from typing import Annotated

from fastapi import APIRouter, Depends

from app.agent.agent import FoodAgent
from app.api.schemas import MessageRequest, MessageResponse
from app.dependencies import get_agent

router = APIRouter()


@router.post("/agent/message", response_model=MessageResponse)
async def agent_message(
    request: MessageRequest,
    agent: Annotated[FoodAgent, Depends(get_agent)],
) -> MessageResponse:
    reply = await agent.handle(request.text)
    return MessageResponse(
        message=reply.message,
        needs_clarification=reply.needs_clarification,
        data=reply.data,
    )


@router.get("/ready")
async def ready() -> dict[str, str]:
    return {"status": "ready"}
