"""Review MongoDB model with SVM and VADER sentiment fields."""

from pymongo import DESCENDING, ReturnDocument
from config.database import get_collection
from utils.helpers import is_valid_object_id, serialize_doc, serialize_docs, to_object_id, utc_now

REVIEWS_COLLECTION = "reviews"
ALLOWED_SENTIMENTS = ("Positive", "Negative", "Neutral")
ALLOWED_ANALYSIS_STATUSES = ("pending", "completed", "failed")


def validate_review_payload(data, is_update=False):
    """Validate review text and star rating."""
    errors = {}
    if not is_update and not is_valid_object_id(data.get("productId")):
        errors["productId"] = "Valid productId is required."

    if not is_update or "reviewText" in data:
        text = str(data.get("reviewText", "")).strip()
        if len(text) < 3:
            errors["reviewText"] = "Review text must be at least 3 characters."

    if not is_update or "rating" in data:
        try:
            rating = int(data.get("rating"))
            if rating < 1 or rating > 5:
                errors["rating"] = "Rating must be between 1 and 5."
        except (TypeError, ValueError):
            errors["rating"] = "Rating must be an integer between 1 and 5."

    return errors


def build_review_document(user_id, product_id, review_text, rating, analysis=None):
    """Construct a review document including SVM and VADER sentiment fields."""
    now = utc_now()
    analysis = analysis or {}
    return {
        "userId": to_object_id(user_id, "userId"),
        "productId": to_object_id(product_id, "productId"),
        "reviewText": str(review_text).strip(),
        "rating": int(rating),
        "svmSentiment": analysis.get("svmSentiment"),
        "vaderSentiment": analysis.get("vaderSentiment"),
        "vaderPositive": float(analysis.get("vaderPositive", 0.0)),
        "vaderNegative": float(analysis.get("vaderNegative", 0.0)),
        "vaderNeutral": float(analysis.get("vaderNeutral", 0.0)),
        "vaderCompound": float(analysis.get("vaderCompound", 0.0)),
        "analysisStatus": analysis.get("analysisStatus", "pending"),
        "createdAt": now,
        "updatedAt": now,
    }


class ReviewModel:
    """Data access layer for the reviews collection."""

    @staticmethod
    def collection():
        return get_collection(REVIEWS_COLLECTION)

    @classmethod
    def create(cls, user_id, product_id, review_text, rating, analysis=None):
        doc = build_review_document(user_id, product_id, review_text, rating, analysis=analysis)
        result = cls.collection().insert_one(doc)
        doc["_id"] = result.inserted_id
        return serialize_doc(doc)

    @classmethod
    def find_by_id(cls, review_id):
        oid = to_object_id(review_id, "reviewId")
        return serialize_doc(cls.collection().find_one({"_id": oid}))

    @classmethod
    def find_by_product(cls, product_id, sentiment=None):
        oid = to_object_id(product_id, "productId")
        query = {"productId": oid}
        if sentiment in ALLOWED_SENTIMENTS:
            query["$or"] = [{"svmSentiment": sentiment}, {"vaderSentiment": sentiment}]
        cursor = cls.collection().find(query).sort("createdAt", DESCENDING)
        return serialize_docs(cursor)

    @classmethod
    def find_by_user(cls, user_id):
        oid = to_object_id(user_id, "userId")
        cursor = cls.collection().find({"userId": oid}).sort("createdAt", DESCENDING)
        return serialize_docs(cursor)

    @classmethod
    def find_all(cls, sentiment=None, page=1, limit=25):
        query = {}
        if sentiment in ALLOWED_SENTIMENTS:
            query["$or"] = [{"svmSentiment": sentiment}, {"vaderSentiment": sentiment}]
        skip = max(0, (int(page) - 1) * int(limit))
        cursor = cls.collection().find(query).sort("createdAt", DESCENDING).skip(skip).limit(int(limit))
        total = cls.collection().count_documents(query)
        return {"items": serialize_docs(cursor), "total": total, "page": int(page), "limit": int(limit)}

    @classmethod
    def update_by_id(cls, review_id, updates):
        oid = to_object_id(review_id, "reviewId")
        allowed_fields = {
            "reviewText",
            "rating",
            "svmSentiment",
            "vaderSentiment",
            "vaderPositive",
            "vaderNegative",
            "vaderNeutral",
            "vaderCompound",
            "analysisStatus",
        }
        safe_updates = {k: v for k, v in updates.items() if k in allowed_fields}
        safe_updates["updatedAt"] = utc_now()
        doc = cls.collection().find_one_and_update(
            {"_id": oid},
            {"$set": safe_updates},
            return_document=ReturnDocument.AFTER,
        )
        return serialize_doc(doc)

    @classmethod
    def delete_by_id(cls, review_id):
        oid = to_object_id(review_id, "reviewId")
        result = cls.collection().delete_one({"_id": oid})
        return result.deleted_count > 0

    @classmethod
    def compute_product_stats(cls, product_id):
        """Aggregate ratings and sentiment metrics for a product."""
        oid = to_object_id(product_id, "productId")
        pipeline = [
            {"$match": {"productId": oid}},
            {
                "$group": {
                    "_id": "$productId",
                    "totalReviews": {"$sum": 1},
                    "averageRating": {"$avg": "$rating"},
                    "averageSentimentScore": {"$avg": "$vaderCompound"},
                    "positiveCount": {
                        "$sum": {
                            "$cond": [
                                {
                                    "$or": [
                                        {"$eq": ["$vaderSentiment", "Positive"]},
                                        {"$eq": ["$svmSentiment", "Positive"]},
                                    ]
                                },
                                1,
                                0,
                            ]
                        }
                    },
                    "negativeCount": {
                        "$sum": {
                            "$cond": [
                                {
                                    "$or": [
                                        {"$eq": ["$vaderSentiment", "Negative"]},
                                        {"$eq": ["$svmSentiment", "Negative"]},
                                    ]
                                },
                                1,
                                0,
                            ]
                        }
                    },
                }
            },
        ]
        results = list(cls.collection().aggregate(pipeline))
        if not results:
            return {
                "totalReviews": 0,
                "averageRating": 0.0,
                "positiveReviewPercentage": 0.0,
                "negativeReviewPercentage": 0.0,
                "averageSentimentScore": 0.0,
            }
        row = results[0]
        total = row["totalReviews"] or 1
        return {
            "totalReviews": row["totalReviews"],
            "averageRating": round(float(row["averageRating"] or 0.0), 2),
            "positiveReviewPercentage": round((row["positiveCount"] / total) * 100.0, 2),
            "negativeReviewPercentage": round((row["negativeCount"] / total) * 100.0, 2),
            "averageSentimentScore": round(float(row["averageSentimentScore"] or 0.0), 4),
        }

    @classmethod
    def sentiment_breakdown(cls):
        """Return overall counts of Positive, Negative, and Neutral reviews."""
        pipeline = [
            {
                "$group": {
                    "_id": {"$ifNull": ["$svmSentiment", "$vaderSentiment"]},
                    "count": {"$sum": 1},
                }
            }
        ]
        counts = {"Positive": 0, "Negative": 0, "Neutral": 0, "Total": 0}
        for row in cls.collection().aggregate(pipeline):
            label = row["_id"]
            cnt = int(row["count"])
            counts["Total"] += cnt
            if label in counts:
                counts[label] += cnt
        return counts
