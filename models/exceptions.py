class AppError(Exception):
    """Parent of our own errors. Each child sets its status code and name."""

    status = 500
    code = "server_error"


class ValidationError(AppError):
    """The data that was sent is missing or wrong."""

    status = 400
    code = "validation_error"


class AuthError(AppError):
    """Nobody is logged in."""

    status = 401
    code = "not_logged_in"


class ForbiddenError(AppError):
    """The user is logged in but has the wrong role."""

    status = 403
    code = "forbidden"


class NotFoundError(AppError):
    """The requested record does not exist."""

    status = 404
    code = "not_found"


class ConflictError(AppError):
    """The request is valid but cannot be done in the current situation."""

    status = 409
    code = "conflict"


class DuplicateError(ConflictError):
    """A record with the same unique value already exists."""

    code = "duplicate"
