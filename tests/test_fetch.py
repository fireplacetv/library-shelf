from dataclasses import dataclass
from datetime import date
from enum import Enum

import pytest

from library_shelf.fetch import LoginRejected, WcclsFetcher, convert_wccls_item, fetch_snapshot
from library_shelf.models import Status

from .conftest import OAK, SECRETS, SF, TODAY, FakeFetcher, item

# Stand-ins named like wccls's classes (conversion matches on class name).
Format = Enum("Format", ["Book", "eBook", "DownloadableAudiobook"])


@dataclass
class Checkout:
    title: str
    isDigital: bool
    format: Format
    dueDate: date
    renewals: int

    @property
    def renewable(self):
        return not self.isDigital and self.renewals > 0


@dataclass
class HoldNotReady:
    title: str
    isDigital: bool
    format: Format
    activationDate: date
    queuePosition: str
    copies: str


@dataclass
class HoldReady:
    title: str
    isDigital: bool
    format: Format
    expiryDate: date


class ParseError(Exception):
    pass


def test_converts_wccls_types():
    c = convert_wccls_item(SF, Checkout("  Piranesi ", False, Format.Book, date(2026, 12, 20), 1))
    assert (c.title, c.status, c.format, c.due, c.renewable) == (
        "Piranesi",
        Status.CHECKED_OUT,
        "Book",
        date(2026, 12, 20),
        True,
    )
    assert c.key == "sfpl:piranesi|book"
    assert c.account == "SFPL"

    h = convert_wccls_item(SF, HoldNotReady("Intermezzo", False, Format.Book, TODAY, "12", "40"))
    assert (h.status, h.queue_position, h.copies) == (Status.WAITING, 12, 40)

    r = convert_wccls_item(OAK, HoldReady("James", False, Format.eBook, date(2026, 12, 17)))
    assert (r.status, r.pickup_by, r.format) == (
        Status.READY_FOR_PICKUP,
        date(2026, 12, 17),
        "eBook",
    )


def test_uses_record_id_when_wccls_provides_it():
    c = Checkout("Piranesi", False, Format.Book, TODAY, 1)
    c.recordId = "S93C1234567"
    out = convert_wccls_item(SF, c)
    assert out.key == "sfpl:S93C1234567"
    assert out.catalog_url == "https://sfpl.bibliocommons.com/v2/record/S93C1234567"


def test_login_failure_is_clear_and_leaks_nothing():
    def boom(subdomain, card, pin):
        raise ParseError(f"failed for {card}/{pin}")

    with pytest.raises(LoginRejected) as e:
        WcclsFetcher(boom).fetch(SF, TODAY)
    assert not any(s in str(e.value) for s in SECRETS)


def test_network_error_reports_type_only():
    def boom(subdomain, card, pin):
        raise ConnectionError(f"https://x/?card={card}")

    snapshot = fetch_snapshot([SF], WcclsFetcher(boom), TODAY)
    assert snapshot.errors == {"SFPL": "request failed (ConnectionError)"}


def test_one_account_failing_keeps_the_other():
    fetcher = FakeFetcher({"SFPL": [item("Piranesi")]}, fail={"Oakland"})
    s = fetch_snapshot([SF, OAK], fetcher, TODAY)
    assert [i.title for i in s.items] == ["Piranesi"]
    assert s.errors == {"Oakland": "login rejected"}
    assert s.ok_accounts == {"SFPL"}
