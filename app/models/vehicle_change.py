from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class VehicleChange(Base):
    """One edit of a vehicle, saved in the same transaction as the edit itself."""

    __tablename__ = "vehicle_changes"

    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"))
    # There is no login yet, so the editor is only known if the client says who it is
    manager_id: Mapped[int | None] = mapped_column(ForeignKey("managers.id"), nullable=True)
    # {"price": {"old": "705000000.00", "new": "690000000.00"}}: only fields that really changed
    changes: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    manager: Mapped["Manager | None"] = relationship()


Index(
    "ix_vehicle_changes_vehicle_created",
    VehicleChange.vehicle_id,
    VehicleChange.created_at.desc(),
)
