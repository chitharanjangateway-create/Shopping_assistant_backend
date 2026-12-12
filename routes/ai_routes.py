"""AI and Machine Learning REST API routes."""

from flask import Blueprint
from controllers.ai_controller import AIController
from middleware.auth_middleware import optional_auth

ai_bp = Blueprint("ai", __name__, url_prefix="/api/ai")


@ai_bp.route("/analyze-sentiment", methods=["POST"])
def analyze_sentiment():
    """Analyze review text using NLTK VADER sentiment analysis."""
    return AIController.analyze_sentiment()


@ai_bp.route("/predict-svm", methods=["POST"])
def predict_svm():
    """Classify a review using the trained TF-IDF + SVM model."""
    return AIController.predict_svm()


@ai_bp.route("/analyze-review", methods=["POST"])
def analyze_review():
    """Run VADER, SVM, and Fake Review detection on a review."""
    return AIController.analyze_review()


@ai_bp.route("/detect-fake-review", methods=["POST"])
def detect_fake_review():
    """Detect whether a review is Genuine or Fake/Spam using TF-IDF + Random Forest."""
    return AIController.detect_fake_review_endpoint()


@ai_bp.route("/product-sentiment/<product_id>", methods=["GET"])
def product_sentiment(product_id):
    """Return aggregated SVM and VADER sentiment statistics for a product."""
    return AIController.get_product_sentiment(product_id)


@ai_bp.route("/product-insights/<product_id>", methods=["GET"])
def product_insights(product_id):
    """Return SmartBuy AI Value Score, Trust Score, 7-day Price Prediction, and Buying Decision."""
    return AIController.get_product_insights(product_id)


@ai_bp.route("/smart-analyze", methods=["POST"])
def smart_analyze():
    """Analyze product URL, product name, or uploaded product image across 10 e-commerce platforms."""
    return AIController.smart_analyze()


@ai_bp.route("/model-metrics", methods=["GET"])
def model_metrics():
    """Return actual evaluation metrics for SVM, Naive Bayes, VADER, and Random Forest."""
    return AIController.get_model_metrics()


@ai_bp.route("/price-alerts", methods=["POST"])
@optional_auth
def create_price_alert():
    """Create a PriceQ-style price drop alert."""
    return AIController.create_price_alert()


@ai_bp.route("/price-alerts", methods=["GET"])
@optional_auth
def list_price_alerts():
    """List saved price drop alerts."""
    return AIController.list_price_alerts()
