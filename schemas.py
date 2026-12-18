"""Pydantic models for the data the pages receive: forms and the tables' query strings.

Pydantic turns form strings into the right types ("3" becomes 3) and strips
whitespace before checking lengths, so "   " counts as empty.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

Name50 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
Name100 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Holder = Annotated[str, StringConstraints(pattern=r"^(employee|location):[0-9]+$")]
# A filter box's text. Stripped, so " ann " finds what "ann" finds; empty
# means no filter.
Filter = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class AssetForm(BaseModel):
    """The add and edit asset form."""

    serial_number: Name100
    category_id: int
    brand: Name100
    holder: Holder | None = None  # "location:2", "employee:1", or None for no holder
    description: Description = ""

    @property
    def holder_type(self):
        return self.holder.split(":")[0] if self.holder else None

    @property
    def holder_id(self):
        return int(self.holder.split(":")[1]) if self.holder else None


class CategoryForm(BaseModel):
    name: Name50


class NameForm(BaseModel):
    """Add or rename an employee or a location."""

    name: Name100


class ListQuery(BaseModel):
    """How the asset table is sorted and filtered, and which page it shows.

    Each filter is named after the field of the asset's JSON it looks at, and
    finds the assets whose field contains the text, ignoring case. With its
    <name>_exact flag, the field must be the whole text, still ignoring case.
    exact makes every filter exact.
    """

    sort: Literal["id", "brand", "category"] = "id"
    order: Literal["asc", "desc"] = "asc"
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)
    serial_number: Filter = ""
    category: Filter = ""
    brand: Filter = ""
    holder_name: Filter = ""
    description: Filter = ""
    # Pydantic reads "true", "false", "1", "0", "yes", "no" as bools.
    serial_number_exact: bool = False
    category_exact: bool = False
    brand_exact: bool = False
    holder_name_exact: bool = False
    description_exact: bool = False
    exact: bool = False  # every filter exact, whatever its own flag says


class NameQuery(BaseModel):
    """The admin lists' filter: the items whose name contains (or with exact,
    is) the text, ignoring case."""

    name: Filter = ""
    exact: bool = False
