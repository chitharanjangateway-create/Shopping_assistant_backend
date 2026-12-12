"""Product MongoDB model."""

import re
from pymongo import ASCENDING, DESCENDING, ReturnDocument
from config.database import get_collection
from utils.helpers import is_valid_object_id, serialize_doc, serialize_docs, to_object_id, utc_now

PRODUCTS_COLLECTION = "products"


def validate_product_payload(data, is_update=False):
    """Validate product payload fields."""
    errors = {}
    if not is_update or "productName" in data:
        if len(str(data.get("productName", "")).strip()) < 2:
            errors["productName"] = "Product name must be at least 2 characters."

    if not is_update or "description" in data:
        if len(str(data.get("description", "")).strip()) < 5:
            errors["description"] = "Product description must be at least 5 characters."

    if not is_update or "brand" in data:
        if len(str(data.get("brand", "")).strip()) < 1:
            errors["brand"] = "Brand is required."

    if not is_update or "categoryId" in data:
        if not is_valid_object_id(data.get("categoryId")):
            errors["categoryId"] = "Valid categoryId is required."

    if not is_update or "price" in data:
        try:
            price = float(data.get("price"))
            if price < 0:
                errors["price"] = "Price cannot be negative."
        except (TypeError, ValueError):
            errors["price"] = "Price must be a valid number."

    if "discount" in data and data.get("discount") is not None:
        try:
            discount = float(data.get("discount"))
            if discount < 0 or discount > 100:
                errors["discount"] = "Discount must be between 0 and 100."
        except (TypeError, ValueError):
            errors["discount"] = "Discount must be a valid number."

    if "stock" in data and data.get("stock") is not None:
        try:
            stock = int(data.get("stock"))
            if stock < 0:
                errors["stock"] = "Stock cannot be negative."
        except (TypeError, ValueError):
            errors["stock"] = "Stock must be a valid integer."

    return errors


def build_product_document(data):
    """Construct a validated product document for insertion."""
    now = utc_now()
    specs = data.get("specifications") or {}
    if not isinstance(specs, dict):
        specs = {}

    return {
        "productName": str(data["productName"]).strip(),
        "description": str(data["description"]).strip(),
        "brand": str(data["brand"]).strip(),
        "categoryId": to_object_id(data["categoryId"], "categoryId"),
        "platform": str(data.get("platform", "SmartShop Catalog")).strip() or "SmartShop Catalog",
        "sourceUrl": str(data.get("sourceUrl", "")).strip(),
        "amazonPrice": float(data["amazonPrice"]) if data.get("amazonPrice") is not None else None,
        "flipkartPrice": float(data["flipkartPrice"]) if data.get("flipkartPrice") is not None else None,
        "price": round(float(data["price"]), 2),
        "discount": round(float(data.get("discount", 0) or 0), 2),
        "productImage": str(data.get("productImage", "")).strip(),
        "specifications": specs,
        "stock": int(data.get("stock", 0) or 0),
        "averageRating": float(data.get("averageRating", 0.0) or 0.0),
        "totalReviews": int(data.get("totalReviews", 0) or 0),
        "positiveReviewPercentage": float(data.get("positiveReviewPercentage", 0.0) or 0.0),
        "negativeReviewPercentage": float(data.get("negativeReviewPercentage", 0.0) or 0.0),
        "averageSentimentScore": float(data.get("averageSentimentScore", 0.0) or 0.0),
        "createdAt": now,
        "updatedAt": now,
    }


class ProductModel:
    """Data access layer for the products collection."""

    @staticmethod
    def collection():
        return get_collection(PRODUCTS_COLLECTION)

    @classmethod
    def create(cls, data):
        doc = build_product_document(data)
        result = cls.collection().insert_one(doc)
        doc["_id"] = result.inserted_id
        return serialize_doc(doc)

    @classmethod
    def find_by_id(cls, product_id):
        oid = to_object_id(product_id, "productId")
        return serialize_doc(cls.collection().find_one({"_id": oid}))

    @classmethod
    def find_by_ids(cls, product_ids):
        oids = [to_object_id(pid, "productId") for pid in product_ids]
        cursor = cls.collection().find({"_id": {"$in": oids}})
        return serialize_docs(cursor)

    @classmethod
    def find_all(
        cls,
        search="",
        category_id=None,
        brand=None,
        platform=None,
        min_price=None,
        max_price=None,
        min_rating=None,
        sentiment_filter=None,
        sort_by="createdAt",
        sort_order="desc",
        page=1,
        limit=12,
    ):
        query = {}

        if search:
            regex = {"$regex": re.escape(search.strip()), "$options": "i"}
            query["$or"] = [{"productName": regex}, {"brand": regex}, {"description": regex}]

        if category_id and is_valid_object_id(category_id):
            query["categoryId"] = to_object_id(category_id, "categoryId")

        if brand:
            query["brand"] = {"$regex": f"^{re.escape(brand.strip())}$", "$options": "i"}

        if platform:
            query["platform"] = {"$regex": f"^{re.escape(platform.strip())}$", "$options": "i"}

        price_filter = {}
        if min_price is not None and min_price != "":
            price_filter["$gte"] = float(min_price)
        if max_price is not None and max_price != "":
            price_filter["$lte"] = float(max_price)
        if price_filter:
            query["price"] = price_filter

        if min_rating is not None and min_rating != "":
            query["averageRating"] = {"$gte": float(min_rating)}

        if sentiment_filter == "Positive":
            query["averageSentimentScore"] = {"$gte": 0.05}
        elif sentiment_filter == "Negative":
            query["averageSentimentScore"] = {"$lte": -0.05}
        elif sentiment_filter == "Neutral":
            query["averageSentimentScore"] = {"$gt": -0.05, "$lt": 0.05}

        sort_map = {
            "price": "price",
            "rating": "averageRating",
            "sentiment": "averageSentimentScore",
            "reviews": "totalReviews",
            "createdAt": "createdAt",
        }
        sort_field = sort_map.get(sort_by, "createdAt")
        direction = ASCENDING if str(sort_order).lower() == "asc" else DESCENDING

        skip = max(0, (int(page) - 1) * int(limit))
        cursor = (
            cls.collection()
            .find(query)
            .sort(sort_field, direction)
            .skip(skip)
            .limit(int(limit))
        )
        total = cls.collection().count_documents(query)
        return {"items": serialize_docs(cursor), "total": total, "page": int(page), "limit": int(limit)}

    @classmethod
    def update_by_id(cls, product_id, updates):
        oid = to_object_id(product_id, "productId")
        safe_updates = {}

        if "productName" in updates:
            safe_updates["productName"] = str(updates["productName"]).strip()
        if "description" in updates:
            safe_updates["description"] = str(updates["description"]).strip()
        if "brand" in updates:
            safe_updates["brand"] = str(updates["brand"]).strip()
        if "categoryId" in updates:
            safe_updates["categoryId"] = to_object_id(updates["categoryId"], "categoryId")
        if "platform" in updates:
            safe_updates["platform"] = str(updates["platform"]).strip()
        if "sourceUrl" in updates:
            safe_updates["sourceUrl"] = str(updates["sourceUrl"]).strip()
        if "amazonPrice" in updates:
            safe_updates["amazonPrice"] = float(updates["amazonPrice"]) if updates["amazonPrice"] is not None else None
        if "flipkartPrice" in updates:
            safe_updates["flipkartPrice"] = float(updates["flipkartPrice"]) if updates["flipkartPrice"] is not None else None
        if "price" in updates:
            safe_updates["price"] = round(float(updates["price"]), 2)
        if "discount" in updates:
            safe_updates["discount"] = round(float(updates["discount"]), 2)
        if "productImage" in updates:
            safe_updates["productImage"] = str(updates["productImage"]).strip()
        if "specifications" in updates and isinstance(updates["specifications"], dict):
            safe_updates["specifications"] = updates["specifications"]
        if "stock" in updates:
            safe_updates["stock"] = int(updates["stock"])

        safe_updates["updatedAt"] = utc_now()

        doc = cls.collection().find_one_and_update(
            {"_id": oid},
            {"$set": safe_updates},
            return_document=ReturnDocument.AFTER,
        )
        return serialize_doc(doc)

    @classmethod
    def update_sentiment_and_rating_stats(cls, product_id, stats):
        oid = to_object_id(product_id, "productId")
        doc = cls.collection().find_one_and_update(
            {"_id": oid},
            {
                "$set": {
                    "averageRating": round(float(stats.get("averageRating", 0.0)), 2),
                    "totalReviews": int(stats.get("totalReviews", 0)),
                    "positiveReviewPercentage": round(float(stats.get("positiveReviewPercentage", 0.0)), 2),
                    "negativeReviewPercentage": round(float(stats.get("negativeReviewPercentage", 0.0)), 2),
                    "averageSentimentScore": round(float(stats.get("averageSentimentScore", 0.0)), 4),
                    "updatedAt": utc_now(),
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        return serialize_doc(doc)

    @classmethod
    def delete_by_id(cls, product_id):
        oid = to_object_id(product_id, "productId")
        result = cls.collection().delete_one({"_id": oid})
        return result.deleted_count > 0

    @classmethod
    def count(cls):
        return cls.collection().count_documents({})
