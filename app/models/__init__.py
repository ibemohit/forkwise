# Import all models to register them with Base.metadata
from app.models import (
    addresses,  # noqa: F401
    analytics,  # noqa: F401
    budget,  # noqa: F401
    carts,  # noqa: F401
    conversations,  # noqa: F401
    identity,  # noqa: F401
    nutrition,  # noqa: F401
    orders,  # noqa: F401
    provider_catalog,  # noqa: F401
    provider_oauth,  # noqa: F401
)
from app.models.base import Base

__all__ = ["Base"]
