"""State stores remember the previous snapshot so the core can compute changes.

Exactly one state store is used per run. Built-in: a local JSON file. Others (the
Google Sheet's Current tab, Postgres) register under the `library_shelf.state`
entry-point group.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Protocol, runtime_checkable

from .models import Snapshot
from .plugins import configured_plugins, json_text, path_from_env, write_text_atomic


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
        self.path = path_from_env(env, "LIBRARY_SHELF_STATE_FILE")
        return self.path is not None

    def load_previous(self) -> Snapshot | None:
        if not self.path or not self.path.exists():
            return None
        return Snapshot.from_dict(json.loads(self.path.read_text()))

    def save(self, snapshot: Snapshot) -> None:
        assert self.path is not None
        write_text_atomic(self.path, json_text(snapshot.to_dict()))


_BUILTIN_STATE_STORES = {"json": lambda: JsonFileStateStore}


def select_state_store(env: Mapping[str, str]) -> StateStore | None:
    """LIBRARY_SHELF_STATE names the store; otherwise the first configured one, if any."""
    wanted = (env.get("LIBRARY_SHELF_STATE") or "").strip()
    stores = configured_plugins(
        "state store", "library_shelf.state", _BUILTIN_STATE_STORES, env, [wanted] if wanted else []
    )
    return next(stores, None)
