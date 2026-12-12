"""JWT authentication and role-based access control middleware."""

from functools import wraps
from flask import g
from flask_jwt_extended import (
    JWTManager,
    get_jwt_identity,
    verify_jwt_in_request,
)
from models.user_model import UserModel
from utils.responses import error_response

jwt = JWTManager()


def configure_jwt(app):
    """Initialize Flask-JWT-Extended with standardized JSON error handlers."""
    jwt.init_app(app)

    @jwt.expired_token_loader
    def handle_expired_token(_jwt_header, _jwt_payload):
        return error_response(
            message="Your session has expired. Please log in again.",
            status_code=401,
            error_code="TOKEN_EXPIRED",
        )

    @jwt.invalid_token_loader
    def handle_invalid_token(reason):
        return error_response(
            message=f"Invalid authentication token: {reason}",
            status_code=401,
            error_code="INVALID_TOKEN",
        )

    @jwt.unauthorized_loader
    def handle_missing_token(reason):
        return error_response(
            message=f"Authentication required: {reason}",
            status_code=401,
            error_code="AUTH_REQUIRED",
        )

    @jwt.revoked_token_loader
    def handle_revoked_token(_jwt_header, _jwt_payload):
        return error_response(
            message="Token has been revoked.",
            status_code=401,
            error_code="TOKEN_REVOKED",
        )

    return jwt


def get_current_user():
    """Return the authenticated active user loaded on flask.g, or fetch from MongoDB."""
    cached = getattr(g, "current_user", None)
    if cached is not None:
        return cached

    identity = get_jwt_identity()
    if not identity:
        return None

    user = UserModel.find_by_id(identity)
    if not user or user.get("status") != "active":
        return None

    g.current_user = user
    return user


def auth_required(fn):
    """Decorator enforcing a valid JWT and an active user account."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        verify_jwt_in_request()
        user = get_current_user()
        if not user:
            return error_response(
                message="User account not found or deactivated.",
                status_code=401,
                error_code="ACCOUNT_UNAVAILABLE",
            )
        return fn(*args, **kwargs)

    return wrapper


def role_required(*allowed_roles):
    """Decorator enforcing both authentication and user role membership."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            verify_jwt_in_request()
            user = get_current_user()
            if not user:
                return error_response(
                    message="User account not found or deactivated.",
                    status_code=401,
                    error_code="ACCOUNT_UNAVAILABLE",
                )
            if user.get("role") not in allowed_roles:
                return error_response(
                    message="You do not have permission to access this resource.",
                    status_code=403,
                    error_code="FORBIDDEN",
                )
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def admin_required(fn):
    """Shortcut decorator restricting access to admin users."""
    return role_required("admin")(fn)


def optional_auth(fn):
    """Decorator that populates g.current_user when a valid JWT is sent, without failing."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        g.current_user = None
        try:
            verify_jwt_in_request(optional=True)
            if get_jwt_identity():
                get_current_user()
        except Exception:
            g.current_user = None
        return fn(*args, **kwargs)

    return wrapper
