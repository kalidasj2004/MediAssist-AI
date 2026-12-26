"""Flask application factory for MediAssist AI."""

from pathlib import Path
from flask import Flask, jsonify
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

from app.config import Config
from app.database import close_db, init_db
from app.routes.auth import auth_bp
from app.routes.dashboard import dashboard_bp
from app.routes.health import health_bp
from app.routes.medicines import medicines_bp
from app.routes.prescriptions import prescriptions_bp
from app.routes.reports import reports_bp


def create_app(config_class=Config) -> Flask:
    """Create, configure, and return the Flask application instance."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Ensure required local directories exist
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    Path(app.config["DATABASE_PATH"]).parent.mkdir(parents=True, exist_ok=True)

    # Enable CORS with session cookies for configured frontend origins
    CORS(
        app,
        supports_credentials=True,
        resources={r"/api/*": {"origins": app.config["FRONTEND_ORIGINS"]}},
    )

    # Initialize SQLite schema & sample medicine dataset
    init_db(app)
    app.teardown_appcontext(close_db)

    # Register modular API blueprints
    app.register_blueprint(health_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(medicines_bp)
    app.register_blueprint(prescriptions_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(dashboard_bp)

    # Clean JSON error handlers (no confusing HTML stack traces for API clients)
    @app.errorhandler(413)
    def handle_file_too_large(_error):
        max_mb = app.config["MAX_UPLOAD_MB"]
        return (
            jsonify({"error": f"Uploaded file exceeds the {max_mb} MB size limit."}),
            413,
        )

    @app.errorhandler(404)
    def handle_not_found(_error):
        return jsonify({"error": "The requested API endpoint was not found."}), 404

    @app.errorhandler(HTTPException)
    def handle_http_exception(error):
        return jsonify({"error": error.description}), error.code

    @app.errorhandler(Exception)
    def handle_unexpected_error(error):
        app.logger.exception("Unhandled server error: %s", error)
        return jsonify({"error": "An unexpected internal server error occurred."}), 500

    return app
