import argparse
import json
from pathlib import Path
from typing import Any

from apps.goals.schema import load_goal
from apps.learning.models import LearningProposal
from apps.learning.service import export_reviewed, propose, summary
from config.settings import Settings
from database.session import make_engine, make_session_factory


def register(actions: Any) -> None:
    learning = actions.add_parser("learning", help="Offline ranking improvement proposals")
    commands = learning.add_subparsers(dest="learning_action", required=True)
    candidate = commands.add_parser("propose")
    candidate.add_argument("--goal", type=Path, required=True)
    candidate.add_argument("--fixture", action="store_true")
    show = commands.add_parser("show")
    show.add_argument("proposal_id", type=int)
    export = commands.add_parser("export")
    export.add_argument("proposal_id", type=int)
    export.add_argument("--goal", type=Path, required=True)
    export.add_argument("--output", type=Path, required=True)
    export.add_argument("--reviewed", action="store_true", required=True)


def handle(args: argparse.Namespace) -> None:
    engine = make_engine(Settings().database_url)
    try:
        with make_session_factory(engine).begin() as session:
            if args.learning_action == "propose":
                proposal = propose(
                    session, load_goal(args.goal), "fixture" if args.fixture else "live"
                )
            else:
                proposal = session.get(LearningProposal, args.proposal_id)
                if proposal is None:
                    raise ValueError("Learning proposal not found")
                if args.learning_action == "export":
                    goal = load_goal(args.goal)
                    if proposal.mode == "live" and propose(session, goal, "live").id != proposal.id:
                        raise ValueError("Feedback or goal changed; review a fresh proposal")
                    export_reviewed(proposal, goal, args.output)
            result = summary(proposal)
        print(json.dumps(result, indent=2))
    finally:
        engine.dispose()
