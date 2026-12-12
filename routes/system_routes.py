"""System health and backend status routes."""

import os
from datetime import datetime, timezone
from flask import Blueprint, current_app
from config.database import ping_db
from utils.responses import success_response

system_bp = Blueprint("system", __name__, url_prefix="/api")


@system_bp.route("/health", methods=["GET"])
def health_check():
    """Verify Flask API availability and MongoDB connectivity."""
    connected, db_message = ping_db()
    return success_response(
        data={
            "service": "AI-Based Smart Shopping Assistant Flask Backend",
            "environment": os.getenv("FLASK_ENV", "development"),
            "database": {
                "connected": connected,
                "message": db_message,
            },
            "mlModels": {
                "svmReady": os.path.exists(
                    os.path.join(current_app.root_path, "ml", "models", "svm_model.pkl")
                ),
                "vectorizerReady": os.path.exists(
                    os.path.join(current_app.root_path, "ml", "models", "tfidf_vectorizer.pkl")
                ),
            },
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
        message="Backend health check passed",
    )


@system_bp.route("/status", methods=["GET"])
def api_status():
    """Return available API base modules and configuration summary."""
    return success_response(
        data={
            "version": "1.0.0",
            "architecture": "React + Python Flask + MongoDB Atlas + SVM & VADER",
            "modules": [
                "system",
                "auth",
                "categories",
                "products",
                "reviews",
                "ai",
                "recommendations",
                "admin",
            ],
        },
        message="Smart Shopping Assistant API status",
    )
