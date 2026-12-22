import argparse
import json
import time
from pathlib import Path
from typing import Any

from sqlalchemy import select

from apps.research.models import ResearchRun
from apps.research.replay import VERSION, evaluate
from apps.research.schema import load_study
from apps.sources.collection import digest
from config.settings import Settings
from database.session import make_engine, make_session_factory


def register(actions: Any) -> None:
    research = actions.add_parser("research", help="Offline financial forecast studies")
    commands = research.add_subparsers(dest="research_action", required=True)
    replay = commands.add_parser("replay")
    replay.add_argument("file", type=Path)
    report = commands.add_parser("show")
    report.add_argument("run_id", type=int)


def handle(args: argparse.Namespace) -> None:
    engine = make_engine(Settings().database_url)
    try:
        with make_session_factory(engine).begin() as session:
            if args.research_action == "replay":
                study = load_study(args.file)
                snapshot = study.model_dump(mode="json")
                input_hash = digest([VERSION, snapshot])
                run = session.scalar(
                    select(ResearchRun).where(ResearchRun.input_hash == input_hash)
                )
                if run is None:
                    run = ResearchRun(
                        input_hash=input_hash,
                        mode=study.mode,
                        created_at=int(time.time()),
                        input_snapshot=snapshot,
                        report=evaluate(study),
                    )
                    session.add(run)
                    session.flush()
            else:
                run = session.get(ResearchRun, args.run_id)
                if run is None:
                    raise ValueError("Research run not found")
            result = {"run_id": run.id, "input_hash": run.input_hash, **run.report}
        print(json.dumps(result, indent=2))
    finally:
        engine.dispose()
