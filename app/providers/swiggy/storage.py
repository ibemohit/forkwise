import json
import os
import re
import tempfile
from pathlib import Path

from mcp.client.auth import TokenStorage
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

_ENVIRONMENT_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")

_DIRECTORY_MODE = 0o700
_FILE_MODE = 0o600


class FileTokenStorage(TokenStorage):
    """Persist OAuth tokens and client information on the local filesystem.

    Credentials live in a single environment-specific JSON file outside the
    repository. The file holds two independent objects, ``tokens`` and
    ``client_info``, so a restart can restore both halves of the session.
    """

    def __init__(self, environment: str, base_dir: Path | None = None) -> None:
        if not _ENVIRONMENT_PATTERN.match(environment):
            raise ValueError(
                "environment may only contain letters, digits, '-' and '_'"
            )
        self._environment = environment
        self._base_dir = base_dir or Path.home() / ".config" / "forkwise"
        self._path = self._base_dir / f"swiggy-{environment}.json"

    async def get_tokens(self) -> OAuthToken | None:
        raw = self._read().get("tokens")
        if raw is None:
            return None
        try:
            return OAuthToken.model_validate(raw)
        except (ValueError, TypeError):
            return None

    async def set_tokens(self, tokens: OAuthToken) -> None:
        self._write({"tokens": tokens.model_dump(mode="json")})

    async def get_client_info(self) -> OAuthClientInformationFull | None:
        raw = self._read().get("client_info")
        if raw is None:
            return None
        try:
            return OAuthClientInformationFull.model_validate(raw)
        except (ValueError, TypeError):
            return None

    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        self._write({"client_info": client_info.model_dump(mode="json")})

    def _read(self) -> dict:
        try:
            with self._path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (FileNotFoundError, json.JSONDecodeError, OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _write(self, updates: dict) -> None:
        data = self._read()
        data.update(updates)
        self._ensure_directory()
        descriptor, temporary = tempfile.mkstemp(
            dir=str(self._base_dir), prefix=".swiggy-", suffix=".tmp"
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump(data, handle)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(temporary, _FILE_MODE)
            os.replace(temporary, self._path)
        except OSError:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise

    def _ensure_directory(self) -> None:
        self._base_dir.mkdir(parents=True, exist_ok=True, mode=_DIRECTORY_MODE)
        try:
            os.chmod(self._base_dir, _DIRECTORY_MODE)
        except OSError:
            pass
