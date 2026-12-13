"""Local file outputs, for running on your own computer (e.g. from cron). Never used in CI."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

from ..models import Change, Snapshot
from ..render import reading_list_markdown
from .base import OutputResult


class _FileOutput:
    name = ""
    env_var = ""

    def __init__(self) -> None:
        self.path: Path | None = None

    def configure(self, env: Mapping[str, str]) -> bool:
        value = env.get(self.env_var)
        self.path = Path(value).expanduser() if value else None
        return self.path is not None

    def render(self, snapshot: Snapshot, changes: list[Change]) -> str:
        raise NotImplementedError

    def write(self, snapshot: Snapshot, changes: list[Change]) -> OutputResult:
        assert self.path is not None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(self.render(snapshot, changes))
        return OutputResult(self.name, True, f"wrote {len(snapshot.items)} items")


class MarkdownFileOutput(_FileOutput):
    """Writes the readable list to LIBRARY_SHELF_MARKDOWN_FILE."""

    name = "markdown"
    env_var = "LIBRARY_SHELF_MARKDOWN_FILE"

    def render(self, snapshot: Snapshot, changes: list[Change]) -> str:
        return reading_list_markdown(snapshot)


class JsonFileOutput(_FileOutput):
    """Writes the snapshot and changes to LIBRARY_SHELF_JSON_FILE."""

    name = "json"
    env_var = "LIBRARY_SHELF_JSON_FILE"

    def render(self, snapshot: Snapshot, changes: list[Change]) -> str:
        data = snapshot.to_dict() | {"changes": [c.to_dict() for c in changes]}
        return json.dumps(data, indent=2) + "\n"
