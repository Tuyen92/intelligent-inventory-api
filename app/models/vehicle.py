from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(primary_key=True)
    dealership_id: Mapped[int] = mapped_column(ForeignKey("dealerships.id"))
    vin: Mapped[str] = mapped_column(String(17), unique=True)
    make: Mapped[str] = mapped_column(String(100))
    model: Mapped[str] = mapped_column(String(100))
    year: Mapped[int]
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    stocked_on: Mapped[date] = mapped_column(Date)
    sold_on: Mapped[date | None] = mapped_column(Date, nullable=True)

    dealership: Mapped["Dealership"] = relationship(back_populates="vehicles")
    actions: Mapped[list["VehicleAction"]] = relationship(
        back_populates="vehicle",
        order_by="[VehicleAction.created_at.desc(), VehicleAction.id.desc()]",
    )

    __table_args__ = (
        CheckConstraint("price >= 0", name="price_non_negative"),
        CheckConstraint("sold_on IS NULL OR sold_on >= stocked_on", name="sold_after_stocked"),
        Index(
            "ix_vehicles_dealership_stocked_in_stock",
            "dealership_id",
            "stocked_on",
            postgresql_where=text("sold_on IS NULL"),
        ),
        Index("ix_vehicles_dealership_make_model", "dealership_id", "make", "model"),
    )