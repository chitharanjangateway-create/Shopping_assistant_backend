"""MongoDB Atlas configuration, PyMongo client singleton, and index initialization."""

import os
from pymongo import ASCENDING, DESCENDING, MongoClient, TEXT
from pymongo.errors import PyMongoError

_client = None
_db = None


def get_mongodb_uri():
    """Return the configured MongoDB connection URI from environment variables."""
    for env_key in ("MONGODB_URI", "MONGO_URI", "DATABASE_URL"):
        val = (os.getenv(env_key) or "").strip()
        if val:
            return val
    return "mongodb://127.0.0.1:27017/smart_shopping_assistant"


def describe_mongodb_target():
    """Return a masked host/source description for startup diagnostics without leaking credentials."""
    for env_key in ("MONGODB_URI", "MONGO_URI", "DATABASE_URL"):
        val = (os.getenv(env_key) or "").strip()
        if val:
            host_part = val.split("@")[-1].split("/")[0].split("?")[0]
            return f"{env_key} -> {host_part}"
    return "default fallback -> 127.0.0.1:27017 (MONGODB_URI not set)"


def get_database_name():
    """Return the configured MongoDB database name."""
    return os.getenv("MONGODB_DB_NAME", "smart_shopping_assistant")


def get_client():
    """Return a singleton PyMongo MongoClient configured for MongoDB Atlas or local MongoDB."""
    global _client
    if _client is None:
        uri = get_mongodb_uri()
        _client = MongoClient(
            uri,
            serverSelectionTimeoutMS=15000,
            connectTimeoutMS=10000,
            socketTimeoutMS=20000,
            retryWrites=True,
        )
    return _client


def get_db():
    """Return the PyMongo Database instance."""
    global _db
    if _db is None:
        client = get_client()
        _db = client[get_database_name()]
    return _db


def get_collection(collection_name):
    """Shortcut to obtain a named PyMongo collection."""
    return get_db()[collection_name]


def ping_db():
    """Check MongoDB connectivity and return (is_connected: bool, message: str)."""
    try:
        client = get_client()
        client.admin.command("ping")
        return True, f"Connected to MongoDB database '{get_database_name()}'"
    except PyMongoError as exc:
        return False, f"MongoDB connection failed: {exc}"


def init_indexes(db=None):
    """Create required indexes across all collections for fast queries and uniqueness."""
    target_db = db if db is not None else get_db()

    # Users collection indexes
    target_db["users"].create_index([("email", ASCENDING)], unique=True, name="idx_users_email_unique")
    target_db["users"].create_index([("role", ASCENDING), ("status", ASCENDING)], name="idx_users_role_status")

    # Categories collection indexes
    target_db["categories"].create_index(
        [("categoryName", ASCENDING)], unique=True, name="idx_categories_name_unique"
    )

    # Products collection indexes
    target_db["products"].create_index([("categoryId", ASCENDING)], name="idx_products_category")
    target_db["products"].create_index([("brand", ASCENDING)], name="idx_products_brand")
    target_db["products"].create_index([("price", ASCENDING)], name="idx_products_price")
    target_db["products"].create_index(
        [("averageRating", DESCENDING), ("averageSentimentScore", DESCENDING)],
        name="idx_products_rating_sentiment",
    )
    target_db["products"].create_index(
        [("productName", TEXT), ("description", TEXT), ("brand", TEXT)],
        name="idx_products_text_search",
    )

    # Reviews collection indexes
    target_db["reviews"].create_index([("productId", ASCENDING), ("createdAt", DESCENDING)], name="idx_reviews_product")
    target_db["reviews"].create_index([("userId", ASCENDING), ("createdAt", DESCENDING)], name="idx_reviews_user")
    target_db["reviews"].create_index([("svmSentiment", ASCENDING)], name="idx_reviews_svm_sentiment")
    target_db["reviews"].create_index([("vaderSentiment", ASCENDING)], name="idx_reviews_vader_sentiment")

    # User preferences collection indexes
    target_db["user_preferences"].create_index(
        [("userId", ASCENDING)], unique=True, name="idx_preferences_user_unique"
    )

    # Recommendations collection indexes
    target_db["recommendations"].create_index(
        [("userId", ASCENDING), ("recommendationScore", DESCENDING)],
        name="idx_recommendations_user_score",
    )
    target_db["recommendations"].create_index(
        [("productId", ASCENDING), ("recommendationType", ASCENDING)],
        name="idx_recommendations_product_type",
    )

    # User activity collection indexes
    target_db["user_activity"].create_index(
        [("userId", ASCENDING), ("timestamp", DESCENDING)],
        name="idx_activity_user_time",
    )
    target_db["user_activity"].create_index(
        [("productId", ASCENDING), ("activityType", ASCENDING)],
        name="idx_activity_product_type",
    )

    return True


def init_db():
    """Verify MongoDB connection and ensure all collection indexes exist."""
    connected, message = ping_db()
    if not connected:
        return False, message
    try:
        init_indexes()
        return True, f"{message} (indexes verified)"
    except PyMongoError as exc:
        return False, f"Index initialization failed: {exc}"


def close_db():
    """Close the MongoDB client connection cleanly."""
    global _client, _db
    if _client is not None:
        _client.close()
        _client = None
        _db = None
