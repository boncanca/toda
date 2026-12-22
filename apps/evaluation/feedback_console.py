import argparse
import json
from typing import Any

from apps.evaluation.feedback import LABELS, metrics, record_feedback
from config.settings import Settings
from database.session import make_engine, make_session_factory


def register(actions: Any) -> None:
    feedback = actions.add_parser("feedback", help="Record human reviews and outcomes")
    commands = feedback.add_subparsers(dest="feedback_action", required=True)
    record = commands.add_parser("record")
    record.add_argument("decision_id", type=int)
    label = record.add_mutually_exclusive_group(required=True)
    label.add_argument("--judgment", choices=sorted(LABELS["judgment"]))
    label.add_argument("--outcome", choices=sorted(LABELS["outcome"]))
    record.add_argument("--note", default="")
    report = commands.add_parser("metrics")
    report.add_argument("run_id", type=int)
    report.add_argument("--top", type=int, default=3)


def handle(args: argparse.Namespace) -> None:
    engine = make_engine(Settings().database_url)
    try:
        factory = make_session_factory(engine)
        if args.feedback_action == "record":
            kind = "judgment" if args.judgment else "outcome"
            with factory.begin() as session:
                event = record_feedback(
                    session, args.decision_id, kind, getattr(args, kind), args.note
                )
                result = {
                    "feedback_id": event.id,
                    "decision_id": event.decision_id,
                    "kind": event.kind,
                    "value": event.value,
                }
        else:
            with factory() as session:
                result = metrics(session, args.run_id, args.top)
        print(json.dumps(result, indent=2))
    finally:
        engine.dispose()
