"""The Teams app's credentials, its access tokens, and calls made with them.

One Microsoft Entra app registration serves both uses: the bot that messages
people, and reading the directory through Microsoft Graph. Its credentials come
from the tenant's connection, else from the server's settings, and always as a
whole: an app ID from one with a secret from the other would never sign in.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from urllib.parse import quote

import httpx

from core.domain.errors import ProviderConfigurationError, ProviderUnavailable
from core.ports.connections import ConnectionResolver

TEAMS_CHAT_CONNECTOR = "teams_bot"
APP_ID = "app_id"
APP_PASSWORD = "app_password"
DIRECTORY_TENANT_ID = "directory_tenant_id"

BOT_SCOPE = "https://api.botframework.com/.default"
GRAPH_SCOPE = "https://graph.microsoft.com/.default"
LOGIN_BASE_URL = "https://login.microsoftonline.com"
GRAPH_BASE_URL = "https://graph.microsoft.com/v1.0"

# Microsoft asks bots to retry these; 503 is Graph's "try again later".
_RETRY_STATUSES = frozenset({412, 429, 502, 503, 504})
# Waits stay short so a send finishes inside its send-once claim.
_MAX_RETRY_WAIT_SECONDS = 8.0
# A token is renewed this long before it expires.
_TOKEN_MARGIN_SECONDS = 300.0
_TIMEOUT_SECONDS = 10.0


@dataclass(frozen=True)
class TeamsCredentials:
    app_id: str
    app_password: str = field(repr=False)
    directory_tenant_id: str


@dataclass(frozen=True)
class TeamsCredentialSource:
    tenant_id: str
    connections: ConnectionResolver | None
    app_id: str | None = None
    app_password: str | None = field(default=None, repr=False)
    directory_tenant_id: str | None = None

    async def get(self) -> TeamsCredentials | None:
        if self.connections is not None:
            values = await self.connections.resolve(self.tenant_id, TEAMS_CHAT_CONNECTOR)
            if values is not None:
                stored = _complete(
                    values.get(APP_ID), values.get(APP_PASSWORD), values.get(DIRECTORY_TENANT_ID)
                )
                if stored is not None:
                    return stored
        return _complete(self.app_id, self.app_password, self.directory_tenant_id)

    async def require(self) -> TeamsCredentials:
        credentials = await self.get()
        if credentials is None:
            raise ProviderConfigurationError(
                "the Teams app is not set up: add its app ID, client secret and tenant ID "
                "under Admin, Integrations, or set teams_app_id, teams_app_password and "
                "teams_tenant_id in the server settings"
            )
        return credentials


@dataclass
class TeamsTokenCache:
    """Access tokens by app, secret and scope, shared by every adapter in this process."""

    login_base_url: str = LOGIN_BASE_URL
    clock: Callable[[], float] = time.monotonic
    _tokens: dict[tuple[TeamsCredentials, str], tuple[str, float]] = field(
        default_factory=dict, repr=False
    )

    async def get(self, credentials: TeamsCredentials, scope: str) -> str:
        cached = self._tokens.get((credentials, scope))
        if cached is not None and self.clock() < cached[1]:
            return cached[0]
        payload = await self._request(credentials, scope)
        token = payload.get("access_token")
        if not isinstance(token, str) or not token:
            raise ProviderUnavailable("Microsoft sign-in did not return an access token")
        lifetime = payload.get("expires_in")
        seconds = float(lifetime) if isinstance(lifetime, int | float) else 0.0
        self._tokens[(credentials, scope)] = (token, self.clock() + seconds - _TOKEN_MARGIN_SECONDS)
        return token

    def forget(self, credentials: TeamsCredentials, scope: str) -> None:
        self._tokens.pop((credentials, scope), None)

    async def _request(self, credentials: TeamsCredentials, scope: str) -> Mapping[str, object]:
        tenant = quote(credentials.directory_tenant_id, safe="")
        response = await send_with_retries(
            "POST",
            f"{self.login_base_url}/{tenant}/oauth2/v2.0/token",
            data={
                "grant_type": "client_credentials",
                "client_id": credentials.app_id,
                "client_secret": credentials.app_password,
                "scope": scope,
            },
        )
        if 400 <= response.status_code < 500 and response.status_code != 429:
            raise ProviderConfigurationError(
                "Microsoft refused the Teams app ID, client secret or tenant ID"
            )
        return json_object(response, "Microsoft sign-in")


@dataclass(frozen=True)
class TeamsApi:
    """Calls to the Bot Connector or Microsoft Graph, signed in as the Teams app."""

    credentials: TeamsCredentialSource
    tokens: TeamsTokenCache
    scope: str
    retry_attempts: int = 3
    retry_backoff_seconds: float = 0.5

    async def request(
        self, method: str, url: str, *, json: Mapping[str, object] | None = None
    ) -> httpx.Response:
        credentials = await self.credentials.require()
        response = await self._send(credentials, method, url, json)
        if response.status_code == 401:
            # A cached token can be revoked before it expires: sign in once more.
            self.tokens.forget(credentials, self.scope)
            response = await self._send(credentials, method, url, json)
        return response

    async def _send(
        self,
        credentials: TeamsCredentials,
        method: str,
        url: str,
        json: Mapping[str, object] | None,
    ) -> httpx.Response:
        token = await self.tokens.get(credentials, self.scope)
        return await send_with_retries(
            method,
            url,
            json=json,
            headers={"Authorization": f"Bearer {token}"},
            attempts=self.retry_attempts,
            backoff_seconds=self.retry_backoff_seconds,
        )


@dataclass(frozen=True)
class TeamsCredentialsReadinessProbe:
    """Ready when the app's credentials are set, here or in settings."""

    credentials: TeamsCredentialSource

    async def check(self) -> bool:
        return await self.credentials.get() is not None


async def send_with_retries(
    method: str,
    url: str,
    *,
    json: Mapping[str, object] | None = None,
    data: Mapping[str, str] | None = None,
    headers: Mapping[str, str] | None = None,
    attempts: int = 3,
    backoff_seconds: float = 0.5,
) -> httpx.Response:
    """Send a request, retrying what Microsoft asks to retry. Errors never carry the URL."""
    async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
        attempt = 1
        while True:
            try:
                response = await client.request(
                    method,
                    url,
                    json=json,
                    data=data,
                    headers=headers,
                )
            except httpx.HTTPError as error:
                raise ProviderUnavailable(
                    f"could not reach Microsoft ({type(error).__name__})"
                ) from error
            if response.status_code not in _RETRY_STATUSES or attempt >= attempts:
                return response
            await asyncio.sleep(
                _retry_wait(response.headers.get("retry-after"), backoff_seconds * attempt)
            )
            attempt += 1


def json_object(response: httpx.Response, system: str) -> Mapping[str, object]:
    if response.status_code >= 400:
        raise ProviderUnavailable(f"{system} answered with HTTP {response.status_code}")
    try:
        payload = response.json()
    except ValueError as error:
        raise ProviderUnavailable(f"{system} did not answer as expected") from error
    if not isinstance(payload, Mapping):
        raise ProviderUnavailable(f"{system} did not answer as expected")
    return payload


def _retry_wait(retry_after: str | None, fallback: float) -> float:
    try:
        wait = float(retry_after) if retry_after is not None else fallback
    except ValueError:
        # Retry-After may also be a date; the backoff is close enough.
        wait = fallback
    return min(max(wait, 0.0), _MAX_RETRY_WAIT_SECONDS)


def _complete(
    app_id: str | None, app_password: str | None, directory_tenant_id: str | None
) -> TeamsCredentials | None:
    values = [(value or "").strip() for value in (app_id, app_password, directory_tenant_id)]
    if not all(values):
        return None
    return TeamsCredentials(app_id=values[0], app_password=values[1], directory_tenant_id=values[2])
