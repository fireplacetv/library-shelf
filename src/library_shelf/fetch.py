"""Fetching loans and holds from BiblioCommons.

The `Fetcher` protocol keeps the scraper swappable. `WcclsFetcher` uses the open-source
`wccls` package, which handles the BiblioCommons login and account pages. It does not
yet return author or catalog record IDs; those come from a planned upstream patch
(see docs/design.md, "Data source").
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import Any, Protocol

from .config import Account
from .models import ShelfItem, Snapshot, Status, make_key


class FetchError(RuntimeError):
    """A failure for one account. The message must not contain secrets or titles."""


class LoginRejected(FetchError):
    pass


class Fetcher(Protocol):
    def fetch(self, account: Account, today: date) -> list[ShelfItem]: ...


# --- wccls -----------------------------------------------------------------------

_WCCLS_STATUS = {
    "Checkout": Status.CHECKED_OUT,
    "HoldReady": Status.READY_FOR_PICKUP,
    "HoldInTransit": Status.IN_TRANSIT,
    "HoldNotReady": Status.WAITING,
    "HoldPaused": Status.PAUSED,
}

_WCCLS_FORMAT = {
    "DownloadableAudiobook": "Audiobook (digital)",
    "eBook": "eBook",
    "Book": "Book",
    "DVD": "DVD",
    "BluRay": "Blu-ray",
    "GraphicNovel": "Graphic novel",
    "Object3D": "Object",
}


def _int_or_none(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def convert_wccls_item(account: Account, item: Any) -> ShelfItem:
    """Turn a wccls item (matched by class name, so tests can use stand-ins) into a ShelfItem."""
    kind = type(item).__name__
    if kind not in _WCCLS_STATUS:
        raise FetchError(f"unexpected item type from wccls: {kind}")
    fmt_enum = getattr(item, "format", None)
    fmt = _WCCLS_FORMAT.get(fmt_enum.name, fmt_enum.name) if fmt_enum is not None else None
    title = " ".join(str(item.title).split())
    # Forward-compatible: picked up automatically once wccls exposes these.
    record_id = getattr(item, "recordId", None) or getattr(item, "record_id", None)
    author = getattr(item, "author", None)

    fields: dict[str, Any] = {}
    if kind == "Checkout":
        fields["due"] = getattr(item, "dueDate", None)
        fields["renewable"] = bool(getattr(item, "renewable", False))
    elif kind == "HoldReady":
        fields["pickup_by"] = getattr(item, "expiryDate", None)
    elif kind == "HoldNotReady":
        fields["queue_position"] = _int_or_none(getattr(item, "queuePosition", None))
        fields["copies"] = _int_or_none(getattr(item, "copies", None))

    return ShelfItem(
        key=make_key(account.subdomain, record_id, title, fmt),
        account=account.label,
        title=title,
        status=_WCCLS_STATUS[kind],
        format=fmt,
        digital=bool(getattr(item, "isDigital", False)),
        author=author,
        record_id=record_id,
        catalog_url=f"{account.base_url}/v2/record/{record_id}" if record_id else None,
        **fields,
    )


class WcclsFetcher:
    def __init__(self, fetch_fn: Callable[[str, str, str], Iterable[Any]] | None = None):
        self._fetch_fn = fetch_fn

    def _fn(self) -> Callable[[str, str, str], Iterable[Any]]:
        if self._fetch_fn is None:
            from wccls import BiblioCommons  # lazy: tests don't need the network stack

            self._fetch_fn = BiblioCommons
        return self._fetch_fn

    def fetch(self, account: Account, today: date) -> list[ShelfItem]:
        try:
            raw = list(self._fn()(account.subdomain, account.card, account.pin))
        except Exception as e:  # never let a library error message (or URL) leak through
            if type(e).__name__ == "ParseError":
                raise LoginRejected(
                    "couldn't read the account pages: check the card number and PIN, "
                    "or the site layout may have changed"
                ) from None
            raise FetchError(f"request failed ({type(e).__name__})") from None
        return [convert_wccls_item(account, it) for it in raw]


# --- orchestration ---------------------------------------------------------------


def fetch_snapshot(
    accounts: Iterable[Account], fetcher: Fetcher, today: date | None = None
) -> Snapshot:
    """Fetch every account in parallel. One account failing never drops another's items."""
    accounts = tuple(accounts)
    today = today or date.today()
    items: list[ShelfItem] = []
    errors: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=max(1, len(accounts))) as pool:
        futures = [(a, pool.submit(fetcher.fetch, a, today)) for a in accounts]
        for account, fut in futures:
            try:
                items.extend(fut.result())
            except FetchError as e:
                errors[account.label] = str(e)
            except Exception as e:  # unexpected bug: report the type only
                errors[account.label] = f"unexpected error ({type(e).__name__})"
    return Snapshot(
        taken_on=today,
        items=tuple(items),
        errors=errors,
        accounts=tuple(a.label for a in accounts),
    )
