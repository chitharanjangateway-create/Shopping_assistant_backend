"""Reusable input validation and request parsing utilities."""

import re
from flask import request
from utils.helpers import is_valid_object_id

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PASSWORD_UPPER_REGEX = re.compile(r"[A-Z]")
PASSWORD_LOWER_REGEX = re.compile(r"[a-z]")
PASSWORD_DIGIT_REGEX = re.compile(r"\d")


def get_json_body():
    """Safely parse the JSON request body and always return a dict."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def parse_pagination_params(default_limit=12, max_limit=100):
    """Extract and clamp page and limit query parameters."""
    try:
        page = max(1, int(request.args.get("page", 1)))
    except (TypeError, ValueError):
        page = 1

    try:
        limit = int(request.args.get("limit", default_limit))
        limit = max(1, min(max_limit, limit))
    except (TypeError, ValueError):
        limit = default_limit

    return page, limit


def validate_password_strength(password):
    """Validate password complexity requirements and return an error message or None."""
    if not isinstance(password, str) or len(password) < 6:
        return "Password must be at least 6 characters long."
    if not PASSWORD_LOWER_REGEX.search(password) or not PASSWORD_DIGIT_REGEX.search(password):
        return "Password must include at least one letter and one number."
    return None


def validate_email_format(email):
    """Return True if email matches standard format."""
    if not isinstance(email, str):
        return False
    return bool(EMAIL_REGEX.match(email.strip().lower()))


def validate_object_id_param(value, field_name="id"):
    """Validate a route or query ObjectId string and return an error message or None."""
    if not is_valid_object_id(value):
        return f"Invalid {field_name} format."
    return None
