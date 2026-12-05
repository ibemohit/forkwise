import asyncio
import contextlib
from collections.abc import Awaitable, Callable

from mcp.client.auth import OAuthClientProvider, TokenStorage
from mcp.shared.auth import AuthorizationCodeResult

from app.providers.swiggy.callback import (
    DEFAULT_TIMEOUT_SECONDS,
    OAuthCallbackListener,
    open_authorization_url,
)
from app.providers.swiggy.config import SwiggyOAuthSettings

BrowserOpener = Callable[[str], Awaitable[None]]


class SwiggyOAuthClient:
    """Wires our loopback listener into the SDK's ``OAuthClientProvider``.

    The SDK calls ``redirect_handler(url)`` first and ``callback_handler()``
    second. The redirect handler starts the listener, waits until it is bound,
    then opens the browser. The callback handler awaits the listener result.
    Discovery, PKCE, state/issuer validation, token exchange, and bearer
    injection are all left to the SDK.
    """

    def __init__(
        self,
        settings: SwiggyOAuthSettings,
        storage: TokenStorage,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        browser_opener: BrowserOpener = open_authorization_url,
    ) -> None:
        self._settings = settings
        self._storage = storage
        self._timeout = timeout
        self._browser_opener = browser_opener
        self._listener: OAuthCallbackListener | None = None
        self._task: asyncio.Task[AuthorizationCodeResult] | None = None

    def build_provider(self) -> OAuthClientProvider:
        return OAuthClientProvider(
            server_url=self._settings.server_url,
            client_metadata=self._settings.client_metadata(),
            storage=self._storage,
            redirect_handler=self.redirect_handler,
            callback_handler=self.callback_handler,
        )

    async def redirect_handler(self, authorization_url: str) -> None:
        listener = OAuthCallbackListener(
            self._settings.redirect_uri, timeout=self._timeout
        )
        self._listener = listener
        self._task = asyncio.create_task(listener.run())
        try:
            await listener.wait_ready()
            await self._browser_opener(authorization_url)
        except BaseException:
            await self._cancel_listener()
            raise

    async def callback_handler(self) -> AuthorizationCodeResult:
        task = self._task
        if task is None:
            raise RuntimeError("callback_handler called before redirect_handler")
        try:
            return await task
        finally:
            self._task = None
            self._listener = None
            if not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task

    async def _cancel_listener(self) -> None:
        task = self._task
        self._task = None
        self._listener = None
        if task is not None:
            if not task.done():
                task.cancel()
            with contextlib.suppress(BaseException):
                await task
