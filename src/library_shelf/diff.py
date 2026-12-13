"""Compute what changed between the previous run and this one. Pure functions, no I/O."""

from __future__ import annotations

from .models import Change, ChangeKind, ShelfItem, Snapshot, Status


def compute_changes(
    previous: Snapshot | None, current: Snapshot, due_soon_days: int = 2
) -> list[Change]:
    """Return the changes outputs should know about.

    - Accounts that errored in *either* run are skipped for new/returned/renewed/ready,
      so a failed login never looks like every book was returned (or borrowed again).
    - On the first run (no previous snapshot) only DUE_SOON is reported, to avoid
      announcing everything as new.
    """
    today = current.taken_on
    changes: list[Change] = []

    for item in current.by_status(Status.CHECKED_OUT):
        days = item.days_left(today)
        if days is not None and days <= due_soon_days:
            changes.append(Change(ChangeKind.DUE_SOON, item, today))

    if previous is None:
        return changes

    comparable = current.ok_accounts - set(previous.errors)
    if previous.accounts:
        comparable &= set(previous.accounts)

    def index(snap: Snapshot, status: Status) -> dict[str, ShelfItem]:
        return {i.key: i for i in snap.by_status(status) if i.account in comparable}

    prev_out = index(previous, Status.CHECKED_OUT)
    cur_out = index(current, Status.CHECKED_OUT)
    prev_ready = index(previous, Status.READY_FOR_PICKUP)
    cur_ready = index(current, Status.READY_FOR_PICKUP)

    for key, item in cur_out.items():
        old = prev_out.get(key)
        if old is None:
            changes.append(Change(ChangeKind.NEW_CHECKOUT, item, today))
        elif item.due and old.due and item.due > old.due:
            changes.append(Change(ChangeKind.RENEWED, item, today))

    for key, item in prev_out.items():
        if key not in cur_out:
            changes.append(Change(ChangeKind.RETURNED, item, today))

    for key, item in cur_ready.items():
        if key not in prev_ready:
            changes.append(Change(ChangeKind.HOLD_READY, item, today))

    return changes


def snapshot_to_save(previous: Snapshot | None, current: Snapshot) -> Snapshot:
    """The snapshot to store as state for next time.

    For an account that errored this run, keep its items from the previous state (when
    that state was good), so the next successful run compares against real data instead
    of reporting every item as new. Accounts with no good state stay marked as errored,
    which makes the next run skip change detection for them once.
    """
    if not current.errors:
        return current
    carried: list = []
    unknown: dict[str, str] = {}
    for label, message in current.errors.items():
        if previous and label in previous.accounts and label not in previous.errors:
            carried.extend(i for i in previous.items if i.account == label)
        else:
            unknown[label] = message
    return Snapshot(
        taken_on=current.taken_on,
        items=current.items + tuple(carried),
        errors=unknown,
        accounts=current.accounts,
    )
