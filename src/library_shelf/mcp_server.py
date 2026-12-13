"""MCP server: lets Claude ask about your loans and holds live. Requires the `mcp` extra."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .config import Settings
from .fetch import Fetcher, fetch_snapshot
from .models import Status
from .render import reading_list_markdown


def run(settings: Settings, make_fetcher: Callable[[], Fetcher]) -> None:
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as e:
        raise SystemExit(
            "The MCP server needs the 'mcp' extra: uv run --extra mcp library-shelf mcp"
        ) from e

    server = FastMCP("library-shelf")

    def snapshot(account: str = "all"):
        accounts = settings.accounts
        if account and account.lower() not in ("all", ""):
            accounts = tuple(a for a in accounts if a.label.lower() == account.lower())
        return fetch_snapshot(accounts, make_fetcher())

    @server.tool()
    def reading_list() -> str:
        """Everything checked out across the user's library cards, sorted by due date, plus
        holds ready for pickup, in transit and waiting. Use for "what do I have to read?",
        "what's due soon?" or "anything to pick up?"."""
        return reading_list_markdown(snapshot())

    @server.tool()
    def checkouts(account: str = "all") -> dict[str, Any]:
        """Checked-out items with due date, format and renewability.
        account: 'all' or one account label."""
        snap = snapshot(account)
        rows = [i.to_dict() for i in snap.by_status(Status.CHECKED_OUT)]
        return {"checkouts": rows, "errors": snap.errors}

    @server.tool()
    def holds(account: str = "all") -> dict[str, Any]:
        """Holds: ready_for_pickup, in_transit, waiting (queue position) and paused.
        account: 'all' or one account label."""
        snap = snapshot(account)
        rows = [i.to_dict() for i in snap.items if i.status != Status.CHECKED_OUT]
        return {"holds": rows, "errors": snap.errors}

    server.run()
