"""Microsoft Teams direct messages, over the Bot Connector REST API.

A person is their Microsoft Entra object ID everywhere: the directory reads it
from Microsoft Graph, a conversation is opened with it, and an incoming message
carries it, so one id links all three.

Message ids are unique only within a conversation, so past this adapter an id
is the conversation's id and the message's together. A message that quotes one
of ours gets that message's id as its ``thread_id``, the way a thread reply
does in chats that have threads; any other message has the conversation's id.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol, cast
from urllib.parse import quote

import httpx
from opentelemetry import trace

from core.domain.errors import ProviderConfigurationError, ProviderUnavailable
from core.domain.messaging import ChatUserRef, InboundMessage, OutboundMessage
from infra.adapters.chat.conversation_cache import (
    ConversationCache,
    InMemoryConversationCache,
)
from infra.adapters.chat.rate_limit import RateLimiter
from infra.adapters.chat.send_cap import DailySendCap, InMemoryDailySendCap
from infra.adapters.chat.send_once import (
    InMemorySendOnceStore,
    SendOnceStore,
    idempotency_key,
    post_once,
)
from infra.adapters.chat.teams_connection import TeamsApi, json_object
from infra.adapters.chat.teams_text import plain_text, quoted_reply, teams_html

_tracer = trace.get_tracer("openprogram.adapters.chat.teams")

DEFAULT_SERVICE_URL = "https://smba.trafficmanager.net/teams"


class TeamsClient(Protocol):
    async def bot_app_id(self) -> str: ...

    async def open_conversation(self, user_id: str) -> str: ...

    async def post_message(self, conversation_id: str, text: str) -> str: ...


@dataclass(frozen=True)
class HttpTeamsClient:
    """The Bot Connector calls a direct message needs.

    Messages go to the configured service address, never to the ``serviceUrl``
    of an incoming message, so nothing received can redirect the app's token.
    """

    api: TeamsApi
    service_url: str = DEFAULT_SERVICE_URL

    async def bot_app_id(self) -> str:
        return (await self.api.credentials.require()).app_id

    async def open_conversation(self, user_id: str) -> str:
        with _tracer.start_as_current_span("teams.http.open_conversation"):
            credentials = await self.api.credentials.require()
            payload = await self._post(
                "/v3/conversations",
                {
                    "bot": {"id": f"28:{credentials.app_id}"},
                    "isGroup": False,
                    "members": [{"id": user_id}],
                    "tenantId": credentials.directory_tenant_id,
                    "channelData": {"tenant": {"id": credentials.directory_tenant_id}},
                },
            )
            return _required_id(payload)

    async def post_message(self, conversation_id: str, text: str) -> str:
        with _tracer.start_as_current_span("teams.http.post_message"):
            payload = await self._post(
                f"/v3/conversations/{quote(conversation_id, safe='')}/activities",
                {"type": "message", "textFormat": "xml", "text": teams_html(text)},
            )
            return _required_id(payload)

    async def _post(self, path: str, body: Mapping[str, object]) -> Mapping[str, object]:
        response = await self.api.request(
            "POST", f"{self.service_url.rstrip('/')}{path}", json=body
        )
        if response.status_code == 401:
            raise ProviderConfigurationError("Teams does not accept the app as a bot")
        if response.status_code == 403:
            raise ProviderUnavailable(_forbidden(response))
        return json_object(response, "Teams")


@dataclass
class TeamsChatAdapter:
    tenant_id: str
    client: TeamsClient
    rate_limiter: RateLimiter
    conversation_cache: ConversationCache = field(default_factory=InMemoryConversationCache)
    send_once_store: SendOnceStore = field(default_factory=InMemorySendOnceStore)
    # Daily DMs per recipient (send_cap.py); the default has no limit.
    send_cap: DailySendCap = field(default_factory=InMemoryDailySendCap)
    # As in the Slack adapter: how long to wait for a send in flight with the same key.
    send_once_wait_seconds: float = 35.0
    send_once_poll_seconds: float = 0.25

    async def send_dm(self, user: ChatUserRef, message: OutboundMessage) -> str:
        with _tracer.start_as_current_span("teams.send_dm"):
            return await post_once(
                self.send_once_store,
                self.tenant_id,
                idempotency_key(message),
                lambda: self._post(user, message),
                wait_seconds=self.send_once_wait_seconds,
                poll_seconds=self.send_once_poll_seconds,
            )

    async def open_thread(self, user: ChatUserRef) -> str:
        with _tracer.start_as_current_span("teams.open_thread"):
            # Microsoft asks for a conversation to be created once and kept, and
            # a conversation belongs to one bot: a new app opens its own.
            cache_key = f"{await self.client.bot_app_id()}:{user.external_id}"
            conversation_id = await self.conversation_cache.get(cache_key)
            if conversation_id is None:
                await self.rate_limiter.acquire(f"chat-open:{self.tenant_id}:{user.external_id}")
                conversation_id = await self.client.open_conversation(user.external_id)
                await self.conversation_cache.put(cache_key, conversation_id)
            return conversation_id

    async def fetch_reply(self, thread_id: str) -> InboundMessage | None:
        # A bot cannot read a conversation's history; replies come to the webhook.
        del thread_id
        return None

    async def _post(self, user: ChatUserRef, message: OutboundMessage) -> str:
        await self.rate_limiter.acquire(f"chat:{self.tenant_id}:{user.external_id}")
        await self.send_cap.take(self.tenant_id, user.external_id)
        conversation_id = await self.open_thread(user)
        activity_id = await self.client.post_message(conversation_id, message.text)
        return message_ref(conversation_id, activity_id)


@dataclass(frozen=True)
class TeamsChatWebhookMapper:
    tenant_id: str

    def map_webhook(
        self, payload: Mapping[str, object], correlation_id: str
    ) -> InboundMessage | None:
        with _tracer.start_as_current_span("teams.webhook.map"):
            # Edits, reactions and installs are other activity types, and only a
            # direct message is a reply: a channel mention is not for us.
            if payload.get("type") != "message":
                return None
            conversation = _mapping(payload, "conversation")
            if conversation.get("conversationType") != "personal":
                return None
            user_id = _string(_mapping(payload, "from"), "aadObjectId")
            conversation_id = _string(conversation, "id")
            activity_id = _string(payload, "id")
            if user_id is None or conversation_id is None or activity_id is None:
                return None
            text, quoted_id = _words(payload)
            if not text:
                return None
            return InboundMessage(
                tenant_id=self.tenant_id,
                user=ChatUserRef(tenant_id=self.tenant_id, external_id=user_id.lower()),
                text=text,
                thread_id=(
                    message_ref(conversation_id, quoted_id) if quoted_id else conversation_id
                ),
                message_id=message_ref(conversation_id, activity_id),
                correlation_id=correlation_id,
                received_at=datetime.now(tz=UTC),
                metadata={"source": "teams"},
            )


def message_ref(conversation_id: str, activity_id: str) -> str:
    """A message's id across all conversations, written the way Teams itself does."""
    return f"{conversation_id};messageid={activity_id}"


def _words(payload: Mapping[str, object]) -> tuple[str, str | None]:
    """What the person wrote, and the id of the message they quoted, if any."""
    attachments = payload.get("attachments")
    for attachment in attachments if isinstance(attachments, list) else []:
        if not isinstance(attachment, Mapping) or attachment.get("contentType") != "text/html":
            continue
        html = attachment.get("content")
        reply = quoted_reply(html) if isinstance(html, str) else None
        if reply is not None:
            return reply[1], reply[0]
    return plain_text(_string(payload, "text") or ""), None


def _forbidden(response: httpx.Response) -> str:
    if "MessageWritesBlocked" in response.text:
        return "this person has blocked or removed the Teams app"
    return "the Teams app is not installed for this person"


def _required_id(payload: Mapping[str, object]) -> str:
    value = _string(payload, "id")
    if value is None:
        raise ProviderUnavailable("Teams did not return an id")
    return value


def _mapping(payload: Mapping[str, object], key: str) -> Mapping[str, object]:
    value = payload.get(key)
    return cast(Mapping[str, object], value) if isinstance(value, Mapping) else {}


def _string(payload: Mapping[str, object], key: str) -> str | None:
    value = payload.get(key)
    return value if isinstance(value, str) and value else None
