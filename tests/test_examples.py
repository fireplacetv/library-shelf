"""The example config files in examples/ must load, and use only settings that exist."""

from pathlib import Path

import pytest

from library_shelf.config import load_settings
from library_shelf.outputs import select_outputs
from library_shelf.state import select_state_store

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
KNOWN_SETTINGS = {
    "LIBRARY_ACCOUNTS",
    "LIBRARY_SHELF_QUIET",
    "LIBRARY_SHELF_OUTPUTS",
    "LIBRARY_SHELF_MARKDOWN_FILE",
    "LIBRARY_SHELF_JSON_FILE",
    "LIBRARY_SHELF_STATE_FILE",
    "LIBRARY_SHELF_STATE",
}


def load(name: str):
    return load_settings(env={"LIBRARY_SHELF_CONFIG": str(EXAMPLES / name)})


@pytest.mark.parametrize("name", ["library-shelf.example.json", "accounts.example.json"])
def test_example_loads_with_placeholder_cards(name):
    settings = load(name)
    assert [a.label for a in settings.accounts] == ["SFPL", "Oakland"]
    assert {a.card for a in settings.accounts} == {"YOUR_CARD_NUMBER"}
    assert {a.pin for a in settings.accounts} == {"YOUR_PIN"}
    assert set(settings.env) - {"LIBRARY_SHELF_CONFIG"} <= KNOWN_SETTINGS


def test_full_example_turns_on_file_outputs_and_state():
    env = load("library-shelf.example.json").env
    assert [o.name for o in select_outputs(env)] == ["markdown", "json"]
    assert select_state_store(env).name == "json"
