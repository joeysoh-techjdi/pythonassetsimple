"""Errors the SQLite triggers raise (init_db.py) and services/assets.py looks for.

Every RAISE(ABORT, ...) reaches Python as IntegrityError with the same SQLite
code, SQLITE_CONSTRAINT_TRIGGER, so each trigger error gets its own code in
its text: "T102: asset holder does not exist". services/assets.py compares the
whole text.

Changing one here changes only new databases: init_db.py keeps triggers that
already exist. Delete assets.sqlite and run init_db.py again after a change.
"""

from enum import Enum


class TriggerError(Enum):
    BAD_HOLDER_TYPE = ("T101", "asset holder_type must be employee or location")
    HOLDER_MISSING = ("T102", "asset holder does not exist")
    EMPLOYEE_HAS_ASSETS = ("T103", "employee still has assets")
    LOCATION_HAS_ASSETS = ("T104", "location still has assets")

    def __init__(self, code, message):
        self.code = code
        self.message = message

    @property
    def text(self):
        """What the trigger raises, and what str(IntegrityError.orig) then is."""
        return f"{self.code}: {self.message}"

    @classmethod
    def from_exc(cls, exc):
        """The TriggerError an IntegrityError came from, or None."""
        return next((e for e in cls if e.text == str(exc.orig)), None)
