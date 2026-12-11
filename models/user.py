from werkzeug.security import check_password_hash, generate_password_hash

from models.checks import check_text
from models.exceptions import ValidationError

SHORTEST_PASSWORD = 8


def hash_password(password):
    """Check a new password and return its hash. Only the hash is stored."""
    if not isinstance(password, str) or len(password) < SHORTEST_PASSWORD:
        raise ValidationError(
            f"password must have at least {SHORTEST_PASSWORD} characters"
        )
    return generate_password_hash(password)


class User:
    """What every user has in common. The roles below are its children."""

    role = None  # set by each child class

    def __init__(self, username, full_name, password_hash, user_id=None):
        # Lower case, so "Ana" and "ana" cannot be two different accounts.
        username = check_text(username, "username", longest=30).lower()
        if not username.replace("_", "").isalnum():
            raise ValidationError("username may only have letters, numbers and _")
        self._id = user_id
        self._username = username
        self._full_name = check_text(full_name, "full_name")
        # Two underscores make this private. There is no property for it, so
        # other code can check a password but cannot read the hash.
        self.__password_hash = password_hash

    @property
    def id(self):
        return self._id

    @property
    def username(self):
        return self._username

    @property
    def full_name(self):
        return self._full_name

    def check_password(self, password):
        return check_password_hash(self.__password_hash, password)

    def permissions(self):
        """Things every logged-in user may do."""
        return {"view_ponds", "view_limits", "view_alerts", "manage_readings"}

    def can_manage_users(self):
        # self may be any child class, so the answer depends on the role.
        return "manage_users" in self.permissions()

    def to_dict(self):
        """Return the fields that are safe to send. The hash is left out."""
        return {
            "id": self._id,
            "username": self._username,
            "full_name": self._full_name,
            "role": self.role,
            "permissions": sorted(self.permissions()),
        }


class Caretaker(User):
    role = "caretaker"


class Operator(User):
    role = "operator"

    def permissions(self):
        """Everything a user may do, plus managing the farm."""
        return super().permissions() | {
            "manage_ponds",
            "manage_limits",
            "manage_users",
            "resolve_alerts",
            "view_reports",
        }


ROLES = {"operator": Operator, "caretaker": Caretaker}


def make_user(role, username, full_name, password_hash, user_id=None):
    """Create an Operator or a Caretaker, depending on the role."""
    role = check_text(role, "role")
    if role not in ROLES:
        raise ValidationError(f"role must be one of: {', '.join(ROLES)}")
    return ROLES[role](username, full_name, password_hash, user_id)
