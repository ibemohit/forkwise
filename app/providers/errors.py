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


class InvalidProviderId(ProviderError):
    pass


class OrderRejected(ProviderError):
    pass


class OrderOutcomeUncertain(ProviderError):
    pass


class DuplicateOrder(ProviderError):
    pass
