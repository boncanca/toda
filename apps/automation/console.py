import argparse
import json
from pathlib import Path
from typing import Any

from apps.automation.runner import paused, tick
from apps.goals.schema import load_goal
from apps.sources.registry import SourceRegistry
from config.settings import Settings
from database.session import make_engine, make_session_factory


def register(actions: Any) -> None:
    automation = actions.add_parser("automation", help="Run an opt-in local intelligence tick")
    commands = automation.add_subparsers(dest="automation_action", required=True)
    run = commands.add_parser("tick")
    run.add_argument("--goal", type=Path, required=True)
    run.add_argument("--limit", type=int, default=10)
    run.add_argument("--fixture-dir", type=Path, help="Use isolated fixtures named SOURCE.json")


def handle(args: argparse.Namespace) -> None:
    settings = Settings()
    if paused(settings):
        print(json.dumps({"status": "paused", "collections": []}))
        return
    goal = load_goal(args.goal)
    sources = SourceRegistry(settings.sources_file).load()
    engine = make_engine(settings.database_url)
    try:
        result = tick(
            make_session_factory(engine),
            goal,
            sources,
            settings,
            fixture_dir=args.fixture_dir,
            limit=args.limit,
        )
        print(json.dumps(result, indent=2))
    finally:
        engine.dispose()
