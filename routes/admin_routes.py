"""Admin REST API routes (strictly restricted to admin role)."""

from flask import Blueprint
from controllers.admin_controller import AdminController
from middleware.auth_middleware import admin_required

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@admin_bp.route("/dashboard", methods=["GET"])
@admin_required
def get_dashboard():
    """Return high-level admin KPI summary, top categories, and top recommended products."""
    return AdminController.get_dashboard()


@admin_bp.route("/users", methods=["GET"])
@admin_required
def get_users():
    """List and search registered customer and admin accounts."""
    return AdminController.get_users()


@admin_bp.route("/users/<user_id>/status", methods=["PUT"])
@admin_required
def update_user_status(user_id):
    """Activate or deactivate a customer account."""
    return AdminController.update_user_status(user_id)


@admin_bp.route("/products", methods=["GET"])
@admin_required
def get_products():
    """List products for admin management."""
    return AdminController.get_products()


@admin_bp.route("/reviews", methods=["GET"])
@admin_required
def get_reviews():
    """List and filter customer reviews for moderation."""
    return AdminController.get_reviews()


@admin_bp.route("/sentiment-statistics", methods=["GET"])
@admin_required
def get_sentiment_statistics():
    """Return overall, product-wise, and category-wise sentiment analytics."""
    return AdminController.get_sentiment_statistics()


@admin_bp.route("/recommendation-statistics", methods=["GET"])
@admin_required
def get_recommendation_statistics():
    """Return recommendation, view, top-rated, and category analytics."""
    return AdminController.get_recommendation_statistics()
