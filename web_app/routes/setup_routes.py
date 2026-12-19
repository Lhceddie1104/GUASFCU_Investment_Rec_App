"""Adding the GL account map from the home page. Only the double-click version offers this."""

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for

from app.gl_config import ConfigError, import_gl_config, load_gl_config

setup_routes = Blueprint("setup_routes", __name__)


@setup_routes.app_context_processor
def check_setup():
    """Tell every page whether the account map still has to be added."""
    return {"needs_account_map": current_app.config["IS_DESKTOP"] and load_gl_config().get("example", False)}


@setup_routes.route("/account-map", methods=["POST"])
def add_account_map():
    """Save the account map the CIO was given. Refused on a server, where visitors would share it."""
    if not current_app.config["IS_DESKTOP"]:
        abort(404)
    file = request.files.get("account_map")
    try:
        import_gl_config(file.read() if file else b"")
    except ConfigError as error:
        return render_template("home.html", error=str(error)), 400
    flash("Saved the GL account map. You're ready to run a month.")
    return redirect(url_for("home_routes.home"))
