"""Swiggy MCP smoke test: OAuth + list tools + get_addresses count only."""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Refuse to run if orders are enabled.
if os.getenv("ORDERS_ENABLED", "").lower() in ("1", "true", "yes"):
    print("ERROR: ORDERS_ENABLED must be false for smoke test.", file=sys.stderr)
    sys.exit(1)

from app.providers.swiggy.client import SwiggyMCPClient
from app.providers.swiggy.config import SwiggySettings
from app.providers.swiggy.oauth import SwiggyOAuthClient
from app.providers.swiggy.storage import FileTokenStorage


async def main() -> None:
    settings = SwiggySettings.from_env()
    oauth_settings = settings.to_oauth_settings()
    storage = FileTokenStorage(settings.environment)
    oauth_client = SwiggyOAuthClient(oauth_settings, storage)

    async with SwiggyMCPClient(oauth_settings, oauth_client) as client:
        tools = await client.caller.list_tools()
        tool_names = [t.name for t in tools]
        print("Tool names:", tool_names)

        result = await client.caller.call_tool("get_addresses", {})
        structured = result.structured
        # Redact: only print count, never addresses.
        count = None
        if isinstance(structured, dict):
            for key in ("addresses", "data", "items"):
                if isinstance(structured.get(key), list):
                    count = len(structured[key])
                    break
        if count is None and isinstance(structured, list):
            count = len(structured)
        print("get_addresses count:", count)
        print(
            "get_addresses field names:",
            list(structured.keys())
            if isinstance(structured, dict)
            else type(structured).__name__,
        )


if __name__ == "__main__":
    asyncio.run(main())
