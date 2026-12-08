# Web walk recipe: demos/sdk_demo

How to drive the SDK demo in a browser with Playwright. The demo is a Flutter web harness (never shipped);
the example API is `services/sdk_example` in fake mode. Run everything from the repo root.

## Start

1. Example API (fake mode, no secrets, no network), backgrounded, pid saved: `make serve-example`
   (uvicorn on :8012). `curl -s localhost:8012/health` must return `"mode": "fake"`.
2. Demo, backgrounded, pid saved: `make demo-sdk-web` (debug `web-server` on :8078, runs
   `flutter run -d web-server --web-hostname 0.0.0.0 --web-port 8078 --no-web-experimental-hot-reload
   --dart-define=SDK_EXAMPLE_URL=http://localhost:8012`).
3. Save pids and logs under `tmp/logs/` (`sdk_demo.pid`, `sdk_example.pid`; gitignored).
4. Wait until `http://localhost:8078/main.dart.js` answers. The first compile takes minutes. A cold first
   browser can sit blank: retry on a fresh page.

Rules for the server:
- Serve a DEBUG build. No `flutter build web`, no renderer flags.
- `--no-web-experimental-hot-reload` is mandatory. Without it the debug service wedges after a few connect
  cycles and pages stay blank (dart-lang/sdk#60289). Recover by killing the pid and restarting.
- A debug build does not rebuild while running. Restart it (or `kill -USR2 <pid>`) after code changes.

Sign-in: `/auth` and `/connections` use real sign-in against the fake providers: see "Sign-in walk" below. A page that is
opened signed out first tries `completeWeb()` (the refresh cookie), then `DemoSession.ensureSignedIn()` falls back to
`POST /auth/demo` as `demo-user-1`; `/connections` still does this fallback. Opening `/connections` while signed out therefore silently signs in as the demo user, so the signed-out and uninvited steps must stay on `/auth`. The session cookies are same-site between :8078
and :8012 (same host, different port), so the connect flow's top-level navigation carries them.

## Page setup

- After EVERY full page load (`goto`, `reload`, a redirect back from the consent page) switch the semantics
  tree on when the placeholder is present: `page.locator('flt-semantics-placeholder').dispatchEvent('click')`
  (the demo calls `ensureSemantics()`, so it is usually already gone; click only if present). With the MCP server:
  `browser_evaluate` of `() => { document.querySelector('flt-semantics-placeholder').click(); return 'ok'; }`.
  A real click fails with "outside of the viewport". In-app navigation keeps semantics on. The demo also
  calls `ensureSemantics()` in `main()` as a convenience; do not rely on it.
- Viewports: 1280x800 (desktop, left nav) and 390x844 (phone lane, `/ui`, `/tasks` and the TODO pages; below 600 px the nav is
  a scrolling strip under the page, same `sdk.nav.<id>` ids). Nothing may overflow at 390.

## Selectors

- Convention: `Semantics(identifier: 'sdk.<page>.<element>')`, exposed as the DOM attribute
  `flt-semantics-identifier`: `page.locator('[flt-semantics-identifier="sdk.auth.sign-in"]')`, or
  `getByRole('button', {name: /Sign in/})`. `ValueKey`s are not in the DOM.
- Select or segmented options are `<id>-<value>`. A confirm control is `<id>`, then `<id>-confirm`
  or `<id>-cancel`. Static text is found by text. A labelled card or button exposes only its label.
- Every `sdk.*` text node exposes its text as the semantics label, so read `getAttribute('aria-label')` or
  the accessible name instead of taking screenshots.
- Elements below the fold are absent from the tree: wheel-scroll until they appear.
- `sdk.ui.text-field` is a wrapper: the input is its child. Plain text fields put the caret at the end on a mouse click.
- At 390 px the nav strip scrolls sideways: ids to the right of the visible part are absent from the tree until the strip is
  wheel-scrolled horizontally.
- Helpers in `demos/sdk_demo/e2e/lib.mjs`: `enableSemantics(page)`, `sid(page, id)`, `typeInto(locator,
  text)`, `collectErrors(page)`.
- `locator.fill` empties Flutter fields. Click the field, wait 400 ms, `ControlOrMeta+a`, then
  `pressSequentially(text, {delay: 25})`. A text field has a disabled twin: use `.first()` or `:not([disabled])`.

## Error check (every route, every step)

Zero `[role=dialog],[role=alertdialog]`; empty `pageerror` list; no console message of type `error`
(`page.on('dialog' | 'console' | 'pageerror')`; MCP: `browser_console_messages`); the inline strip
`sdk.errors` is absent (it shows `sdk.errors.count`, newest error first, when the framework reports one).

## Routes

| Route | Nav id | Shows |
|---|---|---|
| `/` | `sdk.nav.home` | Every route, one line each with module and phase |
| `/ui` | `sdk.nav.ui` | `bond_ui` gallery: primitives, inputs, select, confirm, navigation, states; `sdk.ui.last-event` |
| `/api` | `sdk.nav.api` | Three probe buttons and one inline result line |
| `/auth` | `sdk.nav.auth` | Sign-in buttons per fake provider, claims chips, refresh, simulate reuse, break-glass link (flag), sign out |
| `/sync` | `sdk.nav.sync` | Row editor, upload with per-row verdicts, server clock, sync token |
| `/connections` | `sdk.nav.connections` | A card per fake provider, return banner, simulate expiry, the wanted-scope ask card |
| `/tasks` | `sdk.nav.tasks` | Landing: summary, list, quick add, form, run due jobs, mirror ids |
| `/today` | `sdk.nav.today` | The day view (Overdue, Today, No date, Done today), stage banners, the TODO form with priority and links, the fake-clock strip |
| `/capture` | `sdk.nav.capture` | A note field, the review of task and event candidates, accepted events sent count |
| `/calendar` | `sdk.nav.calendar` | Month grid with due markers, the due lane of the selected day, accepted events |
| `/todo-settings` | `sdk.nav.todo-settings` | Work day, lead minutes, quiet hours sentence, zone, phone-alert permission |
| `/inbox` | `sdk.nav.inbox` | Unread badge, polling and watch feeds, the notice list with Done, Snooze, Cancel, undo, the fake-clock strip |

## Walk steps (ids are `[flt-semantics-identifier=...]`)

1. **Home.** `sdk.home.route-<id>` for home, ui, api, auth, sync, connections, tasks, today, capture, calendar, todo-settings, inbox; `sdk.errors` absent.
2. **UI.** Sections `sdk.ui.section-<id>`; widgets `sdk.ui.button`, `.text-field`, `.select`,
   `.select-chips`, `.select-radio`, `.segmented`, `.confirm`, `.banner`, `.table`, `.bottom-tasks`, `.nav-tasks`,
   `.error-state-retry`. Open `sdk.ui.select`: the list expands inline, no dialog. Confirm is two steps:
   `sdk.ui.confirm`, then `sdk.ui.confirm-confirm` (or `-cancel`). Read `sdk.ui.last-event`. Repeat at 390x844.
3. **API.** Click `sdk.api.health`, then `sdk.api.not-found`, then `sdk.api.validation`; after each, read
   `sdk.api.result` (health ok; a not-found message; code, message and hint for validation).
4. **Auth.** The sign-in chain, steps 1 to 5 and 7 of "Sign-in walk" below, in that order. Ids: `sdk.signin.fake-google`,
   `sdk.signin.fake-microsoft`, `sdk.signin.error`, `sdk.signin.break-glass`, `sdk.auth.user`, `sdk.auth.capabilities`,
   `sdk.auth.token-tail`, `sdk.auth.refresh`, `sdk.auth.refresh-result`, `sdk.auth.simulate-reuse`, `sdk.auth.sign-out`,
   `sdk.auth.signed-out`, `sdk.auth.loading`, `sdk.auth.ended`, `sdk.auth.error`, `sdk.auth.force-401` with
   `sdk.auth.force-401-result` and `sdk.auth.renewals`. The break-glass form holds `sdk.auth.email`, `sdk.auth.sign-in`,
   `sdk.auth.sign-in-demo` and `sdk.auth.not-invited`.
5. **Sync.** Click `sdk.sync.add-row` twice and `sdk.sync.add-bad-row` once; read `sdk.sync.queued`, `sdk.sync.rows`.
   Click `sdk.sync.upload`; read `sdk.sync.verdict-0`, `-1`, `-2` (two accepted, one rejected). Click
   `sdk.sync.fix-row`, then `sdk.sync.resend`: the fixed row is accepted. Read `sdk.sync.server-clock` (skew);
   `sdk.sync.fetch-token` shows `sdk.sync.token`: the fake example mints a sync token by default (stand-in endpoint), so it always appears. Errors land in `sdk.sync.error`, notes in `sdk.sync.info`.
6. **Connections.** Start with steps 6 and 8 of "Sign-in walk" (role asks, then Microsoft), then the plain connect round trip. Wait for
   `sdk.connections.list`. Click `sdk.connections.connect-fake-google`. The window leaves
   the app: `:8012/connections/fake-google/go?state=...` sets the nonce cookie and redirects to the fake
   consent page `:8012/connections/fake/consent`; click `#sdk-consent-allow` (plain HTML, a normal click).
   The API redirects to `http://localhost:8078/connections?connection=connected&provider=fake-google`, a full load:
   click the semantics placeholder again. Assert `sdk.connections.return` (it carries the banner label; dismiss it with `sdk.connections.return-dismiss`) and
   `sdk.connections.state-fake-google` (connected). Click `sdk.connections.simulate-expiry-fake-google`: the
   state becomes needs-reconnect; click `sdk.connections.reconnect-fake-google` and repeat the round trip.
   Disconnect is two steps: `sdk.connections.disconnect-fake-google`, then `...-confirm`. Repeat with
   `fake-microsoft`. A failure shows in `sdk.connections.error`; a headless run that cannot navigate shows
   `sdk.connections.start-url`.
7. **Tasks.** Quick add: `sdk.tasks.quick-add`, then `sdk.tasks.quick-add-add`. Form: `sdk.tasks.form-title`;
   checklist input `sdk.tasks.form-checklist-add` and `sdk.tasks.form-checklist-add-button` (twice). A due moment:
   `sdk.tasks.form-due-date` (opens an inline calendar, pick a day), then `sdk.tasks.form-due-time-add`, the time boxes
   `sdk.tasks.form-due-time-hour`, `-minute`, `-meridiem-am` and `-meridiem-pm` (the boxes select their text on focus, so typing replaces it),
   and `sdk.tasks.form-due-time-remove` to clear it. Reminder choice `sdk.tasks.form-reminder` (the options include "Use my
   default"), `sdk.tasks.form-mirror` for the calendar mirror, `sdk.tasks.form-save`. Row `sdk.tasks.row-<id>`; tick a
   checklist item; `sdk.tasks.complete-<id>` completes and reopens. With the mirror on, `sdk.tasks.external-<id>` reads "Calendar: <status>". In fake mode it reads "Calendar: skipped", with or
   without a connected Google account, because it shows an external id ("Calendar: google <event id>") only when the task has an `external_provider`. Turn the mirror off with the per-row toggle `sdk.tasks.mirror-<id>`: `sdk.tasks.external-<id>` is then absent and the row reads "Calendar: off". Click
   `sdk.tasks.reload` after saving or toggling the mirror: the mirror runs after the response as a background task, so the
   first answer does not carry its result yet. Delete is two steps: `sdk.tasks.delete-<id>`, then `-confirm`. Messages:
   `sdk.tasks.info`, `sdk.tasks.error`. Notices for a due time are walked in "TODO checklist walk" below (the Tasks page keeps only `sdk.tasks.run-due-jobs`; the notice list and `show-notices` are gone).
8. **Error check** after every step (section above).

## Sign-in walk (`/auth` and `/connections`)

State chain: each step starts from the state the previous one left, so run them in order in ONE browser context. The example
runs in fake mode with its seeded rows: `demo@example.com` (capabilities include `connections.manage`, `allow_password` true),
`crew@example.com` (no mail asks, `allow_password` false), `demo.microsoft@example.com` (fake-microsoft) and NO row for
`uninvited@example.com`. Lanes: 1280x800 and 390x844. After every full load (including each return from the consent page)
click the semantics placeholder. The fake consent page (`:8012/connections/fake/consent`) is plain HTML: `#sdk-consent-identity`
(select, preselected per provider), `#sdk-consent-email` (free text, wins over the select), `#sdk-consent-set-mail_send` and
`#sdk-consent-set-calendar` (connect only, ticked by default), `#sdk-consent-allow`, `#sdk-consent-deny`.

1. **Surface, signed out.** `/auth` shows `sdk.signin.fake-google` and `sdk.signin.fake-microsoft`, the invite-only line and
   no e-mail form. `sdk.signin.break-glass` is ABSENT (flag off). No dialog.
2. **Sign in.** Click `sdk.signin.fake-google`. The window leaves the app (`POST /auth/signin/fake-google/start` set the nonce
   cookie, then the browser goes to the consent page). Keep the preselected demo identity, click `#sdk-consent-allow`. The
   API redirects to `http://localhost:8078/auth?signin=ok` (full load). Assert `sdk.auth.user`, `sdk.auth.capabilities`,
   `sdk.auth.token-tail`. Cookie proof is behavioural: `document.cookie` holds neither `sdk_example_access_token` nor
   `sdk_example_refresh_token` (both HttpOnly); after a full reload `fetch('http://localhost:8012/auth/me', {credentials:
   'include'})` answers 200 with no bearer, and `POST /auth/refresh` with body `{}`, credentials and the demo origin succeeds.
   Not executed in a browser by the builders: the walker proves it.
3. **Refresh.** Click `sdk.auth.refresh`: `sdk.auth.refresh-result` reads "Refreshed: token ends <tail>" with a new tail, the
   chips are unchanged, no error strip.
4. **Simulate reuse.** Click `sdk.auth.simulate-reuse` (`POST /auth/simulate-reuse`: the example rotates, ages the old row past
   the grace, replays it and answers 401 `refresh_reused`). The page signs out; `sdk.auth.ended` shows "You were signed out
   because this session was used somewhere else. Sign in again." Sign in again as in step 2: it works (a new family).
5. **Uninvited.** Click `sdk.auth.sign-out` first (start signed out). Click `sdk.signin.fake-google`, type `uninvited@example.com`
   into `#sdk-consent-email`, allow. The return is `/auth?signin=error&reason=not_invited`: `sdk.signin.error` shows the inline
   message and `GET /auth/me` answers 401. No user row exists.
6. **Role asks.** Sign in as the demo identity again. Open `/connections`: two sets are wanted and ungranted, "Send mail"
   (`sdk.scopes.ask-mail_send`) and "Calendar" (`sdk.scopes.ask-calendar`). Click the mail ask. First decline: untick
   `#sdk-consent-set-mail_send` (or click `#sdk-consent-deny`) and allow. The return is `/connections?connection=error&reason=
   consent_declined`, the banner reads "You did not allow that access. You can allow it later.", NO row was stored and the set is
   still wanted. Ask again, leave both ticked, allow: the set is granted and the Google connection is connected. Each set is its own ask: if only the mail set was granted (calendar unticked), the calendar ask stays until it is granted too.
   The ask stays inline, no dialog.
7. **Break-glass.** Sign out. Stop the example and restart it with `SDK_EXAMPLE_BREAKGLASS=1 make serve-example`, then reload `/auth`:
   `sdk.signin.break-glass` is visible and opens the inline e-mail form (no dialog). `demo@example.com` signs in
   (`sdk.auth.sign-in`); `crew@example.com` answers 403 `provider_not_allowed` in `sdk.auth.error`. Restart without the flag afterwards.
8. **Microsoft.** Sign out, then `sdk.signin.fake-microsoft` with its preselected demo identity. `/connections` shows the Microsoft
   connection connected at once (full scopes at sign-in) and the wanted list is empty.
9. **Phone lane (390x844).** Steps 1, 2 and 6 wrap without horizontal overflow; the ask card and buttons stay reachable.
10. **Error check** after every step: no dialog, no console error, no `pageerror`, `sdk.errors` absent.

## TODO checklist walk (`/today`, `/capture`, `/calendar`, `/todo-settings`, `/inbox`)

Contracts: `docs/contracts/tasks.md`, `docs/contracts/notices.md`. Lanes: 1280x800 and 390x844 for everything. The simulator
step is in `docs/test/MOBILE.md`. Fake mode only. The numbers are the walk plan's step numbers (step 10 is the simulator).
The example is in fake mode with the demo user `demo@example.com`, a pretend model and a pretend Apple sender.

Routes the walk uses on the example (`:8012`), besides the task and notice routes of the contracts:

| Route | Use |
|---|---|
| `GET /fake/clock`, `PUT /fake/clock` `{now: "<iso Z>" or null}` | pin the server clock to an instant, or release it (fake mode only). A tick with no pin releases the clock |
| `POST /jobs/tick` `{now}` | runs the sweep (claims the notices due at `now`, writes inbox rows, queues push), then delivers, then runs due jobs. Answer: `{ran, sweep: {claimed, skipped, queued, repaired, errors}, deliver: {leased, sent, retryable, unregistered, failed, superseded, unrouted}}` |
| `GET /fake/push/sent` | what the mock Apple sender received: `token`, `title`, `body`, `collapse_id`, `data` |
| `PUT /fake/capture` `{down}` | switch the pretend model off (true) or on |
| `PUT /fake/capture/limit` `{limit}` | tighten the per-person parse limit, to reach 429 `capture_denied` |
| `GET /capture/events`, `POST /capture/events` | the accepted-event stub (in memory, fake mode only) |

The fake clock: `/today` and `/inbox` show a strip with `<page>.clock-now` (an ISO instant), `<page>.clock-tick`,
`<page>.clock-real` and `<page>.clock-state`. Type an instant, click Tick: the page calls `PUT /fake/clock`, then
`POST /jobs/tick` with the instant, then moves its own clock there and re-reads. `clock-real` (Real time) unpins it. Errors show in
`<page>.clock-error`. Reset by deleting `services/sdk_example/out/`. Ids below use the page id: `sdk.today`, `sdk.capture`,
`sdk.calendar`, `sdk.todo` (the settings page), `sdk.inbox`. A plain tap on a phone notification opens `/today` and shows
`sdk.today.opened` (dismiss with `sdk.today.opened-dismiss`).

1. **Today, by hand.** `/today`: fill `sdk.today.form-title`, pick priority high (the high option under `sdk.today.form-priority`), add a contact link with `sdk.today.form-links` (type a name, pick a result inline),
   a due date today, `sdk.today.form-save`. The task appears in `sdk.today.section-today` (row `sdk.today.row-<id>`) with the
   high-priority chip and the link chip (`sdk.today.row-<id>-link-<n>`).
2. **Capture.** `/capture`: type "Call Sam tomorrow, send the estimate by Friday, and lunch with Dana at noon" in
   `sdk.capture.text`, click `sdk.capture.parse`. The pretend model answers its fixed fixture whatever is typed: the drafts are "Call Sam", "Send the appraisal to Dana" and "Day off" (two tasks and one event). Flip one between task and event (`sdk.capture.review-item-<n>-kind-task` / `-kind-event`), accept
   (`sdk.capture.review-accept`; `-discard` drops the review, the draft notice is `sdk.capture.review-notice` and a discarded count `sdk.capture.review-dropped`; the answer line is `sdk.capture.result`). The two accepted tasks are due tomorrow and Friday, so they are NOT on `/today`: find them on `/tasks` and on `/calendar` on their days. `sdk.capture.events-sent` reads "Events sent: 1".
   Nothing is created by parsing alone.
3. **Capture, model off.** Click `sdk.capture.model-off` (it calls `PUT /fake/capture {"down": true}`), parse again: one draft with the low-confidence mark and a degraded note, never an error. Switch it back.
   `PUT /fake/capture/limit {"limit": 0}` then parse: the inline error reads the capture label "Too many notes in a short time. Try again in a minute." (429 `capture_denied`; the text is `CaptureLabels.captureDenied` in the source). Starting a new parse clears the old review.
4. **Calendar.** `/calendar`: the month cell of a day with TODOs has the id `sdk.calendar.grid-<YYYY-MM-DD>` and a label like "12, 2 due" or "12, 2 overdue": click this cell to select a day and read the label from it. The count marker inside the cell is `sdk.calendar.marker-<YYYY-MM-DD>`, whose own label is the count text ("2 due"); the
   due lane of the selected day lists the day's TODOs with their local times. An accepted event shows as
   `sdk.calendar.event-<n>`. A past event reads "Missed", never "Overdue". The calendar follows the fake clock: `sdk.calendar.clock-state` reads "Clock: real time (today yyyy-mm-dd)" or "Clock: <iso> (today yyyy-mm-dd)", and today and the first selected day follow it unless you already picked a day. Set the clock on `/today` or `/inbox`, then open `/calendar` and check the state line.
5. **Settings.** `/todo-settings`: change the end of the work day to 18:00 (`sdk.todo.settings-end`; also `settings-start`, `settings-lead`, `settings-quiet`), save
   (`sdk.todo.settings-save`). A date-only TODO's due time is not shown on its `/today` row: check that it moved to 18:00 local through `GET /tasks` (`due_at`) or the calendar lane. Change the zone
   (`sdk.todo.settings-zone`, pick a result `sdk.todo.settings-zone-result-<n>` (the chip `sdk.todo.settings-zone-picked-0` then shows the chosen zone), then `sdk.todo.settings-save`; the current zone reads in `sdk.todo.zone-state`, and shows the device zone before any change, because the device reports its zone on sign-in): the date-only due time follows (see `GET /tasks`). A timed TODO keeps its instant. Tick the clock across a stage after the change:
   no duplicate notice (the ledger key holds, `GET /notices` shows one row per stage).
5a. **Settings reset.** Still on `/todo-settings` after step 5. (On a fresh page `settings-reset-zone` is already present: the device zone is stored at sign-in, so the zone is the person's own value.) Each field the person set shows an inline "Reset to default"
   control (`sdk.todo.settings-reset-zone`, `-reset-start`, `-reset-end`, `-reset-lead`); a field that follows the app default
   shows the text "Default" instead. After step 5, `settings-reset-end` and `settings-reset-zone` are present and
   `settings-reset-start` is not. Click `sdk.todo.settings-reset-end`: the field returns to the app default (17:00, or
   `SDK_EXAMPLE_END_OF_DAY`), the control is replaced by the text "Default", `GET /tasks/settings` lists `overridden`
   without `end_of_day`, and a date-only TODO's `due_at` in `GET /tasks` moves back to the default end of day. No dialog opens.
6. **Stages in the app.** Create a timed TODO due at a minute you choose, with "Use my default" reminder (60 minutes).
   On `/today` set `clock-now` to 30 minutes before the due time and Tick: the stage banner
   (`sdk.today.task-<id>.banner`) says due soon and the inbox gains one notice. Tick to the due time: the banner changes
   to due now, a second notice. Tick 20 minutes after: past-due, a third notice. The Overdue section holds the task.
   `sdk.inbox.badge` equals the unread count of `GET /notices`.
7. **Inbox, two feeds.** `/inbox`: `sdk.inbox.feed-polling` and `sdk.inbox.feed-watch` list the same notices. Read and
   dismiss one (`sdk.inbox.list.row-<id>-dismiss`), switch feeds and back: the state persists.
8. **Complete.** Click `sdk.today.complete-<id>` on the TODO: no further notice on the next Ticks, its unread notices are put
   away (the badge drops), and `sdk.today.undo` reopens the task.
9. **Two paths, one stage.** Tick the same instant twice (or open the task from two tabs): the inbox still has one notice per
   stage and the web demo has no registered device, so `GET /fake/push/sent` is empty on web; the one-message-per-stage push half is covered by the example's tests.
10. **Simulator.** The local notification, its permission and the three buttons: see `docs/test/MOBILE.md`.
11. **No dialogs.** At 1280x800 and 390x844, on all five pages: zero `[role=dialog],[role=alertdialog]`, no console error, no
    `pageerror`, `sdk.errors` absent.
12. **Three actions, two places.** On a notice row (`sdk.inbox.list.row-<id>-done`, `-snooze`, `-cancel`) and on the stage
    banner (`sdk.today.task-<id>.banner-done`, `-snooze`, `-cancel`) the results match: Done completes, Snooze puts the notice
    or banner away and the next stage still arrives, Cancel cancels the task. An assignee who does not own the task sees no
    Cancel on either (sign in as the assignee, or assign the TODO to another seeded user).
13. **Overdue moves.** A TODO due at a time today moves from Today to Overdue when the clock passes the time: in the list
    (`sdk.today.section-overdue`), in the count in its header, and in the calendar lane and grid label together (read `sdk.calendar.clock-state` first; pick the day if you had already chosen another). The word
    "overdue" appears on no event.
14. **Past-due series.** Tick the clock day by day from the due time: one notice each morning at the start of the work day
    (08:00 local), the last one marked "Last reminder", none after it (5 mornings by default). The task still shows as overdue.
    (These are the default timing; with a `StagePolicy` see `docs/contracts/notices.md`, Configurable stages.)
15. **Quiet hours in words.** On `/todo-settings` the quiet hours sentence names the hours (after the end of the work day
    until its start). Move the end of the work day: a date-only TODO's notice arrives at the new time, and a TODO timed for
    the evening still alerts in the evening.
16. **Error check** after every step. One console 401 from `POST /auth/refresh` on the first signed-out page load is expected: the demo tries the refresh cookie before it falls back to the demo sign-in. Every other console error fails the check.

## Adopter lever: pin the clock and run the sweep once

An adopting app gets the same walk levers as the example with three small pieces. None of them is on in production.

1. **Mount the router behind your own flag.** One `Clock` (`bond_service_kit.Clock`) is the app's only source of "now": routes,
   the sweep and the sync upload read it. Mount `fake_clock_router` with a switch the app owns and an auth dependency:

   ```python
   app.include_router(fake_clock_router(app.state.clock, enabled=lambda: settings.walk_mode,
                                        dependencies=[Depends(current_user_id)]))
   ```

   With the flag off every request answers 404 before the body is read and before auth runs. The library reads no
   environment: the flag is yours (the example uses `settings.mode == "fake"`).
2. **Pin and release.** `PUT /fake/clock {"now": "2026-11-09T09:30:00Z"}` pins the app clock; `GET /fake/clock` reads it back;
   `{"now": null}` releases it. Pass the clock to `bond_sync_py.upload(..., now=app.state.clock.now)` so the upload's
   `server_now` follows the pin (a phone's `ServerClock` then follows too).
3. **Run the sweep once.** Call your own sweep as of the pin: the example's `POST /jobs/tick {now}` (fake mode), or
   `python services/sdk_example/scripts/sweep_interval.py --once --now 2026-11-09T09:30:00Z`, which prints one JSON line
   with the claimed counts. In a worker built on `bond_jobs.run_cli`, `--once` runs each entry once and exits 0 or 1.

Walk the day-boundary and notice stages by pinning, running the sweep once, and reading `GET /notices`. To start from old
data, set `SDK_EXAMPLE_GRANDFATHER_BEFORE` (an app: pass `grandfather_before=` to `sweep_due`) to the activation instant:
a task due before it sends nothing on any later pass.

## Cleanup

Kill the pids in `tmp/logs/` (`kill $(cat tmp/logs/sdk_demo.pid) $(cat tmp/logs/sdk_example.pid)`) and confirm
ports 8078 and 8012 are free. State lives in `services/sdk_example/out/` (gitignored); delete it to reset.
`demos/sdk_demo/e2e/` holds `package.json`, `playwright.config.mjs` (one worker, base URL
`http://localhost:8078`, no `webServer` block) and `lib.mjs`; run `npm install` once, then `npx playwright test`.

# Web walk recipe: demos/roof_demo

> The roof service was removed in 0.6.0; this recipe no longer applies.

The roof demo is a Flutter web harness for `bond_roof_ui` against the `roof_measure` service. Run everything from
the repo root. Written from the 2026-11-11 roof-module-v1 walk.

## Start

1. Service, backgrounded, pid saved: `ROOF_MEASURE_AUTH=off ROOF_MEASURE_HOST=127.0.0.1 ROOF_MEASURE_DEBUG=1
   DATA_DIR=tmp/walk-data services/roof_measure/.venv/bin/uvicorn roof_measure.api:app --host 127.0.0.1 --port 8011`
   (`tmp/logs/roof_measure.pid`). `curl -s localhost:8011/healthz` must return `{"status":"ok", ...}`. Auth off is
   allowed only on a loopback host; `ROOF_MEASURE_DEBUG=1` exposes the fixture routes the demo's "(service)" chips use.
   A real-address job needs the network (Census, Overpass, USGS 3DEP); the address comes from the gitignored
   `local/spike-sites.json` and must never be written into a record.
2. Demo, backgrounded, pid saved (`tmp/logs/roof_demo.pid`): from `demos/roof_demo`, `tool/sync_fixtures.sh` then
   `flutter run -d web-server --web-hostname 0.0.0.0 --web-port 8077 --no-web-experimental-hot-reload
   --dart-define=ROOF_SERVICE=http://localhost:8011`. Same server rules as the SDK demo above (debug build,
   no hot reload, restart after code changes). Wait until `http://localhost:8077/main.dart.js` answers.
3. CORS: the service's default origin regex allows localhost, so :8077 → :8011 works without a flag.

## Page setup

- The demo does NOT call `ensureSemantics()`: after every full load click the placeholder,
  `page.locator('flt-semantics-placeholder').dispatchEvent('click')`, before any locator.
- No `flt-semantics-identifier` attributes exist in this demo. Locate by role and accessible name:
  `getByRole('button', {name: 'Measure'})`, `getByRole('button', {name: /EN|ES/})` (segmented buttons),
  `getByRole('checkbox', {name: 'roof_measurement_0.2_pass', exact: true})` (fixture chips are ChoiceChips and
  expose role checkbox; a "(service)" variant appears only for a service fixture that is not bundled),
  `getByRole('textbox')` (the address field), `getByText(...)` for inline status, totals rows and
  warnings. Method segments are `getByRole('button', {name: 'LiDAR', exact: true})` etc. (labels Auto, LiDAR, LiDAR + agent,
  Solar + agent); `EN`/`ES` need `exact: true` because "EN" also matches the agent labels.
- Viewports: 1280x800 and 390x844. Below 600 px the report strip switches to the compact layout (800x1000 design
  size, two-column legend); above it the wide layout. Nothing may overflow at 390.
- Print and Save/Share PDF: Print calls `Printing.layoutPdf` (the browser print dialog is allowed by the no-popups
  rule; headless Chromium never fires `beforeprint`, so assert the iframe the package inserts or SKIP); Save PDF
  and Share PDF both download the file on web. Playwright: `page.waitForEvent('download')`. The PDF is vector:
  about 12 KB for three Letter pages with the Roboto subset embedded.
- Restarting the demo web-server while a page is open yields a one-off requirejs "Script error for
  web_entrypoint.dart" page error; reload after `main.dart.js` answers again. Playwright's `isMobile`/`hasTouch`
  emulation raises a Flutter "ViewInsets cannot be negative" assertion at load; use a plain 390x844 viewport.
- The service is a separate process: restart it after service code changes, or lazy imports fail with ImportError.

## Walk steps

1. **Load.** Heading "Roof measurement demo" (the browser tab title is "Roof demo"); address field, method segments
   labelled Auto / LiDAR / LiDAR + agent / Solar + agent (values auto, lidar_skeleton, lidar_agent, solar_agent),
   Measure, EN/ES, "Load fixture" chips.
2. **Pass envelope.** Click the `roof_measurement_0.2_pass` chip: diagram visible, totals table with the paired
   variant rows (drip edge eave / eave+rake; ridge cap ridge / ridge+hip), the verdict line, the generated-at line.
3. **Spanish.** Click `ES`: every label changes (e.g. "Aleros"), no overflow, chips still work. Click `EN` back.
4. **390x844.** Repeat 2 at the phone viewport: compact layout, legible, no overflow, buttons reachable.
5. **PDF.** Click Save PDF: a download named `*.pdf` whose first page is the length diagram (size > 20 KB).
   Print: the dialog is the browser's; assert the call was made (a `beforeprint` listener) or SKIP headless.
6. **Adjusted and fail.** Load `roof_measurement_0.2_adjusted` and `_fail`: the verification line shows the
   verdict label and the first note. There are no "(service)" chips when every service fixture is also bundled
   (the demo hides duplicates); `GET /fixtures` on :8011 lists the same ten names.
7. **Service job.** Type an address from `local/spike-sites.json` (one that measured in the spike), method
   `lidar_skeleton`, click Measure: the inline status goes queued → running → done within 90 s and the report
   renders; or an inline `code: message` error line on failure. No dialogs.
8. **Wrong token.** Not walkable with auth off; SKIP (covered by `tests/test_auth.py`).
9. **Error check** after every step: no `[role=dialog]`, no console error, no `pageerror`.

## Cleanup

`kill $(cat tmp/logs/roof_demo.pid) $(cat tmp/logs/roof_measure.pid)`; confirm :8077 and :8011 are free;
`rm -rf tmp/walk-data tmp/handtest`.

# Web walk recipe: services/sdk_example signing page

The signing page of `bond_esign`, served by `services/sdk_example` in fake mode. This is a plain HTML page, NOT
Flutter: no semantics placeholder, no `flt-*` elements, ordinary CSS selectors. Run everything from the repo root.
The page sends a strict Content-Security-Policy (`default-src 'self'; img-src 'self' data:; style-src 'self';
script-src 'self'`), so a console CSP violation is a failure.

## Start

1. Example API, backgrounded, pid saved (`tmp/logs/sdk_example.pid`): `make -C services/sdk_example serve` (uvicorn
   on :8012). Fake mode is the default (`SDK_EXAMPLE_MODE=real` turns it off; the demo routes then answer 404).
   `curl -s localhost:8012/health` must return `"mode": "fake"`. If an older `out/sdk_example.db` exists, run `make -C services/sdk_example migrate` first (startup refuses a database behind head: "run make migrate"), or remove that file for a fresh demo database.
2. Create a demo request: `curl -s -X POST localhost:8012/esign/demo -H 'content-type: application/json' -d '{}'`
   returns `{"request_id": ..., "sign_url": "/esign/sign/<token>"}`. Body keys, all optional: `expires_in_seconds`
   (negative gives an already expired request), `allow_typed`, `allow_drawn`, `signer_name`. Open
   `http://localhost:8012` plus `sign_url`.
3. Sign in as the demo user (needed for the job tick and the evidence): `curl -s -c tmp/jar -X POST
   localhost:8012/auth/demo -H 'Origin: http://localhost:8078' -H 'content-type: application/json'
   -d '{"user_id":"demo-user-1"}'` (the cookie lands in `tmp/jar`; the Origin header is required).
   Run one job tick: `curl -s -b tmp/jar -X POST localhost:8012/jobs/tick -H 'Origin: http://localhost:8078'
   -H 'content-type: application/json' -d '{}'`; the `ran` list in the answer holds an `esign_complete` job.
4. Void a request for step 8: `POST /esign/demo/{request_id}/void`.

## Page setup

- Viewports: 390x844 (primary) and 1280x800. Nothing may overflow horizontally at 390.
- Selectors (from `bond_esign/webform.py`): the form `form[data-bond-esign]`; consent checkbox
  `input[name=consent_accepted]`; name field `input[name=typed_name]`; tabs `[role=tab][data-mode=drawn]` and
  `[role=tab][data-mode=typed]` (hidden until the script runs); canvas `canvas`; clear button `.bond-esign__clear`;
  submit `button[type=submit]` (class `bond-esign__submit`); error line `.bond-esign__error`; the closed notice
  `.bond-esign--closed`. Hidden fields: `mode`, `consent_version`, `drawn_png`.
- Drawing: pointer events on the canvas (`page.mouse.move/down/move/up` over its bounding box). The canvas needs a few
  strokes with at least 12 by 6 pixels of ink, or `sign()` refuses it.
- The submit button is disabled with JavaScript until consent is ticked and there is a typed name (Type) or ink (Draw).
- Without JavaScript: a browser context with `javaScriptEnabled: false`; the tabs and canvas stay hidden.
- The page is served without cache (`Cache-Control: no-store`); reload shows the current state.

## Walk steps

1. **Open the link.** Heading is the document title; a link "View the document (PDF)"; the consent text sits in the
   page as paragraphs (not behind a link); the panel is a form with the checkbox, "Your full name", Draw and Type tabs,
   and "Sign and accept". Submit is disabled.
2. **Gates.** Tick consent with no name and no ink: submit still disabled. Switch to Type, enter a name: enabled.
3. **Draw.** Switch to Draw, draw with the pointer: enabled with consent ticked. Click Clear: the canvas empties and
   submit is disabled. Draw again.
4. **Rotate and resize.** Change the viewport 390x844 to 844x390 and back, and to 1280x800: the strokes are still
   there and not blurry; submit state unchanged.
5. **Submit.** Tick consent, submit: a 303 back to the page; it now says "Your signed copy is being prepared." and
   shows no form. No dialog, popover or overlay appeared at any point (`[role=dialog]`, `dialog`, `[aria-modal]`
   absent). Outside the canvas the page scrolls normally.
6. **Job and download.** Run the tick (Start step 3), reload: a "Download signed copy" link. Open `signed.pdf`:
   the original pages plus a certificate page (name, time, IP, hashes, event timeline); the signature sits on the line
   beside "Accepted by (customer)". Render the pages to images and LOOK at them: placement, scale, nothing clipped.
7. **Replay.** Post the same form again (`fetch` the form body to the same URL): the answer is a 303 back; no second
   signature, same state; the evidence shows one `signed` event.
8. **Closed pages.** Create a request with `expires_in_seconds: -60` and another, then void it: opening either shows
   one plain sentence in `.bond-esign--closed`, no form.
9. **No JavaScript.** With JavaScript disabled, type a name in the name field, tick consent, submit: it signs
   (a `<noscript>` hint says typing works without JavaScript).
10. **Evidence.** Sign in as the demo user (Start step 3), then `curl -s -b tmp/jar localhost:8012/esign/requests/<request_id>/evidence`:
    `chain.ok` true, `check.ok` true, event kinds in order `created`, `token_issued`, `viewed`, `consent_given`,
    `signed`, `document_built`, `completed`, then `downloaded` after the download (a declined request: `created`, `token_issued`, `viewed`, `declined`).
11. **Decline.** Open a fresh request (Start step 2), at 390x844 and again at 1280x800. Under the sign button there is
    a quiet link "Decline to sign" (at least 44px tall, not a second primary button). Expand it: a "Reason
    (optional)" field and an outlined "Decline" button appear; nothing is posted yet. Type a reason, press Decline: a
    303 back to the page, which now shows `.bond-esign--closed` with "You declined to sign this document. Nothing was
    signed." and no form. Reload: the same message. The evidence shows one `declined` event with the reason. No
    dialog, popover or overlay at any point; nothing overflows at 390. With JavaScript disabled it works the same.
12. **Error check** after every step: no console error, no CSP violation, no `pageerror`, no dialog.

## Cleanup

`kill $(cat tmp/logs/sdk_example.pid)`; confirm :8012 is free; `rm -f tmp/jar`. The demo database is
`out/sdk_example.db` (gitignored).
