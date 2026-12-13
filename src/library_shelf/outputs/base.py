"""The output interface. The core never imports a specific output.

To add an output: implement `Output`, then register it under the
`library_shelf.outputs` entry-point group (or in BUILTIN_OUTPUTS for built-ins).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from importlib.metadata import entry_points
from typing import Protocol, runtime_checkable

from ..models import Change, Snapshot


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


def _builtin_outputs() -> dict[str, type]:
    from .files import JsonFileOutput, MarkdownFileOutput

    return {"markdown": MarkdownFileOutput, "json": JsonFileOutput}


def available_outputs() -> dict[str, type]:
    found = _builtin_outputs()
    for ep in entry_points(group="library_shelf.outputs"):
        found.setdefault(ep.name, ep.load())
    return found


def select_outputs(env: Mapping[str, str]) -> list[Output]:
    """LIBRARY_SHELF_OUTPUTS=a,b runs exactly those; otherwise every configured output."""
    registry = available_outputs()
    wanted = [n.strip() for n in (env.get("LIBRARY_SHELF_OUTPUTS") or "").split(",") if n.strip()]
    selected: list[Output] = []
    if wanted:
        unknown = [n for n in wanted if n not in registry]
        if unknown:
            raise ValueError(
                f"unknown output(s): {', '.join(unknown)}. Available: {', '.join(registry)}"
            )
        for n in wanted:
            out = registry[n]()
            if not out.configure(env):
                raise ValueError(f"output '{n}' is selected but its settings are missing")
            selected.append(out)
        return selected
    for cls in registry.values():
        out = cls()
        if out.configure(env):
            selected.append(out)
    return selected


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
