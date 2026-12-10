"""Administration commands: create-server, rotate-key, hash-password."""

import argparse
import asyncio
import getpass
import sys
from collections.abc import Sequence

from openops.core.config import get_settings
from openops.core.passwords import hash_password
from openops.db import create_engine, session_factory
from openops.services.servers import (
    ServerExistsError,
    ServerNotFoundError,
    register_server,
    rotate_key,
)

KEY_NOTICE = "Store this key now: it is shown only once and cannot be recovered."


async def _run(command: str, name: str) -> int:
    engine = create_engine(get_settings().database_url)
    try:
        async with session_factory(engine)() as session:
            if command == "create-server":
                try:
                    _, key = await register_server(session, name)
                except ServerExistsError:
                    print(f"A server named {name!r} already exists.", file=sys.stderr)
                    return 1
                print(f"Created server {name!r}.")
            else:
                try:
                    key = await rotate_key(session, name)
                except ServerNotFoundError:
                    print(f"No server named {name!r}.", file=sys.stderr)
                    return 1
                print(f"Rotated the key of {name!r}; the previous key no longer works.")
            print(f"API key: {key}")
            print(KEY_NOTICE)
            return 0
    finally:
        await engine.dispose()


def _hash_password(from_stdin: bool) -> int:
    """Print the argon2id hash for OPENOPS_ADMIN_PASSWORD_HASH. The password is never echoed."""
    password = sys.stdin.readline().rstrip("\n") if from_stdin else getpass.getpass("Password: ")
    if not password:
        print("The password must not be empty.", file=sys.stderr)
        return 1
    print(hash_password(password))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="openops-admin")
    commands = parser.add_subparsers(dest="command", required=True)
    hasher = commands.add_parser(
        "hash-password", help="print the hash to use as OPENOPS_ADMIN_PASSWORD_HASH"
    )
    hasher.add_argument("--stdin", action="store_true", help="read the password from stdin")
    for command, help_text in (
        ("create-server", "register a server and print its API key"),
        ("rotate-key", "replace a server's API key"),
    ):
        sub = commands.add_parser(command, help=help_text)
        sub.add_argument("name")
    args = parser.parse_args(argv)
    if args.command == "hash-password":
        return _hash_password(args.stdin)
    return asyncio.run(_run(args.command, args.name))


if __name__ == "__main__":
    raise SystemExit(main())
