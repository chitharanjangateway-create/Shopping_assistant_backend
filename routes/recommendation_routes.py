"""Recommendation REST API routes."""

from flask import Blueprint
from controllers.recommendation_controller import RecommendationController
from middleware.auth_middleware import auth_required

recommendation_bp = Blueprint("recommendations", __name__, url_prefix="/api/recommendations")


@recommendation_bp.route("/personalized", methods=["GET"])
@auth_required
def get_personalized():
    """Generate personalized AI product recommendations for the logged-in customer."""
    return RecommendationController.get_personalized()


@recommendation_bp.route("/top-rated", methods=["GET"])
def get_top_rated():
    """Return top-rated products ranked by rating and sentiment."""
    return RecommendationController.get_top_rated()


@recommendation_bp.route("/trending", methods=["GET"])
def get_trending():
    """Return trending products based on view and review activity."""
    return RecommendationController.get_trending()


@recommendation_bp.route("/similar/<product_id>", methods=["GET"])
def get_similar(product_id):
    """Return similar products for a given product ID."""
    return RecommendationController.get_similar(product_id)


@recommendation_bp.route("/history", methods=["GET"])
@auth_required
def get_history():
    """Return customer browsing and interaction history."""
    return RecommendationController.get_history()
