"""Admin analytics, customer management, review moderation, and telemetry service."""

from models.category_model import CategoryModel
from models.product_model import ProductModel
from models.recommendation_model import RecommendationModel, UserActivityModel
from models.review_model import ALLOWED_SENTIMENTS, ReviewModel
from models.user_model import ALLOWED_STATUSES, UserModel
from services.product_service import ProductService
from services.review_service import ReviewService
from utils.validators import validate_object_id_param


class AdminServiceError(Exception):
    """Domain exception for admin operations."""

    def __init__(self, message, status_code=400, errors=None, error_code=None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.errors = errors
        self.error_code = error_code


class AdminService:
    """Service providing admin dashboard KPIs, sentiment statistics, and management."""

    @staticmethod
    def _product_lookup_map():
        products = ProductModel.find_all(limit=500)["items"]
        enriched = ProductService._enrich_products(products)
        return {p["_id"]: p for p in enriched}, enriched

    @classmethod
    def get_dashboard(cls):
        """Return comprehensive admin dashboard statistics and top performers."""
        total_customers = UserModel.count_users(role="customer")
        total_products = ProductModel.count()
        total_categories = CategoryModel.count()
        sentiment_counts = ReviewModel.sentiment_breakdown()
        total_recommendations = RecommendationModel.count()

        product_map, enriched_products = cls._product_lookup_map()
        categories = CategoryModel.find_all()

        # Compute category performance from products
        cat_stats_map = {
            c["_id"]: {
                "categoryId": c["_id"],
                "categoryName": c["categoryName"],
                "productCount": 0,
                "ratingSum": 0.0,
                "positiveSum": 0.0,
                "reviewedProducts": 0,
            }
            for c in categories
        }
        for prod in enriched_products:
            cid = prod.get("categoryId")
            if cid in cat_stats_map:
                entry = cat_stats_map[cid]
                entry["productCount"] += 1
                if int(prod.get("totalReviews", 0) or 0) > 0:
                    entry["reviewedProducts"] += 1
                    entry["ratingSum"] += float(prod.get("averageRating", 0.0) or 0.0)
                    entry["positiveSum"] += float(prod.get("positiveReviewPercentage", 0.0) or 0.0)

        top_categories = []
        for entry in cat_stats_map.values():
            denom = max(1, entry["reviewedProducts"])
            top_categories.append(
                {
                    "categoryId": entry["categoryId"],
                    "categoryName": entry["categoryName"],
                    "productCount": entry["productCount"],
                    "averageRating": round(entry["ratingSum"] / denom, 2) if entry["reviewedProducts"] else 0.0,
                    "positiveReviewPercentage": round(entry["positiveSum"] / denom, 2)
                    if entry["reviewedProducts"]
                    else 0.0,
                }
            )
        top_categories.sort(key=lambda c: (c["averageRating"], c["positiveReviewPercentage"]), reverse=True)

        # Most recommended products
        top_rec_rows = RecommendationModel.top_recommended_products(limit=8)
        most_recommended = []
        for row in top_rec_rows:
            prod = product_map.get(row["productId"])
            if prod:
                most_recommended.append(
                    {
                        "productId": row["productId"],
                        "productName": prod["productName"],
                        "brand": prod["brand"],
                        "averageRating": prod.get("averageRating", 0.0),
                        "recommendationCount": row["recommendationCount"],
                        "averageScore": row["averageScore"],
                    }
                )

        return {
            "summary": {
                "totalCustomers": total_customers,
                "totalProducts": total_products,
                "totalCategories": total_categories,
                "totalReviews": sentiment_counts["Total"],
                "positiveReviews": sentiment_counts["Positive"],
                "negativeReviews": sentiment_counts["Negative"],
                "neutralReviews": sentiment_counts["Neutral"],
                "totalRecommendations": total_recommendations,
            },
            "topCategories": top_categories,
            "mostRecommendedProducts": most_recommended,
        }

    @staticmethod
    def list_users(search="", role=None, status=None, page=1, limit=25):
        return UserModel.list_users(search=search, role=role, status=status, page=page, limit=limit)

    @staticmethod
    def update_user_status(user_id, status, acting_admin_id):
        err = validate_object_id_param(user_id, "userId")
        if err:
            raise AdminServiceError(err, status_code=400, error_code="INVALID_ID")

        if status not in ALLOWED_STATUSES:
            raise AdminServiceError(
                f"Status must be one of: {', '.join(ALLOWED_STATUSES)}.",
                status_code=400,
                error_code="VALIDATION_ERROR",
            )

        if user_id == acting_admin_id and status != "active":
            raise AdminServiceError(
                "You cannot deactivate your own admin account.",
                status_code=400,
                error_code="SELF_DEACTIVATION_BLOCKED",
            )

        target = UserModel.find_by_id(user_id)
        if not target:
            raise AdminServiceError("User not found.", status_code=404, error_code="NOT_FOUND")

        return UserModel.update_by_id(user_id, {"status": status})

    @staticmethod
    def list_products(page=1, limit=50):
        return ProductService.list_products({}, page=page, limit=limit)

    @staticmethod
    def list_reviews(sentiment=None, page=1, limit=50):
        clean_sentiment = sentiment if sentiment in ALLOWED_SENTIMENTS else None
        result = ReviewModel.find_all(sentiment=clean_sentiment, page=page, limit=limit)
        result["items"] = ReviewService._enrich_reviews(result["items"])
        return result

    @classmethod
    def get_sentiment_statistics(cls):
        """Return overall, product-wise, and category-wise sentiment statistics."""
        overall = ReviewModel.sentiment_breakdown()
        _, enriched_products = cls._product_lookup_map()
        categories = CategoryModel.find_all()

        by_product = sorted(
            [
                {
                    "_id": p["_id"],
                    "productName": p["productName"],
                    "brand": p["brand"],
                    "categoryName": p.get("categoryName", "Uncategorized"),
                    "totalReviews": int(p.get("totalReviews", 0) or 0),
                    "positiveReviewPercentage": float(p.get("positiveReviewPercentage", 0.0) or 0.0),
                    "negativeReviewPercentage": float(p.get("negativeReviewPercentage", 0.0) or 0.0),
                    "averageSentimentScore": float(p.get("averageSentimentScore", 0.0) or 0.0),
                }
                for p in enriched_products
            ],
            key=lambda x: (x["totalReviews"], x["averageSentimentScore"]),
            reverse=True,
        )

        cat_agg = {
            c["_id"]: {
                "categoryId": c["_id"],
                "categoryName": c["categoryName"],
                "posSum": 0.0,
                "negSum": 0.0,
                "count": 0,
            }
            for c in categories
        }
        for p in enriched_products:
            cid = p.get("categoryId")
            if cid in cat_agg and int(p.get("totalReviews", 0) or 0) > 0:
                cat_agg[cid]["posSum"] += float(p.get("positiveReviewPercentage", 0.0) or 0.0)
                cat_agg[cid]["negSum"] += float(p.get("negativeReviewPercentage", 0.0) or 0.0)
                cat_agg[cid]["count"] += 1

        by_category = []
        for entry in cat_agg.values():
            denom = max(1, entry["count"])
            by_category.append(
                {
                    "categoryId": entry["categoryId"],
                    "categoryName": entry["categoryName"],
                    "positivePercentage": round(entry["posSum"] / denom, 2) if entry["count"] else 0.0,
                    "negativePercentage": round(entry["negSum"] / denom, 2) if entry["count"] else 0.0,
                }
            )

        return {
            "overall": overall,
            "byProduct": by_product,
            "byCategory": by_category,
        }

    @classmethod
    def get_recommendation_statistics(cls):
        """Return most recommended, most viewed, top-rated, positive, and category stats."""
        product_map, enriched_products = cls._product_lookup_map()

        most_recommended = []
        cat_counts = {}
        for row in RecommendationModel.top_recommended_products(limit=15):
            prod = product_map.get(row["productId"])
            if prod:
                most_recommended.append(
                    {
                        "productId": row["productId"],
                        "productName": prod["productName"],
                        "categoryName": prod.get("categoryName", "Uncategorized"),
                        "recommendationCount": row["recommendationCount"],
                        "averageScore": row["averageScore"],
                    }
                )
                cname = prod.get("categoryName", "Uncategorized")
                cat_counts[cname] = cat_counts.get(cname, 0) + row["recommendationCount"]

        most_viewed = []
        for row in UserActivityModel.get_most_viewed_products(limit=10):
            prod = product_map.get(row["productId"])
            most_viewed.append(
                {
                    "productId": row["productId"],
                    "productName": prod["productName"] if prod else row["productId"],
                    "viewCount": row["viewCount"],
                }
            )

        top_rated = sorted(
            enriched_products,
            key=lambda p: (float(p.get("averageRating", 0.0) or 0.0), int(p.get("totalReviews", 0) or 0)),
            reverse=True,
        )[:8]

        most_positive = sorted(
            enriched_products,
            key=lambda p: (
                float(p.get("positiveReviewPercentage", 0.0) or 0.0),
                float(p.get("averageSentimentScore", 0.0) or 0.0),
            ),
            reverse=True,
        )[:8]

        by_category = [
            {"categoryName": name, "count": count}
            for name, count in sorted(cat_counts.items(), key=lambda item: item[1], reverse=True)
        ]

        return {
            "mostRecommended": most_recommended[:8],
            "mostViewed": most_viewed,
            "topRated": top_rated,
            "mostPositivelyReviewed": most_positive,
            "byCategory": by_category,
        }
