"""The web pages, using Flask's test client (no server or network needed)."""

import pytest

from app.gl_config import EXAMPLE_CONFIG
from app.reportfolio import ReportError
from conftest import SAMPLE_EXPORTS, SAMPLE_PDF
from web_app import create_app
from web_app.routes.home_routes import parse_amount


@pytest.fixture
def make_client(monkeypatch):
    """Start the app with its own settings, ignoring any .env file on this computer."""
    def make(password="", secret_key="test"):
        monkeypatch.setenv("APP_PASSWORD", password)
        monkeypatch.setenv("SECRET_KEY", secret_key)
        monkeypatch.setenv("GL_CONFIG_PATH", str(EXAMPLE_CONFIG))
        return create_app().test_client()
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
    assert b"base64," in response.data  # the workbook is inside the page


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
