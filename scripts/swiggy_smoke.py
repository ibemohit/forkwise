"""Swiggy MCP smoke test: OAuth + list tools + get_addresses count only."""

import argparse
import asyncio
import json
import os
import sys

from dotenv import load_dotenv

load_dotenv()

# Refuse to run if orders are enabled (env wins over .env).
if os.getenv("ORDERS_ENABLED", "").lower() in ("1", "true", "yes"):
    print("ERROR: ORDERS_ENABLED must be false for smoke test.", file=sys.stderr)
    sys.exit(1)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.providers.swiggy.client import SwiggyMCPClient
from app.providers.swiggy.config import SwiggySettings
from app.providers.swiggy.oauth import SwiggyOAuthClient
from app.providers.swiggy.storage import FileTokenStorage


def _write_json(path: str, data: object) -> None:
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


async def main(dump_tools: bool = False) -> None:
    async with asyncio.timeout(180):
        settings = SwiggySettings.from_env()
        oauth_settings = settings.to_oauth_settings()
        storage = FileTokenStorage(settings.environment)
        oauth_client = SwiggyOAuthClient(oauth_settings, storage)

        async with SwiggyMCPClient(oauth_settings, oauth_client) as client:
            tools = await asyncio.wait_for(client.caller.list_tools(), timeout=30)
            tool_names = [t.name for t in tools]
            print("Tool names:", tool_names)

            catalogue = None
            if dump_tools:
                catalogue = []
                for t in tools:
                    catalogue.append(
                        {
                            "name": t.name,
                            "description": t.description,
                            "inputSchema": t.input_schema,
                        }
                    )

            result = await asyncio.wait_for(
                client.caller.call_tool("get_addresses", {}), timeout=30
            )
            structured = result.structured
            if structured is None and result.text:
                try:
                    structured = json.loads(result.text)
                except (json.JSONDecodeError, TypeError):
                    structured = None

            # Redact: only print count and field names/types, never values.
            count = _extract_count(structured)
            print("get_addresses count:", count)

            if isinstance(structured, dict):
                field_info = {}
                for k, v in structured.items():
                    field_info[k] = _type_name(v)
                print("get_addresses field names:", field_info)

            if catalogue is not None:
                out_path = os.path.join(
                    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "docs",
                    "swiggy_tools.json",
                )
                os.makedirs(os.path.dirname(out_path), exist_ok=True)
                _write_json(out_path, catalogue)
                print(f"Wrote tool catalogue to {out_path}")
            print("Requested scope:", oauth_settings.scope)


def _extract_count(structured: object) -> int | None:
    """Extract address count with response-shape fallback."""
    if isinstance(structured, list):
        return len(structured)
    if isinstance(structured, dict):
        for key in ("addresses", "data", "items", "results"):
            val = structured.get(key)
            if isinstance(val, list):
                return len(val)
    return None


def _type_name(v: object) -> str:
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, str):
        return "str"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "float"
    if isinstance(v, list):
        return "list"
    if isinstance(v, dict):
        return "dict"
    if v is None:
        return "None"
    return type(v).__name__


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dump-tools", action="store_true")
    args = parser.parse_args()
    try:
        asyncio.run(main(dump_tools=args.dump_tools))
    except Exception as exc:  # noqa: BLE001
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)
