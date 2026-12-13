import json

import pytest

from library_shelf.config import ConfigError, load_settings, parse_accounts

from .conftest import SECRETS


def test_parses_accounts_and_defaults_label():
    accts = parse_accounts('[{"subdomain": "SFPL", "card": "1", "pin": "2"}]')
    assert accts[0].label == "sfpl"
    assert accts[0].subdomain == "sfpl"
    assert accts[0].base_url == "https://sfpl.bibliocommons.com"


@pytest.mark.parametrize(
    "raw, fragment",
    [
        ("not json", "not valid JSON"),
        ("[]", "non-empty"),
        ('[{"subdomain": "sfpl", "card": "1"}]', "missing: pin"),
        ('[{"subdomain": "sfpl.bibliocommons.com", "card": "1", "pin": "2"}]', "part before"),
        (
            '[{"label": "A", "subdomain": "x", "card": "1", "pin": "2"},'
            ' {"label": "A", "subdomain": "y", "card": "3", "pin": "4"}]',
            "used twice",
        ),
    ],
)
def test_rejects_bad_accounts(raw, fragment):
    with pytest.raises(ConfigError, match=fragment):
        parse_accounts(raw)


def test_errors_and_repr_never_show_secrets():
    accts = parse_accounts(
        '[{"label": "SFPL", "subdomain": "sfpl", "card": "21223000000000", "pin": "9999"}]'
    )
    assert not any(s in repr(accts) for s in SECRETS)
    with pytest.raises(ConfigError) as e:
        parse_accounts('[{"subdomain": "bad domain", "card": "21223000000000", "pin": "9999"}]')
    assert not any(s in str(e.value) for s in SECRETS)


def test_env_wins_over_file(tmp_path):
    f = tmp_path / "cfg.json"
    f.write_text(
        json.dumps(
            {
                "LIBRARY_ACCOUNTS": [{"subdomain": "fromfile", "card": "1", "pin": "2"}],
                "LIBRARY_SHELF_QUIET": "1",
            }
        )
    )
    f.chmod(0o600)
    env = {"LIBRARY_ACCOUNTS": '[{"subdomain": "fromenv", "card": "1", "pin": "2"}]'}
    s = load_settings(env, config_file=f)
    assert s.accounts[0].subdomain == "fromenv"
    assert s.quiet is True  # filled from the file


def test_file_can_be_a_bare_list(tmp_path):
    f = tmp_path / "cfg.json"
    f.write_text('[{"subdomain": "sfpl", "card": "1", "pin": "2"}]')
    f.chmod(0o600)
    assert load_settings({}, config_file=f).accounts[0].subdomain == "sfpl"


def test_missing_accounts_is_a_clear_error(tmp_path):
    with pytest.raises(ConfigError, match="No library accounts"):
        load_settings({}, config_file=tmp_path / "nope.json")


def test_select_accounts():
    from library_shelf.config import select_accounts

    from .conftest import OAK, SF

    both = (SF, OAK)
    assert select_accounts(both, None) == both
    assert select_accounts(both, "ALL") == both
    assert select_accounts(both, "oakland") == (OAK,)
    with pytest.raises(ConfigError, match="Configured: SFPL, Oakland"):
        select_accounts(both, "nope")
