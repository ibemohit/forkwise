import json
import os
import re
import stat
import tempfile
from pathlib import Path

from mcp.client.auth import TokenStorage
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

_ENVIRONMENT_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")

_DIRECTORY_MODE = 0o700
_FILE_MODE = 0o600


class TokenStorageError(Exception):
    """Raised when credentials cannot be read or written safely.

    The message never contains credential contents.
    """


class FileTokenStorage(TokenStorage):
    """Persist OAuth tokens and client information on the local filesystem.

    Credentials live in a single environment-specific JSON file outside the
    repository. The file holds two independent objects, ``tokens`` and
    ``client_info``, so a restart can restore both halves of the session.

    Concurrency: writes are atomic (``os.replace``) so a reader never sees a
    partial file, but there is no cross-process lock. Two simultaneous writers
    are last-writer-wins: one update may be lost, never corrupted. This is
    acceptable for a single-user local developer tool; add an advisory lock if
    multiple processes ever share one environment file.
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
        raw = self._load(allow_corrupt=True).get("tokens")
        if raw is None:
            return None
        try:
            return OAuthToken.model_validate(raw)
        except (ValueError, TypeError):
            return None

    async def set_tokens(self, tokens: OAuthToken) -> None:
        self._write({"tokens": tokens.model_dump(mode="json")})

    async def get_client_info(self) -> OAuthClientInformationFull | None:
        raw = self._load(allow_corrupt=True).get("client_info")
        if raw is None:
            return None
        try:
            return OAuthClientInformationFull.model_validate(raw)
        except (ValueError, TypeError):
            return None

    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        self._write({"client_info": client_info.model_dump(mode="json")})

    def _load(self, *, allow_corrupt: bool) -> dict:
        """Read the credential file.

        A genuinely missing file yields ``{}``. Malformed JSON yields ``{}``
        only when ``allow_corrupt`` is set (readers); writers refuse so they
        never clobber an existing file they cannot parse. Permission errors,
        symlinks, non-regular files, and other filesystem failures always
        raise :class:`TokenStorageError`.
        """

        self._ensure_safe_target()
        try:
            with self._path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        except FileNotFoundError:
            return {}
        except json.JSONDecodeError as exc:
            if allow_corrupt:
                return {}
            raise TokenStorageError("credential file is not valid JSON") from exc
        except OSError as exc:
            raise TokenStorageError("credential file could not be read") from exc

        if not isinstance(data, dict):
            if allow_corrupt:
                return {}
            raise TokenStorageError("credential file has an unexpected structure")
        return data

    def _write(self, updates: dict) -> None:
        data = self._load(allow_corrupt=False)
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
        except BaseException:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise

    def _ensure_safe_target(self) -> None:
        try:
            info = self._path.lstat()
        except FileNotFoundError:
            return
        except OSError as exc:
            raise TokenStorageError("credential file could not be inspected") from exc
        if stat.S_ISLNK(info.st_mode):
            raise TokenStorageError("credential file is a symbolic link")
        if not stat.S_ISREG(info.st_mode):
            raise TokenStorageError("credential file is not a regular file")

    def _ensure_directory(self) -> None:
        try:
            self._base_dir.mkdir(parents=True, exist_ok=True, mode=_DIRECTORY_MODE)
        except OSError as exc:
            raise TokenStorageError(
                "credential directory could not be created"
            ) from exc
        try:
            os.chmod(self._base_dir, _DIRECTORY_MODE)
        except OSError as exc:
            raise TokenStorageError(
                "credential directory permissions could not be set"
            ) from exc
