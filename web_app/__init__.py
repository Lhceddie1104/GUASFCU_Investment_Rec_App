"""The Flask web app. Start it with:  FLASK_APP=web_app flask run"""

import os
import secrets
from urllib.parse import urlsplit

from dotenv import load_dotenv
from flask import Flask, abort, redirect, request, session, url_for

from web_app.routes.cd_routes import cd_routes
from web_app.routes.home_routes import home_routes
from web_app.routes.login_routes import login_routes
from web_app.routes.setup_routes import setup_routes

MAX_UPLOAD_BYTES = 30 * 1024 * 1024   # a Reportfolio PDF is about 2 MB, a GL export under 100 KB


def create_app(is_desktop=False):
    """Build and configure the app. Settings come from environment variables, or a local .env file.

    is_desktop is for the double-click version, where the account map is added from the home page.
    """
    load_dotenv()
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["IS_DESKTOP"] = is_desktop
    app.config["APP_PASSWORD"] = os.getenv("APP_PASSWORD")
    app.secret_key = os.getenv("SECRET_KEY")
    if app.config["APP_PASSWORD"] and not app.secret_key:
        raise RuntimeError("Set SECRET_KEY when APP_PASSWORD is set. See .env.example.")
    app.secret_key = app.secret_key or secrets.token_hex()

    app.register_blueprint(home_routes)
    app.register_blueprint(cd_routes)
    app.register_blueprint(login_routes)
    app.register_blueprint(setup_routes)

    @app.before_request
    def refuse_other_sites():
        """Only accept forms sent from this app's own pages, so another site can't change the GL accounts."""
        origin = request.headers.get("Origin")
        if request.method == "POST" and origin and urlsplit(origin).netloc != request.host:
            abort(403)

    @app.before_request
    def require_login():
        """If APP_PASSWORD is set, every page except the login page needs it."""
        is_public = request.endpoint in ("login_routes.login", "static")
        if app.config["APP_PASSWORD"] and not session.get("logged_in") and not is_public:
            return redirect(url_for("login_routes.login"))

    @app.after_request
    def add_security_headers(response):
        """Keep financial pages out of browser caches and other sites' frames."""
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    return app
