from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from dateutil.relativedelta import relativedelta

from app.db.models import Obligation, Payment
from app.domain import Category, Currency, ObligationStatus, Recurrence
from app.events import EventBroker
from app.repositories.obligations import ObligationRepositoryProtocol
from app.schemas.obligations import ObligationCreate


DUPLICATE_WARNING = "Активное обязательство с таким названием уже существует"


class ObligationNotFoundError(Exception):
    pass


class InvalidObligationStateError(Exception):
    pass


class ObligationService:
    def __init__(
        self,
        repository: ObligationRepositoryProtocol,
        broker: EventBroker,
        today: Callable[[], date] | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self.repository = repository
        self.broker = broker
        self._today = today or date.today
        self._now = now or (lambda: datetime.now(UTC))

    async def create(
        self, payload: ObligationCreate
    ) -> tuple[Obligation, str | None]:
        duplicate = await self.repository.find_active_by_title(payload.title)
        timestamp = self._now()
        obligation = Obligation(
            id=uuid4(),
            title=payload.title,
            amount=payload.amount,
            currency=payload.currency,
            category=payload.category,
            recurrence=payload.recurrence,
            next_payment_date=payload.next_payment_date,
            status=(
                ObligationStatus.EXPIRED
                if payload.next_payment_date < self._today()
                else ObligationStatus.ACTIVE
            ),
            created_at=timestamp,
            updated_at=timestamp,
        )
        try:
            await self.repository.add_obligation(obligation)
            await self.repository.commit()
        except Exception:
            await self.repository.rollback()
            raise
        warning = DUPLICATE_WARNING if duplicate is not None else None
        return obligation, warning

    async def get_all(
        self,
        category: Category | None = None,
        status: ObligationStatus | None = None,
    ) -> list[Obligation]:
        await self._apply_lazy_expiry()
        return await self.repository.list_obligations(category=category, status=status)

    async def upcoming(
        self, days: int
    ) -> tuple[list[Obligation], dict[Currency, Decimal], list[Obligation]]:
        await self._apply_lazy_expiry()
        start = self._today()
        obligations = await self.repository.list_upcoming(start, start + timedelta(days=days))
        totals: dict[Currency, Decimal] = {}
        alerts: list[Obligation] = []
        for obligation in obligations:
            totals[obligation.currency] = totals.get(obligation.currency, Decimal("0")) + obligation.amount
            if (
                obligation.category == Category.SUBSCRIPTION
                and obligation.recurrence is not None
            ):
                alerts.append(obligation)
        return obligations, totals, alerts

    async def pay(self, obligation_id: UUID) -> tuple[Obligation, Payment]:
        obligation = await self.repository.get_for_update(obligation_id)
        if obligation is None:
            raise ObligationNotFoundError("Обязательство не найдено")
        if obligation.status != ObligationStatus.ACTIVE:
            raise InvalidObligationStateError(
                "Оплатить можно только активное обязательство"
            )

        timestamp = self._now()
        payment = Payment(
            id=uuid4(),
            obligation_id=obligation.id,
            amount=obligation.amount,
            currency=obligation.currency,
            paid_at=timestamp,
        )
        if obligation.recurrence is None:
            obligation.status = ObligationStatus.CANCELLED
        else:
            obligation.next_payment_date += self._recurrence_delta(obligation.recurrence)
        obligation.updated_at = timestamp

        try:
            await self.repository.add_payment(payment)
            await self.repository.commit()
        except Exception:
            await self.repository.rollback()
            raise
        return obligation, payment

    async def cancel(self, obligation_id: UUID) -> Obligation:
        obligation = await self.repository.get_for_update(obligation_id)
        if obligation is None:
            raise ObligationNotFoundError("Обязательство не найдено")
        if obligation.status != ObligationStatus.ACTIVE:
            raise InvalidObligationStateError(
                "Отменить можно только активное обязательство"
            )

        obligation.status = ObligationStatus.CANCELLED
        obligation.updated_at = self._now()
        try:
            await self.repository.commit()
        except Exception:
            await self.repository.rollback()
            raise
        return obligation

    async def delete(self, obligation_id: UUID) -> None:
        obligation = await self.repository.get_for_update(obligation_id)
        if obligation is None:
            raise ObligationNotFoundError("Обязательство не найдено")
        try:
            await self.repository.delete_obligation(obligation)
            await self.repository.commit()
        except Exception:
            await self.repository.rollback()
            raise
        await self.broker.publish(
            {"type": "obligation_deleted", "id": str(obligation_id)}
        )

    async def _apply_lazy_expiry(self) -> None:
        try:
            changed = await self.repository.expire_overdue_one_time(
                self._today(), self._now()
            )
            if changed:
                await self.repository.commit()
        except Exception:
            await self.repository.rollback()
            raise

    @staticmethod
    def _recurrence_delta(recurrence: Recurrence) -> relativedelta:
        if recurrence == Recurrence.MONTHLY:
            return relativedelta(months=1)
        if recurrence == Recurrence.QUARTERLY:
            return relativedelta(months=3)
        return relativedelta(years=1)
