"""Asset management: a minimal Flask app for tracking company assets.

    python init_db.py      create the database (once)
    python seed.py         add sample locations, employees and assets (optional)
    flask run --debug      start the site

The app is built in layers. Each layer calls only the one below it:

    web/, templates/,      pages: Flask sends each page's HTML with no data in
    static/js/             it; Alpine.js on the page calls the API and fills it in
    api/                   the JSON API at /api: reads the request, calls a service
    services/, schemas.py  the rules: checks, version numbers, database errors
    models.py, database/   the tables and the session (SQLAlchemy), SQLite or PostgreSQL

Flask decides which page each URL shows, and every link loads a new page. So
this is a multi-page app whose pages draw their data in the browser: not a
single-page app, and not MVC (see mermaid.md, section 3).
"""

from flask import Flask

from database import db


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
