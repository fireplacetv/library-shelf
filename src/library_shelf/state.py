"""State stores remember the previous snapshot so the core can compute changes.

Exactly one state store is used per run. Built-in: a local JSON file. Others (the
Google Sheet's Current tab, Postgres) register under the `library_shelf.state`
entry-point group.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from importlib.metadata import entry_points
from pathlib import Path
from typing import Protocol, runtime_checkable

from .models import Snapshot


@runtime_checkable
class StateStore(Protocol):
    name: str

    def configure(self, env: Mapping[str, str]) -> bool:
        """Read settings from env. Return True if this store has what it needs."""
        ...

    def load_previous(self) -> Snapshot | None:
        """The last saved snapshot, or None on the first run."""
        ...

    def save(self, snapshot: Snapshot) -> None: ...


class JsonFileStateStore:
    """Keeps the last snapshot in a local JSON file (LIBRARY_SHELF_STATE_FILE).

    For local use only: in CI the file would vanish after each run.
    """

    name = "json"

    def __init__(self) -> None:
        self.path: Path | None = None

    def configure(self, env: Mapping[str, str]) -> bool:
        value = env.get("LIBRARY_SHELF_STATE_FILE")
        self.path = Path(value).expanduser() if value else None
        return self.path is not None

    def load_previous(self) -> Snapshot | None:
        if not self.path or not self.path.exists():
            return None
        return Snapshot.from_dict(json.loads(self.path.read_text()))

    def save(self, snapshot: Snapshot) -> None:
        assert self.path is not None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(snapshot.to_dict(), indent=2) + "\n")
        tmp.replace(self.path)  # atomic on the same filesystem


BUILTIN_STATE_STORES: dict[str, type] = {"json": JsonFileStateStore}


def available_state_stores() -> dict[str, type]:
    found = dict(BUILTIN_STATE_STORES)
    for ep in entry_points(group="library_shelf.state"):
        found.setdefault(ep.name, ep.load())
    return found


def select_state_store(env: Mapping[str, str]) -> StateStore | None:
    """LIBRARY_SHELF_STATE names the store; otherwise the first configured one, if any."""
    stores = available_state_stores()
    wanted = (env.get("LIBRARY_SHELF_STATE") or "").strip()
    if wanted:
        if wanted not in stores:
            raise ValueError(f"unknown state store '{wanted}'. Available: {', '.join(stores)}")
        store = stores[wanted]()
        if not store.configure(env):
            raise ValueError(f"state store '{wanted}' is selected but not configured")
        return store
    for cls in stores.values():
        store = cls()
        if store.configure(env):
            return store
    return None
