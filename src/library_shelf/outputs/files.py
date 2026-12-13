"""Local file outputs, for running on your own computer (e.g. from cron). Never used in CI."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from ..models import Change, Snapshot
from ..plugins import json_text, path_from_env, write_text_atomic
from ..render import reading_list_markdown
from .base import OutputResult


class _FileOutput:
    name = ""
    env_var = ""

    def __init__(self) -> None:
        self.path: Path | None = None

    def configure(self, env: Mapping[str, str]) -> bool:
        self.path = path_from_env(env, self.env_var)
        return self.path is not None

    def render(self, snapshot: Snapshot, changes: list[Change]) -> str:
        raise NotImplementedError

    def write(self, snapshot: Snapshot, changes: list[Change]) -> OutputResult:
        assert self.path is not None
        write_text_atomic(self.path, self.render(snapshot, changes))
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
        return json_text(snapshot.to_dict() | {"changes": [c.to_dict() for c in changes]})
