"""Authentication REST API routes."""

from flask import Blueprint
from controllers.auth_controller import AuthController
from middleware.auth_middleware import auth_required

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.route("/register", methods=["POST"])
def register():
    """Register a new customer account."""
    return AuthController.register()


@auth_bp.route("/login", methods=["POST"])
def login():
    """Authenticate customer or admin user and return JWT."""
    return AuthController.login()


@auth_bp.route("/profile", methods=["GET"])
@auth_required
def get_profile():
    """Fetch authenticated user profile and shopping preferences."""
    return AuthController.get_profile()


@auth_bp.route("/profile", methods=["PUT"])
@auth_required
def update_profile():
    """Update authenticated user profile and preferences."""
    return AuthController.update_profile()


@auth_bp.route("/preferences", methods=["PUT"])
@auth_required
def update_preferences():
    """Update authenticated user shopping preferences."""
    return AuthController.update_preferences()


@auth_bp.route("/forgot-password", methods=["POST"])
def forgot_password():
    """Handle password reset request."""
    return AuthController.forgot_password()
