from models.exceptions import ValidationError


def check_text(value, field, longest=60):
    """Return the text without outer spaces, or raise ValidationError."""
    if not isinstance(value, str) or value.strip() == "":
        raise ValidationError(f"{field} is required and must be text")
    text = value.strip()
    if len(text) > longest:
        raise ValidationError(f"{field} must have at most {longest} characters")
    return text
