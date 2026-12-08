from typing import Any

from pydantic import BaseModel, Field


class MessageRequest(BaseModel):
    text: str = Field(min_length=1)
    from_user_id: str | None = Field(
        default=None, description="Sender identifier for allowlist check"
    )


class MessageResponse(BaseModel):
    message: str
    needs_clarification: bool = False
    data: Any = None
