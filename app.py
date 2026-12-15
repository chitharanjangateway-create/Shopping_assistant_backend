"""Main Flask application factory and entry point."""

import logging
import os
from datetime import timedelta
from dotenv import load_dotenv
from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS


load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

from config.database import describe_mongodb_target, get_collection, init_db  # noqa: E402
from middleware import configure_jwt, register_error_handlers  # noqa: E402
from ml.fake_review_detector import load_fake_review_artifacts  # noqa: E402
from ml.preprocess import ensure_nltk_resources  # noqa: E402
from ml.svm_classifier import load_svm_artifacts  # noqa: E402
from routes import register_blueprints  # noqa: E402


def configure_logging(app):
    """Configure application-wide structured logging."""
    log_level = logging.DEBUG if app.debug else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def create_app():
    """Create and configure the Flask application instance."""
    app = Flask(__name__)
    app.json.sort_keys = False

    # CORS configuration (supports comma-separated origins or '*' fallback on Render)
    default_cors = "*" if os.getenv("RENDER") else "http://localhost:5173"
    cors_origins = [
        origin.strip().rstrip("/")
        for origin in os.getenv("CORS_ORIGINS", default_cors).split(",")
        if origin.strip()
    ]
    allow_all = "*" in cors_origins
    if not allow_all:
        for known_origin in (
            "http://localhost:5173",
            "https://shopping-assistant-frontend-cfxs.onrender.com",
        ):
            if known_origin not in cors_origins:
                cors_origins.append(known_origin)
    CORS(
        app,
        resources={
            r"/api/*": {"origins": "*" if allow_all else cors_origins},
            r"/uploads/*": {"origins": "*" if allow_all else cors_origins},
        },
        supports_credentials=not allow_all,
    )

    # JWT configuration
    app.config["JWT_SECRET_KEY"] = os.getenv(
        "JWT_SECRET_KEY", "dev_jwt_secret_key_change_for_production_use_only"
    )
    expires_hours = int(os.getenv("JWT_ACCESS_TOKEN_EXPIRES_HOURS", 168))
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=expires_hours)

    # File upload configuration
    upload_folder = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        os.getenv("UPLOAD_FOLDER", "uploads"),
    )
    os.makedirs(upload_folder, exist_ok=True)
    app.config["UPLOAD_FOLDER"] = upload_folder
    app.config["MAX_CONTENT_LENGTH"] = int(os.getenv("MAX_CONTENT_LENGTH_MB", 5)) * 1024 * 1024

    configure_logging(app)
    configure_jwt(app)
    register_error_handlers(app)
    register_blueprints(app)

    # Ensure trained ML artifacts & NLTK resources exist on fresh cloud deployments (e.g. Render)
    try:
        ensure_nltk_resources(download_if_missing=True)
        load_svm_artifacts()
        load_fake_review_artifacts()
    except Exception as exc:
        app.logger.warning("Startup ML warmup warning: %s", exc)

    # Initialize MongoDB connection and indexes safely
    app.logger.info("MongoDB target config: %s", describe_mongodb_target())
    db_ok, db_message = init_db()
    app.config["DB_CONNECTED"] = db_ok
    app.config["DB_STATUS_MESSAGE"] = db_message
    if not db_ok:
        app.logger.warning("Startup MongoDB check: %s", db_message)
    else:
        app.logger.info("Startup MongoDB check: %s", db_message)
        if os.getenv("AUTO_SEED_IF_EMPTY", "true").lower() == "true":
            try:
                if (
                    get_collection("users").count_documents({}) == 0
                    and get_collection("products").count_documents({}) == 0
                ):
                    from config.seed import seed_database  # noqa: E402

                    app.logger.info("Empty MongoDB detected — seeding initial catalog and accounts...")
                    seed_database()
            except Exception as exc:
                app.logger.warning("Auto-seed skipped/failed: %s", exc)

    @app.route("/", methods=["GET"])
    def root_index():
        """Root endpoint confirming Render/Flask service status."""
        return jsonify(
            {
                "success": True,
                "service": "AI-Based Smart Shopping Assistant Flask Backend",
                "health": "/api/health",
                "status": "/api/status",
            }
        )

    @app.route("/uploads/<path:filename>", methods=["GET"])
    def serve_uploaded_file(filename):
        """Serve uploaded product or category images safely."""
        return send_from_directory(app.config["UPLOAD_FOLDER"], filename)

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_ENV", "development") == "development"
    app.run(host="0.0.0.0", port=port, debug=debug)
