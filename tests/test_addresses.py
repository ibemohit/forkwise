"""Address selection tests."""

import asyncio

from app.agent.agent import FoodAgent, Intent
from app.providers.base import ProviderCapabilities
from app.providers.models import Address, AddressPage
from app.providers.swiggy.client import ToolResult
from app.providers.swiggy.provider import SwiggyFoodProvider
from tests.test_swiggy_provider import FakeCaller


class FakeInterpreter:
    def __init__(self, intent):
        self._intent = intent

    async def interpret(self, text):
        return self._intent


def _agent(intent, tools, responses, capabilities=None):
    provider = SwiggyFoodProvider(FakeCaller(tools, responses), capabilities)
    return FoodAgent(provider, FakeInterpreter(intent))


MULTIPLE_ADDRESSES_PAGE = AddressPage(
    addresses=[
        Address(
            provider="swiggy",
            id="addr1",
            label="Home",
            line1="1 Main St",
            city="Pune",
            postal_code="411001",
        ),
        Address(
            provider="swiggy",
            id="addr2",
            label="Office",
            line1="2 Office Rd",
            city="Pune",
            postal_code="411002",
        ),
    ],
    total=2,
    resolution_source="ranked_saved_address",
)

SINGLE_ADDRESS_PAGE = AddressPage(
    addresses=[
        Address(
            provider="swiggy",
            id="addr1",
            label="Home",
            line1="1 Main St",
            city="Pune",
            postal_code="411001",
        )
    ],
    total=1,
    resolution_source="explicit_user_address",
)


def test_address_selection_user_replies_1() -> None:
    """User replies with '1' to select the first address from the stored page."""
    agent = _agent(
        Intent(action="search", query="biryani"),
        ["get_addresses", "search_restaurants"],
        {
            "get_addresses": ToolResult(
                structured={
                    "addresses": [
                        {
                            "id": "addr1",
                            "label": "Home",
                            "line1": "1 Main St",
                            "city": "Pune",
                            "postalCode": "411001",
                        },
                        {
                            "id": "addr2",
                            "label": "Office",
                            "line1": "2 Office Rd",
                            "city": "Pune",
                            "postalCode": "411002",
                        },
                    ]
                },
                text="",
            ),
            "search_restaurants": ToolResult(structured={"restaurants": []}, text=""),
        },
        capabilities=ProviderCapabilities(payment_methods=["cod"]),
    )

    # First search: address confirmation required, store page, ask user
    reply = asyncio.run(agent.handle("sender-1", "search biryani"))
    assert reply.needs_clarification is True
    assert "1." in reply.message
    assert "2." in reply.message

    # User replies with "1" - handled by CODE before model
    reply2 = asyncio.run(agent.handle("sender-1", "1"))
    assert reply2.needs_clarification is False
    assert "Home" in reply2.message

    # Now search uses the stored selection
    reply3 = asyncio.run(agent.handle("sender-1", "search biryani"))
    assert reply3.needs_clarification is False


def test_address_selection_user_replies_out_of_range() -> None:
    """User replies with a number out of range gets an error."""
    _agent(
        Intent(action="search", query="biryani"),
        ["get_addresses", "search_restaurants"],
        {
            "get_addresses": ToolResult(
                structured={
                    "addresses": [
                        {
                            "id": "addr1",
                            "label": "Home",
                            "line1": "1 Main St",
                            "city": "Pune",
                            "postalCode": "411001",
                        }
                    ]
                },
                text="",
            ),
            "search_restaurants": ToolResult(structured={"restaurants": []}, text=""),
        },
        capabilities=ProviderCapabilities(payment_methods=["cod"]),
    )

    # First search: only one address, no confirmation needed
    # To test out-of-range, we need multiple addresses
    agent2 = _agent(
        Intent(action="search", query="biryani"),
        ["get_addresses", "search_restaurants"],
        {
            "get_addresses": ToolResult(
                structured={
                    "addresses": [
                        {
                            "id": "addr1",
                            "label": "Home",
                            "line1": "1 Main St",
                            "city": "Pune",
                            "postalCode": "411001",
                        },
                        {
                            "id": "addr2",
                            "label": "Office",
                            "line1": "2 Office Rd",
                            "city": "Pune",
                            "postalCode": "411002",
                        },
                    ]
                },
                text="",
            ),
            "search_restaurants": ToolResult(structured={"restaurants": []}, text=""),
        },
        capabilities=ProviderCapabilities(payment_methods=["cod"]),
    )

    asyncio.run(agent2.handle("sender-2", "search biryani"))
    reply = asyncio.run(agent2.handle("sender-2", "5"))
    assert reply.needs_clarification is True
    assert "1-2" in reply.message


def test_address_selection_user_replies_text() -> None:
    """User replies with text instead of a number gets clarification."""
    agent = _agent(
        Intent(action="search", query="biryani"),
        ["get_addresses", "search_restaurants"],
        {
            "get_addresses": ToolResult(
                structured={
                    "addresses": [
                        {
                            "id": "addr1",
                            "label": "Home",
                            "line1": "1 Main St",
                            "city": "Pune",
                            "postalCode": "411001",
                        },
                        {
                            "id": "addr2",
                            "label": "Office",
                            "line1": "2 Office Rd",
                            "city": "Pune",
                            "postalCode": "411002",
                        },
                    ]
                },
                text="",
            ),
            "search_restaurants": ToolResult(structured={"restaurants": []}, text=""),
        },
        capabilities=ProviderCapabilities(payment_methods=["cod"]),
    )

    asyncio.run(agent.handle("sender-3", "search biryani"))
    reply = asyncio.run(agent.handle("sender-3", "hello"))
    assert reply.needs_clarification is True


def test_another_sender_cannot_use_address_selection() -> None:
    """Another sender cannot use a different sender's stored address selection."""
    agent = _agent(
        Intent(action="search", query="biryani"),
        ["get_addresses", "search_restaurants"],
        {
            "get_addresses": ToolResult(
                structured={
                    "addresses": [
                        {
                            "id": "addr1",
                            "label": "Home",
                            "line1": "1 Main St",
                            "city": "Pune",
                            "postalCode": "411001",
                        },
                        {
                            "id": "addr2",
                            "label": "Office",
                            "line1": "2 Office Rd",
                            "city": "Pune",
                            "postalCode": "411002",
                        },
                    ]
                },
                text="",
            ),
            "search_restaurants": ToolResult(structured={"restaurants": []}, text=""),
        },
        capabilities=ProviderCapabilities(payment_methods=["cod"]),
    )

    asyncio.run(agent.handle("sender-4", "search biryani"))
    # Sender-5 tries to use sender-4's selection - should not work
    reply = asyncio.run(agent.handle("sender-5", "1"))
    assert reply.needs_clarification is True


def test_model_supplied_address_id_ignored_when_confirmation_required() -> None:
    """Model returns a REAL address id but agent still asks when confirmation required."""
    agent = _agent(
        Intent(action="search", query="biryani", address_id="addr2"),
        ["get_addresses", "search_restaurants"],
        {
            "get_addresses": ToolResult(
                structured={
                    "addresses": [
                        {
                            "id": "addr1",
                            "label": "Home",
                            "line1": "1 Main St",
                            "city": "Pune",
                            "postalCode": "411001",
                        },
                        {
                            "id": "addr2",
                            "label": "Office",
                            "line1": "2 Office Rd",
                            "city": "Pune",
                            "postalCode": "411002",
                        },
                    ]
                },
                text="",
            ),
            "search_restaurants": ToolResult(structured={"restaurants": []}, text=""),
        },
        capabilities=ProviderCapabilities(payment_methods=["cod"]),
    )

    reply = asyncio.run(agent.handle("sender-6", "search biryani"))

    # Model supplied addr2 which IS in the page, but requires_address_confirmation
    # is True (multiple addresses, ranked source), so agent should ask
    assert reply.needs_clarification is True
    assert "select an address" in reply.message.lower()
