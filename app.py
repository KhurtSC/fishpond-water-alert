import os
import secrets

from flask import Flask, jsonify

from api import api
from auth import auth
from db import init_db  # importing db also loads the .env file
from display import register_filters
from errors import register_error_handlers
from pages import dashboard, pages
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
app.register_blueprint(pages)
register_error_handlers(app)
register_filters(app)

init_db()
seed_if_empty()


@app.get("/health")
def health():
    """Let the host check that the server is running."""
    return jsonify({"status": "ok"})


# The home page is the dashboard in pages.py. It keeps the name "home" because
# auth.py redirects there after login.
app.add_url_rule("/", "home", dashboard)


if __name__ == "__main__":
    app.run()
