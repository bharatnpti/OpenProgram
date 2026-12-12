# Microsoft Teams setup

For organisations that use Teams instead of Slack. OpenProgram asks each person
for their check-in in a Teams direct message, reads the reply, and imports the
member directory from Microsoft Entra. Day reports to a Teams *channel* are
separate: they use the channel webhook ("Microsoft Teams" under Admin,
Integrations), and work whichever chat service you use.

One server uses one chat service, chosen by `OPENPROGRAM_CHAT_PROVIDER`: `slack`
(the default) or `teams`. The member directory follows it, so leave
`OPENPROGRAM_DIRECTORY_PROVIDER` blank. The server refuses to start with one on
Teams and the other on Slack, as members would carry ids the chat service does
not know. Restart the API and the worker after changing it.

## What you need

- A **public HTTPS address** for the API. Teams delivers replies only by calling
  it; there is no equivalent of Slack's Socket Mode. For local work, use a
  tunnel, or the simulator (`OPENPROGRAM_CHAT_PROVIDER=mock_slack`).
- Someone who may register apps in Microsoft Entra, grant admin consent, create
  an Azure Bot, and upload an app in the Teams admin center.

## 1. Register the app (Microsoft Entra)

1. **App registrations → New registration**, *Accounts in this organizational
   directory only*. Note the **Application (client) ID** and the **Directory
   (tenant) ID**.
2. **Certificates & secrets → New client secret.** Copy its *value* (not its id);
   it is shown once. Note when it expires: check-ins stop when it does.
3. **API permissions → Microsoft Graph → Application permissions →**
   `User.Read.All`, then **Grant admin consent**. It reads names, email
   addresses and job titles. Nothing is written.

## 2. Create the bot (Azure)

1. Create an **Azure Bot**. Type of app: *Single Tenant*; use the existing app
   registration, with its app ID and tenant ID.
2. **Configuration → Messaging endpoint:**
   `https://<api-host>/webhooks/chat/teams`
3. **Channels → Microsoft Teams:** add it.

## 3. Install it for everyone (Teams)

1. In [`infra/teams/manifest.json`](../../infra/teams/manifest.json), put your app
   ID in both `id` and `bots[0].botId`, and your own address in the three
   developer URLs. Raise `version` whenever you upload a change.
2. Zip `manifest.json`, `color.png` and `outline.png` together, at the top level
   of the zip.
3. **Teams admin center → Teams apps → Manage apps → Upload new app**, allow it,
   then add it under **Setup policies → Installed apps** for everyone who gets
   check-ins.

A bot can only message people who have it installed. Policies can take a day to
reach everyone.

## 4. Configure OpenProgram

On the API and the worker:

```bash
OPENPROGRAM_CHAT_PROVIDER=teams
OPENPROGRAM_TEAMS_APP_ID=<application (client) id>
OPENPROGRAM_TEAMS_APP_PASSWORD=<client secret value>
OPENPROGRAM_TEAMS_TENANT_ID=<directory (tenant) id>
```

The three credentials can be set in the console instead, under **Admin,
Integrations, Microsoft Teams chat**. A complete set there wins over the
environment; the two are never mixed. **Test connection** signs in and reads the
directory. It cannot check the messaging endpoint or whether the app is
installed for people.

US GCC also needs
`OPENPROGRAM_TEAMS_SERVICE_URL=https://smba.infra.gcc.teams.microsoft.com/teams`.
GCC High and DoD sign in through other Microsoft addresses and are not supported.

Allow outbound HTTPS to `login.microsoftonline.com`, `login.botframework.com`,
`graph.microsoft.com` and `smba.trafficmanager.net`. Put a rate-based WAF rule on
`/webhooks/*`.

**Verify:** `GET /ready` reports `"teams_provider": true` (the credentials are
set; it does not call Microsoft). Run a directory sync, add yourself as a member,
send a check-in and answer it.

## Try it before switching over

`scripts/teams_live_check.py` runs the real adapter against your tenant without
the database, the worker or any member data. Put the three credentials in
`.env.teams` (ignored by git), then:

```bash
uv run python -m scripts.teams_live_check package
```

Upload `build/openprogram-teams.zip` in Teams, for yourself only. Point a tunnel
at port 8787 and set the bot's messaging endpoint to
`https://<tunnel>/webhooks/chat/teams`, then:

```bash
uv run python -m scripts.teams_live_check run --to you@company.com --public-url https://<tunnel>
```

To tunnel to a whole local OpenProgram, use `scripts.qa_org.webhook_gate` as in
[real-integrations.md](real-integrations.md), never port 8000 itself.

## How replies are matched

- A plain message answers the person's open check-in.
- Direct messages in Teams have no threads, so **quoting a message** (Reply on
  it) stands in for a thread reply. Someone with both an open check-in and a
  teammate's request should quote the request to answer it; a plain message goes
  to the check-in. With no check-in open, a plain message answers the one open
  request.
- Edits, reactions and channel mentions are ignored. So are messages with only a
  picture or a file.

## Security

Every request to the endpoint must carry a token signed by Microsoft's Bot
Connector, for your app, for the address in the message, from your own Microsoft
tenant. Anything else gets 401 and logs `teams_webhook_refused` with a `reason`.
Messages are always sent to the configured service address, never to an address
taken from an incoming message.

## When it does not work

| Symptom | Cause | Fix |
|---|---|---|
| Send fails: `not installed for this person` | The setup policy has not reached them | Check **Setup policies**; wait or install it for them |
| Send fails: `blocked or removed the Teams app` | The person did that | Ask them to unblock or add it again |
| `Microsoft refused the Teams app ID, client secret or tenant ID` | Wrong or expired secret | Create a new secret and save it |
| `Teams does not accept the app as a bot` | No Azure Bot uses this app ID | Step 2, with the same app registration |
| Directory sync: `may not read the directory` | Permission or consent missing | Step 1.3 |
| Replies do nothing, nothing in the log | Teams cannot reach the endpoint | Check the messaging endpoint and that it is public |
| `teams_webhook_refused` `other_tenant` | Message from another organisation, or a domain name set as the tenant ID | Use the tenant ID, a GUID |
| `teams_webhook_refused` `invalid_token` | App ID differs from the bot's, or the server clock is wrong | Compare the app IDs; sync the clock |

## Moving a tenant from Slack to Teams

Members are keyed by their id in the chat service, and an id already linked is
never overwritten. After switching, run a directory sync and set each member's
chat id again under Admin, Directory. Open check-ins do not carry over.
