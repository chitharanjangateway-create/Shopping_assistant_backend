"""HTTP controller for intelligent product recommendation and history endpoints."""

from flask import request
from middleware.auth_middleware import get_current_user
from services.recommendation_service import RecommendationService, RecommendationServiceError
from utils.responses import error_response, success_response


class RecommendationController:
    """Controller exposing personalized, top-rated, trending, similar, and history endpoints."""

    @staticmethod
    def _parse_limit(default=8, maximum=50):
        try:
            return max(1, min(maximum, int(request.args.get("limit", default))))
        except (TypeError, ValueError):
            return default

    @classmethod
    def get_personalized(cls):
        user = get_current_user()
        limit = cls._parse_limit(default=8)
        items = RecommendationService.get_personalized_recommendations(user["_id"], limit=limit)
        return success_response(data=items, message="Personalized recommendations generated successfully.")

    @classmethod
    def get_top_rated(cls):
        limit = cls._parse_limit(default=8)
        items = RecommendationService.get_top_rated(limit=limit)
        return success_response(data=items, message="Top-rated products retrieved successfully.")

    @classmethod
    def get_trending(cls):
        limit = cls._parse_limit(default=8)
        items = RecommendationService.get_trending(limit=limit)
        return success_response(data=items, message="Trending products retrieved successfully.")

    @classmethod
    def get_similar(cls, product_id):
        try:
            limit = cls._parse_limit(default=4)
            items = RecommendationService.get_similar_products(product_id, limit=limit)
            return success_response(data=items, message="Similar products retrieved successfully.")
        except RecommendationServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)

    @staticmethod
    def get_history():
        user = get_current_user()
        history = RecommendationService.get_shopping_history(user["_id"])
        return success_response(data=history, message="Shopping history retrieved successfully.")
