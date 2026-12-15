"""Asset management: a minimal Flask app for tracking company assets.

    python init_db.py      create the database (once)
    python seed.py         add sample locations, employees and assets (optional)
    flask run --debug      start the site

The app is split model / view / controller:

    models.py, services/   model: tables, and the rules for changing them
    api/                   controller: the JSON API at /api, which calls services
    web/, templates/,      view: pages whose JavaScript calls the API and
    static/js/             shows what it returns
"""

from flask import Flask

from models import db


def create_app():
    app = Flask(__name__)

    from api import bp as api_bp
    from web import bp as web_bp

    app.register_blueprint(api_bp)
    app.register_blueprint(web_bp)

    @app.teardown_appcontext  # every time a request finishes
    def remove_db_session(exc=None):
        db.remove()  # throw away that request's session

    return app


app = create_app()
