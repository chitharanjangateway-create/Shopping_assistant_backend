"""HTTP controller for admin dashboard, management, and analytics endpoints."""

from flask import request
from middleware.auth_middleware import get_current_user
from services.admin_service import AdminService, AdminServiceError
from utils.responses import error_response, paginated_response, success_response
from utils.validators import get_json_body, parse_pagination_params


class AdminController:
    """Controller exposing admin dashboard and analytics endpoints."""

    @staticmethod
    def get_dashboard():
        data = AdminService.get_dashboard()
        return success_response(data=data, message="Admin dashboard statistics retrieved.")

    @staticmethod
    def get_users():
        page, limit = parse_pagination_params(default_limit=25, max_limit=100)
        search = request.args.get("search", "")
        role = request.args.get("role")
        status = request.args.get("status")
        result = AdminService.list_users(search=search, role=role, status=status, page=page, limit=limit)
        return paginated_response(
            items=result["items"],
            total=result["total"],
            page=result["page"],
            limit=result["limit"],
            message="Users retrieved successfully.",
        )

    @staticmethod
    def update_user_status(user_id):
        try:
            acting_admin = get_current_user()
            payload = get_json_body()
            updated = AdminService.update_user_status(
                user_id, payload.get("status"), acting_admin["_id"]
            )
            return success_response(data=updated, message="User account status updated.")
        except AdminServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)

    @staticmethod
    def get_products():
        page, limit = parse_pagination_params(default_limit=50, max_limit=200)
        result = AdminService.list_products(page=page, limit=limit)
        return paginated_response(
            items=result["items"],
            total=result["total"],
            page=result["page"],
            limit=result["limit"],
            message="Admin products retrieved successfully.",
        )

    @staticmethod
    def get_reviews():
        page, limit = parse_pagination_params(default_limit=50, max_limit=200)
        sentiment = request.args.get("sentiment")
        result = AdminService.list_reviews(sentiment=sentiment, page=page, limit=limit)
        return paginated_response(
            items=result["items"],
            total=result["total"],
            page=result["page"],
            limit=result["limit"],
            message="Admin reviews retrieved successfully.",
        )

    @staticmethod
    def get_sentiment_statistics():
        data = AdminService.get_sentiment_statistics()
        return success_response(data=data, message="Sentiment statistics retrieved.")

    @staticmethod
    def get_recommendation_statistics():
        data = AdminService.get_recommendation_statistics()
        return success_response(data=data, message="Recommendation statistics retrieved.")
