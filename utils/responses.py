"""Standardized JSON response helpers for Flask API endpoints."""

from flask import jsonify


def success_response(data=None, message="Success", status_code=200, meta=None):
    """Return a standardized JSON success response."""
    payload = {
        "success": True,
        "message": message,
        "data": data,
    }
    if meta is not None:
        payload["meta"] = meta
    return jsonify(payload), status_code


def paginated_response(items, total, page, limit, message="Fetched successfully", status_code=200):
    """Return a standardized paginated JSON response."""
    total_pages = max(1, (int(total) + int(limit) - 1) // max(1, int(limit)))
    return success_response(
        data=items,
        message=message,
        status_code=status_code,
        meta={
            "total": int(total),
            "page": int(page),
            "limit": int(limit),
            "totalPages": total_pages,
        },
    )


def error_response(message="An error occurred", status_code=400, errors=None, error_code=None):
    """Return a standardized JSON error response."""
    payload = {
        "success": False,
        "message": message,
    }
    if error_code:
        payload["errorCode"] = error_code
    if errors:
        payload["errors"] = errors
    return jsonify(payload), status_code
