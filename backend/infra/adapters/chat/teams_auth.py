"""Checks that an incoming Teams message really came from the Bot Connector.

Each request carries a token signed by the Bot Connector. Following Microsoft's
rules it must be issued by the connector, for our app, for the address in the
message, unexpired, and signed with a key endorsed for Teams. The message must
also come from our own Microsoft tenant, as another tenant could install a copy
of the app. Anything else is refused; there is no way to turn the check off.
"""

from __future__ import annotations

import base64
import json
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

import structlog
from authlib.jose import JoseError, JsonWebKey, JsonWebToken

from core.domain.errors import ProviderUnavailable
from infra.adapters.chat.teams_connection import (
    TeamsCredentials,
    json_object,
    send_with_retries,
)

_logger = structlog.get_logger(__name__)

ISSUER = "https://api.botframework.com"
KEYS_URL = "https://login.botframework.com/v1/.well-known/keys"
CHANNEL = "msteams"

_KEYS_MAX_AGE_SECONDS = 86_400.0
# A token with an unknown key refetches the keys (they rotate), but at most this
# often, so made-up tokens cannot make us call Microsoft for each request.
_KEYS_MIN_REFRESH_SECONDS = 60.0
_CLOCK_SKEW_SECONDS = 300


@dataclass
class TeamsRequestVerifier:
    keys_url: str = KEYS_URL
    clock: Callable[[], float] = time.monotonic
    _keys: Mapping[str, Mapping[str, object]] = field(default_factory=dict)
    _keys_read_at: float | None = field(default=None)
    _keys_tried_at: float | None = field(default=None)

    async def verify(
        self, credentials: TeamsCredentials | None, authorization: str | None, body: bytes
    ) -> bool:
        reason = await self._refusal(credentials, authorization, body)
        if reason is None:
            return True
        _logger.warning("teams_webhook_refused", reason=reason)
        return False

    async def _refusal(
        self, credentials: TeamsCredentials | None, authorization: str | None, body: bytes
    ) -> str | None:
        """Why the request is refused, as a fixed word for the log; None when it is genuine."""
        if credentials is None:
            return "not_configured"
        scheme, _, token = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            return "no_token"
        activity = _json_object(body)
        if activity is None or activity.get("channelId") != CHANNEL:
            return "not_a_teams_activity"
        key = await self._key(_key_id(token))
        if key is None:
            return "unknown_key"
        endorsements = key.get("endorsements")
        if not isinstance(endorsements, list) or CHANNEL not in endorsements:
            return "key_not_endorsed"
        try:
            claims = JsonWebToken(["RS256"]).decode(
                token.strip(),
                JsonWebKey.import_key(dict(key)),
                claims_options={
                    "iss": {"essential": True, "value": ISSUER},
                    "aud": {"essential": True, "value": credentials.app_id},
                    "exp": {"essential": True},
                },
            )
            claims.validate(leeway=_CLOCK_SKEW_SECONDS)
        except (JoseError, ValueError):
            return "invalid_token"
        # Documented as serviceUrl; the tokens themselves say serviceurl.
        service_url = claims.get("serviceurl") or claims.get("serviceUrl")
        if not service_url or _address(service_url) != _address(activity.get("serviceUrl")):
            return "service_url_mismatch"
        if _sender_tenant(activity) != credentials.directory_tenant_id.lower():
            return "other_tenant"
        return None

    async def _key(self, key_id: str | None) -> Mapping[str, object] | None:
        if key_id is None:
            return None
        now = self.clock()
        stale = self._keys_read_at is None or now - self._keys_read_at > _KEYS_MAX_AGE_SECONDS
        tried_recently = (
            self._keys_tried_at is not None
            and now - self._keys_tried_at < _KEYS_MIN_REFRESH_SECONDS
        )
        if (stale or key_id not in self._keys) and not tried_recently:
            self._keys_tried_at = now
            try:
                payload = json_object(
                    await send_with_retries("GET", self.keys_url), "the Bot Connector"
                )
            except ProviderUnavailable as error:
                # Keys already held stay good until Microsoft can be reached again.
                _logger.warning("teams_signing_keys_unavailable", error=str(error))
            else:
                self._keys = _keys_by_id(payload)
                self._keys_read_at = now
        return self._keys.get(key_id)


def _keys_by_id(payload: Mapping[str, object]) -> dict[str, Mapping[str, object]]:
    keys = payload.get("keys")
    return {
        key["kid"]: key
        for key in (keys if isinstance(keys, list) else [])
        if isinstance(key, Mapping) and isinstance(key.get("kid"), str)
    }


def _key_id(token: str) -> str | None:
    """The key a token says it is signed with; read unverified, only to pick the key."""
    head = token.strip().split(".", 1)[0]
    try:
        header = _json_object(base64.urlsafe_b64decode(head + "=" * (-len(head) % 4)))
    except ValueError:
        return None
    key_id = header.get("kid") if header is not None else None
    return key_id if isinstance(key_id, str) else None


def _json_object(body: bytes) -> Mapping[str, object] | None:
    try:
        payload = json.loads(body)
    except ValueError:
        return None
    return payload if isinstance(payload, Mapping) else None


def _address(value: object) -> str:
    return str(value or "").rstrip("/").lower()


def _sender_tenant(activity: Mapping[str, object]) -> str | None:
    channel_data = activity.get("channelData")
    tenant = channel_data.get("tenant") if isinstance(channel_data, Mapping) else None
    value = tenant.get("id") if isinstance(tenant, Mapping) else None
    if value is None:
        conversation = activity.get("conversation")
        value = conversation.get("tenantId") if isinstance(conversation, Mapping) else None
    return value.lower() if isinstance(value, str) else None
