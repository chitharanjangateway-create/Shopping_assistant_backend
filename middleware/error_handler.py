"""Global error handlers and HTTP security headers for Flask."""

import logging
from pymongo.errors import DuplicateKeyError, PyMongoError
from werkzeug.exceptions import HTTPException
from utils.responses import error_response

logger = logging.getLogger(__name__)


def register_error_handlers(app):
    """Register standardized JSON error handlers and security headers."""

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    @app.errorhandler(400)
    def handle_bad_request(err):
        return error_response(getattr(err, "description", "Bad request."), 400, error_code="BAD_REQUEST")

    @app.errorhandler(401)
    def handle_unauthorized(err):
        return error_response(getattr(err, "description", "Unauthorized."), 401, error_code="UNAUTHORIZED")

    @app.errorhandler(403)
    def handle_forbidden(err):
        return error_response(getattr(err, "description", "Forbidden."), 403, error_code="FORBIDDEN")

    @app.errorhandler(404)
    def handle_not_found(_err):
        return error_response("Requested resource was not found.", 404, error_code="NOT_FOUND")

    @app.errorhandler(405)
    def handle_method_not_allowed(_err):
        return error_response("HTTP method is not allowed for this endpoint.", 405, error_code="METHOD_NOT_ALLOWED")

    @app.errorhandler(413)
    def handle_payload_too_large(_err):
        return error_response("Uploaded file exceeds the maximum allowed size.", 413, error_code="PAYLOAD_TOO_LARGE")

    @app.errorhandler(ValueError)
    def handle_value_error(err):
        return error_response(str(err), 400, error_code="VALIDATION_ERROR")

    @app.errorhandler(DuplicateKeyError)
    def handle_duplicate_key(_err):
        return error_response("A record with this unique value already exists.", 409, error_code="DUPLICATE_KEY")

    @app.errorhandler(PyMongoError)
    def handle_pymongo_error(err):
        logger.exception("MongoDB operation failed: %s", err)
        return error_response(
            "Database service is currently unavailable. Please check MongoDB configuration.",
            503,
            error_code="DATABASE_ERROR",
        )

    @app.errorhandler(HTTPException)
    def handle_http_exception(err):
        return error_response(err.description or err.name, err.code or 500, error_code="HTTP_ERROR")

    @app.errorhandler(Exception)
    def handle_unexpected_error(err):
        logger.exception("Unhandled server exception: %s", err)
        return error_response("An unexpected internal server error occurred.", 500, error_code="INTERNAL_ERROR")
