"""One sync run: fetch, compare with saved state, write outputs, save state."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from .config import Account
from .diff import compute_changes, snapshot_to_save
from .fetch import Fetcher, fetch_snapshot
from .models import Change, Snapshot
from .outputs import Output, OutputResult, run_outputs, select_outputs
from .state import StateStore, select_state_store


@dataclass
class SyncResult:
    snapshot: Snapshot
    changes: list[Change]
    outputs: list[Output]
    store: StateStore | None
    results: list[OutputResult] = field(default_factory=list)  # empty on a dry run


def run_sync(
    accounts: Iterable[Account], env: Mapping[str, str], fetcher: Fetcher, *, dry_run: bool = False
) -> SyncResult:
    """State is saved only if at least one account was read, so a total failure can't
    overwrite good state (see `snapshot_to_save` for partial failures)."""
    outputs = select_outputs(env)
    store = select_state_store(env)
    snapshot = fetch_snapshot(accounts, fetcher)
    previous = store.load_previous() if store else None
    result = SyncResult(snapshot, compute_changes(previous, snapshot), outputs, store)
    if dry_run:
        return result
    result.results = run_outputs(outputs, snapshot, result.changes)
    if store and snapshot.ok_accounts:
        store.save(snapshot_to_save(previous, snapshot))
    return result
