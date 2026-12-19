import enum
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class ActionType(str, enum.Enum):
    PRICE_REDUCTION_PLANNED = "PRICE_REDUCTION_PLANNED"
    TRANSFER_PLANNED = "TRANSFER_PLANNED"
    AUCTION_PLANNED = "AUCTION_PLANNED"
    PROMOTION_PLANNED = "PROMOTION_PLANNED"
    UNDER_REVIEW = "UNDER_REVIEW"


class VehicleAction(Base):
    """A status / proposed action a manager logged for a vehicle.

    Rows are never physically deleted: "remove" sets removed_at / removed_by_manager_id,
    so the full history (who planned what, and who withdrew it) is kept for audit.
    """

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
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    removed_by_manager_id: Mapped[int | None] = mapped_column(
        ForeignKey("managers.id"), nullable=True
    )

    vehicle: Mapped["Vehicle"] = relationship(back_populates="actions")
    manager: Mapped["Manager"] = relationship(foreign_keys=[manager_id])
    removed_by: Mapped["Manager | None"] = relationship(foreign_keys=[removed_by_manager_id])

    __table_args__ = (
        CheckConstraint(
            "(removed_at IS NULL) = (removed_by_manager_id IS NULL)",
            name="removed_fields_together",
        ),
    )

    @property
    def is_removed(self) -> bool:
        return self.removed_at is not None


Index(
    "ix_vehicle_actions_vehicle_created",
    VehicleAction.vehicle_id,
    VehicleAction.created_at.desc(),
)
