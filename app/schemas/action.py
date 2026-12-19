from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import ActionType, VehicleAction
from app.schemas.common import DbId, PageNumber, SafeStr, SortOrder, UtcDatetime


class VehicleRef(BaseModel):
    """Short car info shown with every action."""

    id: int
    vin: str
    make: str
    model: str
    year: int


class ActionRead(BaseModel):
    id: int
    vehicle: VehicleRef
    action_type: ActionType
    note: str | None
    manager_id: int
    manager_name: str
    created_at: datetime
    is_removed: bool
    removed_at: datetime | None
    removed_by_manager_id: int | None
    removed_by_name: str | None

    @classmethod
    def from_model(cls, a: VehicleAction) -> "ActionRead":
        v = a.vehicle
        return cls(
            id=a.id,
            vehicle=VehicleRef(id=v.id, vin=v.vin, make=v.make, model=v.model, year=v.year),
            action_type=a.action_type,
            note=a.note,
            manager_id=a.manager_id,
            manager_name=a.manager.name,
            created_at=a.created_at,
            is_removed=a.is_removed,
            removed_at=a.removed_at,
            removed_by_manager_id=a.removed_by_manager_id,
            removed_by_name=a.removed_by.name if a.removed_by else None,
        )


class ActionCreate(BaseModel):
    """Record a status / proposed action for an aging car. The time is set by the server."""

    model_config = ConfigDict(extra="forbid")

    action_type: ActionType
    manager_id: DbId = Field(description="The manager recording the action")
    note: SafeStr | None = Field(None, max_length=2000)


class ActionListParams(BaseModel):
    """Query parameters for GET /actions."""

    model_config = ConfigDict(extra="forbid")

    dealership_id: DbId | None = None
    vehicle_id: DbId | None = None
    manager_id: DbId | None = Field(None, description="Who recorded the action")
    action_type: list[ActionType] = Field(
        default_factory=list, description="Repeatable: ?action_type=AUCTION_PLANNED&action_type=UNDER_REVIEW"
    )
    include_removed: bool = False
    created_from: UtcDatetime | None = Field(None, description="UTC if no timezone is given")
    created_to: UtcDatetime | None = Field(None, description="UTC if no timezone is given")

    order: SortOrder = Field(SortOrder.DESC, description="By time recorded; newest first by default")
    page: PageNumber = 1
    page_size: int = Field(20, ge=1, le=100)

    @model_validator(mode="after")
    def check_range(self):
        if self.created_from and self.created_to and self.created_from > self.created_to:
            raise ValueError("created_from must be before or equal to created_to")
        return self
