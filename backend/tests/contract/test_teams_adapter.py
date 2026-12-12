from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Iterator
from dataclasses import dataclass, field

import httpx
import pytest
import respx
from authlib.jose import JsonWebKey, JsonWebToken

from core.domain.errors import OutboundLimitReached, ProviderConfigurationError, ProviderUnavailable
from core.domain.messaging import ChatUserRef, OutboundMessage
from infra.adapters.chat import teams_connection
from infra.adapters.chat.rate_limit import InMemoryRateLimiter
from infra.adapters.chat.send_cap import InMemoryDailySendCap
from infra.adapters.chat.teams import HttpTeamsClient, TeamsChatAdapter, TeamsChatWebhookMapper
from infra.adapters.chat.teams_auth import ISSUER, KEYS_URL, TeamsRequestVerifier
from infra.adapters.chat.teams_connection import (
    BOT_SCOPE,
    GRAPH_SCOPE,
    TeamsApi,
    TeamsCredentials,
    TeamsCredentialSource,
    TeamsTokenCache,
)
from infra.adapters.chat.teams_text import plain_text, quoted_reply, teams_html
from infra.adapters.directory.teams import TeamsDirectoryProvider
from tests.contract.contracts import assert_chat_contract, assert_chat_webhook_mapper_contract

APP_ID = "11111111-1111-1111-1111-111111111111"
TENANT_ID = "22222222-2222-2222-2222-222222222222"
PERSON = "33333333-3333-3333-3333-333333333333"
SERVICE_URL = "https://smba.trafficmanager.net/teams"
CONVERSATION = "a:1conversation"
TOKEN_URL = f"https://login.microsoftonline.com/{TENANT_ID}/oauth2/v2.0/token"
CREDENTIALS = TeamsCredentials(app_id=APP_ID, app_password="secret", directory_tenant_id=TENANT_ID)
ASHA = ChatUserRef(tenant_id="demo", external_id=PERSON)


def _activity(**overrides: object) -> dict[str, object]:
    return {
        "type": "message",
        "id": "1700000000001",
        "channelId": "msteams",
        "serviceUrl": f"{SERVICE_URL}/",
        "from": {"id": "29:abc", "aadObjectId": PERSON, "name": "Asha"},
        "conversation": {
            "conversationType": "personal",
            "tenantId": TENANT_ID,
            "id": CONVERSATION,
        },
        "channelData": {"tenant": {"id": TENANT_ID}},
        "text": "PROJ-1 is done",
        **overrides,
    }


def _api(scope: str = BOT_SCOPE, tokens: TeamsTokenCache | None = None) -> TeamsApi:
    return TeamsApi(
        credentials=TeamsCredentialSource(
            tenant_id="demo",
            connections=None,
            app_id=APP_ID,
            app_password="secret",
            directory_tenant_id=TENANT_ID,
        ),
        tokens=tokens or TeamsTokenCache(),
        scope=scope,
    )


def _message(text: str = "How is it going?", key: str | None = None) -> OutboundMessage:
    return OutboundMessage(
        tenant_id="demo",
        text=text,
        correlation_id="corr-1",
        metadata={"idempotency_key": key} if key else {},
    )


@dataclass
class RecordingClient:
    opened: list[str] = field(default_factory=list)
    posted: list[tuple[str, str]] = field(default_factory=list)
    app_id: str = APP_ID
    fail_next: bool = False

    async def bot_app_id(self) -> str:
        return self.app_id

    async def open_conversation(self, user_id: str) -> str:
        self.opened.append(user_id)
        return f"a:{self.app_id}:{user_id}"

    async def post_message(self, conversation_id: str, text: str) -> str:
        await asyncio.sleep(0)
        if self.fail_next:
            self.fail_next = False
            raise ProviderUnavailable("down")
        self.posted.append((conversation_id, text))
        return str(len(self.posted))


def _adapter(client: RecordingClient, **options: object) -> TeamsChatAdapter:
    return TeamsChatAdapter(
        tenant_id="demo",
        client=client,
        rate_limiter=InMemoryRateLimiter(),
        send_once_poll_seconds=0.001,
        **options,  # type: ignore[arg-type]
    )


@pytest.fixture
def microsoft() -> Iterator[respx.MockRouter]:
    with respx.mock(assert_all_called=False) as router:
        router.post(TOKEN_URL, name="token").mock(
            return_value=httpx.Response(200, json={"access_token": "token-1", "expires_in": 3600})
        )
        yield router


# --- Sending --------------------------------------------------------------------------


async def test_teams_adapter_satisfies_chat_contract() -> None:
    await assert_chat_contract(_adapter(RecordingClient()))


async def test_a_conversation_is_opened_once_per_person_and_bot() -> None:
    client = RecordingClient()
    adapter = _adapter(client)

    thread = await adapter.open_thread(ASHA)
    message_id = await adapter.send_dm(ASHA, _message())
    await adapter.send_dm(ASHA, _message())

    assert client.opened == [PERSON]
    assert message_id == f"{thread};messageid=1"

    client.app_id = "other-app"
    assert await adapter.open_thread(ASHA) != thread


async def test_a_retried_or_racing_send_posts_once_and_a_failed_one_can_retry() -> None:
    client = RecordingClient(fail_next=True)
    adapter = _adapter(client)

    with pytest.raises(ProviderUnavailable):
        await adapter.send_dm(ASHA, _message(key="k"))
    first, second = await asyncio.gather(
        adapter.send_dm(ASHA, _message(key="k")), adapter.send_dm(ASHA, _message(key="k"))
    )

    assert first == second
    assert len(client.posted) == 1


async def test_the_daily_message_limit_applies_to_teams() -> None:
    adapter = _adapter(RecordingClient(), send_cap=InMemoryDailySendCap(limit=1))

    await adapter.send_dm(ASHA, _message())
    with pytest.raises(OutboundLimitReached):
        await adapter.send_dm(ASHA, _message())


async def test_http_client_opens_a_conversation_and_posts_escaped_text(
    microsoft: respx.MockRouter,
) -> None:
    opened = microsoft.post(f"{SERVICE_URL}/v3/conversations").mock(
        return_value=httpx.Response(201, json={"id": CONVERSATION})
    )
    posted = microsoft.post(url__regex=r".*/activities$").mock(
        return_value=httpx.Response(201, json={"id": "1700"})
    )
    client = HttpTeamsClient(api=_api(), service_url=f"{SERVICE_URL}/")

    assert await client.open_conversation(PERSON) == CONVERSATION
    assert await client.post_message(CONVERSATION, "<at>all</at>\nnext") == "1700"

    body = json.loads(opened.calls.last.request.content)
    assert body["members"] == [{"id": PERSON}]
    assert body["bot"] == {"id": f"28:{APP_ID}"}
    assert body["channelData"] == {"tenant": {"id": TENANT_ID}}
    request = posted.calls.last.request
    assert request.headers["authorization"] == "Bearer token-1"
    assert request.url.raw_path == b"/teams/v3/conversations/a%3A1conversation/activities"
    assert json.loads(request.content)["text"] == "&lt;at&gt;all&lt;/at&gt;<br/>next"
    # One sign-in serves both calls.
    assert microsoft["token"].call_count == 1


async def test_http_client_waits_out_a_rate_limit(
    microsoft: respx.MockRouter, monkeypatch: pytest.MonkeyPatch
) -> None:
    waits: list[float] = []

    async def _sleep(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr(teams_connection.asyncio, "sleep", _sleep)
    microsoft.post(url__regex=r".*/activities$").mock(
        side_effect=[
            httpx.Response(429, headers={"retry-after": "2"}),
            httpx.Response(429, headers={"retry-after": "600"}),
            httpx.Response(201, json={"id": "1"}),
        ]
    )

    assert await HttpTeamsClient(api=_api()).post_message(CONVERSATION, "hi") == "1"
    assert waits == [2.0, 8.0]


async def test_a_revoked_token_is_replaced_once(microsoft: respx.MockRouter) -> None:
    microsoft["token"].mock(
        side_effect=[
            httpx.Response(200, json={"access_token": "old", "expires_in": 3600}),
            httpx.Response(200, json={"access_token": "new", "expires_in": 3600}),
        ]
    )
    posted = microsoft.post(url__regex=r".*/activities$").mock(
        side_effect=[httpx.Response(401), httpx.Response(201, json={"id": "1"})]
    )

    assert await HttpTeamsClient(api=_api()).post_message(CONVERSATION, "hi") == "1"
    assert posted.calls.last.request.headers["authorization"] == "Bearer new"


@pytest.mark.parametrize(
    ("response", "words"),
    [
        (httpx.Response(403, json={"error": {"code": "ForbiddenOperation"}}), "not installed"),
        (httpx.Response(403, json={"subCode": "MessageWritesBlocked"}), "blocked"),
        (httpx.Response(500), "HTTP 500"),
        (httpx.Response(201, text="<html>"), "as expected"),
    ],
)
async def test_http_client_says_why_a_message_did_not_go(
    microsoft: respx.MockRouter, response: httpx.Response, words: str
) -> None:
    microsoft.post(url__regex=r".*/activities$").mock(return_value=response)

    with pytest.raises(ProviderUnavailable, match=words):
        await HttpTeamsClient(api=_api()).post_message(CONVERSATION, "hi")


async def test_refused_or_missing_credentials_are_configuration_errors(
    microsoft: respx.MockRouter,
) -> None:
    microsoft["token"].mock(return_value=httpx.Response(401, json={"error": "invalid_client"}))
    with pytest.raises(ProviderConfigurationError) as refused:
        await HttpTeamsClient(api=_api()).post_message(CONVERSATION, "hi")
    assert "secret'" not in str(refused.value)

    # An app ID without its secret is not half a set-up: nothing is sent.
    missing = TeamsApi(
        credentials=TeamsCredentialSource(tenant_id="demo", connections=None, app_id=APP_ID),
        tokens=TeamsTokenCache(),
        scope=BOT_SCOPE,
    )
    with pytest.raises(ProviderConfigurationError, match="not set up"):
        await HttpTeamsClient(api=missing).post_message(CONVERSATION, "hi")
    assert "secret" not in repr(CREDENTIALS).replace("app_password", "")


async def test_tokens_are_kept_per_scope_until_shortly_before_they_expire(
    microsoft: respx.MockRouter,
) -> None:
    now = [0.0]
    tokens = TeamsTokenCache(clock=lambda: now[0])

    await tokens.get(CREDENTIALS, BOT_SCOPE)
    await tokens.get(CREDENTIALS, GRAPH_SCOPE)
    now[0] = 3200
    await tokens.get(CREDENTIALS, BOT_SCOPE)
    assert microsoft["token"].call_count == 2
    now[0] = 3400
    await tokens.get(CREDENTIALS, BOT_SCOPE)
    assert microsoft["token"].call_count == 3


# --- Text -----------------------------------------------------------------------------


def test_outbound_text_is_never_markup_and_keeps_its_lines_and_links() -> None:
    assert teams_html("a < b & **c**\n  • d") == "a &lt; b &amp; **c**<br/>\xa0\xa0• d"
    assert (
        teams_html("See https://op.example/r?a=1&b=2.")
        == 'See <a href="https://op.example/r?a=1&amp;b=2">https://op.example/r?a=1&amp;b=2</a>.'
    )


def test_inbound_text_loses_mention_tags_and_entities() -> None:
    assert plain_text("<at>OpenProgram</at> done &amp; merged\xa0") == "OpenProgram done & merged"
    assert plain_text("a < b at noon") == "a < b at noon"


def test_a_quoted_reply_is_the_id_quoted_and_only_the_persons_words() -> None:
    html = (
        '<blockquote itemscope="" itemtype="http://schema.skype.com/Reply" itemid="1699">\r\n'
        '<strong itemprop="mri" itemid="28:x">OpenProgram</strong>'
        '<p itemprop="preview">Are you blocked?</p></blockquote>\r\n'
        "<p>No, all&nbsp;good<br>PR &amp; tests done</p>"
    )
    assert quoted_reply(html) == ("1699", "No, all good\nPR & tests done")
    assert quoted_reply("<p>plain</p>") is None
    assert quoted_reply("<blockquote>typed quote</blockquote><p>x</p>") is None


# --- Receiving ------------------------------------------------------------------------


def test_teams_mapper_satisfies_the_contract() -> None:
    assert_chat_webhook_mapper_contract(TeamsChatWebhookMapper("demo"), _activity())


def test_a_direct_message_is_mapped_by_the_persons_directory_id() -> None:
    activity = _activity(**{"from": {"id": "29:abc", "aadObjectId": PERSON.upper()}})
    message = TeamsChatWebhookMapper("demo").map_webhook(activity, "corr")

    assert message is not None
    assert message.user.external_id == PERSON
    assert message.text == "PROJ-1 is done"
    assert message.thread_id == CONVERSATION
    assert message.message_id == f"{CONVERSATION};messageid=1700000000001"


async def test_quoting_a_message_answers_in_that_messages_thread() -> None:
    client = RecordingClient()
    sent = await _adapter(client).send_dm(ASHA, _message())
    conversation_id = client.posted[0][0]
    html = (
        '<blockquote itemtype="http://schema.skype.com/Reply" itemid="1">How is it?</blockquote>'
        "<p>done</p>"
    )
    message = TeamsChatWebhookMapper("demo").map_webhook(
        _activity(
            conversation={"conversationType": "personal", "id": conversation_id},
            text="How is it? done",
            attachments=[{"contentType": "text/html", "content": html}],
        ),
        "corr",
    )

    assert message is not None
    assert message.thread_id == sent
    assert message.text == "done"


@pytest.mark.parametrize(
    "overrides",
    [
        {"type": "conversationUpdate"},
        {"type": "messageUpdate"},
        {"conversation": {"conversationType": "channel", "id": "19:x"}},
        {"conversation": None},
        {"from": {"id": "29:abc"}},
        {"text": None},
        {"text": "  "},
        {"id": None},
    ],
)
def test_anything_but_a_direct_message_from_a_known_person_is_ignored(
    overrides: dict[str, object],
) -> None:
    assert TeamsChatWebhookMapper("demo").map_webhook(_activity(**overrides), "corr") is None


# --- Checking who sent it -------------------------------------------------------------


@dataclass
class Signer:
    key_id: str = "key-1"
    endorsements: tuple[str, ...] = ("msteams",)

    def __post_init__(self) -> None:
        self.key = JsonWebKey.generate_key("RSA", 2048, {"kid": self.key_id}, is_private=True)

    def public(self) -> dict[str, object]:
        return {**self.key.as_dict(), "endorsements": list(self.endorsements)}

    def header(self, **claims: object) -> str:
        payload = {
            "iss": ISSUER,
            "aud": APP_ID,
            "exp": int(time.time()) + 600,
            "nbf": int(time.time()) - 10,
            "serviceurl": f"{SERVICE_URL}/",
            **claims,
        }
        payload = {name: value for name, value in payload.items() if value is not None}
        token = JsonWebToken(["RS256"]).encode(
            {"alg": "RS256", "kid": self.key_id}, payload, self.key
        )
        return f"Bearer {token.decode()}"


SIGNER = Signer()


async def _verify(
    authorization: str | None,
    body: object = None,
    credentials: TeamsCredentials | None = CREDENTIALS,
) -> bool:
    raw = body if isinstance(body, bytes) else json.dumps(body or _activity()).encode()
    return await TeamsRequestVerifier().verify(credentials, authorization, raw)


@pytest.fixture
def keys() -> Iterator[respx.Route]:
    with respx.mock(assert_all_called=False) as router:
        yield router.get(KEYS_URL).mock(
            return_value=httpx.Response(200, json={"keys": [SIGNER.public()]})
        )


async def test_a_genuine_teams_request_is_accepted(keys: respx.Route) -> None:
    assert await _verify(SIGNER.header()) is True


@pytest.mark.parametrize(
    "claims",
    [
        {"iss": "https://evil.example"},
        {"iss": None},
        {"aud": "another-app"},
        {"aud": None},
        {"exp": int(time.time()) - 3600},
        {"exp": None},
        {"nbf": int(time.time()) + 3600},
        {"serviceurl": "https://evil.example/"},
        {"serviceurl": None},
    ],
)
async def test_a_token_with_a_wrong_or_missing_claim_is_refused(
    keys: respx.Route, claims: dict[str, object]
) -> None:
    assert await _verify(SIGNER.header(**claims)) is False


async def test_requests_not_from_our_teams_are_refused(keys: respx.Route) -> None:
    good = SIGNER.header()
    other_tenant = _activity(channelData={"tenant": {"id": "other"}})
    # Signed by someone else who claims the connector's key id.
    forged = Signer().header()
    unsigned = JsonWebToken(["none"]).encode({"alg": "none", "kid": "key-1"}, {"iss": ISSUER}, None)

    assert await _verify(None) is False
    assert await _verify("Bearer ") is False
    assert await _verify("Bearer not-a-token") is False
    assert await _verify("Bearer é.é.é") is False
    assert await _verify(good.replace("Bearer", "Basic")) is False
    assert await _verify(forged) is False
    assert await _verify(f"Bearer {unsigned.decode()}") is False
    assert await _verify(good, b"not json") is False
    assert await _verify(good, b"[]") is False
    assert await _verify(good, _activity(channelId="webchat")) is False
    assert await _verify(good, other_tenant) is False
    assert await _verify(good, credentials=None) is False


async def test_a_key_not_endorsed_for_teams_is_refused(keys: respx.Route) -> None:
    other = Signer(endorsements=("webchat",))
    keys.mock(return_value=httpx.Response(200, json={"keys": [other.public()]}))

    assert await _verify(other.header()) is False


async def test_signing_keys_are_refetched_when_they_rotate_but_not_for_every_bad_token(
    keys: respx.Route,
) -> None:
    now = [1000.0]
    verifier = TeamsRequestVerifier(clock=lambda: now[0])
    body = json.dumps(_activity()).encode()
    rotated = Signer(key_id="key-2")

    assert await verifier.verify(CREDENTIALS, SIGNER.header(), body)
    for _ in range(3):
        assert not await verifier.verify(CREDENTIALS, rotated.header(), body)
    assert keys.call_count == 1

    now[0] += 61
    keys.mock(return_value=httpx.Response(200, json={"keys": [SIGNER.public(), rotated.public()]}))
    assert await verifier.verify(CREDENTIALS, rotated.header(), body)

    # Microsoft out of reach: the keys already held still work.
    now[0] += 90_000
    keys.mock(return_value=httpx.Response(500))
    assert await verifier.verify(CREDENTIALS, rotated.header(), body)


# --- Directory ------------------------------------------------------------------------


async def test_the_directory_is_read_page_by_page(microsoft: respx.MockRouter) -> None:
    next_page = "https://graph.microsoft.com/v1.0/users?$skiptoken=x"
    microsoft.get(url__regex=r".*/users\?.*skiptoken.*").mock(
        return_value=httpx.Response(
            200,
            json={
                "value": [
                    {
                        "id": "G1",
                        "displayName": "Guest",
                        "userPrincipalName": "g_x.io#EXT#@acme.example",
                    }
                ]
            },
        )
    )
    microsoft.get(url__regex=r".*/users\?.*select.*").mock(
        return_value=httpx.Response(
            200,
            json={
                "@odata.nextLink": next_page,
                "value": [
                    {
                        "id": PERSON.upper(),
                        "displayName": "Asha Rao",
                        "mail": None,
                        "userPrincipalName": "asha@acme.example",
                        "jobTitle": "Engineer",
                        "accountEnabled": True,
                    },
                    {"id": "gone", "displayName": "Left", "accountEnabled": False},
                ],
            },
        )
    )

    asha, guest = await TeamsDirectoryProvider(api=_api(GRAPH_SCOPE)).fetch_users("demo")

    assert (asha.external_id, asha.display_name, asha.email, asha.handle, asha.title) == (
        PERSON,
        "Asha Rao",
        "asha@acme.example",
        "asha",
        "Engineer",
    )
    assert asha.source == "teams"
    assert (guest.email, guest.handle) == (None, None)


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (httpx.Response(403), ProviderConfigurationError),
        (httpx.Response(200, json={}), ProviderUnavailable),
        (
            httpx.Response(
                200, json={"value": [], "@odata.nextLink": "https://evil.example/v1.0/users"}
            ),
            ProviderUnavailable,
        ),
    ],
)
async def test_a_directory_that_cannot_be_read_in_full_is_an_error(
    microsoft: respx.MockRouter, response: httpx.Response, error: type[Exception]
) -> None:
    microsoft.get(url__regex=r"https://graph.*").mock(return_value=response)

    with pytest.raises(error):
        await TeamsDirectoryProvider(api=_api(GRAPH_SCOPE)).fetch_users("demo")
