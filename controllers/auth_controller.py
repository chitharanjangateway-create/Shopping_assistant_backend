"""HTTP controllers for authentication, profile, and preferences endpoints."""

from middleware.auth_middleware import get_current_user
from services.auth_service import AuthService, AuthServiceError
from utils.responses import error_response, success_response
from utils.validators import get_json_body


class AuthController:
    """Controller mapping Flask HTTP requests to AuthService actions."""

    @staticmethod
    def register():
        try:
            data = get_json_body()
            result = AuthService.register_customer(data)
            return success_response(
                data=result,
                message="Registration successful. Welcome to SmartShop AI!",
                status_code=201,
            )
        except AuthServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)

    @staticmethod
    def login():
        try:
            data = get_json_body()
            result = AuthService.login(data)
            return success_response(
                data=result,
                message="Login successful.",
                status_code=200,
            )
        except AuthServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)

    @staticmethod
    def get_profile():
        try:
            user = get_current_user()
            result = AuthService.get_profile(user["_id"])
            return success_response(
                data=result,
                message="Profile retrieved successfully.",
                status_code=200,
            )
        except AuthServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)

    @staticmethod
    def update_profile():
        try:
            user = get_current_user()
            data = get_json_body()
            result = AuthService.update_profile(user["_id"], data)
            return success_response(
                data=result,
                message="Profile updated successfully.",
                status_code=200,
            )
        except AuthServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)

    @staticmethod
    def update_preferences():
        try:
            user = get_current_user()
            data = get_json_body()
            result = AuthService.update_preferences(user["_id"], data)
            return success_response(
                data=result,
                message="Shopping preferences updated successfully.",
                status_code=200,
            )
        except AuthServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)

    @staticmethod
    def forgot_password():
        try:
            data = get_json_body()
            result = AuthService.request_password_reset(data)
            return success_response(
                data=result,
                message="If an account exists for that email, password reset instructions have been prepared.",
                status_code=200,
            )
        except AuthServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)
