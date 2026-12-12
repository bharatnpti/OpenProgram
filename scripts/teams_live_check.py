"""Try the Teams integration against a real tenant, without the rest of OpenProgram.

    uv run python -m scripts.teams_live_check package --host <public host>
    uv run python -m scripts.teams_live_check run --to you@company.com

``package`` writes the app to upload to Teams. ``run`` uses the same adapter,
signature check and directory reader as the product: it signs in, finds the
person, sends them a message and waits for their replies on
127.0.0.1:8787/webhooks/chat/teams, which the public tunnel points at. It uses
no database and changes nothing in OpenProgram. Credentials are read from
``.env.teams``, which git ignores, and are never printed.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import uvicorn
from dotenv import dotenv_values
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from core.domain.errors import ProviderUnavailable
from core.domain.messaging import ChatUserRef, InboundMessage, OutboundMessage
from infra.adapters.chat.rate_limit import InMemoryRateLimiter
from infra.adapters.chat.teams import (
    DEFAULT_SERVICE_URL,
    HttpTeamsClient,
    TeamsChatAdapter,
    TeamsChatWebhookMapper,
)
from infra.adapters.chat.teams_auth import TeamsRequestVerifier
from infra.adapters.chat.teams_connection import (
    BOT_SCOPE,
    GRAPH_SCOPE,
    TeamsApi,
    TeamsCredentialSource,
    TeamsTokenCache,
)
from infra.adapters.directory.teams import TeamsDirectoryProvider

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env.teams"
PATH = "/webhooks/chat/teams"
TENANT = "teams-live-check"

STEPS = (
    ("directory", "Directory read through Microsoft Graph"),
    ("sent", "Message delivered to Teams"),
    ("plain", "Signed reply received"),
    ("quoted", "Quoted reply matched to the message it quotes"),
)


@dataclass
class LiveCheck:
    credentials: TeamsCredentialSource
    service_url: str = DEFAULT_SERVICE_URL
    passed: set[str] = field(default_factory=set)
    sent_ids: set[str] = field(default_factory=set)
    finished: asyncio.Event = field(default_factory=asyncio.Event)
    verifier: TeamsRequestVerifier = field(default_factory=TeamsRequestVerifier)

    def __post_init__(self) -> None:
        tokens = TeamsTokenCache()
        self.directory = TeamsDirectoryProvider(
            api=TeamsApi(credentials=self.credentials, tokens=tokens, scope=GRAPH_SCOPE)
        )
        self.chat = TeamsChatAdapter(
            tenant_id=TENANT,
            client=HttpTeamsClient(
                api=TeamsApi(credentials=self.credentials, tokens=tokens, scope=BOT_SCOPE),
                service_url=self.service_url,
            ),
            rate_limiter=InMemoryRateLimiter(),
        )

    def app(self) -> Starlette:
        return Starlette(routes=[Route(PATH, self.receive, methods=["POST"])])

    async def receive(self, request: Request) -> JSONResponse:
        body = await request.body()
        genuine = await self.verifier.verify(
            await self.credentials.get(), request.headers.get("authorization"), body
        )
        if not genuine:
            return JSONResponse({"detail": "invalid webhook signature"}, status_code=401)
        payload = json.loads(body)
        message = TeamsChatWebhookMapper(TENANT).map_webhook(payload, "live-check")
        if message is None:
            print(f"  .. a genuine Teams event that is not a reply: {payload.get('type')}")
            return JSONResponse({"status": "ignored"})
        # Teams expects an answer within seconds; what we say back can wait.
        self._answering = asyncio.create_task(self.read(message, payload))
        return JSONResponse({"status": "accepted"})

    async def read(self, message: InboundMessage, payload: Mapping[str, object]) -> None:
        print(f'\nReply received: "{message.text}"')
        if message.thread_id in self.sent_ids:
            self.mark("quoted")
            words = "Got your quoted reply, and I know which message it answers. All done, thanks!"
        elif "messageid=" in message.thread_id or "blockquote" in json.dumps(payload):
            print("  !! It quotes a message, but not one this check sent. What Teams sent:")
            print(json.dumps(_shape(payload), indent=2))
            words = "I saw a quote but could not match it to my message."
        else:
            self.mark("plain")
            words = (
                "Got your reply.\nNow hover over this message, choose Reply, and answer it, "
                "so I can check quoted replies."
            )
        await self.send(message.user, words)
        if {"plain", "quoted"} <= self.passed:
            self.finished.set()

    async def send(self, user: ChatUserRef, text: str) -> None:
        try:
            message = OutboundMessage(tenant_id=TENANT, text=text, correlation_id="live-check")
            self.sent_ids.add(await self.chat.send_dm(user, message))
        except ProviderUnavailable as error:
            print(f"  !! Not sent: {error}")
            return
        self.mark("sent")

    async def find(self, wanted: str) -> ChatUserRef | None:
        try:
            people = await self.directory.fetch_users(TENANT)
        except ProviderUnavailable as error:
            print(f"  !! Directory: {error}")
            return None
        self.mark("directory")
        print(f"  .. {len(people)} people in the directory")
        matches = [p for p in people if wanted.lower() in {(p.email or "").lower(), p.external_id}]
        if len(matches) != 1:
            print(f"  !! Nobody, or more than one person, has the address {wanted}")
            return None
        return ChatUserRef(
            tenant_id=TENANT,
            external_id=matches[0].external_id,
            display_name=matches[0].display_name,
        )

    def mark(self, step: str) -> None:
        if step not in self.passed:
            self.passed.add(step)
            print(f"  OK {dict(STEPS)[step]}")


async def check_public_url(url: str) -> bool:
    """Whether the public address reaches this process: an unsigned request must get our 401."""
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(url.rstrip("/") + PATH, json={})
    except httpx.HTTPError as error:
        print(f"  !! {url} cannot be reached ({type(error).__name__})")
        return False
    if response.status_code != 401:
        print(f"  !! {url} answered {response.status_code}, so it does not lead here")
        return False
    print("  OK The public address leads here, and an unsigned request is refused")
    return True


async def run(check: LiveCheck, *, to: str | None, public_url: str | None, port: int) -> int:
    server = uvicorn.Server(
        uvicorn.Config(check.app(), host="127.0.0.1", port=port, log_level="warning")
    )
    serving = asyncio.create_task(server.serve())
    while not server.started:
        if serving.done():
            return 1
        await asyncio.sleep(0.05)
    print(f"Listening on 127.0.0.1:{port}{PATH}")
    if public_url:
        await check_public_url(public_url)
    if to:
        person = await check.find(to)
        if person is not None:
            await check.send(
                person,
                "Hello from OpenProgram.\nThis is the second line of a connection test, with a "
                "link: https://example.com/?a=1&b=2\nPlease answer with any short message.",
            )
    print("\nWaiting for replies in Teams. Anyone can also write to the bot first. Ctrl+C stops.")
    finished = asyncio.create_task(check.finished.wait())
    await asyncio.wait({finished, serving}, return_when=asyncio.FIRST_COMPLETED)
    finished.cancel()
    server.should_exit = True
    await serving
    print("\nResult")
    for step, label in STEPS:
        print(f"  {'PASS' if step in check.passed else 'not seen'}: {label}")
    return 0 if check.finished.is_set() else 1


def package(app_id: str, host: str, out: Path) -> None:
    source = ROOT / "infra" / "teams"
    manifest = (source / "manifest.json").read_text()
    manifest = manifest.replace("REPLACE-WITH-APP-ID", app_id)
    manifest = manifest.replace("REPLACE-WITH-YOUR-HOST", host)
    json.loads(manifest)
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", manifest)
        for icon in ("color.png", "outline.png"):
            archive.write(source / icon, icon)
    print(f"Wrote {out}. Upload it in Teams.")


def _shape(value: object) -> object:
    """A payload with its words left out, safe to share when asking for help."""
    if isinstance(value, Mapping):
        return {str(key): _shape(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_shape(item) for item in value]
    if isinstance(value, str) and "<blockquote" in value:
        # How Teams marks a quote is what matters here: the tags stay, the words go.
        return re.sub(r">[^<]+<", ">...<", f">{value}<")[1:-1]
    return f"<{type(value).__name__}>"


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    pack = commands.add_parser("package", help="write the app to upload to Teams")
    pack.add_argument("--host", default="example.com", help="shown as the developer's website")
    pack.add_argument("--out", type=Path, default=ROOT / "build" / "openprogram-teams.zip")
    live = commands.add_parser("run", help="send a message and wait for the replies")
    live.add_argument("--to", help="the email address of the person to message")
    live.add_argument("--public-url", help="the tunnel's https address, to check it leads here")
    live.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()

    values = dotenv_values(ENV_FILE)
    names = ("OPENPROGRAM_TEAMS_APP_ID", "OPENPROGRAM_TEAMS_TENANT_ID")
    secret = "OPENPROGRAM_TEAMS_APP_PASSWORD"
    needed = names[:1] if args.command == "package" else (*names, secret)
    missing = [name for name in needed if not values.get(name)]
    if missing:
        print(f"Fill in {', '.join(missing)} in {ENV_FILE.name} first.")
        return 2
    if args.command == "package":
        package(values[names[0]] or "", args.host, args.out)
        return 0
    check = LiveCheck(
        credentials=TeamsCredentialSource(
            tenant_id=TENANT,
            connections=None,
            app_id=values[names[0]],
            app_password=values[secret],
            directory_tenant_id=values[names[1]],
        ),
        service_url=values.get("OPENPROGRAM_TEAMS_SERVICE_URL") or DEFAULT_SERVICE_URL,
    )
    try:
        return asyncio.run(run(check, to=args.to, public_url=args.public_url, port=args.port))
    except KeyboardInterrupt:
        return 1


if __name__ == "__main__":
    sys.exit(main())
