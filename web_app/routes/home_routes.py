"""The upload page and the results page."""

from base64 import b64encode
from io import BytesIO
from pathlib import Path

from flask import Blueprint, render_template, request

from app.gl_config import EXAMPLE_CONFIG, load_gl_config
from app.reconcile import reconcile
from app.reportfolio import ReportError, read_report
from app.wisdom import ExportError, read_gl_export
from app.workbook import build_workbook

home_routes = Blueprint("home_routes", __name__)

SAMPLE_FOLDER = Path(__file__).parent.parent.parent / "sample_data"
SAMPLE_SETTLEMENT_FIGURE = -126051.09


@home_routes.route("/")
def home():
    """The upload form."""
    return render_template("home.html")


@home_routes.route("/reconcile", methods=["POST"])
def run_reconciliation():
    """Read the uploaded files and show the results. Nothing is kept afterwards."""
    try:
        rec = reconcile(
            report=read_report(uploaded_report()),
            config=load_gl_config(),
            gl_accounts=[read_gl_export(BytesIO(file.read()), file.filename)
                         for file in request.files.getlist("gl_exports") if file.filename],
            settlement_figure=parse_amount(request.form.get("settlement_figure", "")),
            interest_in_transit="interest_in_transit" in request.form,
        )
    except (ReportError, ExportError) as error:
        return render_template("home.html", error=str(error)), 400
    return show_results(rec)


@home_routes.route("/sample")
def sample():
    """Run the fictional sample month, so anyone can try the app without private files."""
    rec = reconcile(
        report=read_report(SAMPLE_FOLDER / "sample_report.pdf"),
        config=load_gl_config(EXAMPLE_CONFIG),
        gl_accounts=[read_gl_export(path) for path in sorted((SAMPLE_FOLDER / "gl_exports").glob("*.xlsx"))],
        settlement_figure=SAMPLE_SETTLEMENT_FIGURE,
    )
    return show_results(rec, is_sample=True)


@home_routes.app_errorhandler(413)
def file_too_large(_error):
    """Flask raises 413 when an upload is over MAX_CONTENT_LENGTH."""
    return render_template("home.html", error="Those files are over the 30 MB limit."), 413


def show_results(rec, is_sample=False):
    """The results page. The Excel file travels inside the page, so the server never stores it."""
    return render_template(
        "results.html",
        rec=rec,
        is_sample=is_sample,
        workbook=b64encode(build_workbook(rec)).decode(),
        filename=f"{'Sample' if is_sample else 'Investment'} Rec {rec.report.date:%Y-%m}.xlsx",
    )


def uploaded_report():
    """The uploaded PDF, held in memory."""
    file = request.files.get("report")
    if not file or not file.filename:
        raise ReportError("Choose the month's Reportfolio PDF first.")
    return BytesIO(file.read())


def parse_amount(text):
    """'-54,174.49' or '(54,174.49)' -> -54174.49. Blank -> None."""
    text = text.strip().replace(",", "").replace("$", "")
    if not text:
        return None
    if text.startswith("(") and text.endswith(")"):
        text = f"-{text[1:-1]}"
    try:
        return round(float(text), 2)
    except ValueError:
        raise ReportError("The settlement figure should be a number, like 35,745.51.") from None
