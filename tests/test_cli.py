import json

import pytest

from library_shelf import cli

from .conftest import OAK, SECRETS, SF, FakeFetcher, item


@pytest.fixture
def fake(monkeypatch):
    def install(items_by_label, fail=frozenset()):
        monkeypatch.setattr(cli, "make_fetcher", lambda: FakeFetcher(items_by_label, set(fail)))

    return install


def test_list_prints_reading_list(accounts_env, fake, capsys):
    fake({"SFPL": [item("Piranesi")], "Oakland": [item("James", account=OAK)]})
    assert cli.main(["list"]) == 0
    out = capsys.readouterr().out
    assert "Piranesi" in out and "James" in out


def test_quiet_never_prints_titles_or_secrets(accounts_env, fake, capsys, monkeypatch):
    fake({"SFPL": [item("Piranesi")]}, fail={"Oakland"})
    monkeypatch.setenv("LIBRARY_SHELF_JSON_FILE", str(accounts_env / "out.json"))
    monkeypatch.setenv("LIBRARY_SHELF_STATE_FILE", str(accounts_env / "state.json"))
    code = cli.main(["--quiet", "sync", "--strict"])
    captured = capsys.readouterr()
    text = captured.out + captured.err
    assert code == 1  # strict + one account failed
    assert "Piranesi" not in text
    assert not any(s in text for s in SECRETS)
    assert "SFPL: 1 items · Oakland: error" in text
    # ...but the files were still written with what worked
    assert json.loads((accounts_env / "out.json").read_text())["items"][0]["title"] == "Piranesi"


def test_sync_reports_changes_between_runs(accounts_env, fake, capsys, monkeypatch):
    monkeypatch.setenv("LIBRARY_SHELF_STATE_FILE", str(accounts_env / "state.json"))
    monkeypatch.setenv("LIBRARY_SHELF_JSON_FILE", str(accounts_env / "out.json"))
    fake({"SFPL": [item("Piranesi")]})
    assert cli.main(["sync"]) == 0
    fake({"SFPL": [item("Piranesi"), item("James")]})
    assert cli.main(["sync"]) == 0
    changes = json.loads((accounts_env / "out.json").read_text())["changes"]
    assert [(c["kind"], c["item"]["title"]) for c in changes] == [("new_checkout", "James")]


def test_dry_run_writes_nothing(accounts_env, fake, capsys, monkeypatch):
    monkeypatch.setenv("LIBRARY_SHELF_STATE_FILE", str(accounts_env / "state.json"))
    fake({"SFPL": [item("Piranesi")]})
    assert cli.main(["sync", "--dry-run"]) == 0
    assert not (accounts_env / "state.json").exists()
    assert "dry run" in capsys.readouterr().out


def test_all_accounts_failing_exits_nonzero(accounts_env, fake):
    fake({}, fail={"SFPL", "Oakland"})
    assert cli.main(["sync"]) == 1


def test_config_error_exit_code(accounts_env, monkeypatch, capsys):
    monkeypatch.setenv("LIBRARY_ACCOUNTS", "not json")
    assert cli.main(["list"]) == 2
    assert "not valid JSON" in capsys.readouterr().err


def test_unknown_account_label(accounts_env, fake, capsys):
    fake({})
    assert cli.main(["list", "--account", "nope"]) == 2
    assert SF.label in capsys.readouterr().err
