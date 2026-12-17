import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class ActionType(str, enum.Enum):
    PRICE_REDUCTION_PLANNED = "PRICE_REDUCTION_PLANNED"
    TRANSFER_PLANNED = "TRANSFER_PLANNED"
    AUCTION_PLANNED = "AUCTION_PLANNED"
    PROMOTION_PLANNED = "PROMOTION_PLANNED"
    UNDER_REVIEW = "UNDER_REVIEW"


class VehicleAction(Base):
    __tablename__ = "vehicle_actions"

    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"))
    manager_id: Mapped[int] = mapped_column(ForeignKey("managers.id"), index=True)
    action_type: Mapped[ActionType] = mapped_column(
        Enum(ActionType, name="action_type", native_enum=False, length=40, create_constraint=True)
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    vehicle: Mapped["Vehicle"] = relationship(back_populates="actions")
    manager: Mapped["Manager"] = relationship()


Index(
    "ix_vehicle_actions_vehicle_created",
    VehicleAction.vehicle_id,
    VehicleAction.created_at.desc(),
)