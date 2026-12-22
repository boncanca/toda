import argparse
import json
from pathlib import Path
from typing import Any

from apps.evaluation.service import report, run_evaluation
from apps.goals.schema import load_goal
from apps.sources.registry import SourceRegistry
from config.settings import Settings
from database.session import make_engine, make_session_factory


def register(actions: Any) -> None:
    evaluate = actions.add_parser("evaluate", help="Evaluate a configured procurement goal")
    evaluate.add_argument("--goal", type=Path, required=True)
    evaluate.add_argument("--fixture", action="store_true", help="Evaluate offline fixtures only")
    evaluate.add_argument("--limit", type=int, default=3)
    previous = actions.add_parser("report", help="Show a previous evaluation")
    previous.add_argument("run_id", type=int)
    previous.add_argument("--limit", type=int, default=3)


def handle(args: argparse.Namespace) -> None:
    if not 1 <= args.limit <= 20:
        raise ValueError("Report limit must be between 1 and 20")
    settings = Settings()
    engine = make_engine(settings.database_url)
    try:
        factory = make_session_factory(engine)
        if args.action == "evaluate":
            goal = load_goal(args.goal)
            result = run_evaluation(
                factory,
                goal,
                SourceRegistry(settings.sources_file).load(),
                mode="fixture" if args.fixture else "live",
            )
            run_id = result["run_id"]
        else:
            run_id = args.run_id
        with factory() as session:
            print(json.dumps(report(session, run_id, args.limit), indent=2))
    finally:
        engine.dispose()
