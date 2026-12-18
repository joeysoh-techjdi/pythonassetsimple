"""The JSON API, under /api: the API layer. Each route reads the request, calls
one service function, and answers with JSON. The web pages call it from
JavaScript.

Errors come back as {"errors": {field: [messages]}, "conflict": bool}, with
404 (not found), 422 (invalid) or 409 (clashes with the database). Flask's
own errors under /api, such as an unknown URL (404), a wrong method (405) or
a crash (500), come back in the same shape.
"""

from flask import Blueprint, request
from pydantic import ValidationError
from werkzeug.exceptions import HTTPException

from services.errors import Invalid, ServiceError

bp = Blueprint("api", __name__, url_prefix="/api")


@bp.errorhandler(ServiceError)
def service_error(exc):
    return {"errors": exc.errors, "conflict": exc.conflict}, exc.status


# Flask's own errors, as three messages: what happened, its possible causes,
# and who to ask. static/js/api.js writes its own errors the same way.
HTTP_ERRORS = {
    404: ("The requested item or address was not found (error 404).",
          "Possible causes: the address is mistyped, or the item was deleted."),
    405: ("This address does not accept this kind of request (error 405).",
          "Possible causes: the page is out of date, or the request went to the wrong address."),
    500: ("The server ran into an unexpected error (error 500).",
          "Possible causes: a fault in the application, or a problem with the database."),
}
CONTACT = "If the problem continues, please contact the site administrator."


def http_error_messages(exc):
    what, causes = HTTP_ERRORS.get(exc.code, (
        f"The request could not be completed: {exc.name} (error {exc.code}).",
        "Possible causes: the request was not valid for this address.",
    ))
    return [what, causes, CONTACT]


# app_errorhandler, not errorhandler: a URL that matches no route belongs to no
# blueprint, so only an app-wide handler sees its 404.
@bp.app_errorhandler(HTTPException)
def http_error(exc):
    if not request.path.startswith(bp.url_prefix + "/"):
        return exc  # a page: Flask's usual HTML error page
    return {"errors": {"_form": http_error_messages(exc)}, "conflict": False}, exc.code


def json_body():
    """The request's JSON object; Invalid if it sent something else."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise Invalid("Send a JSON object.")
    return body


def query_args(model):
    """The request's query string as model, a Pydantic model such as ListQuery.

    A bad value gives that field's default, and keeps the good ones: with
    ?sort=brand&page=abc the table is still sorted by brand.
    """
    values = request.args.to_dict()
    try:
        return model.model_validate(values)
    except ValidationError as exc:
        bad = {error["loc"][0] for error in exc.errors()}
        return model.model_validate({k: v for k, v in values.items() if k not in bad})


from api import assets, lists  # noqa: E402, F401  (they add their routes to bp)
