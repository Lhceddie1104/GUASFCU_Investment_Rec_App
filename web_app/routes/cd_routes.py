"""The page for adding, changing and removing the GL accounts of each CD."""

from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.gl_config import ConfigError, add_cd, load_gl_config, remove_cd

cd_routes = Blueprint("cd_routes", __name__)


@cd_routes.route("/cds")
def cds():
    """The list of CDs and the form to add one. The form can be filled in from the link."""
    return show_cds(request.args)


@cd_routes.route("/cds", methods=["POST"])
def save():
    """Add a CD, or change the accounts of one that is already listed."""
    try:
        add_cd(*(request.form.get(field, "") for field in ("cusip", "name", "principal", "interest")))
    except ConfigError as error:
        return show_cds(request.form, str(error)), 400
    flash(f"Saved {request.form['name']}.")
    return redirect(url_for("cd_routes.cds"))


@cd_routes.route("/cds/<cusip>/remove", methods=["POST"])
def remove(cusip):
    """Remove a CD that has matured and been cleared."""
    try:
        cd = remove_cd(cusip)
    except ConfigError as error:
        return show_cds({}, str(error)), 400
    if cd:
        flash(f"Removed {cd['name']} (CUSIP {cusip}, GL {cd['principal']} and {cd['interest']}).")
    return redirect(url_for("cd_routes.cds"))


def show_cds(form, error=None):
    """The page, with any error and whatever was typed."""
    config = load_gl_config()
    return render_template("cds.html", cds=config["cds"], is_example=config.get("example"), form=form, error=error)
