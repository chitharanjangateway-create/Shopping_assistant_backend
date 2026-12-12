"""Product management, search, filtering, and activity logging service."""

from models.category_model import CategoryModel
from models.product_model import ProductModel, validate_product_payload
from models.recommendation_model import UserActivityModel
from utils.validators import validate_object_id_param


class ProductServiceError(Exception):
    """Domain exception for product operations."""

    def __init__(self, message, status_code=400, errors=None, error_code=None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.errors = errors
        self.error_code = error_code


class ProductService:
    """Service layer handling product CRUD, search, filtering, and enrichment."""

    @staticmethod
    def _enrich_products(products):
        """Attach categoryName, finalPrice, and sentimentLabel to product dicts."""
        if not products:
            return []

        categories = CategoryModel.find_all()
        category_map = {cat["_id"]: cat["categoryName"] for cat in categories}

        enriched = []
        for product in products:
            item = dict(product)
            price = float(item.get("price", 0) or 0)
            discount = float(item.get("discount", 0) or 0)
            final_price = round(price * (1.0 - discount / 100.0), 2)

            score = float(item.get("averageSentimentScore", 0.0) or 0.0)
            if int(item.get("totalReviews", 0) or 0) == 0:
                sentiment_label = "No Reviews"
            elif score >= 0.05:
                sentiment_label = "Positive"
            elif score <= -0.05:
                sentiment_label = "Negative"
            else:
                sentiment_label = "Neutral"

            item["categoryName"] = category_map.get(item.get("categoryId"), "Uncategorized")
            item["platform"] = item.get("platform") or "SmartShop Catalog"
            item["finalPrice"] = final_price
            item["sentimentLabel"] = sentiment_label
            enriched.append(item)
        return enriched

    @classmethod
    def list_products(cls, filters, page=1, limit=12):
        result = ProductModel.find_all(
            search=filters.get("search", ""),
            category_id=filters.get("categoryId"),
            brand=filters.get("brand"),
            platform=filters.get("platform"),
            min_price=filters.get("minPrice"),
            max_price=filters.get("maxPrice"),
            min_rating=filters.get("minRating"),
            sentiment_filter=filters.get("sentiment"),
            sort_by=filters.get("sortBy", "createdAt"),
            sort_order=filters.get("sortOrder", "desc"),
            page=page,
            limit=limit,
        )
        result["items"] = cls._enrich_products(result["items"])
        return result

    @classmethod
    def search_products(cls, query_text, page=1, limit=12):
        cleaned = str(query_text or "").strip()
        result = ProductModel.find_all(
            search=cleaned,
            sort_by="rating",
            sort_order="desc",
            page=page,
            limit=limit,
        )
        result["items"] = cls._enrich_products(result["items"])
        suggestions = [
            {
                "_id": p["_id"],
                "productName": p["productName"],
                "brand": p["brand"],
                "categoryName": p["categoryName"],
                "finalPrice": p["finalPrice"],
                "productImage": p.get("productImage", ""),
            }
            for p in result["items"][:6]
        ]
        result["suggestions"] = suggestions
        return result

    @classmethod
    def list_by_category(cls, category_id, page=1, limit=12, sort_by="createdAt", sort_order="desc"):
        err = validate_object_id_param(category_id, "categoryId")
        if err:
            raise ProductServiceError(err, status_code=400, error_code="INVALID_ID")

        category = CategoryModel.find_by_id(category_id)
        if not category:
            raise ProductServiceError("Category not found.", status_code=404, error_code="NOT_FOUND")

        result = ProductModel.find_all(
            category_id=category_id,
            sort_by=sort_by,
            sort_order=sort_order,
            page=page,
            limit=limit,
        )
        result["items"] = cls._enrich_products(result["items"])
        result["category"] = category
        return result

    @classmethod
    def get_product_details(cls, product_id, current_user=None):
        err = validate_object_id_param(product_id, "productId")
        if err:
            raise ProductServiceError(err, status_code=400, error_code="INVALID_ID")

        product = ProductModel.find_by_id(product_id)
        if not product:
            raise ProductServiceError("Product not found.", status_code=404, error_code="NOT_FOUND")

        enriched = cls._enrich_products([product])[0]

        if current_user:
            UserActivityModel.log_activity(current_user["_id"], product_id, "view")

        return enriched

    @classmethod
    def create_product(cls, payload):
        errors = validate_product_payload(payload, is_update=False)
        if errors:
            raise ProductServiceError(
                "Please fix the product validation errors.",
                status_code=400,
                errors=errors,
                error_code="VALIDATION_ERROR",
            )

        category = CategoryModel.find_by_id(payload["categoryId"])
        if not category:
            raise ProductServiceError(
                "Selected category does not exist.",
                status_code=404,
                errors={"categoryId": "Category not found."},
                error_code="CATEGORY_NOT_FOUND",
            )

        created = ProductModel.create(payload)
        return cls._enrich_products([created])[0]

    @classmethod
    def update_product(cls, product_id, payload):
        err = validate_object_id_param(product_id, "productId")
        if err:
            raise ProductServiceError(err, status_code=400, error_code="INVALID_ID")

        existing = ProductModel.find_by_id(product_id)
        if not existing:
            raise ProductServiceError("Product not found.", status_code=404, error_code="NOT_FOUND")

        errors = validate_product_payload(payload, is_update=True)
        if errors:
            raise ProductServiceError(
                "Please fix the product validation errors.",
                status_code=400,
                errors=errors,
                error_code="VALIDATION_ERROR",
            )

        if "categoryId" in payload:
            category = CategoryModel.find_by_id(payload["categoryId"])
            if not category:
                raise ProductServiceError(
                    "Selected category does not exist.",
                    status_code=404,
                    errors={"categoryId": "Category not found."},
                    error_code="CATEGORY_NOT_FOUND",
                )

        updated = ProductModel.update_by_id(product_id, payload)
        return cls._enrich_products([updated])[0]

    @staticmethod
    def delete_product(product_id):
        err = validate_object_id_param(product_id, "productId")
        if err:
            raise ProductServiceError(err, status_code=400, error_code="INVALID_ID")

        existing = ProductModel.find_by_id(product_id)
        if not existing:
            raise ProductServiceError("Product not found.", status_code=404, error_code="NOT_FOUND")

        ProductModel.delete_by_id(product_id)
        return {"deleted": True, "productId": product_id}

    @staticmethod
    def list_brands():
        brands = ProductModel.collection().distinct("brand")
        return sorted([b for b in brands if isinstance(b, str) and b.strip()])

    @classmethod
    def compare_products(cls, product_ids, external_products=None, current_user=None):
        """Compare 2 to 4 catalog and/or external-store products across price, ratings, specs, and sentiment."""
        if product_ids is None:
            product_ids = []
        if external_products is None:
            external_products = []

        if not isinstance(product_ids, list) or not isinstance(external_products, list):
            raise ProductServiceError(
                "productIds and externalProducts must be lists.",
                status_code=400,
                error_code="VALIDATION_ERROR",
            )

        deduped = []
        for pid in product_ids:
            if isinstance(pid, str) and pid.strip() and pid.strip() not in deduped:
                deduped.append(pid.strip())

        for pid in deduped:
            err = validate_object_id_param(pid, "productId")
            if err:
                raise ProductServiceError(err, status_code=400, error_code="INVALID_ID")

        ordered_products = []
        if deduped:
            raw_products = ProductModel.find_by_ids(deduped)
            enriched_map = {p["_id"]: p for p in cls._enrich_products(raw_products)}
            for pid in deduped:
                if pid in enriched_map:
                    item = enriched_map[pid]
                    item["platform"] = item.get("platform") or "SmartShop Catalog"
                    item["isExternal"] = False
                    ordered_products.append(item)

        if current_user:
            for prod in ordered_products:
                UserActivityModel.log_activity(current_user["_id"], prod["_id"], "compare")

        for idx, ext in enumerate(external_products):
            if not isinstance(ext, dict):
                continue
            price = float(ext.get("price", 0) or 0)
            discount = float(ext.get("discount", 0) or 0)
            final_price = float(ext.get("finalPrice", round(price * (1.0 - discount / 100.0), 2)) or 0)
            ordered_products.append(
                {
                    "_id": str(ext.get("_id") or f"ext-{idx + 1}"),
                    "isExternal": True,
                    "platform": str(ext.get("platform") or "External Store"),
                    "sourceUrl": str(ext.get("sourceUrl") or ""),
                    "productName": str(ext.get("productName") or "External Product"),
                    "brand": str(ext.get("brand") or ext.get("platform") or "External"),
                    "categoryName": str(ext.get("categoryName") or ext.get("platform") or "External Store"),
                    "price": round(price, 2),
                    "discount": round(discount, 2),
                    "finalPrice": round(final_price, 2),
                    "currency": str(ext.get("currency") or "USD"),
                    "productImage": str(ext.get("productImage") or ""),
                    "averageRating": round(float(ext.get("averageRating", 0) or 0), 2),
                    "totalReviews": int(ext.get("totalReviews", 0) or 0),
                    "positiveReviewPercentage": round(float(ext.get("positiveReviewPercentage", 0) or 0), 2),
                    "negativeReviewPercentage": round(float(ext.get("negativeReviewPercentage", 0) or 0), 2),
                    "averageSentimentScore": round(float(ext.get("averageSentimentScore", 0) or 0), 4),
                    "specifications": ext.get("specifications") if isinstance(ext.get("specifications"), dict) else {},
                }
            )

        if len(ordered_products) < 2 or len(ordered_products) > 4:
            raise ProductServiceError(
                "Please select between 2 and 4 products (catalog or pasted store links) to compare.",
                status_code=400,
                errors={"productIds": "Select 2 to 4 products."},
                error_code="VALIDATION_ERROR",
            )

        # Determine leaders across rating, sentiment, price, and composite quality
        best_rated = max(ordered_products, key=lambda p: (float(p.get("averageRating", 0)), int(p.get("totalReviews", 0))))
        best_sentiment = max(
            ordered_products,
            key=lambda p: (float(p.get("positiveReviewPercentage", 0)), float(p.get("averageSentimentScore", 0))),
        )
        priced_products = [p for p in ordered_products if float(p.get("finalPrice", 0)) > 0] or ordered_products
        lowest_price = min(priced_products, key=lambda p: float(p.get("finalPrice", p.get("price", 0))))
        highest_price = max(priced_products, key=lambda p: float(p.get("finalPrice", p.get("price", 0))))

        def composite_quality(prod):
            rating_part = (float(prod.get("averageRating", 0)) / 5.0) * 55.0
            sent_part = float(prod.get("positiveReviewPercentage", 0)) * 0.45
            return rating_part + sent_part

        best_overall = max(ordered_products, key=composite_quality)

        spec_keys = sorted(
            {
                key
                for p in ordered_products
                if isinstance(p.get("specifications"), dict)
                for key in p["specifications"].keys()
            }
        )

        price_diff = round(
            float(highest_price.get("finalPrice", 0)) - float(lowest_price.get("finalPrice", 0)), 2
        )

        differences = [
            f"Lowest price: {lowest_price['productName']} ({lowest_price.get('platform', 'Store')}) at {float(lowest_price.get('finalPrice', 0)):.2f} (saves {price_diff:.2f} vs highest).",
            f"Highest customer rating: {best_rated['productName']} ({float(best_rated.get('averageRating', 0)):.1f}/5).",
            f"Strongest positive sentiment: {best_sentiment['productName']} ({float(best_sentiment.get('positiveReviewPercentage', 0)):.1f}% positive reviews).",
        ]

        summary = (
            f"{best_overall['productName']} ({best_overall.get('platform', 'Store')}) leads overall with a "
            f"{float(best_overall.get('averageRating', 0)):.1f}/5 rating and "
            f"{float(best_overall.get('positiveReviewPercentage', 0)):.1f}% positive sentiment, "
            f"while {lowest_price['productName']} ({lowest_price.get('platform', 'Store')}) offers the lowest price at "
            f"{float(lowest_price.get('finalPrice', 0)):.2f}."
        )

        return {
            "products": ordered_products,
            "bestProductId": best_overall["_id"],
            "bestRatedId": best_rated["_id"],
            "bestSentimentId": best_sentiment["_id"],
            "lowestPriceId": lowest_price["_id"],
            "specificationKeys": spec_keys,
            "differences": differences,
            "summary": summary,
        }
