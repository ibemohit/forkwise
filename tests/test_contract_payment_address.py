import pytest
from pydantic import ValidationError

from app.providers.errors import InvalidProviderId
from app.providers.models import (
    Address,
    AddressPage,
    Cart,
    Order,
    OrderStatus,
    validate_address_id,
)


def test_order_status_has_pending_payment_and_failed() -> None:
    assert OrderStatus.PENDING_PAYMENT.value == "pending_payment"
    assert OrderStatus.FAILED.value == "failed"


def test_order_optional_fields_default_none() -> None:
    from decimal import Decimal

    from app.providers.models import Cart, PriceBreakdown

    cart = Cart(
        provider="swiggy",
        restaurant_id="r1",
        address_id="addr1",
        lines=[],
        breakdown=PriceBreakdown(
            provider="swiggy",
            subtotal=Decimal(0),
            tax=Decimal(0),
            delivery=Decimal(0),
            other=Decimal(0),
        ),
        total=Decimal(0),
    )
    order = Order(provider="swiggy", id="o1", status=OrderStatus.PLACED, cart=cart)
    assert order.payment_method is None
    assert order.paas_id is None
    assert order.transaction_id is None


def test_cart_restaurant_name_optional() -> None:
    from decimal import Decimal

    from app.providers.models import PriceBreakdown

    cart = Cart(
        provider="swiggy",
        restaurant_id="r1",
        address_id="addr1",
        lines=[],
        breakdown=PriceBreakdown(
            provider="swiggy",
            subtotal=Decimal(0),
            tax=Decimal(0),
            delivery=Decimal(0),
            other=Decimal(0),
        ),
        total=Decimal(0),
    )
    assert cart.restaurant_name is None


def test_address_page_requires_confirmation_ranked() -> None:
    page = AddressPage(
        addresses=[],
        total=2,
        resolution_source="ranked_saved_address",
    )
    assert page.requires_address_confirmation() is True


def test_address_page_no_confirmation_single() -> None:
    page = AddressPage(
        addresses=[],
        total=1,
        resolution_source="ranked_saved_address",
    )
    assert page.requires_address_confirmation() is False


def test_address_page_no_confirmation_explicit() -> None:
    page = AddressPage(
        addresses=[],
        total=2,
        resolution_source="explicit_user_address",
    )
    assert page.requires_address_confirmation() is False


def test_address_page_no_confirmation_selected() -> None:
    page = AddressPage(
        addresses=[],
        total=2,
        resolution_source="user_selected_address",
    )
    assert page.requires_address_confirmation() is False


def test_address_page_confirmation_none() -> None:
    page = AddressPage(addresses=[], total=2, resolution_source=None)
    assert page.requires_address_confirmation() is True


def test_address_page_confirmation_empty() -> None:
    page = AddressPage(addresses=[], total=2, resolution_source="")
    assert page.requires_address_confirmation() is True


def test_address_page_confirmation_unknown() -> None:
    page = AddressPage(addresses=[], total=2, resolution_source="unknown_value")
    assert page.requires_address_confirmation() is True


def test_validate_address_id_valid() -> None:
    assert validate_address_id("addr_123") == "addr_123"


def test_validate_address_id_invalid_empty() -> None:
    with pytest.raises(InvalidProviderId):
        validate_address_id("")


def test_validate_address_id_invalid_too_long() -> None:
    with pytest.raises(InvalidProviderId):
        validate_address_id("a" * 65)


def test_validate_address_id_invalid_spaces() -> None:
    with pytest.raises(InvalidProviderId):
        validate_address_id("addr 123")


def test_validate_address_id_invalid_slashes() -> None:
    with pytest.raises(InvalidProviderId):
        validate_address_id("addr/123")


def test_validate_address_id_invalid_semicolons() -> None:
    with pytest.raises(InvalidProviderId):
        validate_address_id("addr;123")


def test_invalid_address_id_rejected() -> None:
    with pytest.raises(ValidationError):
        Address(
            provider="swiggy",
            id="bad id!",
            label="Home",
            line1="123 St",
            city="City",
            postal_code="12345",
        )


def test_valid_address_id_accepted() -> None:
    addr = Address(
        provider="swiggy",
        id="addr_123",
        label="Home",
        line1="123 St",
        city="City",
        postal_code="12345",
    )
    assert addr.id == "addr_123"
