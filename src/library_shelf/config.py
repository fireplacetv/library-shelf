"""Configuration: library accounts and runtime settings.

Everything comes from environment variables (GitHub secrets, a shell, or an MCP config).
Locally, ~/.library-shelf.json can hold the same keys; environment variables win.
Secrets are never included in messages, reprs or logs.
"""

from __future__ import annotations

import json
import os
import re
import stat
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_CONFIG_FILE = Path.home() / ".library-shelf.json"
_SUBDOMAIN_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")


class ConfigError(ValueError):
    """Bad or missing configuration. Messages never contain secret values."""


@dataclass(frozen=True)
class Account:
    label: str
    subdomain: str  # the part before .bibliocommons.com
    card: str = field(repr=False)
    pin: str = field(repr=False)

    @property
    def base_url(self) -> str:
        return f"https://{self.subdomain}.bibliocommons.com"


@dataclass(frozen=True)
class Settings:
    accounts: tuple[Account, ...]
    quiet: bool = False
    env: Mapping[str, str] = field(default_factory=dict, repr=False)


def _truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


def _read_config_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        mode = path.stat().st_mode
        if mode & (stat.S_IRGRP | stat.S_IROTH):
            print(
                f"warning: {path} is readable by other users; run `chmod 600 {path}`",
                file=sys.stderr,
            )
        data = json.loads(path.read_text())
    except json.JSONDecodeError as e:
        raise ConfigError(f"{path} is not valid JSON (line {e.lineno})") from None
    if isinstance(data, list):  # shorthand: the file is just the accounts list
        return {"LIBRARY_ACCOUNTS": data}
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must contain a JSON object or a list of accounts")
    return data


def parse_accounts(raw: Any) -> tuple[Account, ...]:
    """Validate LIBRARY_ACCOUNTS (a JSON string or an already-parsed list)."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError as e:
            raise ConfigError(f"LIBRARY_ACCOUNTS is not valid JSON (line {e.lineno})") from None
    if not isinstance(raw, list) or not raw:
        raise ConfigError("LIBRARY_ACCOUNTS must be a non-empty JSON list of accounts")

    accounts: list[Account] = []
    labels: set[str] = set()
    for i, entry in enumerate(raw):
        where = f"LIBRARY_ACCOUNTS[{i}]"
        if not isinstance(entry, dict):
            raise ConfigError(f"{where} must be an object")
        missing = [k for k in ("subdomain", "card", "pin") if not str(entry.get(k) or "").strip()]
        if missing:
            raise ConfigError(f"{where} is missing: {', '.join(missing)}")
        subdomain = str(entry["subdomain"]).strip().lower()
        if not _SUBDOMAIN_RE.match(subdomain):
            raise ConfigError(
                f"{where}.subdomain should be like 'sfpl' (the part before .bibliocommons.com)"
            )
        label = str(entry.get("label") or subdomain).strip()
        if label in labels:
            raise ConfigError(f"{where}.label '{label}' is used twice; labels must be unique")
        labels.add(label)
        accounts.append(
            Account(
                label=label,
                subdomain=subdomain,
                card=str(entry["card"]).strip(),
                pin=str(entry["pin"]),
            )
        )
    return tuple(accounts)


def load_settings(
    env: Mapping[str, str] | None = None, config_file: Path | None = None
) -> Settings:
    env = dict(os.environ if env is None else env)
    path = Path(env.get("LIBRARY_SHELF_CONFIG") or config_file or DEFAULT_CONFIG_FILE)
    file_values = _read_config_file(path)

    # Environment wins; the file fills gaps. Non-string file values are JSON-encoded.
    merged: dict[str, str] = {
        k: v if isinstance(v, str) else json.dumps(v) for k, v in file_values.items()
    }
    merged.update({k: v for k, v in env.items() if v != ""})

    if "LIBRARY_ACCOUNTS" not in merged:
        raise ConfigError(
            f"No library accounts configured. Set LIBRARY_ACCOUNTS or create {path} (see README)."
        )
    return Settings(
        accounts=parse_accounts(merged["LIBRARY_ACCOUNTS"]),
        quiet=_truthy(merged.get("LIBRARY_SHELF_QUIET")),
        env=merged,
    )


def select_accounts(accounts: tuple[Account, ...], label: str | None) -> tuple[Account, ...]:
    """The account with this label (any case), or every account for None, '' or 'all'."""
    if not label or label.lower() == "all":
        return accounts
    chosen = tuple(a for a in accounts if a.label.lower() == label.lower())
    if not chosen:
        labels = ", ".join(a.label for a in accounts)
        raise ConfigError(f"no account labelled '{label}'. Configured: {labels}")
    return chosen
