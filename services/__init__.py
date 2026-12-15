"""The service layer: business rules on top of models.py. No Flask in here.

Each function takes plain values, returns plain dicts, and raises a
ServiceError (services/errors.py) when it cannot do what was asked.
"""
