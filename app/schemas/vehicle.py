from datetime import date, datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import ActionType
from app.schemas.action import ActionRead
from app.schemas.common import MAX_DB_INT, DbId, PageNumber, SafeStr, SortOrder, TrimmedStr
from app.schemas.dealership import DealershipRead
from app.services.aging import VehicleStatus


class SortField(str, Enum):
    STOCKED_ON = "stocked_on"
    DAYS_IN_STOCK = "days_in_stock"
    PRICE = "price"
    YEAR = "year"
    MAKE = "make"
    MODEL = "model"


class VehicleListParams(BaseModel):
    """Query parameters for GET /vehicles: filter, search, order and pagination."""

    model_config = ConfigDict(extra="forbid")

    # search
    q: TrimmedStr | None = Field(None, min_length=1, max_length=100, description="Search VIN, make or model")

    # filter
    dealership_id: DbId | None = None
    make: list[SafeStr] = Field(default_factory=list, description="Repeatable: ?make=Toyota&make=Honda")
    model: list[SafeStr] = Field(default_factory=list, description="Repeatable")
    status: VehicleStatus | None = Field(None, description="in_stock or sold; default all")
    aging: bool | None = Field(None, description="true = only aging cars, false = only non-aging")
    action_type: list[ActionType] = Field(
        default_factory=list, description="Current (latest, not removed) action is one of these. Repeatable"
    )
    has_action: bool | None = Field(
        None, description="false + aging=true = aging cars nobody has planned anything for yet"
    )
    year_min: int | None = Field(None, ge=1900, le=2100)
    year_max: int | None = Field(None, ge=1900, le=2100)
    price_min: Decimal | None = Field(None, ge=0)
    price_max: Decimal | None = Field(None, ge=0)
    days_min: int | None = Field(None, ge=0, le=MAX_DB_INT, description="Minimum days in stock")
    days_max: int | None = Field(None, ge=0, le=MAX_DB_INT, description="Maximum days in stock")

    # order
    sort_by: SortField = SortField.STOCKED_ON
    order: SortOrder = SortOrder.ASC

    # pagination
    page: PageNumber = 1
    page_size: int = Field(20, ge=1, le=100)

    @model_validator(mode="after")
    def check_ranges(self):
        for low, high in (("year_min", "year_max"), ("price_min", "price_max"), ("days_min", "days_max")):
            lo, hi = getattr(self, low), getattr(self, high)
            if lo is not None and hi is not None and lo > hi:
                raise ValueError(f"{low} must be less than or equal to {high}")
        return self


class VehicleSummary(BaseModel):
    id: int
    vin: str
    make: str
    model: str
    year: int
    price: Decimal
    stocked_on: date
    sold_on: date | None
    dealership_id: int
    dealership_name: str
    status: VehicleStatus
    days_in_stock: int
    is_aging: bool
    current_action: ActionRead | None = Field(
        description="Latest action that has not been removed, if any"
    )


class VehicleDetail(VehicleSummary):
    dealership: DealershipRead
    actions: list[ActionRead] = Field(
        description="Active actions, newest first. Full history incl. removed: GET /vehicles/{id}/actions"
    )


class VehicleUpdate(BaseModel):
    """PATCH body. Send only the fields to change. sold_on may be null to mark a car unsold again."""

    model_config = ConfigDict(extra="forbid")

    make: TrimmedStr | None = Field(None, min_length=1, max_length=100)
    model: TrimmedStr | None = Field(None, min_length=1, max_length=100)
    year: int | None = Field(None, ge=1900, le=2100)
    price: Decimal | None = Field(None, ge=0, max_digits=12, decimal_places=2)
    stocked_on: date | None = None
    sold_on: date | None = None

    @model_validator(mode="after")
    def non_nullable_fields(self):
        for name in ("make", "model", "year", "price", "stocked_on"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        return self


class FieldChange(BaseModel):
    field: str
    old: str | int | None
    new: str | int | None


class VehicleChangeRead(BaseModel):
    """One edit of a car."""

    id: int
    vehicle_id: int
    manager_id: int | None = Field(description="Who made the edit; null if the client did not say")
    manager_name: str | None
    created_at: datetime
    changes: list[FieldChange]


class AgeBucket(BaseModel):
    label: str
    min_days: int
    max_days: int | None
    count: int


class MakeCount(BaseModel):
    make: str
    count: int


class ActionTypeCount(BaseModel):
    action_type: ActionType
    count: int


class DashboardSummary(BaseModel):
    """Aging overview of cars currently in stock."""

    dealership_id: int | None
    aging_threshold_days: int
    total_in_stock: int
    aging_count: int
    aging_ratio: float = Field(description="aging_count / total_in_stock, 0..1")
    inventory_value: Decimal
    aging_value: Decimal = Field(description="Capital tied up in aging cars")
    avg_days_in_stock: float | None
    max_days_in_stock: int | None
    aging_without_action: int = Field(description="Aging cars with no active action: need attention")
    age_buckets: list[AgeBucket]
    aging_by_make: list[MakeCount]
    aging_by_action_type: list[ActionTypeCount] = Field(
        description="Aging cars grouped by their current action"
    )
