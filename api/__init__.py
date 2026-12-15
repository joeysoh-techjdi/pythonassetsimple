"""The JSON API, under /api. The controller: it reads the request, calls a
service, and answers with JSON. The web pages call it from JavaScript.

Errors come back as {"errors": {field: [messages]}, "conflict": bool}, with
404 (not found), 422 (invalid) or 409 (clashes with the database).
"""

from flask import Blueprint, request

from services.errors import Invalid, ServiceError

bp = Blueprint("api", __name__, url_prefix="/api")


@bp.errorhandler(ServiceError)
def service_error(exc):
    return {"errors": exc.errors, "conflict": exc.conflict}, exc.status


def json_body():
    """The request's JSON object; Invalid if it sent something else."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise Invalid("Send a JSON object.")
    return body


from api import assets, lists  # noqa: E402, F401  (they add their routes to bp)
