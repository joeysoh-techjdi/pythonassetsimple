"""Errors the services raise. The API turns each one into a JSON response."""

from pydantic import ValidationError


class ServiceError(Exception):
    status = 400

    def __init__(self, errors, conflict=False):
        if isinstance(errors, str):
            errors = {"_form": [errors]}
        super().__init__(errors)
        self.errors = errors  # {field: [messages]}; "_form" is about the whole form
        self.conflict = conflict  # True when someone else changed the row first


class NotFound(ServiceError):
    status = 404


class Invalid(ServiceError):
    status = 422


class Conflict(ServiceError):
    status = 409


def form_errors(exc):
    """Pydantic's errors as {field: [messages]}, which the pages show by each field."""
    errors = {}
    for error in exc.errors():
        field = str(error["loc"][0]) if error["loc"] else "_form"
        if error["type"] in ("missing", "string_too_short"):
            message = "This field is required."
        else:
            message = error["msg"]
        errors.setdefault(field, []).append(message)
    return errors


def validate(schema, values):
    """values checked by a Pydantic schema. Raises Invalid with the errors by field.

    A blank string counts as not sent, so it reads "This field is required."
    """
    values = {k: v for k, v in values.items() if not (isinstance(v, str) and not v.strip())}
    try:
        return schema.model_validate(values)
    except ValidationError as exc:
        raise Invalid(form_errors(exc)) from None
