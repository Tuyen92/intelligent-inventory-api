from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import PageNumber, SafeStr, UtcDatetime


class HttpMethod(str, Enum):
    GET = "GET"
    POST = "POST"
    PATCH = "PATCH"
    PUT = "PUT"
    DELETE = "DELETE"


class RequestLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    request_id: str = Field(description="Same value as the X-Request-ID response header")
    method: str
    path: str
    query: str | None
    status: int
    duration_ms: float
    created_at: datetime


class RequestLogParams(BaseModel):
    """Query parameters for GET /request-logs."""

    model_config = ConfigDict(extra="forbid")

    method: HttpMethod | None = None
    path: SafeStr | None = Field(None, min_length=1, max_length=200, description="Part of the path")
    status: int | None = Field(None, ge=100, le=599)
    errors_only: bool = Field(False, description="Only status 400 and above")
    request_id: SafeStr | None = Field(None, max_length=100)
    created_from: UtcDatetime | None = Field(None, description="UTC if no timezone is given")
    created_to: UtcDatetime | None = Field(None, description="UTC if no timezone is given")

    page: PageNumber = 1
    page_size: int = Field(20, ge=1, le=100)

    @model_validator(mode="after")
    def check_range(self):
        if self.created_from and self.created_to and self.created_from > self.created_to:
            raise ValueError("created_from must be before or equal to created_to")
        return self
