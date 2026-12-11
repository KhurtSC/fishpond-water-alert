from functools import wraps

from flask import Blueprint, redirect, render_template, request, session, url_for

from db import fetch_one
from models.exceptions import AuthError, ForbiddenError
from models.user import make_user

auth = Blueprint("auth", __name__)


def user_from_row(row):
    """Turn a row of the users table into an Operator or a Caretaker."""
    return make_user(
        row["role"], row["username"], row["full_name"], row["password_hash"], row["id"]
    )


def current_user():
    """Return the logged-in user, or None.

    Only the id is kept in the session. Reading the rest from the database
    means a deleted user or a changed role takes effect at once.
    """
    if "user_id" not in session:
        return None
    row = fetch_one("SELECT * FROM users WHERE id = ?", (session["user_id"],))
    return user_from_row(row) if row else None


def login_required(view):
    """Decorator: stop with 401 unless someone is logged in."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        if current_user() is None:
            raise AuthError("Please log in first.")
        return view(*args, **kwargs)

    return wrapper


def role_required(role):
    """Decorator: 401 if not logged in, 403 if the user has another role."""

    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user = current_user()
            if user is None:
                raise AuthError("Please log in first.")
            if user.role != role:
                raise ForbiddenError(f"Only the {role} role may do this.")
            return view(*args, **kwargs)

        return wrapper

    return decorator


@auth.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    username = request.form.get("username", "").strip().lower()
    password = request.form.get("password", "")
    row = fetch_one("SELECT * FROM users WHERE username = ?", (username,))
    if row is None or not user_from_row(row).check_password(password):
        # The same message for both cases, so nobody can find out which
        # usernames exist.
        error = "Wrong username or password."
        return render_template("login.html", error=error), 401

    session.clear()
    session["user_id"] = row["id"]
    return redirect(url_for("home"))


@auth.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
