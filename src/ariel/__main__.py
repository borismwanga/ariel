"""Command line: `ariel serve`, `ariel chat`, `ariel set-key`, `ariel set-password`."""

import argparse
import asyncio
import getpass
import sys

from ariel.config import Settings, read_secret, write_secret
from ariel.conversation.turn import Ariel
from ariel.memory.store import Store
from ariel.router.claude import Claude, Reply

API_KEY = "anthropic-api-key"
LOGIN_HASH = "login-hash"


def build(settings: Settings) -> tuple[Ariel, Store]:
    store = Store(settings.db_path)
    return Ariel(settings, store, Claude(read_secret(API_KEY))), store


def serve(settings: Settings) -> None:
    import uvicorn

    from ariel.web.app import create_app

    password_hash = read_secret(LOGIN_HASH)
    if not password_hash:
        sys.exit("No login password set. Run: ariel set-password")
    ariel, store = build(settings)
    uvicorn.run(create_app(ariel, store, password_hash), host=settings.host, port=settings.port,
                proxy_headers=True, forwarded_allow_ips="*")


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
                print(f"\n   · {item.model}\n")
            else:
                print(item, end="", flush=True)


def set_key() -> None:
    key = getpass.getpass("Anthropic API key (input hidden): ").strip()
    if not key.startswith("sk-ant-"):
        sys.exit("That doesn't look like an Anthropic API key (sk-ant-…). Nothing stored.")
    print(f"Stored in {write_secret(API_KEY, key)} (readable by you only).")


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
    sub.add_parser("set-key", help="store the Anthropic API key")
    sub.add_parser("set-password", help="set the web login password")
    args = parser.parse_args()

    settings = Settings.from_env()
    if args.command == "serve":
        serve(settings)
    elif args.command == "chat":
        asyncio.run(chat(settings, args.new))
    elif args.command == "set-key":
        set_key()
    else:
        set_password()


if __name__ == "__main__":
    main()
