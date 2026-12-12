"""Recommendation and UserActivity MongoDB models."""

from pymongo import DESCENDING
from config.database import get_collection
from utils.helpers import serialize_doc, serialize_docs, to_object_id, utc_now

RECOMMENDATIONS_COLLECTION = "recommendations"
USER_ACTIVITY_COLLECTION = "user_activity"

ALLOWED_RECOMMENDATION_TYPES = (
    "personalized",
    "top_rated",
    "trending",
    "positive_reviews",
    "similar",
    "category",
    "budget",
)
ALLOWED_ACTIVITY_TYPES = ("view", "search", "compare", "purchase", "review")


def build_recommendation_document(user_id, product_id, score, reason, rec_type="personalized"):
    """Construct a recommendation document."""
    return {
        "userId": to_object_id(user_id, "userId") if user_id else None,
        "productId": to_object_id(product_id, "productId"),
        "recommendationScore": round(float(score), 2),
        "recommendationReason": str(reason).strip(),
        "recommendationType": rec_type if rec_type in ALLOWED_RECOMMENDATION_TYPES else "personalized",
        "createdAt": utc_now(),
    }


def build_activity_document(user_id, product_id, activity_type):
    """Construct a user activity document."""
    return {
        "userId": to_object_id(user_id, "userId"),
        "productId": to_object_id(product_id, "productId"),
        "activityType": activity_type if activity_type in ALLOWED_ACTIVITY_TYPES else "view",
        "timestamp": utc_now(),
    }


class RecommendationModel:
    """Data access layer for the recommendations collection."""

    @staticmethod
    def collection():
        return get_collection(RECOMMENDATIONS_COLLECTION)

    @classmethod
    def save_many(cls, items):
        if not items:
            return []
        docs = [
            build_recommendation_document(
                item.get("userId"),
                item["productId"],
                item["recommendationScore"],
                item["recommendationReason"],
                item.get("recommendationType", "personalized"),
            )
            for item in items
        ]
        result = cls.collection().insert_many(docs)
        for doc, oid in zip(docs, result.inserted_ids):
            doc["_id"] = oid
        return serialize_docs(docs)

    @classmethod
    def find_by_user(cls, user_id, limit=20):
        oid = to_object_id(user_id, "userId")
        cursor = (
            cls.collection()
            .find({"userId": oid})
            .sort([("createdAt", DESCENDING), ("recommendationScore", DESCENDING)])
            .limit(int(limit))
        )
        return serialize_docs(cursor)

    @classmethod
    def clear_for_user(cls, user_id, rec_type=None):
        oid = to_object_id(user_id, "userId")
        query = {"userId": oid}
        if rec_type:
            query["recommendationType"] = rec_type
        cls.collection().delete_many(query)

    @classmethod
    def count(cls):
        return cls.collection().count_documents({})

    @classmethod
    def top_recommended_products(cls, limit=10):
        pipeline = [
            {
                "$group": {
                    "_id": "$productId",
                    "recommendationCount": {"$sum": 1},
                    "averageScore": {"$avg": "$recommendationScore"},
                }
            },
            {"$sort": {"recommendationCount": -1, "averageScore": -1}},
            {"$limit": int(limit)},
        ]
        rows = list(cls.collection().aggregate(pipeline))
        return [
            {
                "productId": str(row["_id"]),
                "recommendationCount": row["recommendationCount"],
                "averageScore": round(float(row["averageScore"] or 0.0), 2),
            }
            for row in rows
        ]


class UserActivityModel:
    """Data access layer for the user_activity collection."""

    @staticmethod
    def collection():
        return get_collection(USER_ACTIVITY_COLLECTION)

    @classmethod
    def log_activity(cls, user_id, product_id, activity_type="view"):
        doc = build_activity_document(user_id, product_id, activity_type)
        result = cls.collection().insert_one(doc)
        doc["_id"] = result.inserted_id
        return serialize_doc(doc)

    @classmethod
    def find_by_user(cls, user_id, activity_type=None, limit=50):
        oid = to_object_id(user_id, "userId")
        query = {"userId": oid}
        if activity_type in ALLOWED_ACTIVITY_TYPES:
            query["activityType"] = activity_type
        cursor = cls.collection().find(query).sort("timestamp", DESCENDING).limit(int(limit))
        return serialize_docs(cursor)

    @classmethod
    def get_most_viewed_products(cls, limit=10):
        pipeline = [
            {"$match": {"activityType": "view"}},
            {"$group": {"_id": "$productId", "viewCount": {"$sum": 1}}},
            {"$sort": {"viewCount": -1}},
            {"$limit": int(limit)},
        ]
        return [
            {"productId": str(row["_id"]), "viewCount": row["viewCount"]}
            for row in cls.collection().aggregate(pipeline)
        ]

    @classmethod
    def count_by_product(cls, product_id, activity_type=None):
        oid = to_object_id(product_id, "productId")
        query = {"productId": oid}
        if activity_type in ALLOWED_ACTIVITY_TYPES:
            query["activityType"] = activity_type
        return cls.collection().count_documents(query)
