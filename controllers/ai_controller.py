"""HTTP controller for AI/ML sentiment, fake review detection, price prediction, and SmartBuy analysis."""

from flask import current_app, request
from middleware.auth_middleware import get_current_user
from ml.fake_review_detector import detect_fake_review, get_fake_review_metrics
from ml.sentiment_analysis import analyze_review_combined, analyze_vader_sentiment
from ml.svm_classifier import get_model_evaluation, predict_svm_sentiment
from models.price_alert_model import PriceAlertModel
from models.product_model import ProductModel
from models.review_model import ReviewModel
from services.smart_buy_service import SmartBuyService
from utils.responses import error_response, success_response
from utils.upload import save_uploaded_image
from utils.validators import get_json_body, validate_email_format, validate_object_id_param


class AIController:
    """Controller exposing VADER, SVM, Fake Review Detection, and SmartBuy AI endpoints."""

    @staticmethod
    def analyze_sentiment():
        payload = get_json_body()
        review_text = str(payload.get("reviewText", "")).strip()
        if len(review_text) < 3:
            return error_response(
                "reviewText must be at least 3 characters long.",
                status_code=400,
                errors={"reviewText": "Please provide review text."},
                error_code="VALIDATION_ERROR",
            )
        try:
            result = analyze_vader_sentiment(review_text)
            return success_response(data=result, message="VADER sentiment analysis completed.")
        except RuntimeError as exc:
            return error_response(str(exc), status_code=503, error_code="VADER_UNAVAILABLE")
        except ValueError as exc:
            return error_response(str(exc), status_code=400, error_code="VALIDATION_ERROR")

    @staticmethod
    def predict_svm():
        payload = get_json_body()
        review_text = str(payload.get("reviewText", "")).strip()
        if len(review_text) < 3:
            return error_response(
                "reviewText must be at least 3 characters long.",
                status_code=400,
                errors={"reviewText": "Please provide review text."},
                error_code="VALIDATION_ERROR",
            )
        try:
            result = predict_svm_sentiment(review_text)
            return success_response(data=result, message="SVM sentiment prediction completed.")
        except FileNotFoundError as exc:
            return error_response(str(exc), status_code=503, error_code="MODEL_NOT_TRAINED")
        except ValueError as exc:
            return error_response(str(exc), status_code=400, error_code="VALIDATION_ERROR")

    @staticmethod
    def analyze_review():
        payload = get_json_body()
        review_text = str(payload.get("reviewText", "")).strip()
        if len(review_text) < 3:
            return error_response(
                "reviewText must be at least 3 characters long.",
                status_code=400,
                errors={"reviewText": "Please provide review text."},
                error_code="VALIDATION_ERROR",
            )
        try:
            result = analyze_review_combined(review_text)
            result["fakeReview"] = detect_fake_review(review_text)
            return success_response(data=result, message="Combined SVM, VADER & Fake Review analysis completed.")
        except RuntimeError as exc:
            return error_response(str(exc), status_code=503, error_code="ML_UNAVAILABLE")
        except ValueError as exc:
            return error_response(str(exc), status_code=400, error_code="VALIDATION_ERROR")

    @staticmethod
    def detect_fake_review_endpoint():
        payload = get_json_body()
        review_text = str(payload.get("reviewText", "")).strip()
        if len(review_text) < 3:
            return error_response(
                "reviewText must be at least 3 characters long.",
                status_code=400,
                errors={"reviewText": "Please provide review text."},
                error_code="VALIDATION_ERROR",
            )
        try:
            result = detect_fake_review(review_text)
            result["modelMetrics"] = get_fake_review_metrics()
            return success_response(data=result, message="Fake review detection completed.")
        except ValueError as exc:
            return error_response(str(exc), status_code=400, error_code="VALIDATION_ERROR")

    @staticmethod
    def get_product_sentiment(product_id):
        err = validate_object_id_param(product_id, "productId")
        if err:
            return error_response(err, status_code=400, error_code="INVALID_ID")

        product = ProductModel.find_by_id(product_id)
        if not product:
            return error_response("Product not found.", status_code=404, error_code="PRODUCT_NOT_FOUND")

        reviews = ReviewModel.find_by_product(product_id)
        total = len(reviews)

        counts = {"Positive": 0, "Neutral": 0, "Negative": 0}
        svm_counts = {"Positive": 0, "Neutral": 0, "Negative": 0}
        vader_counts = {"Positive": 0, "Neutral": 0, "Negative": 0}
        compound_sum = 0.0

        for r in reviews:
            svm_label = r.get("svmSentiment")
            vader_label = r.get("vaderSentiment")
            primary_label = vader_label or svm_label
            if primary_label in counts:
                counts[primary_label] += 1
            if svm_label in svm_counts:
                svm_counts[svm_label] += 1
            if vader_label in vader_counts:
                vader_counts[vader_label] += 1
            compound_sum += float(r.get("vaderCompound", 0.0) or 0.0)

        divisor = total if total > 0 else 1
        percentages = {
            label: round((cnt / divisor) * 100.0, 2) if total > 0 else 0.0
            for label, cnt in counts.items()
        }

        return success_response(
            data={
                "productId": product_id,
                "productName": product["productName"],
                "totalReviews": total,
                "averageRating": float(product.get("averageRating", 0.0) or 0.0),
                "averageCompound": round(compound_sum / divisor, 4) if total > 0 else 0.0,
                "counts": counts,
                "percentages": percentages,
                "svmCounts": svm_counts,
                "vaderCounts": vader_counts,
            },
            message="Product sentiment summary retrieved.",
        )

    @staticmethod
    def get_product_insights(product_id):
        try:
            insights = SmartBuyService.get_catalog_product_insights(product_id)
            return success_response(data=insights, message="SmartBuy AI product insights generated.")
        except ValueError as exc:
            return error_response(str(exc), status_code=400, error_code="INVALID_ID")
        except LookupError as exc:
            return error_response(str(exc), status_code=404, error_code="PRODUCT_NOT_FOUND")

    @staticmethod
    def smart_analyze():
        uploaded_image_url = None
        uploaded_filename = None

        if request.content_type and "multipart/form-data" in request.content_type:
            payload = dict(request.form.items())
            image_file = request.files.get("productImage") or request.files.get("image")
            if image_file and image_file.filename:
                saved_url, err = save_uploaded_image(
                    image_file, current_app.config["UPLOAD_FOLDER"], subfolder="queries"
                )
                if err:
                    return error_response(err, status_code=400, error_code="VALIDATION_ERROR")
                uploaded_image_url = saved_url
                uploaded_filename = image_file.filename
        else:
            payload = get_json_body()

        try:
            result = SmartBuyService.smart_analyze(
                payload,
                uploaded_image_url=uploaded_image_url,
                uploaded_filename=uploaded_filename,
            )
            return success_response(data=result, message="SmartBuy AI analysis completed.")
        except ValueError as exc:
            return error_response(str(exc), status_code=400, error_code="VALIDATION_ERROR")

    @staticmethod
    def get_model_metrics():
        try:
            metrics = get_model_evaluation()
            return success_response(data=metrics, message="SVM, Naive Bayes & VADER evaluation metrics retrieved.")
        except FileNotFoundError as exc:
            return error_response(str(exc), status_code=503, error_code="METRICS_NOT_FOUND")

    @staticmethod
    def create_price_alert():
        payload = get_json_body()
        user = get_current_user()
        email = str(payload.get("email") or (user.get("email") if user else "")).strip().lower()
        product_name = str(payload.get("productName", "")).strip()
        try:
            target_price = float(payload.get("targetPrice", 0))
        except (TypeError, ValueError):
            target_price = 0.0

        if not validate_email_format(email):
            return error_response("Valid email address is required for price alerts.", 400, error_code="VALIDATION_ERROR")
        if len(product_name) < 2:
            return error_response("Product name is required.", 400, error_code="VALIDATION_ERROR")
        if target_price <= 0:
            return error_response("Target price must be greater than 0.", 400, error_code="VALIDATION_ERROR")

        alert = PriceAlertModel.create(
            {
                "email": email,
                "productName": product_name,
                "platform": payload.get("platform", "Amazon / Flipkart"),
                "productUrl": payload.get("productUrl", ""),
                "currentPrice": payload.get("currentPrice", 0),
                "targetPrice": target_price,
                "currency": payload.get("currency", "INR"),
            },
            user_id=user["_id"] if user else None,
        )
        return success_response(data=alert, message="Price drop alert saved!", status_code=201)

    @staticmethod
    def list_price_alerts():
        user = get_current_user()
        email = request.args.get("email")
        if not user and not email:
            return success_response(data=[], message="Provide email or sign in to view price alerts.")
        alerts = PriceAlertModel.find_for_user_or_email(
            user_id=user["_id"] if user else None,
            email=email,
        )
        return success_response(data=alerts, message="Price alerts retrieved.")
