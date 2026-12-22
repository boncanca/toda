import argparse
import json
from typing import Any

from apps.knowledge.retrieval import search
from apps.sources.registry import SourceRegistry
from config.settings import Settings
from database.session import make_engine, make_session_factory


def register(actions: Any) -> None:
    knowledge = actions.add_parser("knowledge", help="Retrieve stored evidence")
    commands = knowledge.add_subparsers(dest="knowledge_action", required=True)
    find = commands.add_parser("search", help="Search evidence with source-version citations")
    find.add_argument("query")
    find.add_argument("--source", action="append", required=True)
    find.add_argument("--limit", type=int, default=10)
    find.add_argument("--fixture", action="store_true")
    find.add_argument("--history", action="store_true")


def handle(args: argparse.Namespace) -> None:
    settings = Settings()
    engine = make_engine(settings.database_url)
    try:
        with make_session_factory(engine)() as session:
            rows = search(
                session,
                SourceRegistry(settings.sources_file).load(),
                args.source,
                args.query,
                mode="fixture" if args.fixture else "live",
                limit=args.limit,
                include_history=args.history,
            )
        print(
            json.dumps({"mode": "fixture" if args.fixture else "live", "results": rows}, indent=2)
        )
    finally:
        engine.dispose()
