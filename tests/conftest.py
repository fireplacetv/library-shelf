from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

from library_shelf.config import Account
from library_shelf.fetch import FetchError
from library_shelf.models import ShelfItem, Snapshot, Status, make_key

TODAY = date(2026, 12, 13)
SF = Account(label="SFPL", subdomain="sfpl", card="21223000000000", pin="9999")
OAK = Account(label="Oakland", subdomain="oaklandlibrary", card="21321000000000", pin="8888")
SECRETS = ("21223000000000", "9999", "21321000000000", "8888")


def item(
    title: str,
    account: Account = SF,
    status: Status = Status.CHECKED_OUT,
    due_in: int | None = 10,
    **kw,
) -> ShelfItem:
    fields = dict(
        key=make_key(account.subdomain, None, title, "Book"),
        account=account.label,
        title=title,
        status=status,
        format="Book",
    )
    if status == Status.CHECKED_OUT and due_in is not None:
        fields["due"] = TODAY + timedelta(days=due_in)
    fields.update(kw)
    return ShelfItem(**fields)


def snap(*items: ShelfItem, errors=None, accounts=("SFPL", "Oakland"), on=TODAY) -> Snapshot:
    return Snapshot(
        taken_on=on, items=tuple(items), errors=dict(errors or {}), accounts=tuple(accounts)
    )


class FakeFetcher:
    """Returns canned items per account label; raises for labels in `fail`."""

    def __init__(self, items_by_label: dict[str, list[ShelfItem]], fail: set[str] = frozenset()):
        self.items_by_label = items_by_label
        self.fail = fail

    def fetch(self, account, today):
        if account.label in self.fail:
            raise FetchError("login rejected")
        return list(self.items_by_label.get(account.label, []))


@pytest.fixture
def accounts_env(tmp_path, monkeypatch):
    """A clean environment with two accounts and no config file."""
    for k in list(__import__("os").environ):
        if k.startswith("LIBRARY_SHELF") or k == "LIBRARY_ACCOUNTS":
            monkeypatch.delenv(k)
    monkeypatch.setenv("LIBRARY_SHELF_CONFIG", str(tmp_path / "missing.json"))
    monkeypatch.setenv(
        "LIBRARY_ACCOUNTS",
        json.dumps(
            [
                {"label": "SFPL", "subdomain": "sfpl", "card": SF.card, "pin": SF.pin},
                {
                    "label": "Oakland",
                    "subdomain": "oaklandlibrary",
                    "card": OAK.card,
                    "pin": OAK.pin,
                },
            ]
        ),
    )
    return tmp_path
