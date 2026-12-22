import argparse
import json
from collections.abc import Sequence

from alembic import command
from alembic.config import Config

from config.settings import Settings


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="toda")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("health", help="Show the CLI service identity")
    actions.add_parser("migrate", help="Apply database migrations")
    args = parser.parse_args(argv)
    if args.action == "health":
        print(json.dumps({"status": "ok", "service": Settings().app_name}))
    elif args.action == "migrate":
        command.upgrade(Config("alembic.ini"), "head")


if __name__ == "__main__":
    main()
