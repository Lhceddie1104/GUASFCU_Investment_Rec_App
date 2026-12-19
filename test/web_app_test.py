"""The web pages, using Flask's test client (no server or network needed)."""

import json

import pytest

from app.gl_config import EXAMPLE_CONFIG
from app.reportfolio import ReportError
from conftest import SAMPLE_EXPORTS, SAMPLE_PDF
from web_app import create_app
from web_app.routes.home_routes import parse_amount


@pytest.fixture
def make_client(monkeypatch):
    """Start the app with its own settings, ignoring any .env file on this computer."""
    def make(password="", secret_key="test", config=EXAMPLE_CONFIG, is_desktop=False):
        monkeypatch.setenv("APP_PASSWORD", password)
        monkeypatch.setenv("SECRET_KEY", secret_key)
        monkeypatch.setenv("GL_CONFIG_PATH", str(config))
        return create_app(is_desktop).test_client()
    return make


def test_home_page(make_client):
    response = make_client().get("/")
    assert response.status_code == 200
    assert b"Run the reconciliation" in response.data


def test_sample_page(make_client):
    response = make_client().get("/sample")
    assert response.status_code == 200
    assert b"March 2026" in response.data
    assert b"Not found" in response.data
    assert response.headers["Cache-Control"] == "no-store"


def test_upload(make_client):
    response = make_client().post("/reconcile", data={
        "report": SAMPLE_PDF.open("rb"),
        "gl_exports": [path.open("rb") for path in SAMPLE_EXPORTS],
        "settlement_figure": "(126,051.09)",
    })
    assert response.status_code == 200
    assert b"Difference to write off" in response.data
    assert response.data.count(b"base64,") == 2  # both Excel files are inside the page


def test_upload_with_only_the_report(make_client):
    response = make_client().post("/reconcile", data={"report": SAMPLE_PDF.open("rb")})
    assert response.status_code == 200
    assert b"is ready to post" in response.data


@pytest.mark.parametrize("data, message", [
    ({}, b"Choose the month"),
    ({"report": SAMPLE_EXPORTS[0]}, b"could not be read as a Reportfolio PDF"),
    ({"report": SAMPLE_PDF, "gl_exports": SAMPLE_PDF}, b"not a Wisdom Detailed Trial Balance export"),
])
def test_bad_uploads_explain_the_problem(make_client, data, message):
    files = {name: path.open("rb") for name, path in data.items()}
    response = make_client().post("/reconcile", data=files)
    assert response.status_code == 400
    assert message in response.data


def test_cd_accounts_page(make_client, private_config):
    client = make_client(config=private_config)
    response = client.post("/cds", data={"cusip": "00000eee5", "name": "Elm Bank", "principal": "210500",
                                         "interest": "220500"}, follow_redirects=True)
    assert b"Saved Elm Bank" in response.data
    assert json.loads(private_config.read_text())["cds"]["00000EEE5"] == {
        "name": "Elm Bank", "principal": "210500", "interest": "220500"}

    response = client.post("/cds/00000EEE5/remove", follow_redirects=True)
    assert b"Removed Elm Bank (CUSIP 00000EEE5, GL 210500 and 220500)" in response.data
    assert "00000EEE5" not in json.loads(private_config.read_text())["cds"]


def test_cd_accounts_page_keeps_what_was_typed(make_client, private_config):
    response = make_client(config=private_config).post("/cds", data={"cusip": "123", "name": "Elm Bank"})
    assert response.status_code == 400
    assert b"A CUSIP has 9 letters" in response.data
    assert b"Elm Bank" in response.data


def test_a_new_cd_links_to_the_form(make_client, private_config):
    config = json.loads(private_config.read_text())
    del config["cds"]["00000CCC3"]
    private_config.write_text(json.dumps(config))
    response = make_client(config=private_config).post("/reconcile", data={"report": SAMPLE_PDF.open("rb")})
    assert b"/cds?cusip=00000CCC3" in response.data


def test_desktop_app_asks_for_the_account_map_once(make_client, private_config, tmp_path):
    client = make_client(config=tmp_path / "new computer" / "gl_accounts.json", is_desktop=True)
    assert b"First, add the GL account map" in client.get("/").data
    response = client.post("/account-map", data={"account_map": private_config.open("rb")}, follow_redirects=True)
    assert b"Saved the GL account map" in response.data
    assert b"First, add the GL account map" not in response.data
    assert b"Maple Street Bank" in client.get("/cds").data


def test_only_the_desktop_app_takes_an_account_map(make_client, private_config, tmp_path):
    client = make_client(config=tmp_path / "gl_accounts.json")
    assert b"First, add the GL account map" not in client.get("/").data
    assert client.post("/account-map", data={"account_map": private_config.open("rb")}).status_code == 404


def test_forms_from_other_sites_are_refused(make_client):
    response = make_client().post("/cds", headers={"Origin": "https://example.com"})
    assert response.status_code == 403


def test_password_protects_every_page(make_client):
    client = make_client(password="hoya")
    assert client.get("/").headers["Location"] == "/login"
    assert client.post("/reconcile").headers["Location"] == "/login"
    assert client.post("/login", data={"password": "wrong"}).status_code == 401
    assert client.post("/login", data={"password": "hoya"}).headers["Location"] == "/"
    assert client.get("/").status_code == 200
    client.post("/logout")
    assert client.get("/").status_code == 302


def test_a_password_needs_a_secret_key(make_client):
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        make_client(password="hoya", secret_key="")


def test_parse_amount():
    assert parse_amount("-54,174.49") == -54174.49
    assert parse_amount("($54,174.49)") == -54174.49
    assert parse_amount("  ") is None
    with pytest.raises(ReportError):
        parse_amount("about 50")
