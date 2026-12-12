"""MongoDB collection models package."""

from models.category_model import CATEGORIES_COLLECTION, CategoryModel, validate_category_payload
from models.price_alert_model import PRICE_ALERTS_COLLECTION, PriceAlertModel
from models.product_model import PRODUCTS_COLLECTION, ProductModel, validate_product_payload
from models.recommendation_model import (
    RECOMMENDATIONS_COLLECTION,
    USER_ACTIVITY_COLLECTION,
    RecommendationModel,
    UserActivityModel,
)
from models.review_model import REVIEWS_COLLECTION, ReviewModel, validate_review_payload
from models.user_model import (
    USER_PREFERENCES_COLLECTION,
    USERS_COLLECTION,
    UserModel,
    UserPreferencesModel,
    sanitize_user,
    validate_user_payload,
)

__all__ = [
    "CATEGORIES_COLLECTION",
    "PRICE_ALERTS_COLLECTION",
    "PRODUCTS_COLLECTION",
    "RECOMMENDATIONS_COLLECTION",
    "REVIEWS_COLLECTION",
    "USERS_COLLECTION",
    "USER_ACTIVITY_COLLECTION",
    "USER_PREFERENCES_COLLECTION",
    "CategoryModel",
    "PriceAlertModel",
    "ProductModel",
    "RecommendationModel",
    "ReviewModel",
    "UserActivityModel",
    "UserModel",
    "UserPreferencesModel",
    "sanitize_user",
    "validate_category_payload",
    "validate_product_payload",
    "validate_review_payload",
    "validate_user_payload",
]
