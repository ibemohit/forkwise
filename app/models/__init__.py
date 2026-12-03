from app.models.base import Base

# Import all models to register them with Base.metadata
from app.models import (
    identity,      # noqa: F401
    addresses,     # noqa: F401
    provider_oauth,  # noqa: F401
    conversations,  # noqa: F401
    provider_catalog,  # noqa: F401
    carts,         # noqa: F401
    orders,        # noqa: F401
    budget,        # noqa: F401
    nutrition,     # noqa: F401
    analytics,     # noqa: F401
)

__all__ = ["Base"]