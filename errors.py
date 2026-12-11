from flask import jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from models.exceptions import AppError


HEADINGS = {403: "You cannot open this", 404: "Page not found"}


def error_response(status, code, message):
    """Answer the API with JSON and a browser with a page."""
    if request.path.startswith("/api/"):
        return jsonify({"error": {"code": code, "message": message}}), status
    if status == 401:
        # The login form explains itself, so it needs no message.
        return render_template("login.html"), status
    if status >= 500:
        # Plain text, because drawing a page could fail for the same reason.
        return message, status, {"Content-Type": "text/plain; charset=utf-8"}
    heading = HEADINGS.get(status, "That did not work")
    return render_template(
        "error.html", status=status, heading=heading, message=message
    ), status


def register_error_handlers(app):
    """Handle every error in one place, so routes only need to raise."""

    @app.errorhandler(AppError)
    def handle_app_error(error):
        return error_response(error.status, error.code, str(error))

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        # Raised by Flask itself, for example 404 for an unknown address.
        code = error.name.lower().replace(" ", "_")
        message = error.description
        if error.code == 404:
            message = "There is nothing at this address. It may have been deleted."
        return error_response(error.code, code, message)

    @app.errorhandler(OverflowError)
    def handle_huge_number(error):
        # SQLite cannot hold whole numbers above 64 bits.
        return error_response(400, "validation_error", "A number is too large")

    @app.errorhandler(Exception)
    def handle_unexpected_error(error):
        # The details go to the server log and are never sent to the user.
        app.logger.exception("Unexpected error")
        return error_response(500, "server_error", "Something went wrong.")
