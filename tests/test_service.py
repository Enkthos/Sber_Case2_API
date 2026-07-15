import asyncio
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from app.db.models import Obligation, Payment
from app.domain import Category, Currency, ObligationStatus, Recurrence
from app.schemas.obligations import ObligationCreate
from app.services.obligations import (
    DUPLICATE_WARNING,
    InvalidObligationStateError,
    ObligationNotFoundError,
    ObligationService,
)
from tests.fakes import MemoryRepository, RecordingBroker


TODAY = date(2025, 2, 15)
NOW = datetime(2025, 2, 15, 12, 0, tzinfo=UTC)


def run(coroutine):
    return asyncio.run(coroutine)


def make_obligation(
    *,
    title: str = "Netflix",
    amount: str = "9.99",
    currency: Currency = Currency.USD,
    category: Category = Category.SUBSCRIPTION,
    recurrence: Recurrence | None = Recurrence.MONTHLY,
    next_payment_date: date = date(2025, 3, 1),
    status: ObligationStatus = ObligationStatus.ACTIVE,
) -> Obligation:
    return Obligation(
        id=uuid4(),
        title=title,
        amount=Decimal(amount),
        currency=currency,
        category=category,
        recurrence=recurrence,
        next_payment_date=next_payment_date,
        status=status,
        created_at=NOW,
        updated_at=NOW,
    )


def make_service(
    obligations: list[Obligation] | None = None,
) -> tuple[ObligationService, MemoryRepository, RecordingBroker]:
    repository = MemoryRepository(obligations)
    broker = RecordingBroker()
    service = ObligationService(
        repository,
        broker,
        today=lambda: TODAY,
        now=lambda: NOW,
    )
    return service, repository, broker


def test_past_obligation_is_created_as_expired() -> None:
    service, repository, _ = make_service()
    payload = ObligationCreate(
        title="Old receipt",
        amount="120.00",
        currency="RUB",
        category="bill",
        recurrence=None,
        next_payment_date=date(2025, 2, 14),
    )

    obligation, warning = run(service.create(payload))

    assert obligation.status == ObligationStatus.EXPIRED
    assert warning is None
    assert repository.obligations == [obligation]
    assert repository.commits == 1


def test_case_insensitive_duplicate_is_created_with_warning() -> None:
    existing = make_obligation(title="Netflix")
    service, repository, _ = make_service([existing])
    payload = ObligationCreate(
        title="nEtFlIx",
        amount="9.99",
        currency="USD",
        category="subscription",
        recurrence="monthly",
        next_payment_date=date(2025, 3, 15),
    )

    obligation, warning = run(service.create(payload))

    assert obligation in repository.obligations
    assert len(repository.obligations) == 2
    assert warning == DUPLICATE_WARNING


def test_lazy_expiry_skips_recurring_obligations() -> None:
    one_time = make_obligation(
        title="Invoice",
        category=Category.BILL,
        recurrence=None,
        next_payment_date=date(2025, 2, 14),
    )
    recurring = make_obligation(next_payment_date=date(2025, 2, 14))
    service, repository, _ = make_service([one_time, recurring])

    result = run(service.get_all())

    assert one_time.status == ObligationStatus.EXPIRED
    assert recurring.status == ObligationStatus.ACTIVE
    assert {item.id for item in result} == {one_time.id, recurring.id}
    assert repository.commits == 1


def test_list_combines_filters_and_sorts_by_payment_date() -> None:
    later = make_obligation(next_payment_date=date(2025, 3, 20))
    earlier = make_obligation(next_payment_date=date(2025, 3, 10))
    bill = make_obligation(
        category=Category.BILL,
        recurrence=None,
        next_payment_date=date(2025, 3, 5),
    )
    cancelled = make_obligation(status=ObligationStatus.CANCELLED)
    service, _, _ = make_service([later, bill, cancelled, earlier])

    result = run(
        service.get_all(
            category=Category.SUBSCRIPTION, status=ObligationStatus.ACTIVE
        )
    )

    assert result == [earlier, later]


@pytest.mark.parametrize(
    ("recurrence", "expected_date", "expected_status"),
    [
        (Recurrence.MONTHLY, date(2025, 4, 30), ObligationStatus.ACTIVE),
        (Recurrence.QUARTERLY, date(2025, 6, 30), ObligationStatus.ACTIVE),
        (Recurrence.YEARLY, date(2026, 3, 31), ObligationStatus.ACTIVE),
        (None, date(2025, 3, 31), ObligationStatus.CANCELLED),
    ],
)
def test_pay_handles_every_recurrence(
    recurrence: Recurrence | None,
    expected_date: date,
    expected_status: ObligationStatus,
) -> None:
    obligation = make_obligation(
        recurrence=recurrence, next_payment_date=date(2025, 3, 31)
    )
    service, repository, _ = make_service([obligation])

    updated, payment = run(service.pay(obligation.id))

    assert updated.next_payment_date == expected_date
    assert updated.status == expected_status
    assert payment.amount == obligation.amount
    assert payment.currency == obligation.currency
    assert payment.paid_at == NOW
    assert repository.payments == [payment]


@pytest.mark.parametrize(
    ("start", "expected"),
    [
        (date(2025, 1, 31), date(2025, 2, 28)),
        (date(2024, 1, 31), date(2024, 2, 29)),
    ],
)
def test_month_end_payment_uses_calendar_arithmetic(
    start: date, expected: date
) -> None:
    obligation = make_obligation(
        recurrence=Recurrence.MONTHLY, next_payment_date=start
    )
    service, _, _ = make_service([obligation])

    updated, _ = run(service.pay(obligation.id))

    assert updated.next_payment_date == expected


@pytest.mark.parametrize(
    "status",
    [ObligationStatus.EXPIRED, ObligationStatus.CANCELLED],
)
def test_non_active_obligation_cannot_be_paid(status: ObligationStatus) -> None:
    obligation = make_obligation(status=status)
    service, repository, _ = make_service([obligation])

    with pytest.raises(InvalidObligationStateError):
        run(service.pay(obligation.id))

    assert repository.payments == []


@pytest.mark.parametrize(
    "status",
    [ObligationStatus.EXPIRED, ObligationStatus.CANCELLED],
)
def test_non_active_obligation_cannot_be_cancelled(
    status: ObligationStatus,
) -> None:
    obligation = make_obligation(status=status)
    service, _, _ = make_service([obligation])

    with pytest.raises(InvalidObligationStateError):
        run(service.cancel(obligation.id))


def test_upcoming_window_is_inclusive_and_builds_totals_and_alerts() -> None:
    rub_subscription = make_obligation(
        title="Music",
        amount="300.00",
        currency=Currency.RUB,
        next_payment_date=TODAY,
    )
    rub_bill = make_obligation(
        title="Electricity",
        amount="1200.00",
        currency=Currency.RUB,
        category=Category.BILL,
        recurrence=None,
        next_payment_date=date(2025, 2, 22),
    )
    usd_subscription = make_obligation(
        amount="9.99",
        currency=Currency.USD,
        next_payment_date=date(2025, 2, 22),
    )
    outside = make_obligation(next_payment_date=date(2025, 2, 23))
    service, _, _ = make_service(
        [rub_subscription, rub_bill, usd_subscription, outside]
    )

    obligations, totals, alerts = run(service.upcoming(7))

    assert obligations[0] is rub_subscription
    assert {item.id for item in obligations[1:]} == {rub_bill.id, usd_subscription.id}
    assert totals == {Currency.RUB: Decimal("1500.00"), Currency.USD: Decimal("9.99")}
    assert {item.id for item in alerts} == {rub_subscription.id, usd_subscription.id}


def test_cancel_active_obligation() -> None:
    obligation = make_obligation()
    service, _, _ = make_service([obligation])

    updated = run(service.cancel(obligation.id))

    assert updated.status == ObligationStatus.CANCELLED
    assert updated.updated_at == NOW


def test_delete_removes_payments_and_publishes_event() -> None:
    obligation = make_obligation()
    service, repository, broker = make_service([obligation])
    repository.payments.append(
        Payment(
            id=uuid4(),
            obligation_id=obligation.id,
            amount=obligation.amount,
            currency=obligation.currency,
            paid_at=NOW,
        )
    )

    run(service.delete(obligation.id))

    assert repository.obligations == []
    assert repository.payments == []
    assert broker.events == [
        {"type": "obligation_deleted", "id": str(obligation.id)}
    ]


def test_missing_obligation_returns_domain_error() -> None:
    service, _, _ = make_service()

    with pytest.raises(ObligationNotFoundError):
        run(service.pay(uuid4()))
