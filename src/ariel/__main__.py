"""Command line: serve, chat, memory (…), episodes, nightly, backup, set-key, set-password."""

import argparse
import asyncio
import getpass
import sys

from ariel.config import Settings, read_secret, write_secret
from ariel.conversation.turn import Ariel, Event
from ariel.memory.embed import Embedder
from ariel.memory.episodes import Episodes
from ariel.memory.memories import KINDS, SENSITIVITIES, STABILITIES, Memory, describe
from ariel.memory.reflection import Reflector
from ariel.memory.store import Store
from ariel.router.claude import Claude, Reply
from ariel.router.effort import EffortClassifier

API_KEY = "anthropic-api-key"
LOGIN_HASH = "login-hash"


def open_memory(settings: Settings) -> tuple[Store, Memory, Embedder]:
    store = Store(settings.db_path)
    embedder = Embedder()
    return store, Memory(store.db, embedder, vector=store.vector), embedder


def build(settings: Settings) -> tuple[Ariel, Store]:
    store, memory, embedder = open_memory(settings)
    claude = Claude(read_secret(API_KEY))
    ariel = Ariel(settings, store, claude, memory, EffortClassifier(embedder), Reflector(claude, memory))
    return ariel, store


def diary(ariel: Ariel) -> Episodes:
    return Episodes(ariel.claude, ariel.store, ariel.memory, ariel.settings.timezone)


def serve(settings: Settings) -> None:
    import uvicorn

    from ariel.web.app import create_app

    password_hash = read_secret(LOGIN_HASH)
    if not password_hash:
        sys.exit("No login password set. Run: ariel set-password")
    ariel, store = build(settings)
    uvicorn.run(create_app(ariel, store, password_hash, diary(ariel)), host=settings.host,
                port=settings.port, proxy_headers=True, forwarded_allow_ips="*")


async def chat(settings: Settings, new: bool) -> None:
    ariel, store = build(settings)
    cid = store.new_conversation() if new else store.current_conversation()
    print(f"// ARIEL — conversation {cid} · {settings.chat_model} · /deep for one deeper reply · Ctrl+D to leave\n")
    while True:
        try:
            text = input("▸ ").strip()
        except EOFError:
            print()
            return
        if not text:
            continue
        deep = text.startswith("/deep ")
        text = text.removeprefix("/deep ").strip()
        print()
        async for item in ariel.turn(cid, text, channel="terminal", deep=deep):
            if isinstance(item, Reply):
                if item.stop_reason == "refusal":
                    print("(declined — nothing saved)")
                print(f"\n   · {item.model} · {item.effort}\n")
            elif isinstance(item, Event):
                if item.kind == "turn" and item.data["recalled"]:
                    print(f"   · recalled {', '.join(f'm{i}' for i in item.data['recalled'])}")
                elif item.kind == "memory":
                    print(f"   · {item.data['action']} {item.data.get('id') or item.data.get('query')}")
                elif item.kind == "web":
                    print(f"   · {item.data['action']} {item.data['what']}")
                elif item.kind == "sources":
                    print("\n   sources: " + " · ".join(s["url"] for s in item.data["items"]))
            else:
                print(item, end="", flush=True)


def memory_command(settings: Settings, args: argparse.Namespace) -> None:
    _, memory, _ = open_memory(settings)
    if args.action == "add":
        mid = memory.add(args.text, args.kind, args.stability, args.sensitivity, args.tag or [],
                         replaces=args.replaces)
        print(describe(memory.get(mid)))
    elif args.action == "list":
        statuses = ("proposed",) if args.proposed else None
        for m in memory.all(include_past=args.past, statuses=statuses):
            flags = f"{m['kind']}/{m['stability']}/{m['sensitivity']}" + (f" {m['tags']}" if m["tags"] else "")
            print(f"{describe(m)}  ·  {flags}  ·  {m['source']}")
    elif args.action == "search":
        for m in memory.search(args.text, k=10, include_past=args.past):
            print(describe(m))
    elif args.action == "delete":
        print("deleted" if memory.delete(args.id) else f"no memory m{args.id}")
    elif args.action in ("approve", "reject"):
        ok = getattr(memory, args.action)(args.id)
        print(f"m{args.id} {args.action}d" if ok else f"m{args.id} isn't awaiting approval")
    elif args.action == "reindex":
        print(f"embedded {memory.reindex()} memories")


def set_key() -> None:
    key = getpass.getpass("Anthropic API key (input hidden): ").strip()
    if not key.startswith("sk-ant-"):
        sys.exit("That doesn't look like an Anthropic API key (sk-ant-…). Nothing stored.")
    print(f"Stored in {write_secret(API_KEY, key)} (readable by you only).")


SECRET_NAMES = ("elevenlabs-api-key",)


def set_secret(name: str) -> None:
    value = getpass.getpass(f"{name} (input hidden): ").strip()
    if not value:
        sys.exit("Nothing entered. Nothing stored.")
    print(f"Stored in {write_secret(name, value)} (readable by you only).")


def set_password() -> None:
    from ariel.web.auth import hash_password

    first = getpass.getpass("New Ariel password: ")
    if len(first) < 8 or first != getpass.getpass("Again: "):
        sys.exit("Passwords must match and be at least 8 characters.")
    print(f"Password hash stored in {write_secret(LOGIN_HASH, hash_password(first))}.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="ariel")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("serve", help="run the web app")
    chat_cmd = sub.add_parser("chat", help="talk in the terminal")
    chat_cmd.add_argument("--new", action="store_true", help="start a new conversation")

    mem = sub.add_parser("memory", help="inspect and edit Ariel's memory")
    mem_sub = mem.add_subparsers(dest="action", required=True)
    add = mem_sub.add_parser("add", help="add a memory by hand")
    add.add_argument("text")
    add.add_argument("--kind", choices=KINDS, default="semantic")
    add.add_argument("--stability", choices=STABILITIES, default="stable")
    add.add_argument("--sensitivity", choices=SENSITIVITIES, default="normal")
    add.add_argument("--tag", action="append", help="repeatable, e.g. --tag work")
    add.add_argument("--replaces", type=int, help="id of the memory this one replaces")
    for name in ("list", "search"):
        p = mem_sub.add_parser(name)
        if name == "search":
            p.add_argument("text")
        else:
            p.add_argument("--proposed", action="store_true", help="only memories awaiting approval")
        p.add_argument("--past", action="store_true", help="include memories that are no longer true")
    for name, text in (("delete", "delete a memory for good"), ("approve", "approve a proposed memory"),
                       ("reject", "reject a proposed memory")):
        mem_sub.add_parser(name, help=text).add_argument("id", type=int)
    mem_sub.add_parser("reindex", help="embed memories added while Ollama was down")

    ep = sub.add_parser("episodes", help="write diary entries for quiet conversations now")
    ep.add_argument("--quiet", type=int, default=30, help="minutes of silence before a conversation counts (default 30)")
    sub.add_parser("nightly", help="episodes, encrypted backup to Sol, consolidation (launchd runs it at 03:30)")
    sub.add_parser("backup", help="encrypted backup to Sol, now")
    sub.add_parser("set-key", help="store the Anthropic API key")
    sub.add_parser("set-secret", help="store another secret, e.g. the ElevenLabs API key").add_argument(
        "name", choices=SECRET_NAMES)
    sub.add_parser("set-password", help="set the web login password")
    args = parser.parse_args()

    settings = Settings.from_env()
    if args.command == "serve":
        serve(settings)
    elif args.command == "chat":
        asyncio.run(chat(settings, args.new))
    elif args.command == "memory":
        memory_command(settings, args)
    elif args.command == "episodes":
        ariel, _ = build(settings)
        for mid in asyncio.run(diary(ariel).run_due(quiet=args.quiet * 60)):
            print(describe(ariel.memory.get(mid)))
    elif args.command in ("nightly", "backup"):
        import json

        from ariel import nightly
        if args.command == "backup":
            print(json.dumps(nightly.backup(settings), indent=2))
        else:
            ariel, _ = build(settings)
            report = nightly.run(settings, diary(ariel), ariel.memory)
            print(json.dumps(report, indent=2, default=str))
            sys.exit(1 if report["failures"] else 0)
    elif args.command == "set-key":
        set_key()
    elif args.command == "set-secret":
        set_secret(args.name)
    else:
        set_password()


if __name__ == "__main__":
    main()
