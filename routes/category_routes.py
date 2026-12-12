"""Category REST API routes."""

from flask import Blueprint
from controllers.category_controller import CategoryController
from middleware.auth_middleware import admin_required

category_bp = Blueprint("categories", __name__, url_prefix="/api/categories")


@category_bp.route("", methods=["GET"])
def list_categories():
    """List all product categories with product counts."""
    return CategoryController.list_categories()


@category_bp.route("/<category_id>", methods=["GET"])
def get_category(category_id):
    """Fetch a single category by ID."""
    return CategoryController.get_category(category_id)


@category_bp.route("", methods=["POST"])
@admin_required
def create_category():
    """Create a new category (Admin only)."""
    return CategoryController.create_category()


@category_bp.route("/<category_id>", methods=["PUT"])
@admin_required
def update_category(category_id):
    """Update an existing category (Admin only)."""
    return CategoryController.update_category(category_id)


@category_bp.route("/<category_id>", methods=["DELETE"])
@admin_required
def delete_category(category_id):
    """Delete a category if no products are assigned (Admin only)."""
    return CategoryController.delete_category(category_id)
