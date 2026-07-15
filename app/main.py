from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.obligations import router
from app.core.config import get_settings
from app.db.session import engine
from app.services.obligations import (
    InvalidObligationStateError,
    ObligationNotFoundError,
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await engine.dispose()


app = FastAPI(title=get_settings().app_name, version="1.0.0", lifespan=lifespan)
app.include_router(router)


@app.exception_handler(ObligationNotFoundError)
async def handle_not_found(
    _: Request, exc: ObligationNotFoundError
) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(InvalidObligationStateError)
async def handle_invalid_state(
    _: Request, exc: InvalidObligationStateError
) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok"}

