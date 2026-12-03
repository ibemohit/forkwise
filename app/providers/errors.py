class ProviderError(Exception):
    pass


class OrdersDisabled(ProviderError):
    pass


class ProviderAuthRequired(ProviderError):
    pass


class CapabilityNotSupported(ProviderError):
    pass


class RestaurantClosed(ProviderError):
    pass


class MinimumOrderNotMet(ProviderError):
    pass


class CartLimitExceeded(ProviderError):
    pass


class OrderRejected(ProviderError):
    """Definitive rejection: the order was NOT placed.

    Safe to correct the problem and retry. Never used for transport failures.
    """


class OrderOutcomeUncertain(ProviderError):
    """The order may or may not have been placed.

    Do NOT retry automatically. Check ``get_orders``/``track_order`` first.
    """


class DuplicateOrder(ProviderError):
    """An identical submission was made too recently.

    Check order history before submitting again.
    """
