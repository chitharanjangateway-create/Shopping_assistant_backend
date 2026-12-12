"""User and UserPreferences MongoDB models."""

import re
from pymongo import DESCENDING, ReturnDocument
from config.database import get_collection
from utils.helpers import serialize_doc, serialize_docs, to_object_id, utc_now

USERS_COLLECTION = "users"
USER_PREFERENCES_COLLECTION = "user_preferences"

ALLOWED_ROLES = ("customer", "admin")
ALLOWED_STATUSES = ("active", "inactive")

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_user_payload(data, is_update=False):
    """Validate and normalize user fields."""
    errors = {}
    if not is_update or "firstName" in data:
        first_name = str(data.get("firstName", "")).strip()
        if len(first_name) < 2:
            errors["firstName"] = "First name must be at least 2 characters."

    if not is_update or "lastName" in data:
        last_name = str(data.get("lastName", "")).strip()
        if len(last_name) < 1:
            errors["lastName"] = "Last name is required."

    if not is_update or "email" in data:
        email = str(data.get("email", "")).strip().lower()
        if not EMAIL_REGEX.match(email):
            errors["email"] = "Valid email address is required."

    if "phone" in data and data.get("phone") is not None:
        phone = str(data.get("phone", "")).strip()
        if phone and len(re.sub(r"\D", "", phone)) < 7:
            errors["phone"] = "Phone number must contain at least 7 digits."

    if "role" in data and data["role"] not in ALLOWED_ROLES:
        errors["role"] = f"Role must be one of: {', '.join(ALLOWED_ROLES)}."

    if "status" in data and data["status"] not in ALLOWED_STATUSES:
        errors["status"] = f"Status must be one of: {', '.join(ALLOWED_STATUSES)}."

    return errors


def build_user_document(data, password_hash, role="customer", status="active"):
    """Construct a validated user document ready for MongoDB insertion."""
    now = utc_now()
    return {
        "firstName": str(data["firstName"]).strip(),
        "lastName": str(data["lastName"]).strip(),
        "email": str(data["email"]).strip().lower(),
        "phone": str(data.get("phone", "")).strip(),
        "passwordHash": password_hash,
        "role": role if role in ALLOWED_ROLES else "customer",
        "status": status if status in ALLOWED_STATUSES else "active",
        "createdAt": now,
        "updatedAt": now,
    }


def sanitize_user(user_doc):
    """Strip sensitive passwordHash and serialize a user document."""
    if not user_doc:
        return None
    cleaned = dict(user_doc)
    cleaned.pop("passwordHash", None)
    return serialize_doc(cleaned)


class UserModel:
    """Data access layer for the users collection."""

    @staticmethod
    def collection():
        return get_collection(USERS_COLLECTION)

    @classmethod
    def create(cls, data, password_hash, role="customer", status="active"):
        doc = build_user_document(data, password_hash, role=role, status=status)
        result = cls.collection().insert_one(doc)
        doc["_id"] = result.inserted_id
        return sanitize_user(doc)

    @classmethod
    def find_by_email(cls, email, include_password=False):
        if not email:
            return None
        doc = cls.collection().find_one({"email": str(email).strip().lower()})
        if not doc:
            return None
        return serialize_doc(doc) if include_password else sanitize_user(doc)

    @classmethod
    def find_by_id(cls, user_id, include_password=False):
        oid = to_object_id(user_id, "userId")
        doc = cls.collection().find_one({"_id": oid})
        if not doc:
            return None
        return serialize_doc(doc) if include_password else sanitize_user(doc)

    @classmethod
    def update_by_id(cls, user_id, updates):
        oid = to_object_id(user_id, "userId")
        allowed_fields = {"firstName", "lastName", "phone", "status", "role", "passwordHash"}
        safe_updates = {k: v for k, v in updates.items() if k in allowed_fields}
        safe_updates["updatedAt"] = utc_now()
        doc = cls.collection().find_one_and_update(
            {"_id": oid},
            {"$set": safe_updates},
            return_document=ReturnDocument.AFTER,
        )
        return sanitize_user(doc)

    @classmethod
    def list_users(cls, search="", role=None, status=None, page=1, limit=20):
        query = {}
        if role in ALLOWED_ROLES:
            query["role"] = role
        if status in ALLOWED_STATUSES:
            query["status"] = status
        if search:
            regex = {"$regex": re.escape(search.strip()), "$options": "i"}
            query["$or"] = [{"firstName": regex}, {"lastName": regex}, {"email": regex}, {"phone": regex}]

        skip = max(0, (int(page) - 1) * int(limit))
        cursor = (
            cls.collection()
            .find(query, {"passwordHash": 0})
            .sort("createdAt", DESCENDING)
            .skip(skip)
            .limit(int(limit))
        )
        total = cls.collection().count_documents(query)
        return {"items": serialize_docs(cursor), "total": total, "page": int(page), "limit": int(limit)}

    @classmethod
    def count_users(cls, role=None):
        query = {"role": role} if role else {}
        return cls.collection().count_documents(query)


class UserPreferencesModel:
    """Data access layer for the user_preferences collection."""

    @staticmethod
    def collection():
        return get_collection(USER_PREFERENCES_COLLECTION)

    @classmethod
    def get_by_user_id(cls, user_id):
        oid = to_object_id(user_id, "userId")
        doc = cls.collection().find_one({"userId": oid})
        if not doc:
            return {
                "userId": str(oid),
                "preferredCategories": [],
                "preferredBrands": [],
                "minimumPrice": 0.0,
                "maximumPrice": 100000.0,
                "preferredRating": 3.5,
                "updatedAt": None,
            }
        return serialize_doc(doc)

    @classmethod
    def upsert_for_user(cls, user_id, data):
        oid = to_object_id(user_id, "userId")

        preferred_categories = []
        for cat in data.get("preferredCategories", []) or []:
            if isinstance(cat, str) and cat.strip():
                preferred_categories.append(cat.strip())

        preferred_brands = []
        for brand in data.get("preferredBrands", []) or []:
            if isinstance(brand, str) and brand.strip():
                preferred_brands.append(brand.strip())

        min_price = max(0.0, float(data.get("minimumPrice", 0) or 0))
        max_price = max(min_price, float(data.get("maximumPrice", 100000) or 100000))
        preferred_rating = min(5.0, max(0.0, float(data.get("preferredRating", 3.5) or 3.5)))

        payload = {
            "userId": oid,
            "preferredCategories": preferred_categories,
            "preferredBrands": preferred_brands,
            "minimumPrice": min_price,
            "maximumPrice": max_price,
            "preferredRating": preferred_rating,
            "updatedAt": utc_now(),
        }

        doc = cls.collection().find_one_and_update(
            {"userId": oid},
            {"$set": payload},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return serialize_doc(doc)
