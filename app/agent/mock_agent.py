"""Mock agent for local testing without Ollama or Swiggy MCP.

Requires no external services: no Ollama, no Swiggy MCP, no database.
Useful for verifying the /agent/message endpoint locally.
"""

from app.agent.agent import AgentReply


class MockAgent:
    """Deterministic fallback agent for local development and testing."""

    def __init__(self) -> None:
        self.name = "mock"

    async def handle(self, sender: str, text: str) -> AgentReply:
        query = (text or "").strip().lower()

        if not query:
            return AgentReply(
                message="Say something like 'search biryani', 'menu', 'cart', 'order', or 'track'.",
                needs_clarification=True,
            )

        if any(g in query for g in ("hello", "hi", "hey", "help")):
            return AgentReply(
                message="Hello! I'm Forkwise. Try: 'search biryani', 'menu', 'cart', 'order', 'track order o1'.",
            )

        if "search" in query:
            return AgentReply(
                message="Found 2 restaurants near you: Cafe Delhi, Biryani House.",
                data=[
                    {"id": "r1", "name": "Cafe Delhi", "isOpen": True},
                    {"id": "r2", "name": "Biryani House", "isOpen": True},
                ],
            )

        if "menu" in query:
            return AgentReply(
                message="Loaded menu for Cafe Delhi.",
                data=[
                    {"id": "m1", "name": "Paneer Tikka", "price": 12.0},
                    {"id": "m2", "name": "Vegetable Biryani", "price": 15.0},
                ],
            )

        if "cart" in query:
            return AgentReply(
                message="Your cart has 2 items: Paneer Tikka x1, Vegetable Biryani x1.",
                data={
                    "items": [
                        {"id": "m1", "name": "Paneer Tikka", "qty": 1},
                        {"id": "m2", "name": "Vegetable Biryani", "qty": 1},
                    ]
                },
            )

        if "track" in query:
            return AgentReply(
                message="Order status: out for delivery.",
                data={"status": "out_for_delivery"},
            )

        if "order" in query:
            return AgentReply(
                message="Please review your order summary and reply with CONFIRM <code>.",
                needs_clarification=True,
            )

        return AgentReply(
            message="I can help with search, menu, cart, order, and track. What would you like?",
            needs_clarification=True,
        )
