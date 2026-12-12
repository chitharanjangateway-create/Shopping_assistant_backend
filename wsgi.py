"""WSGI entry point for production deployment (Gunicorn / Waitress)."""

from app import app

application = app

if __name__ == "__main__":
    app.run()
