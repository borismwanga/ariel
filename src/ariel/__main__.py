"""Command line: serve, chat, memory (…), calendar (…), episodes, nightly, backup, set-key, set-password."""

import argparse
import asyncio
import getpass
import sys

from ariel.calendars import Calendars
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
    from zoneinfo import ZoneInfo

    from ariel.homelab import Homelab
    ariel = Ariel(settings, store, claude, memory, EffortClassifier(embedder), Reflector(claude, memory),
                  calendars=Calendars(settings), homelab=Homelab(store.db, ZoneInfo(settings.timezone)))
    return ariel, store


def calendar_command(settings: Settings, args: argparse.Namespace) -> None:
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    from ariel import calendars
    path = settings.data_dir / "secrets.env"
    tz = ZoneInfo(settings.timezone)
    today = datetime.now(tz).date()
    if args.action == "add":
        url = getpass.getpass(f"Private ICS address for '{args.name}' (input hidden): ")
        calendars.add(args.name, url, path)
        cal = Calendars(settings)
        events, errors = cal.events(today, today + timedelta(days=13))
        if args.name.lower() in errors:
            sys.exit(f"Stored, but it can't be read: {errors[args.name.lower()]}")
        print(f"Stored '{args.name}'. Readable: {sum(e.calendar == args.name.lower() for e in events)} events "
              "in the next two weeks.")
    elif args.action == "connect":
        from ariel import graph
        name = args.name.strip().lower()
        if not name.replace("-", "").isalnum():
            sys.exit("Calendar names are letters, digits and dashes, like work.")
        mode = "busy-only" if args.busy_only else "details"
        graph.connect(name, args.tenant, args.client, mode, path)
        events, errors = Calendars(settings).events(today, today + timedelta(days=13))
        if name in errors:
            sys.exit(f"Signed in, but the calendar can't be read: {errors[name]}")
        print(f"Connected '{name}' ({mode}). Readable: {sum(e.calendar == name for e in events)} events in the "
              "next two weeks.")
    elif args.action == "list":
        found = calendars.sources(path)
        print("\n".join(f"{n}  ({'Microsoft 365 sign-in' if k == 'graph' else 'ICS address'})"
                        for n, k in found.items()) or "No calendars connected.")
    elif args.action == "remove":
        print("removed" if calendars.remove(args.name, path) else f"no calendar '{args.name}'")
    elif args.action == "show":
        cal = Calendars(settings)
        events, errors = cal.events(today, today + timedelta(days=args.days - 1))
        for e in events:
            print(e.describe(tz, today))
        for name, err in errors.items():
            print(f"! {name}: {err}")
        if not events and not errors:
            print("Nothing scheduled." if cal.configured else "No calendars connected.")


def diary(ariel: Ariel) -> Episodes:
    return Episodes(ariel.claude, ariel.store, ariel.memory, ariel.settings.timezone)


def serve(settings: Settings) -> None:
    import uvicorn

    from ariel.web.app import create_app

    password_hash = read_secret(LOGIN_HASH)
    if not password_hash:
        sys.exit("No login password set. Run: ariel set-password")
    from ariel.initiative import Initiative
    ariel, store = build(settings)
    uvicorn.run(create_app(ariel, store, password_hash, diary(ariel), Initiative(ariel)), host=settings.host,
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

    cal = sub.add_parser("calendar", help="connect calendars (read-only, private ICS addresses)")
    cal_sub = cal.add_subparsers(dest="action", required=True)
    cal_sub.add_parser("add", help="store a calendar's private ICS address (asked with hidden input)").add_argument(
        "name", help="a short name, e.g. personal, work, outlook")
    connect = cal_sub.add_parser("connect", help="sign in to a Microsoft 365 calendar (Graph, device code)")
    connect.add_argument("name", help="a short name, e.g. work")
    connect.add_argument("--tenant", required=True, help="the Entra ID tenant id (or domain)")
    connect.add_argument("--client", required=True, help="the app registration's application (client) id")
    connect.add_argument("--busy-only", action="store_true", help="keep only when Boris is busy, never what")
    cal_sub.add_parser("list", help="connected calendars (names only)")
    cal_sub.add_parser("remove", help="forget a calendar").add_argument("name")
    cal_sub.add_parser("show", help="upcoming events").add_argument("days", type=int, nargs="?", default=7)
    ep = sub.add_parser("episodes", help="write diary entries for quiet conversations now")
    ep.add_argument("--quiet", type=int, default=30, help="minutes of silence before a conversation counts (default 30)")
    br = sub.add_parser("brief", help="this morning's brief, written now (shown, not pushed)")
    br.add_argument("--push", action="store_true", help="also push it to the phone (a test; not the morning's)")
    sub.add_parser("review", help="this week's review, written now (shown, not pushed)")
    sub.add_parser("nudges", help="what could be worth a nudge right now (no message, no cost)")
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
    elif args.command == "calendar":
        calendar_command(settings, args)
    elif args.command == "episodes":
        ariel, _ = build(settings)
        for mid in asyncio.run(diary(ariel).run_due(quiet=args.quiet * 60)):
            print(describe(ariel.memory.get(mid)))
    elif args.command in ("brief", "review", "nudges"):
        from datetime import datetime

        from ariel.initiative import Initiative
        ariel, _ = build(settings)
        puck = Initiative(ariel)
        now = datetime.now(puck.tz)
        if args.command == "review":
            sent = asyncio.run(puck.review(now, asked=True))
            print(sent["text"] if sent else "Ariel had nothing to say.")
        elif args.command == "nudges":
            print("\n".join(f"{r.key}: {r.text}" for r in puck.reasons(now)) or "Nothing worth a nudge now.")
        else:
            sent = asyncio.run(puck.brief(now, asked=not args.push, test=args.push))
            print(sent["text"] if sent else "Ariel had nothing to say.")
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
