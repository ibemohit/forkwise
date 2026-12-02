from dataclasses import dataclass

from mcp.shared.auth import OAuthClientMetadata
from pydantic import AnyUrl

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
