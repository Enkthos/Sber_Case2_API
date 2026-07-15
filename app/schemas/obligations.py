from datetime import date, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.domain import Category, Currency, ObligationStatus, Recurrence


Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class ObligationCreate(BaseModel):
    title: Title
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: Currency
    category: Category
    recurrence: Recurrence | None = None
    next_payment_date: date


class ObligationRead(BaseModel):
    id: UUID
    title: str
    amount: Decimal
    currency: Currency
    category: Category
    recurrence: Recurrence | None
    next_payment_date: date
    status: ObligationStatus
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ObligationCreateResponse(BaseModel):
    obligation: ObligationRead
    warning: str | None = None


class PaymentRead(BaseModel):
    id: UUID
    obligation_id: UUID
    amount: Decimal
    currency: Currency
    paid_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PaymentResponse(BaseModel):
    obligation: ObligationRead
    payment: PaymentRead


class RenewalAlert(BaseModel):
    id: UUID
    title: str
    next_payment_date: date
    amount: Decimal
    currency: Currency

    model_config = ConfigDict(from_attributes=True)


class UpcomingResponse(BaseModel):
    obligations: list[ObligationRead]
    totals: dict[Currency, Decimal]
    renewal_alerts: list[RenewalAlert]

