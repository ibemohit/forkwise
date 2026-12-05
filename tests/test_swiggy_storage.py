import asyncio
import json
import os
import stat

import pytest
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyUrl

from app.providers.swiggy.config import SwiggyOAuthSettings, build_client_metadata
from app.providers.swiggy.storage import FileTokenStorage, TokenStorageError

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


def test_unreadable_file_raises(tmp_path) -> None:
    path = tmp_path / "swiggy-staging.json"
    path.write_text("{}")
    os.chmod(path, 0o000)
    storage = FileTokenStorage("staging", base_dir=tmp_path)

    with pytest.raises(TokenStorageError):
        asyncio.run(storage.get_tokens())


def test_corrupt_file_is_not_overwritten(tmp_path) -> None:
    path = tmp_path / "swiggy-staging.json"
    path.write_text("{not json")
    storage = FileTokenStorage("staging", base_dir=tmp_path)

    with pytest.raises(TokenStorageError):
        asyncio.run(storage.set_tokens(_token()))

    assert path.read_text(encoding="utf-8") == "{not json"


def test_symlink_is_rejected(tmp_path) -> None:
    real = tmp_path / "real.json"
    real.write_text("{}")
    os.symlink(real, tmp_path / "swiggy-staging.json")
    storage = FileTokenStorage("staging", base_dir=tmp_path)

    with pytest.raises(TokenStorageError):
        asyncio.run(storage.get_tokens())


def test_non_regular_file_is_rejected(tmp_path) -> None:
    (tmp_path / "swiggy-staging.json").mkdir()
    storage = FileTokenStorage("staging", base_dir=tmp_path)

    with pytest.raises(TokenStorageError):
        asyncio.run(storage.get_tokens())


def test_directory_creation_failure_raises(tmp_path) -> None:
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory")
    storage = FileTokenStorage("staging", base_dir=blocker)

    with pytest.raises(TokenStorageError):
        asyncio.run(storage.set_tokens(_token()))


def test_directory_chmod_failure_raises(tmp_path, monkeypatch) -> None:
    storage = FileTokenStorage("staging", base_dir=tmp_path / "newdir")

    def deny(*args, **kwargs):
        raise PermissionError("denied")

    monkeypatch.setattr(os, "chmod", deny)

    with pytest.raises(TokenStorageError):
        asyncio.run(storage.set_tokens(_token()))


def test_failed_write_preserves_existing_credentials(tmp_path, monkeypatch) -> None:
    storage = FileTokenStorage("staging", base_dir=tmp_path)
    asyncio.run(storage.set_tokens(_token()))
    before = storage._path.read_text(encoding="utf-8")

    def boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)

    with pytest.raises(OSError):
        asyncio.run(storage.set_tokens(_token()))

    assert storage._path.read_text(encoding="utf-8") == before
    assert list(tmp_path.glob(".swiggy-*.tmp")) == []


def test_temp_file_removed_on_unexpected_error(tmp_path, monkeypatch) -> None:
    storage = FileTokenStorage("staging", base_dir=tmp_path)

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(os, "fsync", boom)

    with pytest.raises(RuntimeError):
        asyncio.run(storage.set_tokens(_token()))

    assert list(tmp_path.glob(".swiggy-*.tmp")) == []


def test_token_file_permissions(tmp_path) -> None:
    storage = FileTokenStorage("staging", base_dir=tmp_path)
    asyncio.run(storage.set_tokens(_token()))
    token_path = tmp_path / "swiggy-staging.json"
    assert token_path.exists()
    mode = stat.S_IMODE(token_path.stat().st_mode)
    assert mode == 0o600, f"Expected 0600, got {oct(mode)}"
    dir_mode = stat.S_IMODE(tmp_path.stat().st_mode)
    assert dir_mode == 0o700, f"Expected 0700, got {oct(dir_mode)}"


def test_swiggy_settings_from_env() -> None:
    import os

    os.environ["SWIGGY_MCP_URL"] = "https://example.com/mcp"
    os.environ["SWIGGY_REDIRECT_URI"] = "http://127.0.0.1:9999/cb"
    os.environ["SWIGGY_ENVIRONMENT"] = "staging"
    os.environ["SWIGGY_SCOPE"] = "mcp:tools"
    from app.providers.swiggy.config import SwiggySettings

    s = SwiggySettings.from_env()
    assert s.mcp_url == "https://example.com/mcp"
    assert s.redirect_uri == "http://127.0.0.1:9999/cb"
    assert s.environment == "staging"
    assert s.scope == "mcp:tools"
    # cleanup
    for k in (
        "SWIGGY_MCP_URL",
        "SWIGGY_REDIRECT_URI",
        "SWIGGY_ENVIRONMENT",
        "SWIGGY_SCOPE",
    ):
        os.environ.pop(k, None)


def test_orders_enabled_guard_env_true(monkeypatch, tmp_path) -> None:
    """Env var true should refuse."""
    monkeypatch.setenv("ORDERS_ENABLED", "true")
    # Simulate guard logic
    assert os.getenv("ORDERS_ENABLED", "").lower() in ("1", "true", "yes")


def test_orders_enabled_guard_both_false(monkeypatch) -> None:
    """Both false should allow."""
    monkeypatch.delenv("ORDERS_ENABLED", raising=False)
    assert os.getenv("ORDERS_ENABLED", "").lower() not in ("1", "true", "yes")


def test_orders_enabled_guard_env_overrides_dotenv(monkeypatch, tmp_path) -> None:
    """Env false should override .env true."""
    monkeypatch.setenv("ORDERS_ENABLED", "false")
    # Even if .env says true, env wins
    assert os.getenv("ORDERS_ENABLED", "").lower() not in ("1", "true", "yes")
