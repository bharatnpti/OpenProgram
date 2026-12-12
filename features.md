# OpenProgram Features and Business Requirements

## 1. Product Summary

OpenProgram is an agentic program-management system for continuously collecting, reconciling, rolling up, and presenting delivery status across software organizations.

The application replaces manual status chasing and meeting-driven reporting with:

- a graph-backed source of truth for programs, projects, workstreams, pods, developers, and tasks;
- proactive developer check-ins through chat;
- read-only ingestion from delivery systems such as Jira, GitHub, and GitLab, with live calendar availability checks;
- an opt-in, audited write-back of issue state that is off by default;
- deterministic RAG rollups from developer/task level to pod, workstream, project, program, and portfolio level;
- signal-derived risk and drift findings, scheduled narrative briefs, and questions answered from the graph;
- a role-specific console for developers, scrum masters, product owners, managers, executives, and admins;
- runtime configuration screens for the organization hierarchy, check-in schedules, and data-source status.

## 2. Business Goals

- Reduce manual status collection across teams and programs.
- Prevent silence from being interpreted as healthy progress.
- Give each persona a view that maps directly to their daily decisions.
- Make rollups explainable by linking high-level red/amber status back to source developers, tasks, blockers, or facts.
- Keep the platform provider-neutral so chat, issue tracker, VCS, calendar, workflow, LLM, and persistence providers can be swapped through adapters.
- Support both local/demo operation with fake providers and container/runtime operation with real services.

## 3. Primary Personas

| Persona | Business Need | Application Support |
|---|---|---|
| Developer | Know current focus, blockers, tasks, and check-in expectations. | Today with the check-in to confirm or correct, focus list, tasks, requests waiting on them, and where their status rolls up; proactive chat check-ins; own check-in schedule (days and time zone). |
| Scrum Master | Track team check-in completeness and active blockers. | Today with pod selector, check-in board, and blocker aging; Delivery pod panels with tasks and rollup reasons; Signals; Coordination; Reports, sending and setting up the day reports of the projects their pods work on. |
| Product Owner | Track project progress, task health, and delivery risk indicators. | Today with project selector, progress ring, task breakdown, and a needs-your-attention list; Delivery project and workstream panels; Signals; Coordination. |
| Manager | Review team/program health across multiple delivery layers. | Portfolio Today (verdict, momentum, executive brief, heat, top signals); Delivery at every level, including pod check-ins, blockers, and tasks; Signals; Coordination and Ask the graph; Reports, sending and setting up every day report. |
| Executive | View portfolio health at a glance without raw developer-message access. | The same portfolio Today as the manager; Delivery program, project, and workstream panels, but not pod check-ins or blockers; Signals; Coordination and Ask the graph. |
| Admin | Configure hierarchy, members, links, assignments, check-ins, the systems OpenProgram connects to, delivery stages, and workflow dispatch. | Admin screen (Entities, Links, Directory, Check-ins, Integrations, Data sources, Delivery stages, Gates, Escalation, Branding), config APIs, directory sync/import, workflow dispatch and ops APIs; Reports like a manager. |

## 4. Current Implemented Feature Set

### 4.1 Graph of Truth

**Business requirement:** The system shall maintain a single canonical graph of delivery entities so status can be rolled up and drilled down consistently.

Functional requirements:

- The system shall model programs, projects, workstreams, pods, developers, tasks, work items, repos, and sprints as graph nodes.
- The system shall model hierarchy and assignment relationships with typed edges such as `CONTAINS`, `ASSIGNED_TO`, and `DEPENDS_ON`.
- The system shall support drill paths from program to project, pod, developer, and task, and through a workstream where one is in use.
- The system shall treat pods as the one grouping a tenant must set up, and workstreams as optional: a project may contain workstreams, a workstream contains tasks and work items, and pods are assigned to the workstreams they serve.
- A workstream shall be in use on a day when it contains a task or work item on that day. An empty workstream is not in use, whatever pods, repos, or owner it has.
- The system shall record a workstream's type, phase, owner, TPM, scrum master, and target date.
- The system shall support matrixed relationships, including pods linked to multiple projects, pods serving several workstreams, and developers linked through pod membership.
- The system shall store source facts as append-only evidence with timestamps, source identifiers, entity references, payloads, and correlation IDs.
- The system shall expose directory views for configured programs, projects, workstreams, and pods, including relationship IDs, latest rollup status where available, and the names of the people a node refers to, such as a workstream's owner, TPM, and scrum master.
- Directory views shall list only the workstreams in use and name only those in each node's workstream IDs. A direct read of one workstream shall still return an empty one, marked as not in use. The config API shall keep listing every workstream.

### 4.2 Runtime Configuration Management

**Business requirement:** Admins shall configure the business hierarchy at runtime instead of depending on hardcoded seed data.

Functional requirements:

- Admins shall create, view, update, and delete programs.
- Admins shall create, view, update, and delete projects.
- Admins shall create, view, update, and delete workstreams, empty or not. The console shall mark workstreams as optional, and no setup step, empty state, or warning shall ask an admin to create one.
- Admins shall create, view, update, and delete pods.
- Admins shall create, view, update, and delete members/developers.
- Admins shall link and unlink projects to programs.
- Admins shall link and unlink pods to projects.
- Admins shall link and unlink workstreams to projects, pods to workstreams, and tasks to workstreams.
- Admins shall link and unlink members to pods with a role-in-pod label.
- Admins shall assign and unassign tasks to members.
- Every link an admin makes shall hold from that day, and unlinking or deleting shall end it that day, never erase it. A deleted program, project, workstream, pod, member, or task shall be gone from the admin screens and from every view of that day or later, and still be there, with its links, for a view or report of an earlier day. Linking again shall start a new link that day, so the days in between stay unlinked. A link stored without a start day (seeded or synced) shall hold on every earlier day.
- Admins shall create work items (directly, or from a branch or pull request), record work-item transitions, and link work items to workstreams through the config API.
- Admins shall search synced directory users.
- Admins shall add selected directory users as configured members.
- Admins shall trigger directory sync and see synced/deactivated counts through API responses.
- Admins shall set each member's identity links (chat, issue-tracker, and VCS IDs), fill missing chat IDs and issue-tracker emails from the directory without overwriting what an admin set, and see how many members have no chat ID.
- Admins shall set a pod's escalation contacts (scrum master and manager) by picking members, the pod's own members listed first, instead of typing chat IDs.
- Admins shall set each member's write-back consent, and the admin screen shall say whether write-back is switched on for the tenant (see 4.24).
- Admins shall upload the tenant's logo and remove it again. A logo shall be a PNG, JPEG or WebP image of at most 256 KB, judged by the file's own bytes rather than its declared type; SVG shall be refused because it can carry script. A tenant shall have at most one logo, and the console shall record who replaced it last. Every signed-in person of the tenant may read the logo; only an admin may change it.
- The admin screen shall group this work into Entities, Links, Directory, Check-ins, Integrations, Data sources, Delivery stages, Gates, Escalation, and Branding tabs. Day reports are not admin work; they live on the Reports page (see 4.27).
- The system shall reject invalid configuration mutations such as duplicate links, self-links, wrong node kinds, missing references, and conflicting IDs.

### 4.3 Check-In Preference Management

**Business requirement:** Check-ins shall respect each member's check-in days and reply windows. Check-ins go out at one tenant-wide time (see 4.4).

Functional requirements:

- A member shall open their own check-in schedule from the avatar menu and change the days the bot asks them and their time zone.
- The member's own schedule shall refuse any other field: reply windows and write-back consent stay with an admin, and there is no per-person check-in time.
- Only a configured member shall have a check-in schedule; the avatar-menu entry shall not be offered to anyone without a member record, since the bot never asks them.
- A member's time zone shall decide which day their reply counts for (a reply is matched to a check-in by the member's own calendar day). It shall not change when they are asked.
- The member's own schedule and the admin's Check-ins tab shall name the tenant-wide send time from the API (`send` on the check-in preference) in UTC, with the viewer's clock beside it when it reads differently there; a stored per-member time shall never be shown as when someone is asked.
- Only the days the bot sends on shall be offered or shown as a member's check-in days: a stored day it never sends on asks nobody.
- Admins shall view check-in preferences for all configured members.
- Admins shall update a member's timezone.
- Admins shall choose active weekdays for check-ins.
- The system shall refuse an empty list of check-in days, from an admin or from the member, because it would stop that member's check-ins without saying so.
- Admins shall configure reply wait and final reply wait windows as an amount and a unit, with presets, so a stored value is shown exactly and saving a member without changes leaves their windows as they were.
- The system shall reject a negative reply window, or one too large to store.
- The console shall not show or set a per-member check-in time, because check-ins are sent on the single tenant-wide schedule. The API keeps the stored field, and the scheduler does not use it to decide when to send.
- A changed preference shall apply from the member's next check-in, never to one already sent.
- A member shall follow the team default for any field not set for them: check-in days, time zone, and reply windows. Only values set for the member shall be stored, so a later change to a default reaches everyone who hasn't set that field.
- The admin screen shall show which of a member's values are the team default and which were set for them, and let an admin put a field back to the team default. A member shall be able to go back to the team's time zone from their own schedule.

### 4.4 Daily Status Collector

**Business requirement:** The system shall proactively collect status from developers through chat and convert free-text replies into structured delivery signals.

Functional requirements:

- The system shall dispatch developer check-ins through the workflow layer.
- The system shall send the day's check-ins to every member on one tenant-wide schedule (`OPENPROGRAM_CHECKIN_FANOUT_CRON`, read in UTC: 09:30 UTC, Monday to Friday, by default), skipping a member whose check-in days exclude that weekday, judged by the send's UTC date.
- The system shall run a reconcile pass after a configured local cutoff that dispatches a check-in to any member who has none recorded for the day.
- The system shall send at most one check-in per member per day.
- The system shall send direct chat messages with correlation IDs.
- The system shall record outbound check-ins, chat message references, asked timestamps, and developer context.
- The system shall accept inbound chat webhook replies.
- The system shall resolve replies to the correct check-in by explicit correlation, thread-local matching, or user-local matching for the developer's local date.
- The system shall avoid guessing when multiple candidate check-ins are ambiguous.
- The system shall record conversation turns for recent context within the configured retention policy.
- The system shall use the LLM/parser layer to classify whether a reply is a status update.
- The system shall parse status replies into structured signals such as progress note, blockers, ETA change, and mood.
- The system shall ask clarification questions when a status reply is insufficient and the clarification cap has not been reached.
- The system shall finalize the check-in when enough information is available or the clarification cap is reached.
- The system shall acknowledge non-status replies without falsely recording them as healthy status.
- The system shall ignore duplicate message IDs and already-processed replies.
- The system shall turn asks of other people found in a reply into cross-person requests (see 4.22).
- The system shall pass issue-state claims found in a finalized reply to the gated write-back path (see 4.24); a write-back failure shall never lose the recorded check-in.

### 4.5 Non-Response and Nudge Handling

**Business requirement:** Missing replies shall be visible and shall not silently become green status.

Functional requirements:

- The system shall send a follow-up nudge for a pending check-in once the member's reply wait has passed.
- The system shall refuse to nudge a check-in that already has a reply.
- The system shall read the developer's calendar availability before a nudge and hold the nudge back when an event blocks availability, such as time off.
- The system shall escalate a still-unanswered check-in to the pod's scrum master and then its manager, each after a tenant-wide wait, using the pod's escalation contacts; a step with no contact shall send nothing.
- Each escalation step shall be switchable off in tenant settings.
- The system shall record stale or unknown status when the developer does not respond within configured windows.
- A stale status shall name the last confirmed, partly answered, or inferred status once, with its date, however many days in a row the developer has not answered.
- The system shall be able to infer limited status from recent facts when no human confirmation exists, first from what moved in the issue tracker and Git (see 4.35).
- The system shall mark inferred or missing status with reduced confidence/source quality.

### 4.6 Status Parsing and Conversation Context

**Business requirement:** Developer messages shall be interpreted using useful recent context while avoiding raw-message exposure in persona views.

Functional requirements:

- The system shall include recent conversation turns as parser context.
- The system shall expose a conversation-history tool to the status parsing agent within bounded limits.
- The system shall carry forward unresolved prior blockers unless the developer clearly resolves them.
- The system shall avoid clearing blockers on negated or ambiguous language.
- The system shall prioritize blocked and critical active issues in check-in context.
- The system shall avoid exposing raw DM content through public persona APIs or dashboard views.

### 4.7 Read-Only Delivery Integrations

**Business requirement:** The system shall ingest hard delivery signals without writing to source systems. The only write path is the gated, opt-in issue-tracker write-back in 4.24.

Functional requirements:

- The system shall sync issue-tracker projects into graph project nodes.
- The system shall sync issue-tracker sprints into graph sprint nodes.
- The system shall sync issue-tracker issues into graph task nodes.
- The system shall link issues to projects or matching sprints.
- The system shall create developer nodes and task assignments from issue assignees.
- The system shall append issue facts with status, assignee, project, and observed timestamps, and with the due date, fix versions and labels, so their history is kept.
- The system shall keep on each task its reporter and creator (as tracker account ids, and as members when linked), its components, and its severity when the Jira connection names a severity field. The connection test shall offer Jira's custom select and text fields for it, severity-looking ones first.
- The system shall read the history of each issue a sync sees changed and append one `issue_change` fact per changed field to the work item: who changed it, when, from what to what. Only status, resolution, assignee, due date, fix versions, labels, story points, sprint, issue type, parent or epic, priority, components and the severity are kept; for the summary and description only that they changed, never their text. Comments are not read.
- A change's author shall be mapped onto a member through the identity links. An author who is no member keeps only the tracker's account id and never becomes a person. The facts belong to the work item: nothing shall count, list or rank changes per person.
- At most a configured number of issues per sync target and tick (default 200) shall have their history read, the rest on the next tick, without losing a change made meanwhile. The first read of a target shall go back 120 days. A history that cannot be read shall never fail the sync.
- The daily requirement snapshot shall keep each requirement's story points, issue type and due date.
- The system shall sync VCS repositories into graph repo nodes.
- The system shall append commit facts to developer or repo entities.
- The system shall append pull request facts to developer entities.
- The system shall read calendar availability live from the provider when it is needed (see 4.5) rather than syncing calendar events; the calendar sync records nothing.
- The system shall store provider-neutral sync cursors for incremental syncs.
- The system shall record sync metadata such as last checked time and item count.
- The system shall record each sync run's outcome per target, and a failure only as a fixed category (credentials, provider unavailable, or unexpected), never the provider's error text.
- Admins shall see on the Data sources tab, per data source (issue tracker, VCS, calendar, directory), its configured targets, when it last synced, its last attempt, the newest item seen, and a health of healthy, stale, failing, never synced, not configured, or disabled. A source with no recorded run shall never read as healthy.
- The sync status view shall be built only from recorded runs and shall never call a provider.
- The sync status view shall show a source whose provider cannot be built (for example a missing chat token) as failing, with a reason made only of fixed text and the error type, never the error message or a credential value.

### 4.8 Rollup Engine

**Business requirement:** The system shall compute explainable health status across the delivery hierarchy.

Functional requirements:

- The system shall compute RAG values: green, amber, red, and unknown.
- The system shall calculate developer status from confirmed, stale, inferred, unknown, and blocker signals.
- The system shall escalate status when blockers exist.
- The system shall escalate a single blocker on a critical-path task.
- The system shall escalate multiple blockers to red.
- The system shall keep stale or inferred status out of green.
- The system shall aggregate child statuses into pod, workstream, project, and program status.
- The system shall roll a workstream up from its tasks, and shall add an amber factor when the workstream's target date is approaching.
- An empty workstream shall never change its project's or program's status, and its own unknown status shall say that no work is in it yet.
- The system shall record rollup factors explaining why a node has a given RAG value.
- The system shall store node rollups on a schedule (hourly by default), backfilling missed weekdays, so stored history does not depend on who opened which screen.
- Read paths shall compute a rollup that is not stored yet for the response only, and shall never persist it.
- The system shall keep task nodes as source items rather than rollup nodes.

### 4.9 Persona Home (Today)

**Business requirement:** Each user role shall land on one screen focused on the decisions they own.

Functional requirements:

- The console shall open every role on Today, showing the view for the role being viewed as.
- The developer view shall show today's check-in summary and open blockers, where the status came from (answered in chat, confirmed in the console, partly answered, inferred from delivery signals, stale, or carried forward from an earlier day), a focus list ranked by urgency, and assigned tasks with RAG, status source, and confidence.
- A developer shall confirm the day's status, or correct its summary, blockers, and ETA change, from the console. A correction is a full statement, so a blocker left out of it is resolved.
- A correction shall name each blocker it restates by the id the status gave it, and that blocker shall keep its age and history, also when two blockers share a work item or read alike. A blocker without an id (a new one, or one from an older client) shall be matched by work item, then wording.
- When there is no status to show, confirm, or correct, the answer shall say whether the person has no member record or is a member with no status on record yet.
- Confirming a status the developer didn't give that day (inferred, stale, unknown, or carried forward from an earlier day) shall record what was confirmed: the earlier day's status with its date, or what the inference was drawn from. It shall not keep the "no confirmed check-in" wording or the no-reply placeholder blocker.
- The developer view shall show the pods, projects, and programs the developer's check-in rolls up into, each with its current colour, and shall say so plainly when the developer is in no pod.
- The scrum master view shall default to the pods the person belongs to, and shall show each member as confirmed, partial, stale, or missing, plus open blockers with owner, source, and age.
- The product owner view shall default to the projects of the person's pods, and shall show project progress, task counts by RAG, and the tasks that need attention.
- The developer, scrum master, and product owner views shall list the cross-person requests waiting on the person (see 4.22).
- Manager, executive, and admin shall see the same portfolio view: a one-line verdict on the program with the oldest open risk as its reason, a 30-day momentum line measured only over days that reported a status, the newest executive brief, portfolio heat rows for projects, workstreams in use, and pods, and the three oldest open risks.
- The workstreams heat row shall be left out when no workstream is in use. An empty workstream shall never be a tile, a heat-map cell, or an unknown in the headline or brief counts.
- Heat rows shall order items worst first, show four per row, say "worst N of M" when a row is cut short, and open the matching Delivery panel when a tile is clicked.
- A loading, failed, or empty reading shall never be presented as on track.
- The console shall populate pod, project, and program selectors from runtime directory data.
- Screens shall show appropriate loading, unavailable, and unauthorized states, and shall explain which role a refused read needs rather than show a denial as empty data.

### 4.10 Delivery Explorer

**Business requirement:** Users shall walk the delivery graph and see, for any node, its status and why it has it.

Functional requirements:

- The Delivery screen shall list every program, project, workstream in use, and pod in a navigator, and shall keep the selection in the URL (`/delivery/:kind/:id`) so any panel can be linked. A project with no workstream in use shall show no workstream level.
- Project, workstream, and pod panels shall show the node's status chip, a one-line reason naming the worst rollup factor and whom it comes from, links to related nodes coloured by their status, and, when there is more than one reason, a card listing each reason with its sources.
- A node shall never read as on track when nothing is recorded for it: no reasons reads as "nothing recorded".
- The program panel shall name what sets the program's status, list its projects worst first with each one's top reason and its workstreams in use and pods, and count what rolls up into it, leaving workstreams out of the count when none is in use. The reasons behind each status shall need a manager, executive, or admin role.
- The project and workstream panels shall show progress, task counts by RAG, source, confidence, and the task list.
- The workstream panel shall show its type, phase, target date, and its owner, TPM, and scrum master by name. An ID that matches no member shall be shown as an ID, never as a name.
- A direct link to an empty workstream shall open its panel, which shall say that no work is in it yet and how work gets into one, instead of a status, reasons, or a 0% ring.
- The pod panel shall show members, confirmed check-ins, open blockers, and the pod's tasks: those assigned to its members within the pod's remit (the pod itself, the workstreams it serves, or a project that contains it), blocked first, each with its owners and the open blockers attributed to it.
- A pod's open blockers shall include a member's blocker on a task the pod lists even when the blocker counts in another pod (the one its blocked work sits with), marked "counted in <that pod>", so the blocker list and the task list never disagree. Such a blocker shall still count once, in that pod only: the listing pod's colour, blocker reasons and rollups shall not change, and Ask's pod_blockers over several pods shall list it once.
- A pod's reason line shall never contradict its open blockers: when every member's status is confirmed and the pod's blocker list is not empty, the line shall not say "with no blockers" but name what the list holds and where it counts ("All child statuses are confirmed; 1 open blocker (IDP-6, Omar Haddad, 5 days), counted in Identity Pod."). Only the words change: the pod stays green, and the stored rollup keeps its line.
- A panel the viewing role may not read shall say which role opens it, instead of showing a denial as dashes or a 0% ring.

### 4.11 Portfolio Heat and Signals

**Business requirement:** Executives and managers shall review program-level health, and the risks behind it, from a portfolio view.

Functional requirements:

- The console shall show portfolio heat on the manager, executive, and admin Today (see 4.9).
- The portfolio heatmap API shall return rollup cells by entity kind and entity ID.
- The portfolio heatmap shall use an explicit program root when one is supplied.
- The portfolio heatmap shall fall back to the first configured program when no root is supplied.
- The portfolio view shall return an empty state when no programs are configured.
- The Signals screen shall be offered to every role with a team or executive read, and not to developers.
- Signals shall count open risks, watermelons, and drift findings, and shall list them in one stream filterable by Everything, Risks, Drift, Flow, and Feed.
- Risk and drift cards shall put what the owner says beside what the signals say (see 4.19).
- The Flow view shall show active items, features in flight, stale (7 days or more) and abandoned (21 days or more) counts, average cycle time, and average pull-request age for the portfolio, and active, stale, and abandoned counts per workstream that holds work items, saying so when none does.
- The Feed shall list the latest activity (work-item changes, pull requests, commits, issue updates, check-ins, risks, and cross-person requests) from the last 7 days, up to 50 items.

### 4.12 Role-Based Authorization

**Business requirement:** Access to capabilities and sensitive fields shall be explicit and default-deny.

Functional requirements:

- The system shall define roles for developer, product owner, scrum master, manager, executive, and admin.
- The system shall check capabilities centrally in the authorization policy.
- Every role shall read its own work and directory data, since anyone with a member record is asked to check in.
- Developers shall hold no aggregate read; they may write back only to their own issues (see 4.24).
- Scrum masters shall read directory data, team aggregates, pod blockers, and pod check-ins.
- Product owners shall read directory data, team aggregates, and project and workstream progress.
- Managers shall read directory data, team aggregates, executive aggregates, project and workstream progress, pod blockers, pod check-ins, program rollups, and portfolio heatmaps. The manager is the last step of the non-response escalation, so they can open the pod they are escalated about.
- Executives shall read directory data, executive aggregates, project and workstream progress, program rollups, and portfolio heatmaps, but not pod blockers or pod check-ins.
- A pod's task list and rollup reasons shall need both the pod check-in and pod blocker reads, so scrum masters, managers, and admins open them.
- Signals, flow, feed, trends, briefs, the portfolio requests board, and Ask the graph shall need a team or executive aggregate read.
- Only the person a cross-person request asks shall acknowledge it, and only they or its requester shall resolve it. No role grants either, admin included, and no other request status shall be set by hand.
- Admins shall manage configuration and dispatch workflows.
- Admin role shall short-circuit to allowed for capabilities.
- No role, admin included, shall be granted raw DM content: there is no capability or field for it. Budget-like sensitive fields shall be readable only by admins and executives.
- Unauthorized persona API calls shall return forbidden responses.

### 4.13 Admin Workflow Dispatch

**Business requirement:** Admins shall be able to trigger operational workflows manually.

Functional requirements:

- Admins shall dispatch a developer check-in workflow.
- Admins shall dispatch issue-tracker sync for a project/container scope.
- Admins shall dispatch VCS sync for a repository.
- Admins shall dispatch calendar sync for a user/date range.
- Dispatch APIs shall return a workflow ID.
- Workflow dispatch shall be admin-only.
- Admins shall list open dead letters and re-arm one, revert an applied write-back, and read the per-source sync status (see 4.7) through the ops API.

### 4.14 Chat Webhook Handling

**Business requirement:** The system shall process chat-provider callbacks safely and idempotently.

Functional requirements:

- The system shall support chat webhooks under provider-specific paths.
- The system shall return provider verification challenges where required.
- The system shall ignore unsupported providers.
- The system shall ignore uncorrelated replies.
- The system shall detect duplicate replies for already-replied check-ins.
- The system shall map provider payloads into provider-neutral inbound messages before application processing.

### 4.15 Integrations and Provider Adapters

**Business requirement:** External systems shall be replaceable behind stable ports.

Functional requirements:

- The system shall provide a chat provider port and fake, Slack, Microsoft Teams, and built-in chat implementations; Slack events shall arrive over HTTP webhooks or Socket Mode, Teams messages over HTTP webhooks.
- The system shall provide a chat webhook mapper and fake/Slack/Teams implementations.
- The system shall provide an issue tracker port and fake/Jira implementations.
- The system shall provide a VCS port and fake/GitHub/GitLab implementations.
- The system shall provide a calendar provider port and fake/Google Calendar implementations.
- The system shall provide a directory provider and fake, Slack, Microsoft Entra (Teams), and built-in chat directory implementations.
- The system shall provide an LLM provider and fake/LiteLLM implementations.
- The system shall provide workflow scheduler/worker adapters for fake, DBOS, and Temporal modes.
- The system shall use Redis for rate limiting and chat conversation caching when not in memory mode.
- The system shall use encrypted secret storage for connector credentials.
- Admins shall set up each integrated system from the Integrations tab, including how it signs in: Jira (Cloud with email and API token, or Data Center and Server with a personal access token or user name and password), GitLab or GitHub (one code host at a time), Slack (bot, app-level and signing tokens), Microsoft Teams chat (app ID, tenant ID and client secret), email over SMTP, a Microsoft Teams channel webhook, and Google Calendar. Secrets shall be stored encrypted, never returned by any API, kept unless typed over or cleared, and removed with the connection.
- An admin shall test a connection, saved or not, before relying on it. A test shall answer with a fixed sentence and what the system reported (server, signed-in account, and for Jira its number fields to pick story points from), never an error's own text; only a test of the saved values shall be recorded. Testing Teams posts one test message.
- A test of unsaved values shall use a stored secret only with the address and sign-in it was saved with (the address, the SMTP server, port and encryption, the sign-in method and the user). A test that changes one of them shall carry every secret it uses, typed again, or be refused with a plain sentence naming what changed, so a mistyped address never receives a stored secret. A secret, or a setting, cleared in the test shall be left out of it, never taken from what is stored.
- A connection the tenant turned on shall win over the server's own settings, from the next call and without a restart; a connector the tenant has not turned on shall keep using the server's settings. Memory mode shall stay credential-free and never use tenant connections.
- Jira Data Center and Server shall be read through the v2 REST API, paged by offset; Jira Cloud shall keep the enhanced search endpoint. Issue sync shall also read due dates, fix versions and their release dates, labels, priority, created and resolved times, and story points from the configured field, and each issue fact shall keep the tracker's status name, type and points.

### 4.16 Observability, Health, and Readiness

**Business requirement:** Operators shall be able to verify health and trace requests across the stack.

Functional requirements:

- The API shall expose `/health` with status, environment, tenant ID, and correlation ID.
- The API shall expose `/ready` with dependency readiness checks, a boolean per dependency, and a short reason for any dependency whose probe gives one.
- The LLM readiness probe shall ask the configured OpenAI-compatible endpoint to list its models with the configured key, so it shows the endpoint is reachable and accepts the key without spending a token, and shall fall back to a LiteLLM gateway's readiness path for an endpoint that does not list models.
- A readiness reason shall say what went wrong (unreachable, key missing or rejected, rate-limited, failing upstream, or not an OpenAI-compatible endpoint), and shall never carry credentials, hosts, or response bodies, since `/ready` is unauthenticated.
- The API shall expose Prometheus metrics at `/metrics`.
- The API shall attach or generate correlation IDs for requests.
- The API shall return the correlation ID on responses.
- The API shall emit OpenTelemetry spans for HTTP requests.
- The API shall observe request method, route, status code, and duration metrics.
- The application shall support structured logging and tracing configuration.

### 4.17 Persistence and Runtime Modes

**Business requirement:** The app shall run locally with fake/in-memory dependencies and in container/runtime mode with persistent services.

Functional requirements:

- The app shall support memory runtime mode for local and test execution.
- The app shall support Postgres-backed graph, status, rollup, sync cursor, conversation, vector, directory, and time-series repositories.
- The app shall use Redis in non-memory runtime mode for cache/rate-limit functions.
- The app shall use settings-based provider selection.
- The app shall support one-command local infrastructure via Docker Compose.
- The app shall avoid automatic demo seeding on API startup; sample seed data is an explicit bootstrap action.

### 4.18 Frontend Application Shell

**Business requirement:** Users shall access every screen and admin workflow through one typed React console (`frontend-v2/`).

Functional requirements:

- The frontend shall use a typed API client generated from OpenAPI.
- The frontend shall send a unique correlation ID header with API requests.
- The header shall offer Today, Delivery, Signals, and Coordination, plus Chat when the backend serves the built-in chat (see 4.25). Signals shall be hidden from developers, who hold no aggregate read.
- The header shall show the tenant's logo when an admin has uploaded one (see 4.2), and the OpenProgram mark otherwise; uploading or removing a logo shall update the header without a reload. The OpenProgram mark shall also be the console's favicon.
- The avatar menu shall offer the member's own check-in schedule (see 4.3), the check-in chat when it is served, and Admin configuration for the admin role only; the Admin route shall send any other role back to Today.
- On a dev-auth tenant, the avatar menu shall offer "View as" for the roles the acting person holds, and the console shall remember the chosen role in local storage.
- On a local dev-auth tenant with demo mode on, the header shall carry a searchable person picker, grouped by each person's most senior role. Choosing a person shall re-issue every request as them, and changing person or role shall drop all cached data. The picker shall be absent under any real auth provider.
- A command palette (⌘K or Ctrl+K) shall jump to any screen, program, project, workstream in use, or pod.
- The header shall carry the viewing-date control (see 4.20).
- Under a real auth provider, the console shall ask an unauthenticated user to sign in, and shall show a signed-out page after logout.
- The frontend shall provide reusable UI primitives for cards, fields, dialogs, pills, progress rings, RAG chips, segmented bars, and sparklines.
- The original console in `frontend/` shall remain buildable as a reference; CI lints, typechecks, format-checks, and builds both apps.

### 4.19 Risk and Drift Detection

**Business requirement:** The system shall surface delivery risk from hard signals, independently of what an owner says, and shall keep a risk's severity honest as it ages.

Functional requirements:

- The system shall detect a feature that has been active past a threshold with no linked pull request.
- The system shall detect a work item with no state change past a staleness threshold.
- The system shall detect a pull request open past an age threshold, scoped to the project's repositories.
- The system shall resolve each threshold per workstream, falling back to a global default when the workstream does not set one.
- The system shall rate a finding amber at its threshold and red at double it.
- The system shall present a finding's age as the age it has on the date being read, not the age it had when the rule fired.
- The system shall re-derive a finding's severity from that current age, so an open finding escalates as it ages without needing to be re-detected.
- The system shall keep a finding's stored reason as a statement about detection time, since it describes the evidence that opened the finding, except for the day count the rules word into it (open, active or unchanged for N days), which is worded again with the age the finding has on the date being read, so a sentence never shows a second, older age beside the finding's own.
- The system shall keep one finding per pull request, so a person with several open requests has several findings, and a portfolio read counts every one of them.
- The system shall record a fact when a finding opens and when it clears, and shall not duplicate a finding that is already open.
- The system shall show the owner's own narrative beside the signal that contradicts it.
- The system shall detect drift such as work reported done with no pull request, and claimed progress with no activity.
- The system shall detect watermelon risk where a green parent hides a red child.
- The system shall order open findings by severity, so the most severe reach a reader first.

### 4.20 Viewing a Past Date

**Business requirement:** Users shall be able to see how delivery stood on an earlier day, and shall not be able to change anything while they look back.

Functional requirements:

- The header shall carry one viewing-date control for the whole console. It defaults to today and allows no later day.
- A past viewing date shall live in the URL as `?asOf=YYYY-MM-DD`. No parameter means today, and a malformed, impossible, or future value shall be dropped from the URL.
- The viewing date shall carry over to in-app links, and back and forward shall restore the date each history entry had.
- While a past day is viewed, every screen shall show a banner naming the day, with a "Back to today" action.
- While a past day is viewed, nothing shall be changeable. Confirm, correct, acknowledge, resolve, send, request check-in, and clear history shall be disabled, and the client shall refuse any change request as a backstop. Asking the graph and signing out stay allowed.
- These reads shall honour the viewing date: directory statuses and portfolio heat; the developer's status, focus list, and tasks; pod check-ins, blockers, rollup reasons, and tasks; project and workstream progress; the program tree; the 30-day momentum line; open risks and drift; flow metrics; and Ask the graph answers.
- These shall show current state whatever the viewing date, and the screen shall say so: the Signals feed (left out of Everything on a past day), narrative briefs, cross-person requests, and the chat, which is read-only.
- A past day shall read the links, pods, people, and projects of that day: a later unlink or delete shall not change it, nor shall an earlier day's report (see 4.2).
- The Admin screen shall always show current configuration, and the viewing-date control shall be hidden there.
- The console shall move "today" forward when the day changes, so a console left open never keeps asking for yesterday.

### 4.21 Narrative Briefs

**Business requirement:** Leaders shall get short written summaries of delivery without anyone assembling them by hand.

Functional requirements:

- The system shall generate three kinds of brief on configurable schedules: a daily brief per pod on weekdays, a weekly brief per project, and a weekly executive brief for the whole portfolio.
- A brief shall summarize only the delivery facts, feed items, and status rollups it is given (one day of activity for a pod brief, seven days for the others) in two to four sentences, with no recommendations and no raw chat or reply content.
- When the model call fails or returns nothing usable, the system shall store a brief built directly from the same facts.
- The system shall store each brief with its title, body, generation time, and the sources it drew on.
- Reading briefs shall need a team or executive aggregate read, and the read shall filter by kind on the server.
- Coordination shall list the newest briefs, one per scope per day, with a filter for All, Exec, Weekly project, and Daily pod that is kept in the URL.
- The manager, executive, and admin Today shall lead with the newest executive brief, link to Coordination filtered to executive briefs, and say so when none has been generated yet.
- Brief generation shall be switchable off. Briefs are not sent to chat in the current phase.

### 4.22 Cross-Person Requests

**Business requirement:** An ask one person makes of another in a check-in shall be tracked until it is resolved, instead of being lost in a chat thread.

Functional requirements:

- The system shall detect asks of other people in check-in replies (a dependency, a review, or input) and record each as a cross-person request with its requester, note, and source check-in.
- The system shall match the named person to a directory user, and shall mark a request whose person cannot be matched as needing resolution.
- When counterpart notification is on (it is by default; an operator can switch it off with `OPENPROGRAM_CROSS_PERSON_AUTO_NOTIFY=false`), the system shall send the counterpart one DM about the request. The DM shall name who asked, the kind of ask (review, input, or dependency) and a short note, kept under the outbound DM length cap, and shall never quote the requester's reply.
- The system shall send no DM about a request whose person was not matched or is the requester. Such a request stays visible to the requester, and a DM that fails to send shall not lose the request.
- The requester's acknowledgement of the check-in reply ("Got it … your update is recorded.") shall say who was asked and for what, by name and with the work the request names: "I've asked Noah Weber to review storefront-web !2 and will tell you when they answer." Several asks are listed in one sentence. An ask that reached nobody shall say so instead: a name no member has, a member with no chat id, a DM that failed (and is retried), notification switched off, or an open request of the requester's that already asks it ("Noah Weber already has your open review request for storefront-web !2 from 7 Oct; I'll tell you when they answer."). The acknowledgement goes out after the counterpart DMs were attempted and never says someone was asked unless their DM went out, nor names anyone by chat id.
- The system shall retry a counterpart DM that failed to send, from a scheduled pass, with the same message. It shall count every attempt, the first included, stop after a configured number (5 by default) with a wait that doubles after each failure (5 minutes after the first by default), never send the DM twice when passes overlap or the DM was recorded meanwhile, and send nothing while counterpart notification is off. A request recorded while notification was off is never DMed later.
- The requester's "Raised by you" list and the board shall say when the DM is still being retried and when it was not delivered.
- The counterpart's reply shall acknowledge or resolve the request, and the requester shall be told when it is resolved, unless they resolved it themselves. A reply after the request is resolved shall change nothing.
- The system shall record each status change as a fact, with the member who made it and when (none when a merge or a superseding copy closed it), so requests appear in the activity feed. A request its requester resolved shall not read in the feed as completed by the person asked.
- Coordination shall show requests in Open, Acknowledged, and Needs resolution columns, naming requester and counterpart. A card shall offer Acknowledge to the person asked while the request is open, and Resolve to them or the requester; anyone else sees that only the people on the request act on it.
- Team and executive readers shall see the portfolio-wide board; a developer shall see the requests waiting on them.
- Coordination shall show "Raised by you": the open and acknowledged requests the person asked of others, and those that need resolution because nobody was matched (they wait on the requester, who has to say who was meant), and where each one has got to.
- The developer, scrum master, and product owner Today shall show "Waiting on you": the open and acknowledged requests where the person is the counterpart.

### 4.23 Ask the Graph

**Business requirement:** Leaders shall be able to ask a plain-language question about delivery and get an answer drawn from the graph, not a free-form guess.

Functional requirements:

- Coordination shall offer a question box to every role with a team or executive read; a developer shall see an explanation instead.
- The system shall answer through a tool-calling loop over the delivery graph. It shall tell the model which day the question is asked for, and shall resolve named periods (today, yesterday, this week, last week, the last 7 days, the last 30 days) against that day, never the server's clock.
- The system shall offer each role only the tools whose matching endpoint that role may read. Every team or executive reader gets graph search and neighbours, recent activity over a window of up to 31 days, workstream and portfolio flow, and open risks and drift findings. Workstream progress needs the project-progress read, the portfolio heatmap needs the heatmap read, and pod check-ins and blockers need the pod reads. The delivery forecast (a project's or pod's committed date, history's 50% and 85% dates, the verdict and whether there is enough history) answers per project and pod exactly as their delivery reads do: a scrum master reads the projects their pods work on. Release readiness (each criterion, whether it is covered, missing, unsure or not applicable and why, its evidence issue keys, the day it is needed by, and the drafted issue's status) answers per project, release and pod exactly as the readiness board does: a scrum master reads the projects their pods work on and the pods they run, and an executive gets the rows without drafts.
- Whether a project, release or pod is ready for production, or what it still needs before it can go live, shall be answered from release readiness, blocking criteria first; nothing shall be called ready unless every criterion is covered or not applicable, and a board with nothing checked shall never read as ready. The answer shall say what is needed by when as the criterion's own line gives it ("The security review is needed before production, by 2026-11-24; LCH-2 already reached production without it."): the criterion is what is needed, and a requirement that already reached the stage without it is never written as if it were needed.
- A role that Ask refuses, a developer, shall be offered no tool at all, including the delivery forecast, even where a tool's matching endpoint would answer them for their own pod.
- A quick answer shall take at most five tool rounds by default (`OPENPROGRAM_ASK_MAX_TOOL_ITERATIONS`): finding a project, its pods and their blockers, with one look at its status first, takes four. When the rounds run out before its reads finish, the answer shall say what it could not check ("I ran out of steps before checking the open blockers of …") and shall never claim an absence (no blockers, no risks, nothing missing) that no finished read shows.
- Whether a project or pod will make its date shall be answered from the delivery forecast, never from its colour; when the forecast has too little history, the answer shall say so.
- Graph search and neighbours shall leave out empty workstreams, as the other views do; a search naming one exactly shall still find it, marked as not in use with the reason.
- The answer shall be concise prose plus the IDs of the nodes it rests on, shown as references, and shall never contain raw DM or reply content.
- A question asked while a past day is viewed shall be answered as of that day, and the answer shall keep that date after the viewing date changes.

Conversation, for questions that follow on from earlier ones:

- Each question shall be sent with the conversation before it: the turns since the last summary, and that summary. A follow-up such as "and Identity Platform?" shall be answered for what it refers to, with the facts looked up again rather than repeated from an earlier answer.
- Past 12 turns or 8,000 characters, the server shall fold every turn but the last 6 into a summary of at most 150 words, and say in its reply how many turns the summary covers, so the console sends only the newer ones next time. A request shall carry at most 40 turns of 4,000 characters each.
- An answer shall suggest up to 3 questions to ask next about what it names. The console shall show them below the input once the answer is in, none while an answer is on its way, and the page's own suggestions before any question.
- New chat shall start again: the conversation and its summary go, and an investigation still running stops. The conversation stays in the console's memory only, per person and lens; it goes with a reload.
- An answer shall read as its verdict in bold, its drivers as a list, and its "Not known:" line set apart, with its sources and, for an investigation, its steps each folded away under the answer.
- Ora shall open in the whole tab (`/ora`) from the panel's header, with the same conversation, and Back shall return to the page it was opened from.

Investigate (`POST /ask/investigate`), for questions one look-up cannot answer:

- The asker shall choose between a quick answer and Investigate, and shall be able to investigate a quick answer's question with one action.
- A question about a date shall get a step for the delivery forecast of each project or pod it names, and a question about blockers or risk a step of its own for the open blockers of the pods involved, with each blocker's owner, what it waits on and its days open.
- The system shall split the question into at most three steps by default (`OPENPROGRAM_ASK_INVESTIGATE_MAX_STEPS`, one to five), research each step in its own tool loop of up to six rounds (`OPENPROGRAM_ASK_INVESTIGATE_MAX_TOOL_ITERATIONS`), and write one answer from the steps' notes.
- Each step shall use exactly the tools a quick answer offers the same asker, so an investigation never reads more than the asker could. It shall write and send nothing.
- The response shall stream newline-delimited JSON: the plan, each step as it finishes, then the answer or the reason there is none. The console shall show each step as it finishes and, under the answer, what each step found and the tools it read with.
- The answer shall give a verdict, two to six drivers with their evidence, and a "Not known:" line for what the notes could not establish. It shall never predict whether a date will be made unless a note says so.
- A question about release readiness shall get a step for the release readiness of each project, release or pod it names. A question about what to do, or what to do first, or why something is at risk and what to do about it, shall cover everything that can hold the date up, a step each: the delivery forecast and the requirements with no ETA or due date, the release readiness, and the open blockers and risks. Its answer shall end with a "First:" line naming the one action the notes most support, and who acts on it where a note says; it shall never answer "Not known" to what to do while the notes hold a gap, a blocker or an undated requirement.
- How many of a project's open requirements have no ETA or due date, and which, shall come from the delivery forecast (its count and its keys), never from release readiness. An investigation shall give the answer writer the count and keys every forecast read of that day returned, as facts to quote, and shall hold the answer to them whatever the model writes: a different count, or the count without its keys, is rewritten from the forecast, and a what-to-do answer that leaves them out gets them as a bullet before its "First:" line.
- When the planner would answer from one step, or from a step that came back thin (no findings, a failure or gaps), and it may still send steps, it shall be asked once to send the steps the question still needs.
- A step that failed, never ran or ran out of steps shall be named in the answer's "Not known:" line, and the answer shall then claim no absence that a finished step did not read.
- A step that fails shall leave the others to answer from. The whole investigation shall stop after a time limit (`OPENPROGRAM_ASK_INVESTIGATE_TIMEOUT_SECONDS`, 120 by default) and say so. A reader who stops listening shall stop the steps still running.
- Each investigation shall log its outcome, step count, LLM calls, tokens, cost and duration, without the question text. It may run on a model of its own (`OPENPROGRAM_ASK_INVESTIGATE_MODEL`).

### 4.24 Issue-Tracker Write-Back

**Business requirement:** A developer's own check-in may move their issues forward in the tracker, but only when the tenant, the role, and the developer all allow it, and every write shall be reversible.

Functional requirements:

- The system shall write back only when three default-deny gates all hold: the tenant switch is on (off by default; set with `OPENPROGRAM_JIRA_WRITEBACK_ENABLED`, or by an admin in Admin › Jira writes or `PUT /config/tenant/writeback`) together with the switch of the write's kind, the acting principal holds the issue-tracker write capability, and the developer's consent allows it.
- A developer shall write back only to their own issues, from the claims in their own finalized check-in.
- Consent shall be always ask (the default), auto apply, or never. Always ask shall record a proposal and ask the developer in chat, applying it on yes and recording a decline on no. Auto apply shall write at once. Never shall write nothing.
- A write shall transition the issue to the claimed state and add the developer's note as a comment.
- Every write shall be audited with the issue's prior state, shall be idempotent per issue, target state, and check-in, and shall be revertible once by an admin through the ops API.
- Admin › Jira writes (admins only; `GET`/`PUT /config/tenant/jira-writes`) shall hold every Jira write switch. "Jira writes for this tenant" is the tenant switch: off, nothing writes to Jira, a revert neither, whatever else is on; turning it on asks for confirmation. Each kind has its own switch, read only while it is on: "Update tickets from check-ins" (the claim and consent path; on while never set, so nothing changes until an admin turns it off), "Move tickets from task updates" (a person's "Also move in Jira" tick on their own task; on while never set) and "Create release-readiness issues" (off while never set). "Projects new issues may be created in" limits release readiness to the scope's own Jira project by default, with other project keys an admin adds.
- Each setting shall say where its value comes from (the default, the deployment's environment, or an admin), and every change of a value or its source shall be audited with who, when, and the value before and after, listed in the panel.
- The console shall say whether write-back is on wherever an admin views or sets consent, and link to Admin › Jira writes.

### 4.25 Built-In Chat (Local Demo)

**Business requirement:** The whole check-in loop shall be demonstrable on one machine without a connected chat workspace.

Functional requirements:

- The system shall provide a built-in chat provider that stands in for the chat workspace. It shall be enabled by configuration and served only on a local tenant.
- The Chat screen shall show one thread per person, with the bot's check-in question, follow-ups, and nudges, and a composer whose reply travels the same webhook correlation path as real chat, so the parsed status reaches the rollups.
- Everyone shall read and answer their own thread. An admin shall also get the roster, open and write in anyone's thread, request a check-in for that person, and clear the chat history for everyone.
- A message asking someone for a review or input shall offer a Reply action. Replying shall post in that message's thread, as in a real chat workspace, and shall show under the message it answers. It acknowledges the request, or resolves it when the text says the work is done, and is never opened as a check-in or read as a status update. A thread reply under any other message is kept in the conversation and otherwise ignored.
- The same surface shall be available to scripts through test-support endpoints.
- The Chat screen and its nav entry shall be absent when the backend does not serve the built-in chat.

### 4.26 Requirements by Delivery Stage

**Business requirement:** Product owners, managers and executives shall see how many of a project's requirements sit in each delivery stage, and how that changed over time.

Functional requirements:

- Requirements shall move through six stages: raised, groomed, in development, in testing, business testing, and production. Admins shall place each tracker status in one stage, or mark it not counted (won't do, duplicate), on the Delivery stages tab, which lists every status the synced issues carry. Admins may limit which issue types count as requirements.
- A status no stage names shall be counted by its broad state (to do as raised, in progress or blocked as in development, done as production) and shown as unplaced, both to the admin and on the project's requirements view.
- A project's requirements shall be the tracker issues it owns, by the same rule its progress uses. Today's counts shall be read live; a snapshot of every project shall be kept each day, so an earlier day reads what was true then.
- The project's Delivery panel shall show completion (by story points when every requirement has them, else by count), the count in each stage with its change since the previous snapshot, a daily timeline of the stages over the last 30 days with a table view, what moved since the previous snapshot, and each requirement with its stage, status, assignee and the day it entered its stage. It shall be served to whoever may read the project's progress.

### 4.27 Day Reports

**Business requirement:** The people who act on a project shall receive its state at the end of each day, laid out as a status mail is read: the short version, where things stand, what matters most, what is needed from whom, and the open questions.

Functional requirements:

- Day reports shall live on the Reports page of the main navigation, open to every role. Everyone shall see the list of reports (project, schedule, on or off, last send), today's report built live from the project's state and laid out to read (headline, progress, then each section, the asks grouped by person and the open questions as a table), today's note, and past sends with how each destination fared and who sent it. The page shall always show today, whatever past day is being viewed elsewhere; nothing is sent from it unless someone presses Send now.
- A scrum master, a manager or an admin shall set reports up and send them now: create them, change their schedule and destinations, switch them on or off, and remove them. A scrum master may do so only for a project one of their pods works on (they are the pod's scrum master contact or one of its members), by the same rule as a pod's delivery date; a manager or an admin for any project. Each report shall say what the reader may do with it, so the buttons differ by project. Send now shall first say how many destinations will receive it, and where.
- A report shall cover one project, or one release of it, with a local send time, timezone and weekdays, and go to chat channels, people by direct message, email addresses or mailing lists, and the Teams channel. Destinations shall use the connections on the admin Integrations tab; one that is not set up shall be offered as unavailable, with the reason. A reader who may not set a report up shall see where it goes as counts and people's names ("3 people by direct message"), never the addresses or ids; whoever sets it up sees the exact destinations.
- The project's product owner, a manager or an admin may write a note for the day's report, on the Reports page or the project's Delivery page (which links to the report); it opens that day's report only, with the writer's name.
- A report shall have five sections:
  - In short: the day's note, the delivery date with what the forecast and the team's dates say of it, and the asks needed most.
  - Where we stand: progress against the previous snapshot, requirements by stage with their change, what changed and why (requirements that moved, scope added or removed, the delivery date moved, with who and why), and how requirements stand against each gate.
  - Most important: what threatens the delivery date (the forecast's reasons when at risk or off track, requirements that moved on without passing a gate, red risk signals).
  - What we need, and from whom: every ask grouped by the person who can do it, each a fix, a decision, an answer or a review, with how long it has waited and whom it escalated to (see 4.30).
  - Open questions: the questions kept from Jira comments with the ticket, what was asked, of whom, when, and whether they answered.
- An ask's owner shall be: for a blocker waiting on another team's issue, that issue's assignee or that team's scrum master; for any other blocker, its team's scrum master or the person who reported it; for a person waiting on the project's issue, its assignee; for a request, the person asked; for a signal, the issue's owner; for a gate item, the project's decision owner when the product owner or a manager signs that kind off, else the issue's assignee; for a question, the person asked. A requirement waiting at a gate shall ask for its sign-offs, its suggestions to keep, and any kind still missing; one already past it only for sign-offs and failures. Reports describe work, never rank or score people, and never carry the text of anyone's reply.
- A report on a release shall count only the release's issues and what is on them.
- A scheduled report shall go out once per local day, from its send time for three hours; its day shall be claimed before anything is sent, so a repeated or retried tick never sends a second copy. A send now is kept as a manual send with who sent it, and does not use up that day's scheduled send. How every destination fared shall be said in fixed sentences.

### 4.28 Delivery Dates and Forecast

**Business requirement:** Everyone looking at a project shall see the date it is committed to, whether that date will be met, and why.

Functional requirements:

- A project's delivery date shall be set by its product owner or a manager, a pod's part of it by the pod's scrum master or a manager, and a release's by the product owner or a manager; a release without a date of its own shall use its Jira release date. A task's date shall come from Jira.
- A release shall be defined by a Jira fix version or label, chosen from those the project's issues carry.
- Every change of a date shall be kept with who made it, when and why, so a date that moved shows how often and by how many days.
- The forecast shall put two answers side by side: what the last weeks' completion rate says (a throughput simulation, 85% and 50% likely dates, once it has the tenant's minimum of working days of history: ten by default (OPENPROGRAM_FORECAST_MIN_HISTORY_DAYS), from 3 to 60 in Admin › Delivery stages, with the window it reads growing to fit), and what the team's own dates say (check-in estimates, else Jira due dates). The verdict (on track, at risk, off track) shall name its reasons: who committed the date, how it moved, a disagreement of more than five working days between the two answers, pods planned later than the project, and a Jira release date that differs from the committed one.
- The planning baseline, and the forecast as it stood on each day, are described in 4.33.

### 4.29 Acceptance Gates, Test Cases and Questions

**Business requirement:** A requirement shall not reach production without the business's acceptance criteria met and engineering's test cases passed, and the questions holding it up shall be visible until answered.

Functional requirements:

- Admins shall define gates on the Gates tab. Each gate guards one delivery stage and lists the kinds of item it needs, who signs each kind off, whether a kind is met only with a link to its evidence, and the headings under which Jira issues write them. A tenant starts with two gates: business acceptance before production (signed off by the product owner or a manager) and engineering delivery before business testing (test cases, signed off by a developer or scrum master, with evidence). A gate may apply to some issue types only, and may be switched off.
- OpenProgram shall read each requirement's Jira description and comments, only when the issue changed since its last read, and suggest the items written under a gate's headings, as lists, checklists or a short paragraph, and Given/When/Then scenarios where a kind reads them. A language model, when one is configured, may point at criteria in text without headings; only what it quotes word for word from the text is kept.
- A suggestion shall count only once a person keeps it; a dismissed suggestion shall not be suggested again. Items may also be added by hand. Only the roles a gate names, or an admin, shall mark an item met, failed or waived.
- The project shall show each requirement against each gate, flag one that reached a stage without passing the gate before it, and count the suggestions waiting for a person.
- A comment that mentions someone and asks a question, or starts with "Question:", shall be tracked with who asked, whom, when, and whether they have answered: answered once the person asked comments after it, closed unanswered if the issue is done first. A question read from Jira shall be listed once a person keeps it, and a status a person sets shall not be changed by a later read.

### 4.30 Escalation Matrix

**Business requirement:** An ask that waits too long shall go up to someone who can unblock it, by rules each project can set.

Functional requirements:

- Admins shall set escalation on the Escalation tab: the tenant's matrix, which every project uses until it has its own, and a project's own, which can be dropped to go back to the tenant's. A tenant starts with the team's scrum master after two days (three for answers) and the team's manager after four to six.
- A matrix shall name who decides, usually the product owner, and up to five levels above the ask's owner. Each level goes to the ask's team's scrum master, its team's manager, or a named member, and says after how many days each kind of ask (fix, decision, answer, review) reaches it; a kind left empty never does. A higher level shall never be reached sooner than the one below it.
- A report shall name the highest level an ask reached whose contact is someone other than its owner.

### 4.31 Release Readiness

**Business requirement:** A release, project or pod shall not reach production without the work it needs beyond each requirement's gates, such as a security review, a load test, a runbook and handover, a data-protection impact assessment or a change approval, and the missing pieces shall be drafted as Jira issues for a person to create.

Functional requirements:

- Admins shall define release criteria on the Release readiness tab, from a blank form or one of six generic examples; none is on until an admin adds it. A criterion applies to each release (or the project while it has none), each project or each pod, optionally only where an issue carries a label or type; is needed before a delivery stage and a number of working days before the scope's committed date; is blocking or advisory; and is found by a label, an issue type, a phrase in the title, the title's words or the epic, each either counting as evidence or only a hint.
- An agent, switched on per tenant, shall check every scope each hour after the Jira sync, and on demand, over the issues OpenProgram already syncs, without calling Jira. Each criterion reads covered (with its evidence), missing, or unsure (with why). While the Jira sync is failing or behind, a covered criterion shall not turn missing, and a new blocking gap shall wait for fresh data before the day report says it.
- A missing criterion shall get one drafted Jira issue, written from names and dates only, never from Jira text. A person may edit it, dismiss it (it is not drafted again until someone reopens it), link an existing issue or a record instead, or mark the criterion not applicable with a reason; a blocking one only as a manager or admin.
- An issue shall be created in Jira only when a person presses Create on one draft, with the tenant's Jira writes switch and "Create release-readiness issues" both on (Admin › Jira writes, see 4.24), into a Jira project new issues may be created in (by default the scope's own; any other is refused with a 422). It is unassigned, carries a marker label so a retry adopts what an earlier try made, and its text names who approved it.
- Overall shall show the criteria per project, release and pod to the product owner, manager, executive (read only) and admin, and to a scrum master for the projects their pods work on (the project's rows and their own pods'); the console shall not ask for a project's board the person may not read. The answer line shall add a blocking gap near its date as a reason of its own, beside the forecast.
- The day report shall list such gaps first under Most important, so its line cap never hides one, and ask one person to decide on each: the project's recorded owner (the escalation matrix's decision owner, else the project's owner), else a product owner of the scope's pods, else for a pod's gap its scrum master, else a manager from the escalation contacts. The ask climbs the escalation matrix from the pod that person was found on. It says "Nobody named yet" only when none of them is known.
- Every person's action and every change the agent makes shall be kept in an audit trail, shown per criterion.

### 4.32 Profiles in a Pod

**Business requirement:** Each person's discipline in a pod (development, QA, security, product, design, delivery, ops and so on) shall be known, so the right person is asked, named and escalated to. A profile is a role in that pod, never a rating, and grants no rights.

Functional requirements:

- A profile shall belong to a pod membership, so one person can hold a different profile in each pod. It sits beside the role in the pod (developer, scrum master, product owner, manager), which keeps saying who is accountable. Until someone sets it, a membership's profile follows its role and reads as not checked.
- Admins shall pick a profile when they add a person to a pod (Admin › Links), change it later, and give one to everyone imported into a pod (Admin › Directory). A scrum master shall change profiles in the pods they run, from the pod's Delivery panel, and nowhere else; anyone else is refused in words. Each change holds from its day, and earlier days keep the profile they had.
- A suggestion shall come from the person's directory title, the types and labels of their issues in the pod and their Git work, with its reasons in words. It is shown only to whoever sets the profile, never stored, and never applied on its own. A list of the profiles nobody checked yet shall offer every suggestion at once (Accept all), after a confirmation that names each change.
- The catalog shall start with generic profiles; admins shall rename, hide or add profiles (Admin › Profiles). A hidden profile is offered nowhere, and a membership already holding it keeps it.
- Profiles shall route, read per pod: whether a person's "in review" is code work that needs a merge request (only a profile someone chose decides this; otherwise the person's app roles do), who a release criterion asks to create or link its evidence (4.31) beside the unchanged decision ask, how the day report names an ask's owner ("Mina Patel (Product, Payments Pod)", for profiles someone chose), and who the assistant names for "who is the security, QA or product person for X".
- Each person shall read their own profiles, beside their check-in schedule.

### 4.33 Planning Baselines and the Forecast Kept per Day

**Business requirement:** When planning is complete, the requirements agreed shall be frozen, so later scope is read against them. Each day's forecast shall be kept as it stood that day, so the date's history shows what people saw then, not a recomputation.

Functional requirements:

- A product owner, a manager or an admin shall mark planning complete on Overall, for the project or for the release picked there.
  - Marked today, it freezes the requirements in scope, each with its stage, story points, due date and type.
  - Marked for an earlier day, at most a year back, it freezes that day's stored snapshot, or the last one kept within the week before, with points and type as the tracker last said by then.
  - With no snapshot, the issues in scope today that were created by then stand in, and the baseline says it was reconstructed. A release with no snapshot of its own reads the project's, kept to the release's requirements.
  - Nothing in scope is refused in words.
- Marking planning complete again shall add a new baseline and keep the earlier ones, with one baseline active per project or release. Each baseline carries:
  - the tenant's change label, one tracker label ("CR" by default) for changes agreed after planning;
  - a grace period of 0 to 20 working days (2 by default);
  - an optional note.
- Everyone who reads the forecast (product owner, manager, executive, admin) shall see Planning baseline under the Timeline (4.37). It shows:
  - the active baseline and who set it, by name;
  - the requirements added since, and how many of them lack the change label;
  - the requirements gone since, by key only, never who added or removed them;
  - the earlier baselines.
- Mark planning complete, or New baseline once one exists, shall be offered only to product owners, managers and admins, and not while a past day is shown. Scrum masters and developers get no section, and the server refuses them.
- The forecast of every project and release shall be kept per day: the 50% and 85% dates, the verdict and the date it was measured against, the team's latest date, and the forecast's inputs. The hourly snapshot run shall write today's row after the day's snapshots; a later run that day replaces it.
- An admin shall rebuild earlier days from the stored snapshots, 90 days by default and at most 365 (`POST /admin/workflows/forecast-days/reconstruct`).
  - Each past day with a snapshot is forecast against the committed date and the team's dates as they stood at the end of that day, and marked rebuilt.
  - A day the hourly run kept is never replaced.
- The forecast's history (4.28) shall read past days from the kept rows and replay only the days nobody kept. Today is always live. Rebuilt days are marked, and the slip chart (the project row's Band over time, 4.37) says the forecast up to a day was rebuilt afterwards.

### 4.34 Why the Date Moved

**Business requirement:** Product owners, managers and executives shall see what moved a project's, release's or pod's forecast, in working days, and which work items were behind it: scope added after planning (with or without the change label), work finished, requirements closing late.

Functional requirements:

- Each kept forecast day shall say why its forecast moved since the scope's day before: the move replayed one input at a time under the day's own seed, so the parts add up exactly to the real move. The drivers are time passed and work finished (read together as pace), scope added, scope removed, reopened, re-estimated, throughput (the history window changing) and the forecast's rounding. A read shall say a move in a leader's words: first where the likely date stands against the committed date ("Likely by 19 Mar, 3 months after the committed 15 Dec"), then at most three causes in working days, the latest-pushing first: scope added (added after planning, reopened, re-estimated larger), scope removed, and team speed (time passed, work finished, the recent history's speed and the forecast's rounding, read as one). No sentence says throughput, window, replay or a percentage; the 85% date is "likely by" and the 50% date "likely around". The Overall sentence and bars, the timeline's row sentence, the day report line and the assistant's answer say the same causes in the same words. Scope is shared among its items: equally by count, by story points when the forecast counts points. The hourly run keeps it with each project's, pod's and release's row; the reconstruction rebuilds it for earlier days.
- A period (since planning, the last 7 or 30 days, since the committed date last changed, or from a named day) shall add up its days. A day that kept no breakdown shall be shown as not attributed, so the parts still add up.
- Added scope shall be grouped as change requests (carrying the planning baseline's change label, tenant data), additions without the label, bugs, moved in from another release or project, planned, or added before planning was complete. Each item shall carry the day it joined and, for readers other than executives, who brought it in: the author of the change that did, else its creator or reporter. Nothing shall count or rank additions per person.
- Beside the drivers: each move of the committed date with who, when and why (and the additions just before it); the team's latest date at both ends with what moved it; and, as evidence that never gets a share, requirements open past their due date, ETA or baseline due date, and those with no date.
- The day report shall add one line under "What changed" when the 85% date moved since the previous report, naming the items; it shall lead "Most important" when the verdict worsened or the date moved three working days later or more.
- Ask (Ora) shall answer "why did the date move" and "what impacted the timeline" from `delivery_impact`, read-only, with the same gate as the read: a project's readers, a scrum master for their own projects and pods (another pod's dates only), never a developer. Its answer shall carry the timeline's markers and the link to the scope's row. The same data is served by `GET /projects/{id}/delivery/impact`.

### 4.35 The Jira-Observed Day

**Business requirement:** Every member the check-in asks shall have a day on record, and a day nobody gave in words shall say what moved in the tracker and Git, never be read as green, and never be taken for the person's word. Low-level design: `docs/lld/observed-day.md`.

Functional requirements:

- The system shall build each member's day from the tracker's history (4.7) and Git: per task they hold, the stage moves, resolutions, due date and estimate moves, release changes, assignments, and the merge requests and commits that name it, since their last confirmed or partial answer or their previous check-in time, whichever is later. Changes they made on someone else's issue shall read "worked on"; a task under way with no movement for five days shall say so. It shall name keys, status and stage names, release names, dates and numbers only, never tracker or Git free text.
- A check-in that closes unanswered shall be inferred from that digest first: work moved to Done counts, and no task need be under way. With nothing moved, the earlier rule applies (4.5).
- A reply without a status shall keep its own first words and add what moved, and be inferred when anything did, unknown otherwise.
- On a schedule of its own, every 15 minutes, after each member's nudge time, the system shall fill the day of every member the check-in did not reach (no check-in run for the day, no status, a check-in day of theirs, not on leave): inferred from the digest, else stale or unknown, saying in its first words "Not asked today." when the send is off and "Not reached in chat." when it is on. It shall do so once per member and day, send nothing, and run whether or not the check-in is sent; switching the send off shall remove only the send's own schedules.
- Admins shall switch the fill off per tenant in Admin › Check-ins ("Fill the day from Jira for people who were not asked", on by default), which removes its schedule; the deployment can switch it off for every tenant.
- An inferred day's reason in the rollup shall count its evidence by task: "Inferred from Jira: 2 tasks moved, 1 without movement for 8 days."
- The pod's task table and a developer's own task list shall show, under what was last said, what Jira says of the task today: its status since when, who moved it when that was not the task's own people, the day's other changes, or how long it has not moved. It shall never be merged into what anyone said.
- A scrum master's check-in panel shall say how the pod's day was captured ("3 of 6 replied today · 2 from Jira · 1 no data (no Jira link)"), counted per pod, with why a day has no data (no Jira link, Jira not synced, no chat id, nothing moved), and each inferred person's first line of evidence; for someone who can open Admin, a missing Jira link or chat id links to Admin › Directory, which counts the members with no chat id and with no Jira account. Executives shall still see no pod check-ins.
- The assistant's pod check-in read shall return each inferred day's evidence and the pod's coverage, and say that an inferred day is not the person's word.
- Nothing shall count, rank or compare people's activity.

### 4.36 Jira Hygiene

**Business requirement:** Issues that do not meet the tenant's own rules, above all scope added after planning without the change label that marks an agreed change, shall be found in the synced Jira data and reported, with an owner and a suggested fix, without anyone being asked until an admin decides a rule should ask.

Functional requirements:

- Admins shall define per-issue rules on the Jira hygiene tab, from a blank form or one of eight generic examples; none is on until an admin adds it, and each lists only until an admin switches it to ask. A rule reads each project's, release's or pod's issues (the sets release readiness uses, 4.31), narrowed to counted requirements or every issue type, a stage filter and matchers (label, issue type, title phrase, title words, epic), and finds one condition: added after the planning baseline (4.33) and its grace without a change label, a missing label, an empty field (story points, due date, epic, fix version, priority, assignee, component, severity), no gate items of a kind found by the gates' scan (4.29), no Jira change for some working days in a stage, past its due date while open, or more story points than a limit.
- The change labels shall be tenant data: the scan's own list (default "CR", a generic word) and the baseline's label. No rule shall carry a fixed company label or field name.
- Try on a project shall show, before a rule is saved, how many issues it looks at and finds per scope, and the first issues with what is wrong, who would be asked and the suggested fix. It saves nothing and asks nobody.
- A scan, switched on per tenant (and per deployment with `OPENPROGRAM_HYGIENE_SCAN_ENABLED`), shall run inside the hourly readiness tick and on demand (Check now on Overall), over the issues OpenProgram already syncs, without calling or writing to Jira. Readiness off shall not stop it, nor the other way round. A finding attaches to one issue under one rule in one scope; an unchanged one is not written again. While the Jira sync is failing or behind, a finding shall never close, and a new finding of an asking rule shall wait for fresh data before the day report says it. A finding closes when the breach is gone, or as "left the scope".
- Each finding shall name its owner: the rule's (the assignee, the reporter, the holder of a profile in the issue's pod (4.32), the pod's scrum master, or whoever decides on the project), else the pod's scrum master, else whoever decides. It carries fixed words for what is wrong and a suggested fix filled only with keys, titles, stages, names, field names, labels, numbers and dates; never Jira text.
- People who act on readiness shall waive a finding with a reason, mark it not applicable (only a manager or admin for a rule marked blocking), re-check it after a fix in Jira, or reopen a decision. A waived finding asks nobody while the breach stands. Every action, and every change the scan makes, is audited.
- Overall shall show Jira hygiene, after release readiness, to the product owner, manager, admin and to a scrum master for the projects their pods work on: the rule stated first, each rule's open count, new today and oldest, and per rule its issues with what is wrong, the owner, the suggested fix, days open and the actions, with a pod filter. An executive shall read each rule's counts only, never which issues or who; a developer has no section and is refused by the server.
- The day report shall add one count line under Where we stand ("Jira hygiene: 7 open (2 new today).") while the scan is on, and for each asking rule one ask per owner per scope naming up to five keys ("Checkout Revamp: label 2 additions after planning as changes or take them out: CHK-20, CHK-21"). It waits from the earliest finding's day (the change-label rule's from when the addition passed planning's grace) and climbs the project's escalation matrix (4.30). An ask the gates already raise for the same issue is not repeated.
- The assistant shall answer "is Jira clean", "which stories have no estimate" and "what was added after planning without a change label" from a read-only `jira_hygiene` tool, behind the readiness board's own read rule: counts only for an executive, no tool for a developer.
- Nothing shall count or rank people: findings are about issues, aggregates stop at rules and scopes.

### 4.37 Timeline per Project and Pod

**Business requirement:** Leaders shall see, per project, release and pod, how far the work is against the time used, when its date is likely, and which events moved the date, on the day each happened, in one picture. Low-level design: `docs/lld/timeline.md`.

Functional requirements:

- Overall shall show a Timeline second, after the answer line, to the forecast's readers and to scrum masters. It replaces "Dates by pod" and "How the date moved". Each row runs from its planning baseline (4.33) to its committed date: the project's (or the release picked), the project's releases folded under it, then each pod, worst verdict first. A row without a baseline starts at its first kept forecast day and says so; one without a committed date runs open.
- Each row shall be read in five seconds: its name, its verdict and one plain line ("Likely by 19 Mar · committed 15 Dec · 2 of 10 done", with "team says 4 Dec" only when the team's date is more than a week from the likely one); then a grey track from planning to the committed date with a dark fill for the share done, the likely finish as one segment from the 50% to the 85% date in its verdict's colour (drawn past the committed date with "likely 3 Feb – 19 Mar" when it is late), the committed date as a tick, and today's line. Nothing else is drawn on a row.
- A row shall mark each day something changed with one dot and a count, red when the change pushed the date (scope added without the change label, a bug, a blocker, a requirement reopened, the committed date moved later), grey otherwise (per week on an axis longer than twelve weeks). A dot opens what changed in plain words, with its work items, their stage and, by kind, the change label, whether Jira hygiene (4.36) has it open, who brought it in and what a blocker waits on. Under the chart a short "What changed" list per row says its scope since planning and at most five days, newest first ("9 Oct · 2 requirements added (1 without the CR label)"). Changes are events on work items, counted per day, never per person. The legend has at most five entries: Done, To do, Likely finish, Committed date, Change.
- The axis shall say month starts only, end a little after the latest likely finish or committed date, and fit a wide screen without a scrollbar.
- Picking a row shall point Why the date moved (4.34) under the Timeline at it: the period chips (since planning, or Mark planning complete before a baseline; the last 7 or 30 days; since the date last changed), the server's one sentence, at most three causes as bars from zero (red to the right pushed it later, green to the left pulled it in, the days at the end, each opening its requirements), and short lines for the likely date then and now, the committed date, the team's date and the requirements with no date. The date measured (at the latest likely, or likely) and a table sit behind a Details fold, closed. "How the likely date moved, day by day" (the daily band) is folded under it.
- The picture shall be a text alternative of one server sentence per row, and a Table toggle shall list per row the start, the committed date and its moves, the likely finish, the team's date, done, and what changed by date. Rows and dots shall be reachable by keyboard. At phone width the labels sit above the bars and the page never scrolls sideways: the axis scrolls in its own box, opening on today and the nearest committed date ahead. A past day shall be drawn as it stood that day.
- Who sees what, set by the server per row: product owners, managers, admins and executives every row, whole; a scrum master their own pods whole and the project's other pods dates only, with no project row; a developer no Timeline on Overall and only their own pod's row on its Delivery panel. Blocker changes only for the pod blocker read's readers (never a product owner or an executive); who brought an item in and whether Jira hygiene has it open never for executives or developers.
- Delivery's project panel shall show the same timeline for the project's and its pods' rows (labels above the bars, a shorter change list, no Why the date moved) in place of its date history, and a pod's panel the pod's own row; Why it moved opens Overall's Timeline with the row picked.
- The same data shall be served by `GET /projects/{id}/timeline` and `GET /pods/{id}/timeline`: past days from stored rows only, today live as every read of today is, so a row's dates and Why the date moved under it always agree on now. The assistant's `delivery_impact` (4.34) shall carry the same changes and the link to the row.

## 5. Key Business Data Flows

### 5.1 Read Sync Flow

1. Admin or scheduler dispatches a sync workflow.
2. Workflow invokes the relevant read sync service.
3. Adapter fetches provider-neutral DTOs from the issue tracker or VCS provider (Jira, GitHub, or GitLab).
4. Sync service upserts graph nodes and edges.
5. Sync service appends immutable facts.
6. Sync service records cursor and sync metadata.
7. Persona and rollup views consume the updated graph/facts.

### 5.2 Developer Check-In Flow

1. The tenant-wide schedule, the reconcile pass, or an admin starts a developer check-in.
2. Status Collector builds context from active issues, facts, and recent conversation.
3. Chat provider sends a direct message with a correlation ID.
4. Webhook receives developer reply.
5. Status Collector resolves the reply to the correct check-in.
6. LLM/parser evaluates whether the reply is status, sufficient, or needs clarification.
7. The system records check-in, conversation, parsed signals, and developer status.
8. Asks of other people become cross-person requests, and issue-state claims go to write-back when it is switched on.
9. Rollup services compute affected aggregate status.
10. Persona APIs and console screens display updated status.

### 5.3 Runtime Configuration Flow

1. Admin creates programs, projects, pods, and members, and workstreams only where several teams share one piece of a project's scope.
2. Admin links projects to programs, pods to projects, members to pods, and any workstreams to their projects, pods, and work.
3. Admin optionally imports members from synced directory users.
4. Directory APIs expose configured entities and relationship IDs.
5. Console screens populate selectors and the Delivery navigator from directory APIs.
6. Persona views resolve selected pod/project/program to live rollup and status data.

### 5.4 Portfolio Rollup Flow

1. A viewer opens Today or Delivery, for today or a past viewing date.
2. Persona service loads the program tree for that date.
3. Stored node statuses are used when available.
4. A rollup that is not stored yet is computed for the response only; the rollup schedule stores history.
5. Program tree and heatmap are returned with RAG, source, confidence, and factors.
6. The console renders portfolio heat, the program panel, and the reasons behind each status for drill-oriented review.

## 6. Non-Functional Requirements

- The core domain and application layers shall remain provider-neutral.
- Vendor-specific details shall live in infrastructure adapters, tests, configuration, or documentation, not core business models.
- API DTOs shall be owned at the edge and kept in sync with generated frontend types.
- Authorization shall be centralized and default-deny.
- Raw direct-message content shall not be exposed through persona dashboards or public persona APIs.
- External mutations shall be idempotent where applicable.
- Facts shall be append-only evidence.
- Request handling shall preserve correlation IDs for observability.
- The system shall support fake providers for deterministic local tests.
- Secrets shall not be logged and shall be stored encrypted when persisted.

## 7. Current Phase Boundary

The implemented center of the app is Phase 0 foundation plus much of Phase 1 Sense:

- platform skeleton and hexagonal architecture;
- graph, facts, status, rollup, sync cursor, and conversation persistence seams;
- provider adapters and fakes;
- read-only Jira/GitHub/GitLab sync and live calendar availability checks;
- proactive chat check-ins on one tenant-wide schedule;
- reply parsing, clarification, non-response handling, nudges, escalation, and developer status recording;
- deterministic RAG rollups, stored on a schedule;
- signal-derived risk and drift findings;
- role-scoped persona APIs;
- the React console (Today, Delivery, Signals, Coordination, and the local built-in chat), including viewing a past date;
- narrative briefs, cross-person requests, and Ask the graph;
- admin runtime configuration UI and APIs, including data-source sync status.

Phase 1 does not write to VCS or calendars. Issue-tracker write-back is implemented but off by default: it runs only behind the tenant switch, the write capability, and the developer's own consent (see 4.24). Reconciliation goes as far as the risk and drift rules in 4.19; there is no richer confidence scoring beyond source tags and coarse confidence.

## 8. Roadmap and Planned Features

The product docs describe later phases that are not part of the current implemented core.

### 8.1 Reconcile

Planned requirements:

- Compare developer-stated status against Jira, Git, PR, and CI/CD facts.
- Produce richer confidence scores for human-confirmed versus inferred status.
- ~~Detect drift such as "said done, but no PR merged."~~ Implemented — see 4.19.
- ~~Detect watermelon risk where high-level green hides lower-level red.~~ Implemented — see 4.19.
- ~~Write approved transitions and comments back to Jira.~~ Implemented behind default-off gates — see 4.24.
- Write approved estimates back to Jira.
- ~~Keep every external write auditable and reversible.~~ Implemented for issue-tracker write-back — see 4.24.

### 8.2 Predict

Planned requirements:

- Detect repeated blockers and scope creep.
- ~~Detect stale work.~~ Implemented — see 4.19.
- Forecast sprint, milestone, or release slip probability.
- Detect cross-team dependency stalls.
- Apply smart escalation policies for aging blockers.
- Add advanced visualizations such as flow diagrams, blocker timelines, dependency graphs, and trend sparklines.

### 8.3 Coach

Planned requirements:

- Provide privacy-respecting sentiment and overload signals.
- Suggest load balancing or reassignment options.
- Generate standup summaries and retro inputs.
- Generate stakeholder-ready project updates on demand.
- ~~Support natural-language portfolio queries.~~ Implemented as Ask the graph — see 4.23.
- Maintain decision and blocker memory for future recommendations.

## 9. Explicit Current Out of Scope

- User/profile RBAC administration in the UI. Current member management configures developer graph nodes, while principal roles come from auth settings.
- A web form that replaces the chat check-in. Status collection is chat-based; the console only confirms or corrects a status the system already holds.
- A per-member check-in time. Check-ins go out at one tenant-wide time; a stored per-member time is not used.
- Writes to VCS or calendar providers, and issue-tracker write-back of anything beyond state transitions with a comment.
- Sending narrative briefs to chat.
- CI/CD ingestion as a first-class implemented sync service.
- Predictive delivery risk scoring.
- Burnout, sentiment, or people-health dashboards.
- Free-form answers from outside the graph. Ask the graph (4.23) answers only from the tools the asking role may read.
- Full SSO implementation. The app has an auth seam, a cookie-based OIDC backend-for-frontend, and dev-mode principal support.
