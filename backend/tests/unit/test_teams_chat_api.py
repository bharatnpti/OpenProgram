"""Teams from end to end: a check-in or request goes out and the reply comes back in."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterator, Mapping

import httpx
import pytest
import respx
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.main import create_app
from config.settings import Settings
from core.application.person_names import without_member_ids
from core.domain.connections import ConnectionValues
from core.domain.cross_person import CrossPersonRequestResolution, CrossPersonRequestStatus
from core.domain.status import CrossPersonMention
from infra.adapters import catalog
from infra.adapters.chat.teams import TeamsChatAdapter
from infra.adapters.chat.teams_auth import KEYS_URL
from infra.adapters.directory.teams import TeamsDirectoryProvider
from infra.registry import ServiceRegistry
from tests.contract.test_teams_adapter import APP_ID, SIGNER, TENANT_ID, TOKEN_URL, _activity

ASHA = "33333333-3333-3333-3333-333333333333"
LIAM = "44444444-4444-4444-4444-444444444444"


class _Teams:
    """The Bot Connector: one conversation per person, message ids counted up."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def open(self, request: httpx.Request) -> httpx.Response:
        (member,) = json.loads(request.content)["members"]
        return httpx.Response(201, json={"id": f"a:{member['id']}"})

    def post(self, request: httpx.Request) -> httpx.Response:
        conversation = request.url.path.split("/")[-2]
        self.sent.append((conversation, json.loads(request.content)["text"]))
        return httpx.Response(201, json={"id": str(len(self.sent))})


@pytest.fixture
def teams() -> Iterator[_Teams]:
    service = _Teams()
    with respx.mock(assert_all_called=False, assert_all_mocked=True) as router:
        router.route(host="testserver").pass_through()
        router.post(TOKEN_URL).mock(
            return_value=httpx.Response(200, json={"access_token": "t", "expires_in": 3600})
        )
        router.post(url__regex=r".*/activities$").mock(side_effect=service.post)
        router.post(url__regex=r".*/v3/conversations$").mock(side_effect=service.open)
        router.get(KEYS_URL).mock(
            return_value=httpx.Response(200, json={"keys": [SIGNER.public()]})
        )
        yield service


def _teams_settings(settings: Settings, **overrides: object) -> Settings:
    return settings.model_copy(
        update={
            "chat_provider": "teams",
            "directory_provider": "teams",
            "issue_tracker_provider": "fake",
            "llm_provider": "fake",
            "teams_app_id": APP_ID,
            "teams_app_password": "secret",
            "teams_tenant_id": TENANT_ID,
            **overrides,
        }
    )


def _reply(person: str, text: str, *, quoting: str | None = None) -> dict[str, object]:
    activity = _activity(
        **{
            "from": {"id": "29:x", "aadObjectId": person},
            "conversation": {"conversationType": "personal", "id": f"a:{person}"},
        },
        text=text,
    )
    if quoting is not None:
        html = (
            f'<blockquote itemtype="http://schema.skype.com/Reply" itemid="{quoting}">'
            f"<p>the question</p></blockquote><p>{text}</p>"
        )
        activity["text"] = f"the question {text}"
        activity["attachments"] = [{"contentType": "text/html", "content": html}]
    return activity


def _start_checkin(app: FastAPI, person: str, correlation_id: str) -> None:
    asyncio.run(
        app.state.registry.status_collector().start_checkin(
            tenant_id="demo",
            developer_id=f"dev-{person[:4]}",
            developer_name="Asha Rao",
            chat_external_id=person,
            correlation_id=correlation_id,
        )
    )


@pytest.mark.parametrize("quoting", [None, "1"])
def test_a_checkin_is_asked_and_answered_in_teams(
    settings: Settings, teams: _Teams, quoting: str | None
) -> None:
    app = create_app(settings=_teams_settings(settings))
    with TestClient(app) as client:
        _start_checkin(app, ASHA, "teams-corr")
        response = client.post(
            "/webhooks/chat/teams",
            json=_reply(ASHA, "Finished the importer; no blockers.", quoting=quoting),
        )
        checkin = asyncio.run(
            app.state.registry.status_repository().checkin_by_correlation("demo", "teams-corr")
        )

    assert teams.sent[0][0] == f"a:{ASHA}"
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "processed"
    assert checkin is not None
    assert checkin.replied_at is not None


def test_quoting_a_request_answers_it_and_leaves_the_checkin_waiting(
    settings: Settings, teams: _Teams
) -> None:
    app = create_app(settings=_teams_settings(settings))
    with TestClient(app) as client:
        _start_checkin(app, LIAM, "teams-open")
        (request,) = asyncio.run(
            app.state.registry.cross_person_request_service().record_from_checkin(
                tenant_id="demo",
                requester_id="dev-asha",
                requester_chat_ref=ASHA,
                source_correlation_id="teams-source",
                resolutions=[
                    CrossPersonRequestResolution(
                        mention=CrossPersonMention(
                            raw_name="Liam", kind="review", note="API schema review"
                        ),
                        status=CrossPersonRequestStatus.OPEN,
                        counterpart_id=LIAM,
                        counterpart_display_name="Liam",
                    )
                ],
            )
        )
        question = len(teams.sent)
        response = client.post(
            "/webhooks/chat/teams", json=_reply(LIAM, "on it", quoting=str(question))
        )
        stored = asyncio.run(
            app.state.registry.cross_person_request_repository().get("demo", request.id)
        )
        checkin = asyncio.run(
            app.state.registry.status_repository().checkin_by_correlation("demo", "teams-open")
        )

    assert response.json()["status"] == "acknowledged"
    assert stored.status is CrossPersonRequestStatus.ACKNOWLEDGED
    assert checkin.replied_at is None


class _NoConnections:
    async def resolve(self, tenant_id: str, connector: str) -> ConnectionValues | None:
        del tenant_id, connector
        return None


async def test_a_container_accepts_only_requests_teams_signed(
    settings: Settings, teams: _Teams
) -> None:
    del teams
    registry = ServiceRegistry(_teams_settings(settings, runtime_mode="container"))
    registry._connection_resolver = _NoConnections()  # type: ignore[assignment]
    body = json.dumps(_activity()).encode()
    signed: Mapping[str, str] = {"authorization": SIGNER.header()}

    assert await registry.chat_webhook_signature_valid("teams", signed, body)
    assert not await registry.chat_webhook_signature_valid("teams", {}, body)
    # Another provider's path never gets the request read another way.
    assert not await registry.chat_webhook_signature_valid("slack", signed, body)
    assert not await registry.chat_webhook_signature_valid("mock_slack", {}, body)


class _StoredTeamsConnection:
    def __init__(self, **values: str) -> None:
        self.values = values

    async def resolve(self, tenant_id: str, connector: str) -> ConnectionValues | None:
        del tenant_id
        return (
            ConnectionValues(connector=connector, values=self.values)
            if connector == "teams_bot"
            else None
        )


async def test_console_credentials_win_over_settings_but_are_never_mixed_with_them(
    settings: Settings,
) -> None:
    configured = _teams_settings(settings)
    stored = _StoredTeamsConnection(app_id="a", app_password="b", directory_tenant_id="c")
    partial = _StoredTeamsConnection(app_id="a")

    console = await catalog.teams_credentials(configured, stored).get()
    fallback = await catalog.teams_credentials(configured, partial).get()

    assert console is not None and console.app_id == "a"
    assert fallback is not None and fallback.app_id == APP_ID


def test_the_registry_builds_teams_and_reports_its_readiness(settings: Settings) -> None:
    registry = ServiceRegistry(_teams_settings(settings))
    assert isinstance(registry.chat_provider(), TeamsChatAdapter)

    container = _teams_settings(settings, runtime_mode="container")
    provider = catalog.build_directory_provider(container, _NoConnections())
    assert isinstance(provider, TeamsDirectoryProvider)
    assert catalog.effective_directory_provider(container) == "teams"


@pytest.mark.parametrize(("password", "healthy"), [("secret", True), (None, False)])
async def test_readiness_needs_the_teams_credentials(
    settings: Settings, password: str | None, healthy: bool
) -> None:
    probes = catalog.build_readiness_probes(
        _teams_settings(
            settings,
            runtime_mode="container",
            workflow_provider="fake",
            teams_app_password=password,
        ),
        lambda: None,  # type: ignore[arg-type, return-value]
        lambda: None,  # type: ignore[arg-type, return-value]
    )
    assert await probes["teams_provider"].check() is healthy
    assert await probes["slack_provider"].check() is True


def test_a_teams_person_id_left_in_stored_text_is_not_shown() -> None:
    assert without_member_ids(f"risks flagged on {ASHA}", {ASHA: "Asha"}) == "risks flagged on Asha"
    assert without_member_ids(f"waiting on {LIAM}", {}) == "waiting on a team member"
    link = f"https://op.example/r/{LIAM}"
    assert without_member_ids(link, {}) == link
