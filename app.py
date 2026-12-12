"""Main Flask application factory and entry point."""

import logging
import os
from datetime import timedelta
from dotenv import load_dotenv
from flask import Flask, send_from_directory
from flask_cors import CORS

load_dotenv()

from config.database import init_db  # noqa: E402
from middleware import configure_jwt, register_error_handlers  # noqa: E402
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

    # CORS configuration
    cors_origins = [
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
        if origin.strip()
    ]
    CORS(
        app,
        resources={r"/api/*": {"origins": cors_origins}, r"/uploads/*": {"origins": cors_origins}},
        supports_credentials=True,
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

    # Initialize MongoDB connection and indexes safely
    db_ok, db_message = init_db()
    app.config["DB_CONNECTED"] = db_ok
    app.config["DB_STATUS_MESSAGE"] = db_message
    if not db_ok:
        app.logger.warning("Startup MongoDB check: %s", db_message)
    else:
        app.logger.info("Startup MongoDB check: %s", db_message)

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
