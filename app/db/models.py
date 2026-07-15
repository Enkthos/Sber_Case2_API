from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Date, DateTime, Enum, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.domain import Category, Currency, ObligationStatus, Recurrence


class Obligation(Base):
    __tablename__ = "obligations"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[Currency] = mapped_column(Enum(Currency, name="currency"))
    category: Mapped[Category] = mapped_column(Enum(Category, name="category"))
    recurrence: Mapped[Recurrence | None] = mapped_column(
        Enum(Recurrence, name="recurrence"), nullable=True
    )
    next_payment_date: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[ObligationStatus] = mapped_column(
        Enum(ObligationStatus, name="obligation_status"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    payments: Mapped[list["Payment"]] = relationship(
        back_populates="obligation", cascade="all, delete-orphan", passive_deletes=True
    )


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    obligation_id: Mapped[UUID] = mapped_column(
        ForeignKey("obligations.id", ondelete="CASCADE"), index=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[Currency] = mapped_column(Enum(Currency, name="currency"))
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    obligation: Mapped[Obligation] = relationship(back_populates="payments")

