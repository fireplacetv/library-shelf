"""The output interface. The core never imports a specific output.

To add an output: implement `Output`, then register it under the `library_shelf.outputs`
entry-point group (built-ins are listed in `_BUILTIN_OUTPUTS`).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from ..models import Change, Snapshot
from ..plugins import configured_plugins


@dataclass(frozen=True)
class OutputResult:
    name: str
    ok: bool
    message: str = ""  # must not contain titles or secrets: it is logged in CI


@runtime_checkable
class Output(Protocol):
    name: str

    def configure(self, env: Mapping[str, str]) -> bool:
        """Read settings from env. Return True if this output has what it needs."""
        ...

    def write(self, snapshot: Snapshot, changes: list[Change]) -> OutputResult:
        """Send the data. Outputs that keep their own history may ignore `changes`."""
        ...


def _files():
    from . import files

    return files


_BUILTIN_OUTPUTS = {
    "markdown": lambda: _files().MarkdownFileOutput,
    "json": lambda: _files().JsonFileOutput,
}


def select_outputs(env: Mapping[str, str]) -> list[Output]:
    """LIBRARY_SHELF_OUTPUTS=a,b runs exactly those; otherwise every configured output."""
    wanted = [n.strip() for n in (env.get("LIBRARY_SHELF_OUTPUTS") or "").split(",") if n.strip()]
    return list(
        configured_plugins("output", "library_shelf.outputs", _BUILTIN_OUTPUTS, env, wanted)
    )


def run_outputs(
    outputs: list[Output], snapshot: Snapshot, changes: list[Change]
) -> list[OutputResult]:
    """Run every output. One failing never stops the others."""
    results = []
    for out in outputs:
        try:
            result = out.write(snapshot, changes)
        except Exception as e:  # report the type only; messages may hold private data
            result = OutputResult(out.name, False, f"failed ({type(e).__name__})")
        results.append(result)
    return results
