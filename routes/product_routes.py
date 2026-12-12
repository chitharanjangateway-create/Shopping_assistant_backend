"""Product REST API routes."""

from flask import Blueprint
from controllers.product_controller import ProductController
from middleware.auth_middleware import admin_required, optional_auth

product_bp = Blueprint("products", __name__, url_prefix="/api/products")


@product_bp.route("", methods=["GET"])
def list_products():
    """List products with search, filtering, sorting, and pagination."""
    return ProductController.list_products()


@product_bp.route("/search", methods=["GET"])
def search_products():
    """Search products and return autocomplete suggestions."""
    return ProductController.search_products()


@product_bp.route("/brands", methods=["GET"])
def list_brands():
    """Return distinct available product brands."""
    return ProductController.list_brands()


@product_bp.route("/compare", methods=["POST"])
@optional_auth
def compare_products():
    """Compare two or more catalog or external-store products side by side."""
    return ProductController.compare_products()


@product_bp.route("/import-link", methods=["POST"])
@optional_auth
def import_external_link():
    """Extract product metadata and analyze reviews from an Amazon/Flipkart/store URL."""
    return ProductController.import_external_link()


@product_bp.route("/category/<category_id>", methods=["GET"])
def list_by_category(category_id):
    """List products belonging to a specific category."""
    return ProductController.list_by_category(category_id)


@product_bp.route("/<product_id>", methods=["GET"])
@optional_auth
def get_product(product_id):
    """Fetch product details and log view activity for authenticated users."""
    return ProductController.get_product(product_id)


@product_bp.route("", methods=["POST"])
@admin_required
def create_product():
    """Create a new product (Admin only)."""
    return ProductController.create_product()


@product_bp.route("/<product_id>", methods=["PUT"])
@admin_required
def update_product(product_id):
    """Update an existing product (Admin only)."""
    return ProductController.update_product(product_id)


@product_bp.route("/<product_id>", methods=["DELETE"])
@admin_required
def delete_product(product_id):
    """Delete a product (Admin only)."""
    return ProductController.delete_product(product_id)
