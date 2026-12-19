"""Adding and removing CDs in the GL account map."""

import json

import pytest

from app.gl_config import EXAMPLE_CONFIG, ConfigError, add_cd, import_gl_config, load_gl_config, remove_cd


@pytest.fixture(autouse=True)
def use_private_config(monkeypatch, private_config):
    monkeypatch.setenv("GL_CONFIG_PATH", str(private_config))


def test_add_and_change_a_cd():
    add_cd(" 00000eee5 ", "Elm Bank", "210500", "220500")
    assert load_gl_config()["cds"]["00000EEE5"]["principal"] == "210500"
    add_cd("00000EEE5", "Elm Bank", "210500", "220501")  # its own accounts don't count as taken
    assert load_gl_config()["cds"]["00000EEE5"]["interest"] == "220501"


@pytest.mark.parametrize("cusip, name, principal, interest, message", [
    ("12345", "Elm Bank", "210500", "220500", "9 letters and numbers"),
    ("00000EEE5", " ", "210500", "220500", "Give the CD a name"),
    ("00000EEE5", "Elm Bank", "710xxx", "220500", "numbers only"),
    ("00000EEE5", "Elm Bank", "210500", "210500", "two different"),
    ("00000EEE5", "Elm Bank", "210100", "220500", "already belongs to Maple Street Bank"),
    ("00000EEE5", "Elm Bank", "200100", "220500", "already belongs to Pass-Thrus"),
    ("00000EEE5", "Elm Bank", "100100", "220500", "already belongs to the settlement"),
])
def test_bad_accounts_are_refused(cusip, name, principal, interest, message):
    before = load_gl_config()
    with pytest.raises(ConfigError, match=message):
        add_cd(cusip, name, principal, interest)
    assert load_gl_config() == before


def test_a_matured_cds_accounts_can_be_reused_after_it_is_removed():
    assert remove_cd("00000AAA1")["name"] == "Maple Street Bank"
    add_cd("00000EEE5", "Elm Bank", "210100", "220100")
    assert load_gl_config()["cds"]["00000EEE5"]["principal"] == "210100"


@pytest.mark.parametrize("content", [
    b"not json", b"{}", b"[]", EXAMPLE_CONFIG.read_bytes().replace(b'"200100"', b'"abc"')])
def test_import_refuses_a_file_that_is_not_an_account_map(content):
    before = load_gl_config()
    with pytest.raises(ConfigError, match="not a GL account map"):
        import_gl_config(content)
    assert load_gl_config() == before


def test_the_example_accounts_cannot_be_changed(monkeypatch):
    monkeypatch.setenv("GL_CONFIG_PATH", str(EXAMPLE_CONFIG))
    before = json.loads(EXAMPLE_CONFIG.read_text())
    with pytest.raises(ConfigError, match="example accounts"):
        remove_cd("00000AAA1")
    assert json.loads(EXAMPLE_CONFIG.read_text()) == before
