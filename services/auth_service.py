"""Authentication and authorization business logic service."""

from datetime import timedelta
from flask_jwt_extended import create_access_token
from werkzeug.security import check_password_hash, generate_password_hash
from models.user_model import (
    UserModel,
    UserPreferencesModel,
    sanitize_user,
    validate_user_payload,
)
from utils.validators import validate_email_format, validate_password_strength


class AuthServiceError(Exception):
    """Domain exception carrying an HTTP status code and structured error details."""

    def __init__(self, message, status_code=400, errors=None, error_code=None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.errors = errors
        self.error_code = error_code


class AuthService:
    """Service handling registration, login, JWT issuance, profiles, and preferences."""

    @staticmethod
    def _issue_token(user, remember_me=False):
        expires_delta = timedelta(days=30) if remember_me else None
        return create_access_token(
            identity=user["_id"],
            additional_claims={"role": user["role"], "email": user["email"]},
            expires_delta=expires_delta,
        )

    @classmethod
    def register_customer(cls, payload):
        """Validate, hash password, create a customer account, and issue a JWT."""
        errors = validate_user_payload(payload, is_update=False)

        password = payload.get("password", "")
        pw_err = validate_password_strength(password)
        if pw_err:
            errors["password"] = pw_err

        confirm_password = payload.get("confirmPassword")
        if confirm_password is not None and password != confirm_password:
            errors["confirmPassword"] = "Passwords do not match."

        if errors:
            raise AuthServiceError(
                "Please correct the highlighted registration fields.",
                status_code=400,
                errors=errors,
                error_code="VALIDATION_ERROR",
            )

        email = str(payload["email"]).strip().lower()
        if UserModel.find_by_email(email):
            raise AuthServiceError(
                "An account with this email address already exists.",
                status_code=409,
                errors={"email": "Email is already registered."},
                error_code="EMAIL_EXISTS",
            )

        password_hash = generate_password_hash(password)
        # Public registration strictly assigns the customer role
        user = UserModel.create(payload, password_hash=password_hash, role="customer", status="active")
        preferences = UserPreferencesModel.upsert_for_user(user["_id"], payload.get("preferences", {}))
        token = cls._issue_token(user, remember_me=bool(payload.get("rememberMe", False)))

        return {
            "token": token,
            "user": user,
            "preferences": preferences,
        }

    @classmethod
    def login(cls, payload):
        """Authenticate a user by email and password and return JWT + user profile."""
        email = str(payload.get("email", "")).strip().lower()
        password = payload.get("password", "")
        expected_role = payload.get("expectedRole")
        remember_me = bool(payload.get("rememberMe", False))

        errors = {}
        if not validate_email_format(email):
            errors["email"] = "Valid email address is required."
        if not isinstance(password, str) or not password:
            errors["password"] = "Password is required."
        if errors:
            raise AuthServiceError(
                "Email and password are required.",
                status_code=400,
                errors=errors,
                error_code="VALIDATION_ERROR",
            )

        user_record = UserModel.find_by_email(email, include_password=True)
        if not user_record or not check_password_hash(user_record.get("passwordHash", ""), password):
            raise AuthServiceError(
                "Invalid email or password.",
                status_code=401,
                error_code="INVALID_CREDENTIALS",
            )

        if user_record.get("status") != "active":
            raise AuthServiceError(
                "Your account has been deactivated. Please contact support.",
                status_code=403,
                error_code="ACCOUNT_INACTIVE",
            )

        if expected_role and user_record.get("role") != expected_role:
            raise AuthServiceError(
                f"Access denied. This login requires {expected_role} privileges.",
                status_code=403,
                error_code="ROLE_MISMATCH",
            )

        user = sanitize_user(user_record)
        preferences = UserPreferencesModel.get_by_user_id(user["_id"])
        token = cls._issue_token(user, remember_me=remember_me)

        return {
            "token": token,
            "user": user,
            "preferences": preferences,
        }

    @staticmethod
    def get_profile(user_id):
        """Fetch sanitized user profile and shopping preferences."""
        user = UserModel.find_by_id(user_id)
        if not user:
            raise AuthServiceError("User profile not found.", status_code=404, error_code="NOT_FOUND")
        preferences = UserPreferencesModel.get_by_user_id(user_id)
        return {
            "user": user,
            "preferences": preferences,
        }

    @staticmethod
    def update_profile(user_id, payload):
        """Update allowed profile fields, optional password, and optional preferences."""
        updates = {}
        validation_subset = {}

        for field in ("firstName", "lastName", "phone"):
            if field in payload and payload[field] is not None:
                cleaned = str(payload[field]).strip()
                updates[field] = cleaned
                validation_subset[field] = cleaned

        errors = validate_user_payload(validation_subset, is_update=True) if validation_subset else {}

        # Handle optional password update
        new_password = payload.get("newPassword")
        if new_password:
            current_password = payload.get("currentPassword", "")
            user_with_pw = UserModel.find_by_id(user_id, include_password=True)
            if not user_with_pw or not check_password_hash(
                user_with_pw.get("passwordHash", ""), str(current_password)
            ):
                errors["currentPassword"] = "Current password is incorrect."
            pw_err = validate_password_strength(new_password)
            if pw_err:
                errors["newPassword"] = pw_err
            if not errors:
                updates["passwordHash"] = generate_password_hash(new_password)

        if errors:
            raise AuthServiceError(
                "Profile update validation failed.",
                status_code=400,
                errors=errors,
                error_code="VALIDATION_ERROR",
            )

        updated_user = UserModel.update_by_id(user_id, updates) if updates else UserModel.find_by_id(user_id)
        if not updated_user:
            raise AuthServiceError("User not found.", status_code=404, error_code="NOT_FOUND")

        if isinstance(payload.get("preferences"), dict):
            preferences = UserPreferencesModel.upsert_for_user(user_id, payload["preferences"])
        else:
            preferences = UserPreferencesModel.get_by_user_id(user_id)

        return {
            "user": updated_user,
            "preferences": preferences,
        }

    @staticmethod
    def update_preferences(user_id, payload):
        """Update customer shopping preferences."""
        preferences = UserPreferencesModel.upsert_for_user(user_id, payload)
        return {"preferences": preferences}

    @staticmethod
    def request_password_reset(payload):
        """Validate forgot-password request without leaking account existence."""
        email = str(payload.get("email", "")).strip().lower()
        if not validate_email_format(email):
            raise AuthServiceError(
                "Please enter a valid email address.",
                status_code=400,
                errors={"email": "Valid email address is required."},
                error_code="VALIDATION_ERROR",
            )
        return {
            "email": email,
            "requested": True,
        }
