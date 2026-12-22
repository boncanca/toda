import argparse
import json
from collections.abc import Sequence

from alembic import command
from alembic.config import Config
from pydantic import ValidationError

from apps.automation.console import handle as handle_automation
from apps.automation.console import register as register_automation
from apps.evaluation.console import handle as handle_evaluation
from apps.evaluation.console import register as register_evaluation
from apps.evaluation.feedback_console import handle as handle_feedback
from apps.evaluation.feedback_console import register as register_feedback
from apps.knowledge.console import handle as handle_knowledge
from apps.knowledge.console import register as register_knowledge
from apps.learning.console import handle as handle_learning
from apps.learning.console import register as register_learning
from apps.research.console import handle as handle_research
from apps.research.console import register as register_research
from apps.sources.console import handle, register
from apps.sources.registry import SourceRegistry
from config.settings import Settings


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="toda")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("health", help="Show the CLI service identity")
    actions.add_parser("migrate", help="Apply database migrations")
    register(actions)
    register_evaluation(actions)
    register_knowledge(actions)
    register_feedback(actions)
    register_automation(actions)
    register_learning(actions)
    register_research(actions)
    args = parser.parse_args(argv)
    if args.action == "health":
        print(json.dumps({"status": "ok", "service": Settings().app_name}))
    elif args.action == "migrate":
        command.upgrade(Config("alembic.ini"), "head")
    else:
        try:
            if args.action in {"evaluate", "report"}:
                handle_evaluation(args)
            elif args.action == "research":
                handle_research(args)
            elif args.action == "learning":
                handle_learning(args)
            elif args.action == "automation":
                handle_automation(args)
            elif args.action == "feedback":
                handle_feedback(args)
            elif args.action == "knowledge":
                handle_knowledge(args)
            else:
                handle(args, SourceRegistry(Settings().sources_file))
        except ValidationError as exc:
            # Pydantic errors can contain the user's original input. Do not echo it.
            parser.error("; ".join(error["msg"] for error in exc.errors(include_input=False)))
        except (ValueError, OSError, EOFError) as exc:
            # Avoid disclosing local paths or unexpected values in exceptions.
            if isinstance(exc, (OSError, EOFError)):
                parser.error("Could not read input or local source configuration")
            parser.error(str(exc))


if __name__ == "__main__":
    main()
