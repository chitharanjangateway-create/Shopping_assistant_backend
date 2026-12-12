"""HTTP controllers for category management endpoints."""

from flask import current_app, request
from services.category_service import CategoryService, CategoryServiceError
from utils.responses import error_response, success_response
from utils.upload import save_uploaded_image
from utils.validators import get_json_body


class CategoryController:
    """Controller handling HTTP requests for categories."""

    @staticmethod
    def _extract_payload():
        if request.content_type and "multipart/form-data" in request.content_type:
            payload = {
                key: value
                for key, value in request.form.items()
                if value is not None
            }
            image_file = request.files.get("image")
            if image_file and image_file.filename:
                saved_url, err = save_uploaded_image(
                    image_file, current_app.config["UPLOAD_FOLDER"], subfolder="categories"
                )
                if err:
                    raise CategoryServiceError(err, status_code=400, errors={"image": err})
                payload["image"] = saved_url
            return payload
        return get_json_body()

    @staticmethod
    def list_categories():
        categories = CategoryService.list_categories(include_counts=True)
        return success_response(data=categories, message="Categories fetched successfully.")

    @staticmethod
    def get_category(category_id):
        try:
            category = CategoryService.get_category(category_id)
            return success_response(data=category, message="Category fetched successfully.")
        except CategoryServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)

    @classmethod
    def create_category(cls):
        try:
            payload = cls._extract_payload()
            category = CategoryService.create_category(payload)
            return success_response(data=category, message="Category created successfully.", status_code=201)
        except CategoryServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)

    @classmethod
    def update_category(cls, category_id):
        try:
            payload = cls._extract_payload()
            category = CategoryService.update_category(category_id, payload)
            return success_response(data=category, message="Category updated successfully.")
        except CategoryServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)

    @staticmethod
    def delete_category(category_id):
        try:
            result = CategoryService.delete_category(category_id)
            return success_response(data=result, message="Category deleted successfully.")
        except CategoryServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)
