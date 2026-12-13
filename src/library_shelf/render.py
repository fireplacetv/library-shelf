"""Human-readable renderings of a snapshot. Used by the CLI, file outputs and the MCP server."""

from __future__ import annotations

from datetime import date

from .models import Change, ShelfItem, Snapshot, Status


def _fmt_day(d: date) -> str:
    return f"{d:%a %b} {d.day}"


def due_phrase(item: ShelfItem, today: date) -> str:
    days = item.days_left(today)
    if days is None:
        return "due date unknown"
    when = _fmt_day(item.due)
    if days < 0:
        return f"OVERDUE by {-days} day{'s' if days != -1 else ''} ({when})"
    if days == 0:
        return f"due TODAY ({when})"
    if days == 1:
        return f"due tomorrow ({when})"
    return f"due in {days} days ({when})"


def reading_list_markdown(snapshot: Snapshot) -> str:
    today = snapshot.taken_on
    out = sorted(
        snapshot.by_status(Status.CHECKED_OUT),
        key=lambda i: (i.days_left(today) if i.due else 10_000, i.title.lower()),
    )
    ready = sorted(snapshot.by_status(Status.READY_FOR_PICKUP), key=lambda i: i.pickup_by or today)
    transit = snapshot.by_status(Status.IN_TRANSIT)
    waiting = sorted(snapshot.by_status(Status.WAITING), key=lambda i: i.queue_position or 9999)

    def by(item) -> str:
        return f" by {item.author}" if item.author else ""

    lines = [f"# My reading list — {today:%B} {today.day}, {today.year}", ""]
    lines.append(f"## Checked out ({len(out)})")
    if out:
        for i in out:
            fmt = f" · {i.format}" if i.format else ""
            due = due_phrase(i, today)
            lines.append(f"- **{i.title}**{by(i)}{fmt} — {due} · {i.account}")
    else:
        lines.append("- Nothing checked out right now.")
    if ready:
        lines += ["", f"## Ready for pickup ({len(ready)})"]
        for i in ready:
            when = f" — pick up by {_fmt_day(i.pickup_by)}" if i.pickup_by else ""
            lines.append(f"- **{i.title}**{by(i)}{when} · {i.account}")
    if transit:
        lines += ["", f"## In transit ({len(transit)})"]
        lines += [f"- {i.title}{by(i)} · {i.account}" for i in transit]
    if waiting:
        lines += ["", f"## On hold ({len(waiting)})"]
        for i in waiting:
            pos = f" — #{i.queue_position} on {i.copies} copies" if i.queue_position else ""
            lines.append(f"- {i.title}{by(i)}{pos} · {i.account}")
    if snapshot.errors:
        lines += ["", "## Problems"]
        lines += [f"- {acct}: {msg}" for acct, msg in snapshot.errors.items()]
    return "\n".join(lines) + "\n"


def quiet_summary(snapshot: Snapshot, changes: list[Change] | None = None) -> str:
    """One line with counts and account labels only — safe for public CI logs."""
    parts = []
    for label in snapshot.accounts:
        if label in snapshot.errors:
            parts.append(f"{label}: error")
        else:
            n = sum(1 for i in snapshot.items if i.account == label)
            parts.append(f"{label}: {n} items")
    line = " · ".join(parts) or "no accounts"
    if changes is not None:
        line += f" · {len(changes)} changes"
    return line
