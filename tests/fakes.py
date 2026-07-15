from datetime import date, datetime
from uuid import UUID

from app.db.models import Obligation, Payment
from app.domain import Category, ObligationStatus


class MemoryRepository:
    def __init__(self, obligations: list[Obligation] | None = None) -> None:
        self.obligations = obligations or []
        self.payments: list[Payment] = []
        self.commits = 0
        self.rollbacks = 0

    async def find_active_by_title(self, title: str) -> Obligation | None:
        return next(
            (
                item
                for item in self.obligations
                if item.status == ObligationStatus.ACTIVE
                and item.title.casefold() == title.casefold()
            ),
            None,
        )

    async def add_obligation(self, obligation: Obligation) -> None:
        self.obligations.append(obligation)

    async def expire_overdue_one_time(
        self, today: date, updated_at: datetime
    ) -> int:
        changed = 0
        for item in self.obligations:
            if (
                item.status == ObligationStatus.ACTIVE
                and item.recurrence is None
                and item.next_payment_date < today
            ):
                item.status = ObligationStatus.EXPIRED
                item.updated_at = updated_at
                changed += 1
        return changed

    async def list_obligations(
        self,
        category: Category | None = None,
        status: ObligationStatus | None = None,
    ) -> list[Obligation]:
        result = [
            item
            for item in self.obligations
            if (category is None or item.category == category)
            and (status is None or item.status == status)
        ]
        return sorted(result, key=lambda item: (item.next_payment_date, item.id))

    async def list_upcoming(self, start: date, end: date) -> list[Obligation]:
        result = [
            item
            for item in self.obligations
            if start <= item.next_payment_date <= end
        ]
        return sorted(result, key=lambda item: (item.next_payment_date, item.id))

    async def get_for_update(self, obligation_id: UUID) -> Obligation | None:
        return next(
            (item for item in self.obligations if item.id == obligation_id), None
        )

    async def add_payment(self, payment: Payment) -> None:
        self.payments.append(payment)

    async def delete_obligation(self, obligation: Obligation) -> None:
        self.obligations.remove(obligation)
        self.payments = [
            payment
            for payment in self.payments
            if payment.obligation_id != obligation.id
        ]

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rollbacks += 1


class RecordingBroker:
    def __init__(self) -> None:
        self.events: list[dict[str, str]] = []

    async def publish(self, event: dict[str, str]) -> None:
        self.events.append(event)

