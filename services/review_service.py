"""Customer review management service with sentiment hook and product stat recalculation."""

import logging
from models.product_model import ProductModel
from models.recommendation_model import UserActivityModel
from models.review_model import ALLOWED_SENTIMENTS, ReviewModel, validate_review_payload
from models.user_model import UserModel
from utils.helpers import to_object_id
from utils.validators import validate_object_id_param

logger = logging.getLogger(__name__)


class ReviewServiceError(Exception):
    """Domain exception for review operations."""

    def __init__(self, message, status_code=400, errors=None, error_code=None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.errors = errors
        self.error_code = error_code


class ReviewService:
    """Service managing review CRUD, authorization, sentiment analysis integration, and stats."""

    @staticmethod
    def _run_sentiment_analysis(review_text):
        """Run VADER and SVM sentiment modules when available; otherwise return pending status."""
        analysis = {
            "svmSentiment": None,
            "vaderSentiment": None,
            "vaderPositive": 0.0,
            "vaderNegative": 0.0,
            "vaderNeutral": 0.0,
            "vaderCompound": 0.0,
            "analysisStatus": "pending",
        }

        vader_done = False
        svm_done = False

        try:
            from ml.sentiment_analysis import analyze_vader_sentiment  # type: ignore

            vader_res = analyze_vader_sentiment(review_text)
            if vader_res:
                analysis["vaderSentiment"] = vader_res.get("sentiment")
                analysis["vaderPositive"] = float(vader_res.get("positive", 0.0))
                analysis["vaderNegative"] = float(vader_res.get("negative", 0.0))
                analysis["vaderNeutral"] = float(vader_res.get("neutral", 0.0))
                analysis["vaderCompound"] = float(vader_res.get("compound", 0.0))
                vader_done = True
        except ImportError:
            pass
        except Exception as exc:
            logger.warning("VADER analysis failed gracefully: %s", exc)

        try:
            from ml.svm_classifier import predict_svm_sentiment  # type: ignore

            svm_res = predict_svm_sentiment(review_text)
            if svm_res and svm_res.get("sentiment"):
                analysis["svmSentiment"] = svm_res.get("sentiment")
                svm_done = True
        except ImportError:
            pass
        except Exception as exc:
            logger.warning("SVM prediction failed gracefully: %s", exc)

        if vader_done and svm_done:
            analysis["analysisStatus"] = "completed"
        elif vader_done or svm_done:
            analysis["analysisStatus"] = "partial"

        return analysis

    @staticmethod
    def _enrich_reviews(reviews):
        """Attach reviewerName and productName cleanly to review documents."""
        if not reviews:
            return []

        user_ids = list({r.get("userId") for r in reviews if r.get("userId")})
        product_ids = list({r.get("productId") for r in reviews if r.get("productId")})

        user_map = {}
        if user_ids:
            user_oids = [to_object_id(uid, "userId") for uid in user_ids]
            for u in UserModel.collection().find(
                {"_id": {"$in": user_oids}}, {"firstName": 1, "lastName": 1}
            ):
                full_name = f"{u.get('firstName', '')} {u.get('lastName', '')}".strip()
                user_map[str(u["_id"])] = full_name or "Customer"

        product_map = {}
        if product_ids:
            prod_oids = [to_object_id(pid, "productId") for pid in product_ids]
            for p in ProductModel.collection().find({"_id": {"$in": prod_oids}}, {"productName": 1}):
                product_map[str(p["_id"])] = p.get("productName", "Product")

        enriched = []
        for r in reviews:
            item = dict(r)
            item["reviewerName"] = user_map.get(item.get("userId"), "Verified Customer")
            item["productName"] = product_map.get(item.get("productId"), "Product")
            enriched.append(item)
        return enriched

    @staticmethod
    def _refresh_product_stats(product_id):
        """Recalculate and persist rating and sentiment stats on the product document."""
        stats = ReviewModel.compute_product_stats(product_id)
        return ProductModel.update_sentiment_and_rating_stats(product_id, stats)

    @classmethod
    def create_review(cls, user_id, payload):
        errors = validate_review_payload(payload, is_update=False)
        if errors:
            raise ReviewServiceError(
                "Please fix the review validation errors.",
                status_code=400,
                errors=errors,
                error_code="VALIDATION_ERROR",
            )

        product_id = payload["productId"]
        product = ProductModel.find_by_id(product_id)
        if not product:
            raise ReviewServiceError("Product not found.", status_code=404, error_code="PRODUCT_NOT_FOUND")

        review_text = str(payload["reviewText"]).strip()
        rating = int(payload["rating"])
        analysis = cls._run_sentiment_analysis(review_text)

        created = ReviewModel.create(user_id, product_id, review_text, rating, analysis=analysis)
        cls._refresh_product_stats(product_id)
        UserActivityModel.log_activity(user_id, product_id, "review")

        return cls._enrich_reviews([created])[0]

    @classmethod
    def get_product_reviews(cls, product_id, sentiment=None):
        err = validate_object_id_param(product_id, "productId")
        if err:
            raise ReviewServiceError(err, status_code=400, error_code="INVALID_ID")

        product = ProductModel.find_by_id(product_id)
        if not product:
            raise ReviewServiceError("Product not found.", status_code=404, error_code="PRODUCT_NOT_FOUND")

        if sentiment and sentiment not in ALLOWED_SENTIMENTS:
            sentiment = None

        reviews = ReviewModel.find_by_product(product_id, sentiment=sentiment)
        stats = ReviewModel.compute_product_stats(product_id)
        return {
            "reviews": cls._enrich_reviews(reviews),
            "stats": stats,
        }

    @classmethod
    def get_user_reviews(cls, user_id):
        reviews = ReviewModel.find_by_user(user_id)
        return cls._enrich_reviews(reviews)

    @classmethod
    def update_review(cls, review_id, current_user, payload):
        err = validate_object_id_param(review_id, "reviewId")
        if err:
            raise ReviewServiceError(err, status_code=400, error_code="INVALID_ID")

        existing = ReviewModel.find_by_id(review_id)
        if not existing:
            raise ReviewServiceError("Review not found.", status_code=404, error_code="NOT_FOUND")

        if existing["userId"] != current_user["_id"] and current_user.get("role") != "admin":
            raise ReviewServiceError(
                "You can only edit your own reviews.",
                status_code=403,
                error_code="FORBIDDEN",
            )

        errors = validate_review_payload(payload, is_update=True)
        if errors:
            raise ReviewServiceError(
                "Invalid review update details.",
                status_code=400,
                errors=errors,
                error_code="VALIDATION_ERROR",
            )

        updates = {}
        if "rating" in payload:
            updates["rating"] = int(payload["rating"])
        if "reviewText" in payload:
            cleaned_text = str(payload["reviewText"]).strip()
            updates["reviewText"] = cleaned_text
            analysis = cls._run_sentiment_analysis(cleaned_text)
            updates.update(analysis)

        if not updates:
            return cls._enrich_reviews([existing])[0]

        updated = ReviewModel.update_by_id(review_id, updates)
        cls._refresh_product_stats(existing["productId"])
        return cls._enrich_reviews([updated])[0]

    @classmethod
    def delete_review(cls, review_id, current_user):
        err = validate_object_id_param(review_id, "reviewId")
        if err:
            raise ReviewServiceError(err, status_code=400, error_code="INVALID_ID")

        existing = ReviewModel.find_by_id(review_id)
        if not existing:
            raise ReviewServiceError("Review not found.", status_code=404, error_code="NOT_FOUND")

        if existing["userId"] != current_user["_id"] and current_user.get("role") != "admin":
            raise ReviewServiceError(
                "You can only delete your own reviews.",
                status_code=403,
                error_code="FORBIDDEN",
            )

        ReviewModel.delete_by_id(review_id)
        cls._refresh_product_stats(existing["productId"])
        return {"deleted": True, "reviewId": review_id, "productId": existing["productId"]}
