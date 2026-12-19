"""One shared password for the whole app, set with the APP_PASSWORD environment variable."""

import hmac

from flask import Blueprint, current_app, redirect, render_template, request, session, url_for

login_routes = Blueprint("login_routes", __name__)


@login_routes.route("/login", methods=["GET", "POST"])
def login():
    """Show the login form, or check the password that was typed."""
    error = None
    if request.method == "POST":
        typed, password = request.form.get("password", ""), current_app.config["APP_PASSWORD"] or ""
        if hmac.compare_digest(typed.encode(), password.encode()):
            session["logged_in"] = True
            return redirect(url_for("home_routes.home"))
        error = "That password is not right. Try again."
    return render_template("login.html", error=error), 401 if error else 200


@login_routes.route("/logout", methods=["POST"])
def logout():
    """Forget the login."""
    session.clear()
    return redirect(url_for("login_routes.login"))
