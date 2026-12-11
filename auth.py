from functools import wraps

from flask import (
    Blueprint,
    abort,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

from db import fetch_one

auth = Blueprint("auth", __name__)


def current_user():
    """Return the logged-in user, or None.

    Only the id is kept in the session. Reading the rest from the database
    means a deleted user or a changed role takes effect at once.
    """
    if "user_id" not in session:
        return None
    return fetch_one("SELECT * FROM users WHERE id = ?", (session["user_id"],))


def login_required(view):
    """Decorator: stop with 401 unless someone is logged in."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        if current_user() is None:
            abort(401)
        return view(*args, **kwargs)

    return wrapper


def role_required(role):
    """Decorator: 401 if not logged in, 403 if the user has another role."""

    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user = current_user()
            if user is None:
                abort(401)
            if user["role"] != role:
                abort(403)
            return view(*args, **kwargs)

        return wrapper

    return decorator


@auth.app_errorhandler(401)
def show_login(error):
    """Show the login form when a page needs a login."""
    return render_template("login.html", error="Please log in first."), 401


@auth.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    username = request.form.get("username", "").strip().lower()
    password = request.form.get("password", "")
    user = fetch_one("SELECT * FROM users WHERE username = ?", (username,))
    if user is None or not check_password_hash(user["password_hash"], password):
        # The same message for both cases, so nobody can find out which
        # usernames exist.
        error = "Wrong username or password."
        return render_template("login.html", error=error), 401

    session.clear()
    session["user_id"] = user["id"]
    return redirect(url_for("home"))


@auth.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
