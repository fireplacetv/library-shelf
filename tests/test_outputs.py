import json

import pytest

from library_shelf.models import Snapshot
from library_shelf.outputs import OutputResult, run_outputs, select_outputs
from library_shelf.outputs.files import JsonFileOutput, MarkdownFileOutput
from library_shelf.state import JsonFileStateStore, select_state_store

from .conftest import item, snap


class Broken:
    name = "broken"

    def configure(self, env):
        return True

    def write(self, snapshot, changes):
        raise RuntimeError("secret title in here")


class Recorder:
    name = "recorder"

    def __init__(self):
        self.calls = []

    def configure(self, env):
        return True

    def write(self, snapshot, changes):
        self.calls.append((snapshot, changes))
        return OutputResult(self.name, True)


def test_selects_only_configured_outputs(tmp_path):
    assert select_outputs({}) == []
    outs = select_outputs({"LIBRARY_SHELF_MARKDOWN_FILE": str(tmp_path / "a.md")})
    assert [o.name for o in outs] == ["markdown"]


def test_explicit_selection_validates():
    with pytest.raises(ValueError, match="unknown output"):
        select_outputs({"LIBRARY_SHELF_OUTPUTS": "nope"})
    with pytest.raises(ValueError, match="settings are missing"):
        select_outputs({"LIBRARY_SHELF_OUTPUTS": "markdown"})


def test_failing_output_does_not_stop_others_or_leak():
    rec = Recorder()
    results = run_outputs([Broken(), rec], snap(item("Piranesi")), [])
    assert results[0] == OutputResult("broken", False, "failed (RuntimeError)")
    assert results[1].ok and len(rec.calls) == 1


def test_file_outputs_write(tmp_path):
    s = snap(item("Piranesi", author="Susanna Clarke"))
    md, js = MarkdownFileOutput(), JsonFileOutput()
    md.configure({"LIBRARY_SHELF_MARKDOWN_FILE": str(tmp_path / "out/list.md")})
    js.configure({"LIBRARY_SHELF_JSON_FILE": str(tmp_path / "out/list.json")})
    assert md.write(s, []).ok and js.write(s, []).ok
    assert "**Piranesi** by Susanna Clarke" in (tmp_path / "out/list.md").read_text()
    data = json.loads((tmp_path / "out/list.json").read_text())
    assert data["items"][0]["title"] == "Piranesi" and data["changes"] == []


def test_json_state_round_trips(tmp_path):
    store = select_state_store({"LIBRARY_SHELF_STATE_FILE": str(tmp_path / "state.json")})
    assert isinstance(store, JsonFileStateStore)
    assert store.load_previous() is None
    s = snap(item("Piranesi"), errors={"Oakland": "x"})
    store.save(s)
    assert store.load_previous() == s
    assert Snapshot.from_dict(s.to_dict()) == s


def test_state_store_selection(tmp_path):
    assert select_state_store({}) is None
    with pytest.raises(ValueError, match="unknown state store"):
        select_state_store({"LIBRARY_SHELF_STATE": "nope"})
    with pytest.raises(ValueError, match="settings are missing"):
        select_state_store({"LIBRARY_SHELF_STATE": "json"})
