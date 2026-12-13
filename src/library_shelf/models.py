"""Data model shared by the fetcher, the diff and every output.

Everything here is plain data with simple types (str, int, bool, date) so it converts
cleanly to dicts for JSON, spreadsheets or a dlt pipeline.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date
from enum import StrEnum
from typing import Any


class Status(StrEnum):
    CHECKED_OUT = "checked_out"
    READY_FOR_PICKUP = "ready_for_pickup"
    IN_TRANSIT = "in_transit"
    WAITING = "waiting"
    PAUSED = "paused"


STATUS_LABELS = {
    Status.CHECKED_OUT: "Checked out",
    Status.READY_FOR_PICKUP: "Ready for pickup",
    Status.IN_TRANSIT: "In transit",
    Status.WAITING: "On hold",
    Status.PAUSED: "Paused",
}


def make_key(subdomain: str, record_id: str | None, title: str, format_: str | None) -> str:
    """Stable identity for an item across runs.

    Prefer the catalog record ID. Until the scraper provides it, fall back to a
    normalized title + format, which is stable unless the library edits the record.
    """
    if record_id:
        return f"{subdomain}:{record_id}"
    norm = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
    return f"{subdomain}:{norm}|{(format_ or '').lower()}"


@dataclass(frozen=True)
class ShelfItem:
    key: str
    account: str  # the account's label
    title: str
    status: Status
    format: str | None = None
    digital: bool = False
    author: str | None = None
    record_id: str | None = None
    catalog_url: str | None = None
    due: date | None = None  # checkouts
    renewable: bool | None = None  # checkouts, best effort
    pickup_by: date | None = None  # ready holds
    queue_position: int | None = None  # waiting holds
    copies: int | None = None  # waiting holds

    def days_left(self, today: date) -> int | None:
        return (self.due - today).days if self.due else None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["status"] = self.status.value
        for k in ("due", "pickup_by"):
            if d[k] is not None:
                d[k] = d[k].isoformat()
        return d


@dataclass(frozen=True)
class Snapshot:
    """Everything fetched in one run."""

    taken_on: date
    items: tuple[ShelfItem, ...]
    errors: dict[str, str] = field(default_factory=dict)  # account label -> message
    accounts: tuple[str, ...] = ()  # every account label that was attempted

    @property
    def ok_accounts(self) -> set[str]:
        return set(self.accounts) - set(self.errors)

    def by_status(self, status: Status) -> list[ShelfItem]:
        return [i for i in self.items if i.status == status]

    def to_dict(self) -> dict[str, Any]:
        return {
            "taken_on": self.taken_on.isoformat(),
            "accounts": list(self.accounts),
            "errors": dict(self.errors),
            "items": [i.to_dict() for i in self.items],
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Snapshot:
        items = []
        for raw in d.get("items", []):
            raw = dict(raw)
            raw["status"] = Status(raw["status"])
            for k in ("due", "pickup_by"):
                if raw.get(k):
                    raw[k] = date.fromisoformat(raw[k])
            items.append(ShelfItem(**raw))
        return cls(
            taken_on=date.fromisoformat(d["taken_on"]),
            items=tuple(items),
            errors=dict(d.get("errors", {})),
            accounts=tuple(d.get("accounts", ())),
        )


class ChangeKind(StrEnum):
    NEW_CHECKOUT = "new_checkout"
    RETURNED = "returned"
    RENEWED = "renewed"
    HOLD_READY = "hold_ready"
    DUE_SOON = "due_soon"


@dataclass(frozen=True)
class Change:
    kind: ChangeKind
    item: ShelfItem
    on: date

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind.value, "on": self.on.isoformat(), "item": self.item.to_dict()}
