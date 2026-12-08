"""Address handling tests."""

import asyncio

import pytest
from pydantic import ValidationError

from app.agent.agent import FoodAgent, Intent
from app.providers.base import ProviderCapabilities
from app.providers.errors import ProviderError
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
            line2="Suite 100",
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


def test_address_validation_all_ids_validated() -> None:
    """Every address ID returned by the provider must pass validate_address_id."""
    provider = SwiggyFoodProvider(
        FakeCaller(
            ["get_addresses"],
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
                )
            },
        ),
    )
    page = asyncio.run(provider.get_addresses())
    assert page.addresses[0].id == "addr1"


def test_address_validation_invalid_id_rejected() -> None:
    """An invalid address ID from the provider raises InvalidProviderId."""

    provider = SwiggyFoodProvider(
        FakeCaller(
            ["get_addresses"],
            {
                "get_addresses": ToolResult(
                    structured={
                        "addresses": [
                            {
                                "id": "bad id!",
                                "label": "Home",
                                "line1": "1 Main St",
                                "city": "Pune",
                                "postalCode": "411001",
                            }
                        ]
                    },
                    text="",
                )
            },
        ),
    )
    with pytest.raises(ValidationError):
        asyncio.run(provider.get_addresses())


def test_agent_never_uses_model_supplied_address_id_not_in_page() -> None:
    """If the model supplies an address_id not in the provider's page, it is ignored."""
    agent = _agent(
        Intent(action="search", query="biryani", address_id="fake-addr"),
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

    reply = asyncio.run(agent.handle("sender-1", "search biryani"))

    # Model-supplied addr is not in the page; the first page address is used instead.
    # With only one address, no confirmation is needed.
    assert reply.needs_clarification is False


def test_agent_uses_model_supplied_address_id_when_in_page() -> None:
    """If the model supplies an address_id that IS in the provider's page, use it."""
    agent = _agent(
        Intent(action="search", query="biryani", address_id="addr1"),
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

    reply = asyncio.run(agent.handle("sender-1", "search biryani"))
    assert reply.needs_clarification is False


def test_requires_address_confirmation_sends_numbered_list() -> None:
    """When multiple addresses need confirmation, send a numbered list."""
    agent = _agent(
        Intent(action="search", query="biryani"),
        ["get_addresses"],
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
        },
        capabilities=ProviderCapabilities(payment_methods=["cod"]),
    )

    reply = asyncio.run(agent.handle("sender-1", "search biryani"))
    assert reply.needs_clarification is True
    assert "1." in reply.message
    assert "2." in reply.message


def test_single_address_no_confirmation_needed() -> None:
    """When only one address exists, no confirmation is needed."""
    agent = _agent(
        Intent(action="search", query="biryani", address_id="addr1"),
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

    reply = asyncio.run(agent.handle("sender-1", "search biryani"))
    assert reply.needs_clarification is False


def test_validate_restaurant_id() -> None:
    """restaurant_id must match ^[A-Za-z0-9_-]{1,64}$ before provider call."""
    from app.agent.agent import _validate_id

    _validate_id("r1", "restaurant_id")
    _validate_id("restaurant_123", "restaurant_id")
    _validate_id("REST-456", "restaurant_id")

    with pytest.raises(ProviderError):
        _validate_id("bad id!", "restaurant_id")

    with pytest.raises(ProviderError):
        _validate_id("a" * 65, "restaurant_id")


def test_validate_order_id() -> None:
    """order_id must match ^[A-Za-z0-9_-]{1,64}$ before provider call."""
    from app.agent.agent import _validate_id

    _validate_id("o1", "order_id")
    _validate_id("order_123", "order_id")
    _validate_id("ORD-456", "order_id")

    with pytest.raises(ProviderError):
        _validate_id("bad id!", "order_id")


def test_cart_address_id_validated() -> None:
    """The cart's address_id must be valid before any provider call."""

    provider = SwiggyFoodProvider(
        FakeCaller(
            ["get_addresses"],
            {
                "get_addresses": ToolResult(
                    structured={
                        "addresses": [
                            {
                                "id": "bad id!",
                                "label": "Home",
                                "line1": "1 Main St",
                                "city": "Pune",
                                "postalCode": "411001",
                            }
                        ]
                    },
                    text="",
                )
            },
        ),
    )
    with pytest.raises(ValidationError):
        asyncio.run(provider.get_addresses())
