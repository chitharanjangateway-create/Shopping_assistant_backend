"""HTTP controllers for customer review management."""

from flask import request
from middleware.auth_middleware import get_current_user
from services.review_service import ReviewService, ReviewServiceError
from utils.responses import error_response, success_response
from utils.validators import get_json_body


class ReviewController:
    """Controller mapping Flask HTTP requests to ReviewService actions."""

    @staticmethod
    def create_review():
        try:
            user = get_current_user()
            payload = get_json_body()
            review = ReviewService.create_review(user["_id"], payload)
            return success_response(
                data=review,
                message="Review submitted successfully.",
                status_code=201,
            )
        except ReviewServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)

    @staticmethod
    def get_product_reviews(product_id):
        try:
            sentiment = request.args.get("sentiment")
            result = ReviewService.get_product_reviews(product_id, sentiment=sentiment)
            return success_response(data=result, message="Product reviews fetched successfully.")
        except ReviewServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)

    @staticmethod
    def get_my_reviews():
        user = get_current_user()
        reviews = ReviewService.get_user_reviews(user["_id"])
        return success_response(data=reviews, message="Your reviews fetched successfully.")

    @staticmethod
    def update_review(review_id):
        try:
            user = get_current_user()
            payload = get_json_body()
            updated = ReviewService.update_review(review_id, user, payload)
            return success_response(data=updated, message="Review updated successfully.")
        except ReviewServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)

    @staticmethod
    def delete_review(review_id):
        try:
            user = get_current_user()
            result = ReviewService.delete_review(review_id, user)
            return success_response(data=result, message="Review deleted successfully.")
        except ReviewServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)
