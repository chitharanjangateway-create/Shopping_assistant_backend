"""Price drop alert MongoDB model (PriceQ-style price tracking alerts)."""

from pymongo import DESCENDING
from config.database import get_collection
from utils.helpers import serialize_doc, serialize_docs, to_object_id, utc_now

PRICE_ALERTS_COLLECTION = "price_alerts"


class PriceAlertModel:
    """Data access layer for price_alerts collection."""

    @staticmethod
    def collection():
        return get_collection(PRICE_ALERTS_COLLECTION)

    @classmethod
    def create(cls, data, user_id=None):
        current_price = float(data.get("currentPrice", 0) or 0)
        target_price = float(data.get("targetPrice", 0) or 0)
        doc = {
            "userId": to_object_id(user_id, "userId") if user_id else None,
            "email": str(data.get("email", "")).strip().lower(),
            "productName": str(data.get("productName", "")).strip(),
            "platform": str(data.get("platform", "Amazon / Flipkart")).strip(),
            "productUrl": str(data.get("productUrl", "")).strip(),
            "currentPrice": round(current_price, 2),
            "targetPrice": round(target_price, 2),
            "currency": str(data.get("currency", "INR")).strip(),
            "status": "triggered" if (current_price > 0 and current_price <= target_price) else "active",
            "createdAt": utc_now(),
        }
        result = cls.collection().insert_one(doc)
        doc["_id"] = result.inserted_id
        return serialize_doc(doc)

    @classmethod
    def find_for_user_or_email(cls, user_id=None, email=None, limit=25):
        query = {}
        if user_id:
            query["userId"] = to_object_id(user_id, "userId")
        elif email:
            query["email"] = str(email).strip().lower()
        cursor = cls.collection().find(query).sort("createdAt", DESCENDING).limit(int(limit))
        return serialize_docs(cursor)
