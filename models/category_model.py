"""Category MongoDB model."""

import re
from pymongo import ASCENDING, ReturnDocument
from config.database import get_collection
from utils.helpers import serialize_doc, serialize_docs, to_object_id, utc_now

CATEGORIES_COLLECTION = "categories"


def validate_category_payload(data, is_update=False):
    """Validate category input data."""
    errors = {}
    if not is_update or "categoryName" in data:
        name = str(data.get("categoryName", "")).strip()
        if len(name) < 2:
            errors["categoryName"] = "Category name must be at least 2 characters."
    return errors


def build_category_document(data):
    """Construct a category document for insertion."""
    return {
        "categoryName": str(data["categoryName"]).strip(),
        "description": str(data.get("description", "")).strip(),
        "image": str(data.get("image", "")).strip(),
        "createdAt": utc_now(),
    }


class CategoryModel:
    """Data access layer for the categories collection."""

    @staticmethod
    def collection():
        return get_collection(CATEGORIES_COLLECTION)

    @classmethod
    def create(cls, data):
        doc = build_category_document(data)
        result = cls.collection().insert_one(doc)
        doc["_id"] = result.inserted_id
        return serialize_doc(doc)

    @classmethod
    def find_all(cls):
        cursor = cls.collection().find().sort("categoryName", ASCENDING)
        return serialize_docs(cursor)

    @classmethod
    def find_by_id(cls, category_id):
        oid = to_object_id(category_id, "categoryId")
        return serialize_doc(cls.collection().find_one({"_id": oid}))

    @classmethod
    def find_by_name(cls, category_name):
        if not category_name:
            return None
        escaped = re.escape(str(category_name).strip())
        doc = cls.collection().find_one(
            {"categoryName": {"$regex": f"^{escaped}$", "$options": "i"}}
        )
        return serialize_doc(doc)

    @classmethod
    def update_by_id(cls, category_id, updates):
        oid = to_object_id(category_id, "categoryId")
        allowed_fields = {"categoryName", "description", "image"}
        safe_updates = {k: str(v).strip() for k, v in updates.items() if k in allowed_fields and v is not None}
        if not safe_updates:
            return cls.find_by_id(oid)
        doc = cls.collection().find_one_and_update(
            {"_id": oid},
            {"$set": safe_updates},
            return_document=ReturnDocument.AFTER,
        )
        return serialize_doc(doc)

    @classmethod
    def delete_by_id(cls, category_id):
        oid = to_object_id(category_id, "categoryId")
        result = cls.collection().delete_one({"_id": oid})
        return result.deleted_count > 0

    @classmethod
    def count(cls):
        return cls.collection().count_documents({})
