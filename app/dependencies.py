from dataclasses import dataclass

from fastapi import HTTPException

from app.agent.agent import FoodAgent


@dataclass
class AppState:
    """Application-level singletons shared across requests."""

    agent: FoodAgent


_state: AppState | None = None


def set_state(state: AppState) -> None:
    """Install the process-wide state once at startup."""

    global _state
    _state = state


async def get_agent() -> FoodAgent:
    """Return the singleton agent; never rebuild per request."""

    if _state is None:
        raise HTTPException(status_code=503, detail="agent not configured")
    return _state.agent
