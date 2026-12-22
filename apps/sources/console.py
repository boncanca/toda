"""Interactive setup plus scriptable source management."""

import argparse
import json
from typing import Any

from apps.sources.readers import preview, required_extra
from apps.sources.registry import CATALOG, Source, SourceRegistry


def register(actions: Any) -> None:
    actions.add_parser("setup", help="Interactively choose optional sources")
    sources = actions.add_parser("sources", help="Manage configured sources")
    commands = sources.add_subparsers(dest="source_action", required=True)
    commands.add_parser("catalog", help="List available source types")
    commands.add_parser("list", help="List configured sources")
    add = commands.add_parser("add", help="Configure another source")
    add.add_argument("kind", choices=CATALOG)
    add.add_argument("--name")
    add.add_argument("--location", default="")
    add.add_argument("--interval-minutes", type=int, default=60)
    add.add_argument("--token-env")
    for action in ("enable", "disable", "remove"):
        command = commands.add_parser(action)
        command.add_argument("name")
    configure = commands.add_parser("configure", help="Update a source without reinstalling")
    configure.add_argument("name")
    configure.add_argument("--location")
    configure.add_argument("--interval-minutes", type=int)
    token = configure.add_mutually_exclusive_group()
    token.add_argument("--token-env")
    token.add_argument("--clear-token", action="store_true")
    fetch = commands.add_parser("preview", help="Read a bounded sample without database writes")
    fetch.add_argument("name")
    fetch.add_argument("--limit", type=int, default=10)


def show_catalog() -> None:
    for index, (kind, (description, location, extra)) in enumerate(CATALOG.items(), 1):
        print(f"{index}. {kind}: {description}" + (f" ({location})" if location else ""))
        if extra:
            print(f"   Optional extra: {extra}")


def install_hint(sources: dict[str, Source]) -> None:
    extras = {required_extra(s) for s in sources.values() if s.enabled} - {None}
    if "rss" in extras:
        extras.discard("http")  # RSS already includes HTTP support.
    if extras:
        print(
            "Install enabled source dependencies: uv sync --locked "
            + " ".join(f"--extra {extra}" for extra in sorted(extras))
        )
    print("Use 'uv run toda sources preview NAME' (include the selected --extra) to read a sample.")


def setup(registry: SourceRegistry) -> None:
    existing = registry.load()
    print("Choose any sources (or press Enter to keep your current selection).")
    show_catalog()
    selected = input("Enter numbers separated by commas: ").strip()
    if not selected:
        print("No changes made.")
        return
    keys = list(CATALOG)
    try:
        choices = {int(value.strip()) for value in selected.split(",")}
    except ValueError:
        raise ValueError("Select the numbers shown in the catalog") from None
    if not choices or min(choices) < 1 or max(choices) > len(keys):
        raise ValueError("Select the numbers shown in the catalog")
    for index in sorted(choices):
        kind = keys[index - 1]
        if kind in existing:
            print(f"{kind} is already configured; use sources configure or enable.")
            continue
        location_prompt = CATALOG[kind][1]
        location = input(f"{location_prompt}: ").strip() if location_prompt else ""
        existing[kind] = Source(name=kind, kind=kind, location=location)
    registry.save(existing)
    print("Source configuration saved locally.")
    install_hint(existing)


def handle(args: argparse.Namespace, registry: SourceRegistry) -> None:
    if args.action == "setup":
        setup(registry)
        return
    action = args.source_action
    if action == "catalog":
        show_catalog()
        return
    sources = registry.load()
    if action == "list":
        print(json.dumps([s.model_dump() for s in sources.values()], indent=2))
        return
    if action == "add":
        name = args.name or args.kind
        if name in sources:
            raise ValueError("Source name already exists")
        sources[name] = Source(
            name=name,
            kind=args.kind,
            location=args.location,
            interval_minutes=args.interval_minutes,
            token_env=args.token_env,
        )
    else:
        name = args.name
        if name not in sources:
            raise ValueError("Source not found")
        source = sources[name]
        if action == "preview":
            print(json.dumps(preview(source, args.limit), indent=2))
            return
        if action == "remove":
            del sources[name]
        elif action in {"enable", "disable"}:
            sources[name] = source.model_copy(update={"enabled": action == "enable"})
        elif action == "configure":
            updated = source.model_dump()
            for key in ("location", "interval_minutes", "token_env"):
                value = getattr(args, key)
                if value is not None:
                    updated[key] = value
            if args.clear_token:
                updated["token_env"] = None
            sources[name] = Source.model_validate(updated)
    registry.save(sources)
    print(f"Source {name}: {action} complete.")
    if action in {"add", "enable", "configure"}:
        install_hint(sources)
