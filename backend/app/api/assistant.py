from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import enforce_rate_limit
from app.models import User
from app.schemas.ml_ops import AssistantChatRequest, AssistantChatResponse
from app.services.copilot import chat_with_copilot

router = APIRouter(prefix="/assistant", tags=["GeoSense Copilot"])


@router.post("/chat", response_model=AssistantChatResponse)
def assistant_chat(
    payload: AssistantChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> AssistantChatResponse:
    enforce_rate_limit(request, scope="copilot_chat", limit=25)
    result = chat_with_copilot(
        db=db,
        message=payload.message,
        city_id=payload.city_id,
        pollutant=payload.pollutant,
        history=payload.history,
    )
    return AssistantChatResponse(**result)
