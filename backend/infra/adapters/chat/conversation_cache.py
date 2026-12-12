"""Remembers the direct-message conversation opened with each person."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from opentelemetry import trace
from redis.asyncio import Redis

_tracer = trace.get_tracer("openprogram.adapters.chat.conversation_cache")


class ConversationCache(Protocol):
    async def get(self, user_id: str) -> str | None: ...

    async def put(self, user_id: str, channel_id: str) -> None: ...


@dataclass
class InMemoryConversationCache:
    _threads: dict[str, str] = field(default_factory=dict)

    async def get(self, user_id: str) -> str | None:
        with _tracer.start_as_current_span("chat.conversation_cache.memory.get"):
            return self._threads.get(user_id)

    async def put(self, user_id: str, channel_id: str) -> None:
        with _tracer.start_as_current_span("chat.conversation_cache.memory.put"):
            self._threads[user_id] = channel_id


@dataclass(frozen=True)
class RedisConversationCache:
    tenant_id: str
    client: Redis
    provider: str = "slack"

    async def get(self, user_id: str) -> str | None:
        with _tracer.start_as_current_span("chat.conversation_cache.redis.get"):
            value = await self.client.get(self._key(user_id))
            return value if isinstance(value, str) and value else None

    async def put(self, user_id: str, channel_id: str) -> None:
        with _tracer.start_as_current_span("chat.conversation_cache.redis.put"):
            await self.client.set(self._key(user_id), channel_id)

    def _key(self, user_id: str) -> str:
        return f"openprogram:{self.provider}:conversation:{self.tenant_id}:{user_id}"
