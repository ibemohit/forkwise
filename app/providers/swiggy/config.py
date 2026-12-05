"""Swiggy MCP configuration."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv
from mcp.shared.auth import OAuthClientMetadata
from pydantic import AnyUrl

load_dotenv()

DEFAULT_SCOPE = "mcp:tools mcp:resources mcp:prompts"


def build_client_metadata(
    redirect_uri: str, scope: str = DEFAULT_SCOPE
) -> OAuthClientMetadata:
    """Build registration metadata for a public native client using PKCE.

    The grant is authorization-code only, the client authenticates with no
    secret (``token_endpoint_auth_method="none"``), and ``application_type``
    is ``"native"`` because the redirect targets a loopback listener.
    """

    return OAuthClientMetadata(
        redirect_uris=[AnyUrl(redirect_uri)],
        scope=scope,
        grant_types=["authorization_code"],
        token_endpoint_auth_method="none",
        application_type="native",
    )


@dataclass(frozen=True)
class SwiggyOAuthSettings:
    """External OAuth configuration. No endpoint URLs are hardcoded here."""

    server_url: str
    redirect_uri: str
    environment: str
    scope: str = DEFAULT_SCOPE

    def client_metadata(self) -> OAuthClientMetadata:
        return build_client_metadata(self.redirect_uri, self.scope)


@dataclass(frozen=True)
class SwiggySettings:
    """Swiggy MCP settings loaded from environment variables.

    Does not import app.config or require DATABASE_URL.
    """

    mcp_url: str
    redirect_uri: str
    environment: str = "staging"
    scope: str = DEFAULT_SCOPE

    @classmethod
    def from_env(cls) -> "SwiggySettings":
        mcp_url = os.getenv("SWIGGY_MCP_URL", "https://mcp.swiggy.com/food")
        redirect_uri = os.getenv(
            "SWIGGY_REDIRECT_URI", "http://127.0.0.1:8765/callback"
        )
        environment = os.getenv("SWIGGY_ENVIRONMENT", "staging")
        scope = os.getenv("SWIGGY_SCOPE", DEFAULT_SCOPE)
        return cls(
            mcp_url=mcp_url,
            redirect_uri=redirect_uri,
            environment=environment,
            scope=scope,
        )

    def to_oauth_settings(self) -> SwiggyOAuthSettings:
        return SwiggyOAuthSettings(
            server_url=self.mcp_url,
            redirect_uri=self.redirect_uri,
            environment=self.environment,
            scope=self.scope,
        )
