"""Utility helpers for MongoDB ObjectId handling, UTC timestamps, and serialization."""

from datetime import datetime, timezone
from bson import ObjectId
from bson.errors import InvalidId


def utc_now():
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def is_valid_object_id(value):
    """Return True if value is a valid ObjectId or 24-char hex string."""
    if isinstance(value, ObjectId):
        return True
    if not isinstance(value, str):
        return False
    return ObjectId.is_valid(value.strip())


def to_object_id(value, field_name="id"):
    """Convert a string or ObjectId into a BSON ObjectId or raise ValueError."""
    if isinstance(value, ObjectId):
        return value
    if isinstance(value, str):
        cleaned = value.strip()
        try:
            return ObjectId(cleaned)
        except InvalidId as exc:
            raise ValueError(f"Invalid {field_name}: '{value}'") from exc
    raise ValueError(f"Invalid {field_name}: expected ObjectId or hex string")


def serialize_value(value):
    """Recursively convert MongoDB BSON types into JSON-serializable primitives."""
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    if isinstance(value, list):
        return [serialize_value(item) for item in value]
    if isinstance(value, dict):
        return {key: serialize_value(val) for key, val in value.items()}
    return value


def serialize_doc(doc):
    """Serialize a single MongoDB document (or None) into a JSON-safe dict."""
    if doc is None:
        return None
    return serialize_value(doc)


def serialize_docs(docs):
    """Serialize an iterable of MongoDB documents into a list of JSON-safe dicts."""
    return [serialize_value(doc) for doc in docs]
