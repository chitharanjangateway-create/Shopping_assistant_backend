"""Intelligent product recommendation engine combining ratings, SVM+VADER sentiment, preferences, budget, and popularity."""

from models.category_model import CategoryModel
from models.product_model import ProductModel
from models.recommendation_model import RecommendationModel, UserActivityModel
from models.review_model import ReviewModel
from models.user_model import UserPreferencesModel
from services.product_service import ProductService
from utils.validators import validate_object_id_param


class RecommendationServiceError(Exception):
    """Domain exception for recommendation operations."""

    def __init__(self, message, status_code=400, errors=None, error_code=None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.errors = errors
        self.error_code = error_code


class RecommendationService:
    """Weighted multi-factor AI product recommendation service."""

    WEIGHTS = {
        "rating": 0.30,
        "sentiment": 0.25,
        "preference": 0.20,
        "budget": 0.15,
        "popularity": 0.10,
    }

    @staticmethod
    def _build_svm_positive_ratio_map():
        """Compute per-product SVM positive review ratio from MongoDB reviews."""
        pipeline = [
            {
                "$group": {
                    "_id": "$productId",
                    "total": {"$sum": 1},
                    "svmPositive": {
                        "$sum": {"$cond": [{"$eq": ["$svmSentiment", "Positive"]}, 1, 0]}
                    },
                }
            }
        ]
        ratios = {}
        for row in ReviewModel.collection().aggregate(pipeline):
            if row.get("_id") is None:
                continue
            total = int(row.get("total", 0) or 0)
            if total > 0:
                ratios[str(row["_id"])] = (int(row.get("svmPositive", 0)) / total) * 100.0
        return ratios

    @staticmethod
    def _build_view_count_map():
        """Aggregate product view counts from user_activity."""
        pipeline = [
            {"$match": {"activityType": "view"}},
            {"$group": {"_id": "$productId", "views": {"$sum": 1}}},
        ]
        counts = {}
        for row in UserActivityModel.collection().aggregate(pipeline):
            if row.get("_id") is not None:
                counts[str(row["_id"])] = int(row.get("views", 0))
        return counts

    @staticmethod
    def _score_rating(product):
        total_reviews = int(product.get("totalReviews", 0) or 0)
        avg_rating = float(product.get("averageRating", 0.0) or 0.0)
        if total_reviews == 0 or avg_rating <= 0:
            # Neutral prior for cold-start products with no reviews yet
            return 55.0
        raw = (avg_rating / 5.0) * 100.0
        # Bayesian smoothing toward 3.5-star prior (70/100) for very low review counts
        return round(((total_reviews * raw) + (2 * 70.0)) / (total_reviews + 2), 2)

    @staticmethod
    def _score_sentiment(product, svm_pos_map):
        total_reviews = int(product.get("totalReviews", 0) or 0)
        if total_reviews == 0:
            return 50.0

        compound = float(product.get("averageSentimentScore", 0.0) or 0.0)
        vader_norm = ((max(-1.0, min(1.0, compound)) + 1.0) / 2.0) * 100.0
        svm_pos_pct = svm_pos_map.get(
            product["_id"], float(product.get("positiveReviewPercentage", 50.0) or 50.0)
        )
        raw_sentiment = 0.5 * vader_norm + 0.5 * svm_pos_pct
        # Smooth toward neutral 50.0 when review sample size is small
        smoothed = ((total_reviews * raw_sentiment) + (2 * 50.0)) / (total_reviews + 2)
        return round(max(0.0, min(100.0, smoothed)), 2)

    @staticmethod
    def _score_preference(product, preferences, browsed_category_ids, browsed_brands):
        pref_cats = set(preferences.get("preferredCategories", []) or [])
        pref_brands = {b.lower() for b in (preferences.get("preferredBrands", []) or []) if isinstance(b, str)}

        cat_id = product.get("categoryId")
        brand = str(product.get("brand", "")).lower()

        if not pref_cats and not pref_brands and not browsed_category_ids and not browsed_brands:
            return 50.0, False, False

        cat_match = cat_id in pref_cats
        brand_match = brand in pref_brands
        browsed_cat_match = cat_id in browsed_category_ids
        browsed_brand_match = brand in browsed_brands

        score = 30.0
        if cat_match:
            score += 45.0
        elif browsed_cat_match:
            score += 30.0

        if brand_match:
            score += 25.0
        elif browsed_brand_match:
            score += 15.0

        return min(100.0, score), (cat_match or browsed_cat_match), (brand_match or browsed_brand_match)

    @staticmethod
    def _score_budget(product, preferences):
        final_price = float(product.get("finalPrice", product.get("price", 0.0)) or 0.0)
        min_p = float(preferences.get("minimumPrice", 0.0) or 0.0)
        max_p = float(preferences.get("maximumPrice", 100000.0) or 100000.0)

        if max_p <= 0:
            return 70.0, True

        if min_p <= final_price <= max_p:
            return 100.0, True

        if final_price < min_p and min_p > 0:
            distance_ratio = (min_p - final_price) / min_p
            return round(max(25.0, 100.0 - distance_ratio * 60.0), 2), False

        if final_price > max_p:
            over_ratio = (final_price - max_p) / max(1.0, max_p)
            return round(max(10.0, 100.0 - over_ratio * 100.0), 2), False

        return 70.0, True

    @staticmethod
    def _score_popularity(product, view_counts, max_reviews, max_views):
        reviews = int(product.get("totalReviews", 0) or 0)
        views = int(view_counts.get(product["_id"], 0))

        rev_norm = (reviews / max(1, max_reviews)) * 100.0 if max_reviews > 0 else 0.0
        view_norm = (views / max(1, max_views)) * 100.0 if max_views > 0 else 0.0
        return round(min(100.0, 0.6 * rev_norm + 0.4 * view_norm), 2)

    @staticmethod
    def _compose_explanation(product, cat_matched, brand_matched, budget_matched):
        reasons = []
        if cat_matched:
            reasons.append(f"matches your interest in {product.get('categoryName', 'this category')}")
        if brand_matched:
            reasons.append(f"is from your preferred brand {product.get('brand', '')}".strip())
        if budget_matched:
            reasons.append("fits your budget")

        avg_rating = float(product.get("averageRating", 0.0) or 0.0)
        total_reviews = int(product.get("totalReviews", 0) or 0)
        pos_pct = float(product.get("positiveReviewPercentage", 0.0) or 0.0)

        if total_reviews > 0 and avg_rating >= 4.0:
            reasons.append(f"has strong customer ratings ({avg_rating:.1f}/5)")
        elif total_reviews > 0:
            reasons.append(f"is rated {avg_rating:.1f}/5 by customers")

        if total_reviews > 0 and pos_pct >= 60.0:
            reasons.append(f"earned {pos_pct:.0f}% positive SVM & VADER review sentiment")

        if not reasons:
            return "Recommended based on balanced catalog quality, pricing, and overall customer satisfaction."

        if len(reasons) == 1:
            return f"Recommended because this product {reasons[0]}."
        return f"Recommended because this product {', '.join(reasons[:-1])}, and {reasons[-1]}."

    @classmethod
    def get_personalized_recommendations(cls, user_id, limit=8):
        """Generate, persist, and return personalized weighted recommendations for a user."""
        catalog = ProductModel.find_all(limit=200)["items"]
        enriched_products = ProductService._enrich_products(catalog)
        if not enriched_products:
            return []

        preferences = UserPreferencesModel.get_by_user_id(user_id)
        activities = UserActivityModel.find_by_user(user_id, limit=40)

        prod_lookup = {p["_id"]: p for p in enriched_products}
        browsed_category_ids = set()
        browsed_brands = set()
        for act in activities:
            prod = prod_lookup.get(act.get("productId"))
            if prod:
                if prod.get("categoryId"):
                    browsed_category_ids.add(prod["categoryId"])
                if prod.get("brand"):
                    browsed_brands.add(str(prod["brand"]).lower())

        svm_pos_map = cls._build_svm_positive_ratio_map()
        view_counts = cls._build_view_count_map()
        max_reviews = max([int(p.get("totalReviews", 0) or 0) for p in enriched_products] or [1])
        max_views = max(list(view_counts.values()) or [1])

        min_pref_rating = float(preferences.get("preferredRating", 0.0) or 0.0)

        scored_items = []
        for product in enriched_products:
            rating_score = cls._score_rating(product)
            sentiment_score = cls._score_sentiment(product, svm_pos_map)
            pref_score, cat_matched, brand_matched = cls._score_preference(
                product, preferences, browsed_category_ids, browsed_brands
            )
            budget_score, budget_matched = cls._score_budget(product, preferences)
            popularity_score = cls._score_popularity(product, view_counts, max_reviews, max_views)

            total_score = (
                cls.WEIGHTS["rating"] * rating_score
                + cls.WEIGHTS["sentiment"] * sentiment_score
                + cls.WEIGHTS["preference"] * pref_score
                + cls.WEIGHTS["budget"] * budget_score
                + cls.WEIGHTS["popularity"] * popularity_score
            )

            # Soft boost/penalty if user specified a minimum preferred rating
            if int(product.get("totalReviews", 0) or 0) > 0 and float(product.get("averageRating", 0) or 0) < min_pref_rating:
                total_score *= 0.88

            total_score = round(min(100.0, max(0.0, total_score)), 2)
            reason = cls._compose_explanation(product, cat_matched, brand_matched, budget_matched)

            scored_items.append(
                {
                    "product": product,
                    "productId": product["_id"],
                    "recommendationScore": total_score,
                    "recommendationReason": reason,
                    "recommendationType": "personalized",
                    "scoreBreakdown": {
                        "ratingScore": rating_score,
                        "sentimentScore": sentiment_score,
                        "preferenceScore": pref_score,
                        "budgetScore": budget_score,
                        "popularityScore": popularity_score,
                    },
                }
            )

        scored_items.sort(key=lambda item: item["recommendationScore"], reverse=True)
        top_items = scored_items[: int(limit)]

        # Persist fresh personalized recommendations snapshot in MongoDB
        RecommendationModel.clear_for_user(user_id, rec_type="personalized")
        RecommendationModel.save_many(
            [
                {
                    "userId": user_id,
                    "productId": item["productId"],
                    "recommendationScore": item["recommendationScore"],
                    "recommendationReason": item["recommendationReason"],
                    "recommendationType": "personalized",
                }
                for item in top_items
            ]
        )

        return top_items

    @classmethod
    def get_top_rated(cls, limit=8):
        """Return top-rated products combining star rating, review volume, and sentiment."""
        catalog = ProductModel.find_all(limit=200)["items"]
        enriched = ProductService._enrich_products(catalog)
        svm_pos_map = cls._build_svm_positive_ratio_map()

        ranked = []
        for product in enriched:
            rating_score = cls._score_rating(product)
            sentiment_score = cls._score_sentiment(product, svm_pos_map)
            score = round(0.60 * rating_score + 0.40 * sentiment_score, 2)
            avg_rating = float(product.get("averageRating", 0.0) or 0.0)
            pos_pct = float(product.get("positiveReviewPercentage", 0.0) or 0.0)
            total_rev = int(product.get("totalReviews", 0) or 0)

            reason = (
                f"Top-rated with {avg_rating:.1f}/5 stars and {pos_pct:.0f}% positive reviews across {total_rev} review(s)."
                if total_rev > 0
                else "Featured catalog product awaiting customer reviews."
            )
            ranked.append(
                {
                    "product": product,
                    "productId": product["_id"],
                    "recommendationScore": score,
                    "recommendationReason": reason,
                    "recommendationType": "top_rated",
                }
            )

        ranked.sort(key=lambda x: (x["product"].get("averageRating", 0), x["recommendationScore"]), reverse=True)
        return ranked[: int(limit)]

    @classmethod
    def get_trending(cls, limit=8):
        """Return trending products based on views, review activity, and positive satisfaction."""
        catalog = ProductModel.find_all(limit=200)["items"]
        enriched = ProductService._enrich_products(catalog)
        if not enriched:
            return []

        svm_pos_map = cls._build_svm_positive_ratio_map()
        view_counts = cls._build_view_count_map()
        max_reviews = max([int(p.get("totalReviews", 0) or 0) for p in enriched] or [1])
        max_views = max(list(view_counts.values()) or [1])

        ranked = []
        for product in enriched:
            pop = cls._score_popularity(product, view_counts, max_reviews, max_views)
            rating = cls._score_rating(product)
            sentiment = cls._score_sentiment(product, svm_pos_map)
            score = round(0.45 * pop + 0.30 * rating + 0.25 * sentiment, 2)
            views = int(view_counts.get(product["_id"], 0))
            total_rev = int(product.get("totalReviews", 0) or 0)
            reason = f"Trending with {views} view(s), {total_rev} review(s), and solid customer satisfaction."

            ranked.append(
                {
                    "product": product,
                    "productId": product["_id"],
                    "recommendationScore": score,
                    "recommendationReason": reason,
                    "recommendationType": "trending",
                }
            )

        ranked.sort(key=lambda x: x["recommendationScore"], reverse=True)
        return ranked[: int(limit)]

    @classmethod
    def get_similar_products(cls, product_id, limit=4):
        """Recommend products similar in category, brand, and price tier with strong ratings & sentiment."""
        err = validate_object_id_param(product_id, "productId")
        if err:
            raise RecommendationServiceError(err, status_code=400, error_code="INVALID_ID")

        target = ProductModel.find_by_id(product_id)
        if not target:
            raise RecommendationServiceError("Product not found.", status_code=404, error_code="PRODUCT_NOT_FOUND")

        target_enriched = ProductService._enrich_products([target])[0]
        target_price = float(target_enriched.get("finalPrice", target_enriched.get("price", 0)) or 0)

        catalog = ProductModel.find_all(limit=200)["items"]
        candidates = [p for p in ProductService._enrich_products(catalog) if p["_id"] != product_id]
        svm_pos_map = cls._build_svm_positive_ratio_map()

        ranked = []
        for cand in candidates:
            same_category = cand.get("categoryId") == target_enriched.get("categoryId")
            same_brand = str(cand.get("brand", "")).lower() == str(target_enriched.get("brand", "")).lower()

            cand_price = float(cand.get("finalPrice", cand.get("price", 0)) or 0)
            price_diff_ratio = abs(cand_price - target_price) / max(1.0, target_price)
            price_similarity = max(0.0, 100.0 - price_diff_ratio * 80.0)

            similarity_score = (55.0 if same_category else 15.0) + (20.0 if same_brand else 0.0) + 0.25 * price_similarity
            rating_score = cls._score_rating(cand)
            sentiment_score = cls._score_sentiment(cand, svm_pos_map)

            total_score = round(0.45 * min(100.0, similarity_score) + 0.30 * rating_score + 0.25 * sentiment_score, 2)

            if same_category:
                reason = f"Similar in {cand.get('categoryName', 'category')} with {cand.get('averageRating', 0):.1f}/5 rating."
            elif same_brand:
                reason = f"Same trusted brand ({cand.get('brand')}) with strong customer sentiment."
            else:
                reason = "Comparable alternative in price and customer satisfaction."

            ranked.append(
                {
                    "product": cand,
                    "productId": cand["_id"],
                    "recommendationScore": total_score,
                    "recommendationReason": reason,
                    "recommendationType": "similar",
                }
            )

        ranked.sort(key=lambda x: x["recommendationScore"], reverse=True)
        return ranked[: int(limit)]

    @staticmethod
    def get_shopping_history(user_id):
        """Return deduplicated recently viewed products and activity timeline for a user."""
        activities = UserActivityModel.find_by_user(user_id, limit=50)
        if not activities:
            return {"viewedProducts": [], "activities": []}

        unique_viewed_ids = []
        seen = set()
        all_product_ids = set()

        for act in activities:
            pid = act.get("productId")
            if pid:
                all_product_ids.add(pid)
                if act.get("activityType") == "view" and pid not in seen:
                    seen.add(pid)
                    unique_viewed_ids.append(pid)

        products = ProductModel.find_by_ids(list(all_product_ids)) if all_product_ids else []
        enriched_map = {p["_id"]: p for p in ProductService._enrich_products(products)}

        viewed_products = [enriched_map[pid] for pid in unique_viewed_ids if pid in enriched_map]
        enriched_activities = [
            {
                **act,
                "productName": enriched_map.get(act.get("productId"), {}).get("productName", "Product"),
            }
            for act in activities
        ]

        return {
            "viewedProducts": viewed_products,
            "activities": enriched_activities,
        }
