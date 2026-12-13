"""Flask application factory."""
import os

from flask import Flask

from config import BASE_DIR, DEFAULT_DB_PATH
from models.db import init_db, make_engine, make_session_factory, sqlite_url


def create_app(db_url: str | None = None) -> Flask:
    app = Flask(__name__, template_folder=str(BASE_DIR / "templates"),
                static_folder=str(BASE_DIR / "static"))
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-not-for-production")
    engine = make_engine(db_url or sqlite_url(DEFAULT_DB_PATH))
    init_db(engine)
    app.config["SESSION_FACTORY"] = make_session_factory(engine)

    from app.routes import bp, register_helpers
    app.register_blueprint(bp)
    register_helpers(app)
    return app
