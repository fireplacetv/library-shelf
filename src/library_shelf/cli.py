"""Command line: `library-shelf list | sync | mcp`."""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from collections.abc import Callable, Sequence

from .config import ConfigError, Settings, load_settings, select_accounts
from .fetch import Fetcher, WcclsFetcher, fetch_snapshot
from .render import quiet_summary, reading_list_markdown
from .sync import run_sync

# Swappable in tests.
make_fetcher: Callable[[], Fetcher] = WcclsFetcher

EXIT_OK, EXIT_FAILED, EXIT_CONFIG = 0, 1, 2


def cmd_list(settings: Settings, args: argparse.Namespace) -> int:
    snapshot = fetch_snapshot(select_accounts(settings.accounts, args.account), make_fetcher())
    if settings.quiet:
        print(quiet_summary(snapshot))
    elif args.json:
        print(json.dumps(snapshot.to_dict(), indent=2))
    else:
        print(reading_list_markdown(snapshot), end="")
    return EXIT_FAILED if snapshot.errors and not snapshot.ok_accounts else EXIT_OK


def cmd_sync(settings: Settings, args: argparse.Namespace) -> int:
    run = run_sync(settings.accounts, settings.env, make_fetcher(), dry_run=args.dry_run)
    snapshot = run.snapshot

    print(quiet_summary(snapshot, run.changes))
    if not settings.quiet:
        for c in run.changes:
            print(f"  {c.kind.value}: {c.item.title} ({c.item.account})")

    if args.dry_run:
        names = ", ".join(o.name for o in run.outputs) or "none"
        store = run.store.name if run.store else "none"
        print(f"dry run: would write to outputs [{names}]; state store: {store}")
        return EXIT_OK

    if not run.outputs:
        print("warning: no outputs configured; nothing was written", file=sys.stderr)
    for r in run.results:
        detail = f" — {r.message}" if r.message else ""
        print(f"output {r.name}: {'ok' if r.ok else 'FAILED'}{detail}")

    if not snapshot.ok_accounts:
        return EXIT_FAILED
    if args.strict and (snapshot.errors or any(not r.ok for r in run.results)):
        return EXIT_FAILED
    return EXIT_OK


def cmd_mcp(settings: Settings, args: argparse.Namespace) -> int:
    from .mcp_server import run

    run(settings, make_fetcher)
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="library-shelf", description="Your BiblioCommons loans and holds, in one place."
    )
    p.add_argument(
        "--quiet",
        action="store_true",
        help="print counts only, never titles (also LIBRARY_SHELF_QUIET=1)",
    )
    sub = p.add_subparsers(dest="command", required=True)

    pl = sub.add_parser("list", help="print your current loans and holds")
    pl.add_argument("--json", action="store_true", help="print JSON")
    pl.add_argument("--account", help="only this account label")
    pl.set_defaults(func=cmd_list)

    ps = sub.add_parser("sync", help="fetch, compute changes and write to outputs")
    ps.add_argument("--dry-run", action="store_true", help="fetch and diff, but write nothing")
    ps.add_argument(
        "--strict",
        action="store_true",
        help="exit 1 if any account or output failed (after writing what worked)",
    )
    ps.set_defaults(func=cmd_sync)

    pm = sub.add_parser("mcp", help="run the MCP server over stdio")
    pm.set_defaults(func=cmd_mcp)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = load_settings()
        if args.quiet:
            settings = dataclasses.replace(settings, quiet=True)
        return args.func(settings, args)
    except (ConfigError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return EXIT_CONFIG


if __name__ == "__main__":
    sys.exit(main())
