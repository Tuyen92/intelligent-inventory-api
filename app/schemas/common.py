from datetime import datetime, timezone
from enum import Enum
from typing import Annotated, Generic, TypeVar

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

T = TypeVar("T")

# Largest value of a PostgreSQL INTEGER. Anything above it must be rejected with a 422
# here, otherwise the database raises "integer out of range" and the API answers 500.
MAX_DB_INT = 2_147_483_647


def _reject_nul(value: str) -> str:
    if "\x00" in value:
        raise ValueError("must not contain NUL characters")  # PostgreSQL cannot store them
    return value


DbId = Annotated[int, Field(ge=1, le=MAX_DB_INT)]
PageNumber = Annotated[int, Field(ge=1, le=MAX_DB_INT)]
SafeStr = Annotated[str, AfterValidator(_reject_nul)]
# Surrounding spaces are removed first, so a blank string fails any min_length check
TrimmedStr = Annotated[str, StringConstraints(strip_whitespace=True), AfterValidator(_reject_nul)]


def _assume_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


# A time sent without a timezone means UTC, so two filter bounds can always be compared
UtcDatetime = Annotated[datetime, AfterValidator(_assume_utc)]


class SortOrder(str, Enum):
    ASC = "asc"
    DESC = "desc"


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int

    @classmethod
    def build(cls, items: list[T], total: int, page: int, page_size: int) -> "Page[T]":
        pages = -(-total // page_size) if total else 0  # ceiling division
        return cls(items=items, total=total, page=page, page_size=page_size, pages=pages)
