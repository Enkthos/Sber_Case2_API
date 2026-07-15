from datetime import UTC, date, datetime
from uuid import uuid4

import asyncio
import httpx

from app.api.dependencies import get_obligation_service
from app.db.models import Obligation
from app.domain import ObligationStatus
from app.main import app


class CreateServiceStub:
    async def create(self, payload):
        timestamp = datetime(2025, 6, 1, 12, 0, tzinfo=UTC)
        return (
            Obligation(
                id=uuid4(),
                title=payload.title,
                amount=payload.amount,
                currency=payload.currency,
                category=payload.category,
                recurrence=payload.recurrence,
                next_payment_date=payload.next_payment_date,
                status=ObligationStatus.ACTIVE,
                created_at=timestamp,
                updated_at=timestamp,
            ),
            "Активное обязательство с таким названием уже существует",
        )


async def request(method: str, url: str, **kwargs) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.request(method, url, **kwargs)


def test_create_endpoint_returns_201_and_warning() -> None:
    app.dependency_overrides[get_obligation_service] = lambda: CreateServiceStub()
    try:
        response = asyncio.run(
            request(
                "POST",
                "/obligations",
                json={
                    "title": "Netflix",
                    "amount": "9.99",
                    "currency": "USD",
                    "category": "subscription",
                    "recurrence": "monthly",
                    "next_payment_date": "2025-06-27",
                },
            )
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    assert response.json()["obligation"]["title"] == "Netflix"
    assert response.json()["warning"].startswith("Активное обязательство")


def test_create_endpoint_validates_money_and_enums() -> None:
    response = asyncio.run(
        request(
            "POST",
            "/obligations",
            json={
                "title": "Invalid",
                "amount": "-1.00",
                "currency": "GBP",
                "category": "subscription",
                "recurrence": None,
                "next_payment_date": date.today().isoformat(),
            },
        )
    )

    assert response.status_code == 422


def test_upcoming_rejects_negative_days_before_database_access() -> None:
    response = asyncio.run(request("GET", "/obligations/upcoming?days=-1"))

    assert response.status_code == 422
