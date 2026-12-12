"""Central Flask blueprint registration."""

from routes.admin_routes import admin_bp
from routes.ai_routes import ai_bp
from routes.auth_routes import auth_bp
from routes.category_routes import category_bp
from routes.product_routes import product_bp
from routes.recommendation_routes import recommendation_bp
from routes.review_routes import review_bp
from routes.system_routes import system_bp


def register_blueprints(app):
    """Register all API route blueprints onto the Flask application."""
    app.register_blueprint(system_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(category_bp)
    app.register_blueprint(product_bp)
    app.register_blueprint(review_bp)
    app.register_blueprint(ai_bp)
    app.register_blueprint(recommendation_bp)
    app.register_blueprint(admin_bp)
