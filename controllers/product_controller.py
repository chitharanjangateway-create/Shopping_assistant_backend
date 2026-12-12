"""HTTP controllers for product CRUD, search, filtering, and image upload."""

import json
from flask import current_app, request
from middleware.auth_middleware import get_current_user
from services.external_product_service import ExternalProductService
from services.product_service import ProductService, ProductServiceError
from utils.responses import error_response, paginated_response, success_response
from utils.upload import save_uploaded_image
from utils.validators import get_json_body, parse_pagination_params


class ProductController:
    """Controller handling HTTP requests for products."""

    @staticmethod
    def _extract_payload():
        if request.content_type and "multipart/form-data" in request.content_type:
            payload = dict(request.form.items())
            if "specifications" in payload and isinstance(payload["specifications"], str):
                raw_specs = payload["specifications"].strip()
                if raw_specs:
                    try:
                        parsed = json.loads(raw_specs)
                        payload["specifications"] = parsed if isinstance(parsed, dict) else {}
                    except json.JSONDecodeError as exc:
                        raise ProductServiceError(
                            "Specifications must be valid JSON key-value pairs.",
                            status_code=400,
                            errors={"specifications": "Invalid JSON format."},
                        ) from exc
                else:
                    payload["specifications"] = {}

            image_file = request.files.get("productImage") or request.files.get("image")
            if image_file and image_file.filename:
                saved_url, err = save_uploaded_image(
                    image_file, current_app.config["UPLOAD_FOLDER"], subfolder="products"
                )
                if err:
                    raise ProductServiceError(err, status_code=400, errors={"productImage": err})
                payload["productImage"] = saved_url
            return payload

        return get_json_body()

    @staticmethod
    def list_products():
        page, limit = parse_pagination_params(default_limit=12, max_limit=100)
        filters = {
            "search": request.args.get("search") or request.args.get("q", ""),
            "categoryId": request.args.get("categoryId"),
            "brand": request.args.get("brand"),
            "platform": request.args.get("platform"),
            "minPrice": request.args.get("minPrice"),
            "maxPrice": request.args.get("maxPrice"),
            "minRating": request.args.get("minRating"),
            "sentiment": request.args.get("sentiment"),
            "sortBy": request.args.get("sortBy", "createdAt"),
            "sortOrder": request.args.get("sortOrder", "desc"),
        }
        result = ProductService.list_products(filters, page=page, limit=limit)
        return paginated_response(
            items=result["items"],
            total=result["total"],
            page=result["page"],
            limit=result["limit"],
            message="Products fetched successfully.",
        )

    @staticmethod
    def search_products():
        page, limit = parse_pagination_params(default_limit=12, max_limit=50)
        query_text = request.args.get("q") or request.args.get("search", "")
        result = ProductService.search_products(query_text, page=page, limit=limit)
        return success_response(
            data={
                "items": result["items"],
                "suggestions": result["suggestions"],
                "total": result["total"],
                "page": result.get("page", page),
                "limit": result.get("limit", limit),
            },
            message="Product search completed.",
        )

    @staticmethod
    def list_by_category(category_id):
        try:
            page, limit = parse_pagination_params(default_limit=12, max_limit=100)
            sort_by = request.args.get("sortBy", "createdAt")
            sort_order = request.args.get("sortOrder", "desc")
            result = ProductService.list_by_category(
                category_id, page=page, limit=limit, sort_by=sort_by, sort_order=sort_order
            )
            return success_response(data=result, message="Category products fetched successfully.")
        except ProductServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)

    @staticmethod
    def get_product(product_id):
        try:
            current_user = get_current_user()
            product = ProductService.get_product_details(product_id, current_user=current_user)
            return success_response(data=product, message="Product details fetched successfully.")
        except ProductServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)

    @classmethod
    def create_product(cls):
        try:
            payload = cls._extract_payload()
            product = ProductService.create_product(payload)
            return success_response(data=product, message="Product created successfully.", status_code=201)
        except ProductServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)

    @classmethod
    def update_product(cls, product_id):
        try:
            payload = cls._extract_payload()
            product = ProductService.update_product(product_id, payload)
            return success_response(data=product, message="Product updated successfully.")
        except ProductServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)

    @staticmethod
    def delete_product(product_id):
        try:
            result = ProductService.delete_product(product_id)
            return success_response(data=result, message="Product deleted successfully.")
        except ProductServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)

    @staticmethod
    def list_brands():
        brands = ProductService.list_brands()
        return success_response(data=brands, message="Brands fetched successfully.")

    @staticmethod
    def compare_products():
        try:
            payload = get_json_body()
            product_ids = payload.get("productIds", [])
            external_products = payload.get("externalProducts", [])
            current_user = get_current_user()
            comparison = ProductService.compare_products(
                product_ids, external_products=external_products, current_user=current_user
            )
            return success_response(data=comparison, message="Product comparison generated successfully.")
        except ProductServiceError as exc:
            return error_response(exc.message, exc.status_code, errors=exc.errors, error_code=exc.error_code)

    @staticmethod
    def import_external_link():
        try:
            payload = get_json_body()
            result = ExternalProductService.import_from_url(payload)
            return success_response(data=result, message=result.get("fetchNote", "External product link analyzed."))
        except ValueError as exc:
            return error_response(str(exc), status_code=400, error_code="VALIDATION_ERROR")
