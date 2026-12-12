"""Category management business logic service."""

from models.category_model import CategoryModel, validate_category_payload
from models.product_model import ProductModel
from utils.helpers import to_object_id
from utils.validators import validate_object_id_param


class CategoryServiceError(Exception):
    """Domain exception for category operations."""

    def __init__(self, message, status_code=400, errors=None, error_code=None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.errors = errors
        self.error_code = error_code


class CategoryService:
    """Service layer handling category CRUD and product counts."""

    @staticmethod
    def list_categories(include_counts=True):
        categories = CategoryModel.find_all()
        if not include_counts or not categories:
            return categories

        # Aggregate product counts per categoryId in one query
        pipeline = [
            {"$group": {"_id": "$categoryId", "count": {"$sum": 1}}},
        ]
        counts_map = {
            str(row["_id"]): int(row["count"])
            for row in ProductModel.collection().aggregate(pipeline)
            if row.get("_id") is not None
        }
        for cat in categories:
            cat["productCount"] = counts_map.get(cat["_id"], 0)
        return categories

    @staticmethod
    def get_category(category_id):
        err = validate_object_id_param(category_id, "categoryId")
        if err:
            raise CategoryServiceError(err, status_code=400, error_code="INVALID_ID")
        category = CategoryModel.find_by_id(category_id)
        if not category:
            raise CategoryServiceError("Category not found.", status_code=404, error_code="NOT_FOUND")
        category["productCount"] = ProductModel.collection().count_documents(
            {"categoryId": to_object_id(category_id, "categoryId")}
        )
        return category

    @staticmethod
    def create_category(payload):
        errors = validate_category_payload(payload, is_update=False)
        if errors:
            raise CategoryServiceError(
                "Invalid category details.",
                status_code=400,
                errors=errors,
                error_code="VALIDATION_ERROR",
            )

        existing = CategoryModel.find_by_name(payload["categoryName"])
        if existing:
            raise CategoryServiceError(
                "A category with this name already exists.",
                status_code=409,
                errors={"categoryName": "Category name must be unique."},
                error_code="CATEGORY_EXISTS",
            )

        return CategoryModel.create(payload)

    @staticmethod
    def update_category(category_id, payload):
        err = validate_object_id_param(category_id, "categoryId")
        if err:
            raise CategoryServiceError(err, status_code=400, error_code="INVALID_ID")

        existing = CategoryModel.find_by_id(category_id)
        if not existing:
            raise CategoryServiceError("Category not found.", status_code=404, error_code="NOT_FOUND")

        errors = validate_category_payload(payload, is_update=True)
        if errors:
            raise CategoryServiceError(
                "Invalid category details.",
                status_code=400,
                errors=errors,
                error_code="VALIDATION_ERROR",
            )

        if "categoryName" in payload:
            duplicate = CategoryModel.find_by_name(payload["categoryName"])
            if duplicate and duplicate["_id"] != existing["_id"]:
                raise CategoryServiceError(
                    "Another category with this name already exists.",
                    status_code=409,
                    errors={"categoryName": "Category name must be unique."},
                    error_code="CATEGORY_EXISTS",
                )

        updated = CategoryModel.update_by_id(category_id, payload)
        return updated

    @staticmethod
    def delete_category(category_id):
        err = validate_object_id_param(category_id, "categoryId")
        if err:
            raise CategoryServiceError(err, status_code=400, error_code="INVALID_ID")

        existing = CategoryModel.find_by_id(category_id)
        if not existing:
            raise CategoryServiceError("Category not found.", status_code=404, error_code="NOT_FOUND")

        product_count = ProductModel.collection().count_documents(
            {"categoryId": to_object_id(category_id, "categoryId")}
        )
        if product_count > 0:
            raise CategoryServiceError(
                f"Cannot delete category while {product_count} product(s) are assigned to it.",
                status_code=409,
                error_code="CATEGORY_IN_USE",
            )

        CategoryModel.delete_by_id(category_id)
        return {"deleted": True, "categoryId": category_id}
