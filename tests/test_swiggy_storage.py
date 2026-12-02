import asyncio
import json
import stat

import pytest
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyUrl

from app.providers.swiggy.config import SwiggyOAuthSettings, build_client_metadata
from app.providers.swiggy.storage import FileTokenStorage

REDIRECT_URI = "http://127.0.0.1:8765/callback"


def _token() -> OAuthToken:
    return OAuthToken(
        access_token="synthetic-access-token",
        expires_in=432000,
        scope="mcp:tools",
    )


def _client_info() -> OAuthClientInformationFull:
    return OAuthClientInformationFull(
        client_id="synthetic-client-id",
        redirect_uris=[AnyUrl(REDIRECT_URI)],
    )


def test_missing_file_returns_none(tmp_path) -> None:
    storage = FileTokenStorage("staging", base_dir=tmp_path)

    assert asyncio.run(storage.get_tokens()) is None
    assert asyncio.run(storage.get_client_info()) is None


def test_token_roundtrip(tmp_path) -> None:
    storage = FileTokenStorage("staging", base_dir=tmp_path)
    token = _token()

    asyncio.run(storage.set_tokens(token))
    restored = asyncio.run(storage.get_tokens())

    assert restored == token


def test_client_info_roundtrip(tmp_path) -> None:
    storage = FileTokenStorage("staging", base_dir=tmp_path)
    client_info = _client_info()

    asyncio.run(storage.set_client_info(client_info))
    restored = asyncio.run(storage.get_client_info())

    assert restored == client_info


def test_tokens_and_client_info_coexist(tmp_path) -> None:
    storage = FileTokenStorage("staging", base_dir=tmp_path)
    token = _token()
    client_info = _client_info()

    asyncio.run(storage.set_tokens(token))
    asyncio.run(storage.set_client_info(client_info))

    assert asyncio.run(storage.get_tokens()) == token
    assert asyncio.run(storage.get_client_info()) == client_info


def test_malformed_json_returns_none(tmp_path) -> None:
    storage = FileTokenStorage("staging", base_dir=tmp_path)
    (tmp_path / "swiggy-staging.json").write_text("{not valid json")

    assert asyncio.run(storage.get_tokens()) is None
    assert asyncio.run(storage.get_client_info()) is None


def test_environments_are_isolated(tmp_path) -> None:
    staging = FileTokenStorage("staging", base_dir=tmp_path)
    production = FileTokenStorage("production", base_dir=tmp_path)

    asyncio.run(staging.set_tokens(_token()))

    assert asyncio.run(staging.get_tokens()) is not None
    assert asyncio.run(production.get_tokens()) is None


def test_invalid_environment_rejected(tmp_path) -> None:
    with pytest.raises(ValueError):
        FileTokenStorage("../production", base_dir=tmp_path)


def test_permissions_are_restrictive(tmp_path) -> None:
    storage = FileTokenStorage("staging", base_dir=tmp_path)

    asyncio.run(storage.set_tokens(_token()))

    file_mode = stat.S_IMODE(storage._path.stat().st_mode)
    directory_mode = stat.S_IMODE(tmp_path.stat().st_mode)
    assert file_mode == 0o600
    assert directory_mode == 0o700


def test_client_metadata_is_public_pkce_native(tmp_path) -> None:
    metadata = build_client_metadata(REDIRECT_URI)

    assert metadata.grant_types == ["authorization_code"]
    assert metadata.token_endpoint_auth_method == "none"
    assert metadata.application_type == "native"
    assert metadata.response_types == ["code"]
    assert str(metadata.redirect_uris[0]) == REDIRECT_URI


def test_settings_build_metadata_without_hardcoded_urls() -> None:
    settings = SwiggyOAuthSettings(
        server_url="https://example.test/food",
        redirect_uri=REDIRECT_URI,
        environment="staging",
    )

    metadata = settings.client_metadata()

    assert str(metadata.redirect_uris[0]) == REDIRECT_URI
    assert metadata.scope == "mcp:tools mcp:resources mcp:prompts"


def test_written_file_is_valid_json(tmp_path) -> None:
    storage = FileTokenStorage("staging", base_dir=tmp_path)

    asyncio.run(storage.set_tokens(_token()))

    payload = json.loads(storage._path.read_text(encoding="utf-8"))
    assert "tokens" in payload
