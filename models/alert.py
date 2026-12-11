from models.exceptions import ValidationError

STATUSES = ("open", "resolved")


class Alert:
    """A warning about one reading that was outside its limits."""

    def __init__(self, alert_id, reading_id, message, status, pond_id, recorded_at):
        self._id = alert_id
        self._reading_id = reading_id
        self._message = message
        self._pond_id = pond_id
        self._recorded_at = recorded_at
        self.status = status  # goes through the check below

    @property
    def status(self):
        return self._status

    @status.setter
    def status(self, value):
        if value not in STATUSES:
            raise ValidationError(f"status must be one of: {', '.join(STATUSES)}")
        self._status = value

    def to_dict(self):
        return {
            "id": self._id,
            "reading_id": self._reading_id,
            "pond_id": self._pond_id,
            "recorded_at": self._recorded_at,
            "message": self._message,
            "status": self._status,
        }
