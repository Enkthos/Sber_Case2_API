import asyncio
from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import StreamingResponse

from app.api.dependencies import get_obligation_service
from app.domain import Category, ObligationStatus
from app.events import event_broker
from app.schemas.obligations import (
    ObligationCreate,
    ObligationCreateResponse,
    ObligationRead,
    PaymentResponse,
    RenewalAlert,
    UpcomingResponse,
)
from app.services.obligations import ObligationService


router = APIRouter()


@router.post(
    "/obligations",
    response_model=ObligationCreateResponse,
    response_model_exclude_none=True,
    status_code=status.HTTP_201_CREATED,
)
async def create_obligation(
    payload: ObligationCreate,
    service: ObligationService = Depends(get_obligation_service),
) -> ObligationCreateResponse:
    obligation, warning = await service.create(payload)
    return ObligationCreateResponse(obligation=obligation, warning=warning)


@router.get("/obligations", response_model=list[ObligationRead])
async def list_obligations(
    category: Category | None = None,
    status_filter: ObligationStatus | None = Query(default=None, alias="status"),
    service: ObligationService = Depends(get_obligation_service),
) -> list[ObligationRead]:
    return await service.get_all(category=category, status=status_filter)


@router.get("/obligations/upcoming", response_model=UpcomingResponse)
async def upcoming_obligations(
    days: int = Query(default=7, ge=0),
    service: ObligationService = Depends(get_obligation_service),
) -> UpcomingResponse:
    obligations, totals, alerts = await service.upcoming(days)
    return UpcomingResponse(
        obligations=obligations,
        totals=totals,
        renewal_alerts=[RenewalAlert.model_validate(item) for item in alerts],
    )


@router.post("/obligations/{obligation_id}/pay", response_model=PaymentResponse)
async def pay_obligation(
    obligation_id: UUID,
    service: ObligationService = Depends(get_obligation_service),
) -> PaymentResponse:
    obligation, payment = await service.pay(obligation_id)
    return PaymentResponse(obligation=obligation, payment=payment)


@router.patch("/obligations/{obligation_id}/cancel", response_model=ObligationRead)
async def cancel_obligation(
    obligation_id: UUID,
    service: ObligationService = Depends(get_obligation_service),
) -> ObligationRead:
    return await service.cancel(obligation_id)


@router.delete(
    "/obligations/{obligation_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_obligation(
    obligation_id: UUID,
    service: ObligationService = Depends(get_obligation_service),
) -> Response:
    await service.delete(obligation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/events", response_class=StreamingResponse)
async def events(request: Request) -> StreamingResponse:
    async def stream() -> AsyncIterator[str]:
        async with event_broker.subscribe() as queue:
            while not await request.is_disconnected():
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                    yield event_broker.encode(event)
                except TimeoutError:
                    yield ": keep-alive\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
