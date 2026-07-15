from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.events import event_broker
from app.repositories.obligations import ObligationRepository
from app.services.obligations import ObligationService


def get_obligation_service(
    session: AsyncSession = Depends(get_session),
) -> ObligationService:
    return ObligationService(ObligationRepository(session), event_broker)

