import os
import secrets

from flask import Flask, jsonify, render_template_string

from api import api
from auth import auth, current_user, login_required
from db import init_db  # importing db also loads the .env file
from errors import register_error_handlers
from scripts.seed import seed_if_empty

app = Flask(__name__)
app.config.update(
    # Without a SECRET_KEY a random one is used. That is safe, but everyone
    # is logged out whenever the server restarts.
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    # Stops other websites from sending POST requests as a logged-in user.
    SESSION_COOKIE_SAMESITE="Lax",
)
app.json.sort_keys = False  # keep the order used in each to_dict()
app.register_blueprint(auth)
app.register_blueprint(api)
register_error_handlers(app)

init_db()
seed_if_empty()


@app.get("/health")
def health():
    """Let the host check that the server is running."""
    return jsonify({"status": "ok"})


# TEMP: replace when Member 3 delivers the dashboard and navigation
HOME_PAGE = """
<p>Logged in as {{ user.full_name }} ({{ user.role }}).</p>
<form method="post" action="{{ url_for('auth.logout') }}">
  <button type="submit">Log out</button>
</form>
"""


@app.get("/")
@login_required
def home():
    return render_template_string(HOME_PAGE, user=current_user())


if __name__ == "__main__":
    app.run()
