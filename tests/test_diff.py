from datetime import timedelta

from library_shelf.diff import compute_changes, snapshot_to_save
from library_shelf.models import ChangeKind, Status

from .conftest import OAK, TODAY, item, snap


def kinds(changes):
    return sorted((c.kind.value, c.item.title) for c in changes)


def test_first_run_reports_only_due_soon():
    cur = snap(item("Piranesi", due_in=1), item("The Overstory", due_in=9))
    assert kinds(compute_changes(None, cur)) == [("due_soon", "Piranesi")]


def test_new_returned_renewed_and_ready():
    yesterday = TODAY - timedelta(days=1)
    prev = snap(
        item("Returned Book"),
        item("Renewed Book", due_in=3),
        item("James", status=Status.WAITING, due_in=None),
        on=yesterday,
    )
    cur = snap(
        item("Renewed Book", due_in=24),
        item("New Book"),
        item("James", status=Status.READY_FOR_PICKUP, due_in=None),
    )
    assert kinds(compute_changes(prev, cur)) == [
        ("hold_ready", "James"),
        ("new_checkout", "New Book"),
        ("renewed", "Renewed Book"),
        ("returned", "Returned Book"),
    ]


def test_errored_account_never_looks_returned():
    prev = snap(item("Oak Book", account=OAK), item("SF Book"))
    cur = snap(item("SF Book"), errors={"Oakland": "login rejected"})
    assert compute_changes(prev, cur) == []


def test_recovering_account_compares_against_carried_state():
    day0 = snap(item("Oak Book", account=OAK))
    day1 = snap(errors={"Oakland": "login rejected"})
    saved = snapshot_to_save(day0, day1)
    assert [i.title for i in saved.items] == ["Oak Book"] and saved.errors == {}

    day2 = snap(item("Oak Book", account=OAK), item("Oak New", account=OAK))
    assert kinds(compute_changes(saved, day2)) == [("new_checkout", "Oak New")]


def test_account_with_no_good_state_is_skipped_once():
    day0 = snap(errors={"Oakland": "login rejected"})
    saved = snapshot_to_save(None, day0)
    assert saved.errors == {"Oakland": "login rejected"}
    day1 = snap(item("Oak Book", account=OAK))
    assert compute_changes(saved, day1) == []  # not announced as new


def test_due_soon_includes_overdue():
    cur = snap(item("Late", due_in=-3))
    assert [c.kind for c in compute_changes(None, cur)] == [ChangeKind.DUE_SOON]
