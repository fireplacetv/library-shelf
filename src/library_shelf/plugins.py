"""Registries for outputs and state stores.

Built-ins are listed by their owning module; anything else registers under an entry-point
group. Nothing is imported until it is chosen, so an unused plugin's dependencies never load.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator, Mapping, Sequence
from importlib.metadata import entry_points
from pathlib import Path
from typing import Any

from .config import ConfigError

Loader = Callable[[], type]


def registry(group: str, builtins: Mapping[str, Loader]) -> dict[str, Loader]:
    """Name -> loader. Built-ins come first and win over an entry point of the same name."""
    found = dict(builtins)
    for ep in entry_points(group=group):
        found.setdefault(ep.name, ep.load)
    return found


def configured_plugins(
    kind: str,
    group: str,
    builtins: Mapping[str, Loader],
    env: Mapping[str, str],
    wanted: Sequence[str] = (),
) -> Iterator[Any]:
    """Yield configured plugin instances.

    With `wanted`, exactly those, and a missing or unconfigured one is a ConfigError.
    Otherwise every registered plugin whose `configure(env)` returns True.
    """
    found = registry(group, builtins)
    unknown = [n for n in wanted if n not in found]
    if unknown:
        raise ConfigError(f"unknown {kind}(s): {', '.join(unknown)}. Available: {', '.join(found)}")
    for name in wanted or found:
        plugin = found[name]()()
        if plugin.configure(env):
            yield plugin
        elif wanted:
            raise ConfigError(f"{kind} '{name}' is selected but its settings are missing")


# --- helpers for plugins that keep a local file -------------------------------------


def path_from_env(env: Mapping[str, str], var: str) -> Path | None:
    value = env.get(var)
    return Path(value).expanduser() if value else None


def json_text(data: Any) -> str:
    return json.dumps(data, indent=2) + "\n"


def write_text_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text)
    tmp.replace(path)  # atomic on the same filesystem
