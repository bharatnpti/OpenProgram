"""The organisation's people, read from Microsoft Entra through Microsoft Graph."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from core.domain.directory import DirectoryUser
from core.domain.errors import ProviderConfigurationError, ProviderUnavailable
from infra.adapters.chat.teams_connection import GRAPH_BASE_URL, TeamsApi, json_object

_FIELDS = "id,displayName,mail,userPrincipalName,jobTitle,accountEnabled"


@dataclass(frozen=True)
class TeamsDirectoryProvider:
    api: TeamsApi
    base_url: str = GRAPH_BASE_URL

    async def fetch_users(self, tenant_id: str) -> list[DirectoryUser]:
        synced_at = datetime.now(tz=UTC)
        users: list[DirectoryUser] = []
        url: str | None = f"{self.base_url}/users?$select={_FIELDS}&$top=999"
        while url is not None:
            page = await self._page(url)
            items = page.get("value")
            # A page without a list would end the sync early and mark everyone
            # left out as gone, so it is an error rather than an empty page.
            if not isinstance(items, list):
                raise ProviderUnavailable("Microsoft Graph did not return a list of people")
            for item in items:
                user = _map_user(tenant_id, item, synced_at)
                if user is not None:
                    users.append(user)
            url = self._next_page(page)
        return users

    async def _page(self, url: str) -> Mapping[str, object]:
        response = await self.api.request("GET", url)
        if response.status_code in {401, 403}:
            raise ProviderConfigurationError(
                "the Teams app may not read the directory: grant it the Microsoft Graph "
                "application permission User.Read.All, with admin consent"
            )
        return json_object(response, "Microsoft Graph")

    def _next_page(self, page: Mapping[str, object]) -> str | None:
        link = page.get("@odata.nextLink")
        if not isinstance(link, str) or not link:
            return None
        # The app's token goes with the request, so only to Graph itself.
        if not link.startswith(f"{self.base_url}/"):
            raise ProviderUnavailable("Microsoft Graph returned an unexpected next page")
        return link


def _map_user(tenant_id: str, payload: object, synced_at: datetime) -> DirectoryUser | None:
    if not isinstance(payload, Mapping) or payload.get("accountEnabled") is False:
        return None
    external_id = _string(payload, "id")
    if external_id is None:
        return None
    external_id = external_id.lower()
    principal_name = _string(payload, "userPrincipalName")
    if principal_name is not None and "#EXT#" in principal_name:
        # A guest's principal name is made up by Entra; it is no address.
        principal_name = None
    email = _string(payload, "mail") or principal_name
    return DirectoryUser(
        tenant_id=tenant_id,
        external_id=external_id,
        display_name=_string(payload, "displayName") or email or external_id,
        email=email,
        handle=principal_name.split("@", 1)[0] if principal_name else None,
        title=_string(payload, "jobTitle"),
        source="teams",
        synced_at=synced_at,
        metadata={"entra_object_id": external_id},
    )


def _string(payload: Mapping[str, object], key: str) -> str | None:
    value = payload.get(key)
    return value.strip() if isinstance(value, str) and value.strip() else None
