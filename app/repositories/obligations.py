from datetime import date, datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Obligation, Payment
from app.domain import Category, ObligationStatus


class ObligationRepositoryProtocol(Protocol):
    async def find_active_by_title(self, title: str) -> Obligation | None: ...

    async def add_obligation(self, obligation: Obligation) -> None: ...

    async def expire_overdue_one_time(
        self, today: date, updated_at: datetime
    ) -> int: ...

    async def list_obligations(
        self,
        category: Category | None = None,
        status: ObligationStatus | None = None,
    ) -> list[Obligation]: ...

    async def list_upcoming(self, start: date, end: date) -> list[Obligation]: ...

    async def get_for_update(self, obligation_id: UUID) -> Obligation | None: ...

    async def add_payment(self, payment: Payment) -> None: ...

    async def delete_obligation(self, obligation: Obligation) -> None: ...

    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...


class ObligationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def find_active_by_title(self, title: str) -> Obligation | None:
        statement = select(Obligation).where(
            Obligation.status == ObligationStatus.ACTIVE,
            func.lower(Obligation.title) == title.lower(),
        )
        return await self.session.scalar(statement)

    async def add_obligation(self, obligation: Obligation) -> None:
        self.session.add(obligation)
        await self.session.flush()

    async def expire_overdue_one_time(
        self, today: date, updated_at: datetime
    ) -> int:
        statement = (
            update(Obligation)
            .where(
                Obligation.status == ObligationStatus.ACTIVE,
                Obligation.recurrence.is_(None),
                Obligation.next_payment_date < today,
            )
            .values(status=ObligationStatus.EXPIRED, updated_at=updated_at)
        )
        result = await self.session.execute(statement)
        return result.rowcount or 0

    async def list_obligations(
        self,
        category: Category | None = None,
        status: ObligationStatus | None = None,
    ) -> list[Obligation]:
        statement = select(Obligation)
        if category is not None:
            statement = statement.where(Obligation.category == category)
        if status is not None:
            statement = statement.where(Obligation.status == status)
        statement = statement.order_by(Obligation.next_payment_date, Obligation.id)
        return list((await self.session.scalars(statement)).all())

    async def list_upcoming(self, start: date, end: date) -> list[Obligation]:
        statement = (
            select(Obligation)
            .where(Obligation.next_payment_date.between(start, end))
            .order_by(Obligation.next_payment_date, Obligation.id)
        )
        return list((await self.session.scalars(statement)).all())

    async def get_for_update(self, obligation_id: UUID) -> Obligation | None:
        statement = (
            select(Obligation)
            .where(Obligation.id == obligation_id)
            .with_for_update()
        )
        return await self.session.scalar(statement)

    async def add_payment(self, payment: Payment) -> None:
        self.session.add(payment)
        await self.session.flush()

    async def delete_obligation(self, obligation: Obligation) -> None:
        await self.session.delete(obligation)
        await self.session.flush()

    async def commit(self) -> None:
        await self.session.commit()

    async def rollback(self) -> None:
        await self.session.rollback()
