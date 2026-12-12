"""Customer review REST API routes."""

from flask import Blueprint
from controllers.review_controller import ReviewController
from middleware.auth_middleware import auth_required

review_bp = Blueprint("reviews", __name__, url_prefix="/api/reviews")


@review_bp.route("", methods=["POST"])
@auth_required
def create_review():
    """Submit a new product review."""
    return ReviewController.create_review()


@review_bp.route("/my-reviews", methods=["GET"])
@auth_required
def get_my_reviews():
    """Fetch all reviews submitted by the currently authenticated user."""
    return ReviewController.get_my_reviews()


@review_bp.route("/<product_id>", methods=["GET"])
def get_product_reviews(product_id):
    """Fetch all reviews for a specific product."""
    return ReviewController.get_product_reviews(product_id)


@review_bp.route("/<review_id>", methods=["PUT"])
@auth_required
def update_review(review_id):
    """Update an existing review (owner or admin only)."""
    return ReviewController.update_review(review_id)


@review_bp.route("/<review_id>", methods=["DELETE"])
@auth_required
def delete_review(review_id):
    """Delete an existing review (owner or admin only)."""
    return ReviewController.delete_review(review_id)
