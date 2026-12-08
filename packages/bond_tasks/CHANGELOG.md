# Changelog

## 0.2.0 - unreleased
- Configurable reminder stages: `StagePolicy` (`overdueAfterMinutes` 15, `dueWindowMinutes` 15, `dailyAt` start of day, `maxPast` 5 or null for an endless series, `quietHours` all, `noneSilencesAll` false; caps 1 <= window <= overdue <= 10080, maxPast null or 0..3660, enforced by asserts), `StagePolicy.fromJson`, enums `DailyAt` and `QuietHours` (each with `wire` and `fromWire`). `TaskPrefs` gains `policy` (give `policy` or the legacy `maxPast`, not both: an assert); `TaskPrefs.maxPast` stays as the legacy reader, `TaskPrefs.stagePolicy` is what stage code reads. Defaults reproduce the old model exactly. New rule: `due` is current until the earlier of the next stage and `dueAt + dueWindowMinutes`; after that and before past 0 nothing is current (`currentStage` null, `stageOf` none). Past 0 starts at `dueAt + overdueAfterMinutes` and is left out when it would not start before past 1. `QuietHours.none` switches off both quiet-hours rules (`sendAt` and `isSendableNow`). `noneSilencesAll` with remind setting `kRemindNone` (-2 exactly) gives no stages at all.
- `stageTimes` and `stageTimesFor` take `through`: the upper bound of the listing. Without it an endless series lists to now + 7 days; a finite one lists everything, as before. An endless series is generated only around the question asked, so a task open for years costs a handful of stages.
- `Task.snoozedUntil` (getter over `extras['snoozed_until']`: a `DateTime` or an ISO string, no offset = UTC, anything else null; UTC). A stage that starts before it is not listed, never current (null, not the previous stage) and never sendable. App-owned: an app keeps the column and writes it; `toJson` still has the 24 `TaskItem` keys and `kTaskItemKeys` is unchanged. Clearing it when the deadline moves is the app's job.
- A legacy `TaskPrefs(maxPast: n)` with n outside 0..3660 now trips a debug assert when the stage code reads it. `StagePolicy.fromJson` clamps server values to the caps (release builds drop asserts).
- `task_stage.dart` is split with `part`: `stage_policy.dart` and `stage_plan.dart`; no new name besides those above reaches the barrel.
- Fix (K1): new `ChecklistItem.unticked` (default false, not stored, not read from JSON, not part of equality) is set by `copyWith(clearDone: true)`; only such an item sends `done: false`. Every other item sends no `done`, as before. The server already unticks on `done: false`; before, an untick never reached the server (REST or sync) because an omitted `done` means "no change". Fixed on the client side. A client that omits `done` still means no change (server unchanged). `fromJson` ignores `done`. `ChecklistItem.toStoredJson()` is the server-answer shape (`id`, `text`, `done_at`, never `done`); `Task.toJson` uses it, and `toJson` is built from it, so the two cannot drift. Last writer wins only for items the user ticked or unticked in that edit; a stale copy re-sent with a new item cannot untick another person's tick. A stale copy that still holds a tick re-ticks an item someone else unticked since (the server takes `done_at` as sent; unchanged from before). A ticked item sends `done_at` only (`done: true` would make the server stamp its own clock). Changed default: only an explicitly unticked item gains `done: false`.
- K2: `TaskSettingsStore` (`get`, `update`), implemented by `TaskSettingsApi`; `ZoneReporter.api` is typed `TaskSettingsStore` (was `TaskSettingsApi`; constructing it with a `TaskSettingsApi` still compiles, but code that reads `reporter.api.prefix` or `.client` no longer does, since the field is the interface).
- Capture rich mode (read side): `EventCandidate.location`, `notes`, `durationMinutes`, `attendees` (names, never matched to people; default empty) and `TaskCandidate.notes`, read from the keys `location`, `notes`, `duration_minutes`, `attendees` and `notes` when the server sends them. Absent keys read as null (empty list), so every existing candidate is unchanged. The rich keys are read tolerantly: a wrong type (`location: 5`, `notes: {}`, `attendees: "Dana"`, `duration_minutes: true`) reads as null or empty and does not fail the parse; `attendees` keeps only non-blank strings; `duration_minutes` must be a whole number above zero. The required v1 keys stay strict. `copyWith` keeps them and has `clearLocation`, `clearNotes`, `clearDurationMinutes`, `attendees:`; `TaskCandidate.toDraft` carries `notes` into `TaskDraft.notes` (null when absent).
- `Task.extras` (`Map<String, Object?>`, default empty): every key outside `kTaskItemKeys`; kept by `copyWith`, never written by `toJson`. `Task.copyWith` also takes `ownerName`, `assigneeName`, `extras`.
  `TaskDraft.extras` and `TaskPatch.extras` are merged into `toJson` after the known keys and never override one: a known wire key (`kTaskItemKeys`, `time_zone`) in them is dropped. `Task.fromJson` gives an unmodifiable `extras`. A bool extra is stored as 0/1 by a SQL store and reads back as `int`. A new standard server key the client does not know lands in `extras`.
- `TaskTicker.tick()` (minute tick now, day tick if the local date changed); `TaskClock.offsetBy(Duration)`.
- `TaskSettings.overridden` (`Set<String>?`, null when the server did not say), `overriddenKnown`, `isOverridden(field)` (false when unknown), `kTaskSettingFields`; `TaskSettingsPatch.reset` sends an
  explicit null per name; `SettingsLabels.resetToDefault`, `usingDefault`, `resetTimeZone`, `resetWorkDayStart`, `resetWorkDayEnd`, `resetLeadMinutes`, `resetNameFor(field)`. `toJson` writes `overridden` only when it is not null.
- Fix: `TaskTicker` takes its first day from the clock at construction, so the first `tick()` after a jump over midnight emits a day tick.
- `TaskLabels.moreLinks` / `moreLinksText(n)`; `CaptureLabels.captureDenied` now reads "Too many notes in a short time. Try again in a minute."
Removed
- `Task.remindAt` and `Task.remindedAt` (and the `remind_at`, `reminded_at` wire keys); the queued reminder is gone.
- Changed: `TaskDraft.remindMinutesBefore` defaults to -3 (`kRemindUseDefault`).

- `Task.priority` (`TaskPriority`) and `Task.dueAt` (keys `priority`, `due_at`, right after `due_time`);
  `TaskDraft` and `TaskPatch` gain `priority`, `dueAt`, `timeZone`; `TaskFilters.timeZone`; `kRemindUseDefault` (-3);
  `Task.copyWith`.
- `TaskToday`, `TaskTodayCounts`; `ParseResult`, `CaptureItem` (`TaskCandidate`, `EventCandidate`), `LinkCandidate`,
  `LinkOption`; `TaskSettings`, `TaskSettingsPatch`, `TaskSettingsApi`; `LinkSearch`; `TimeZoneSource`, `ZoneReporter`.
- `TasksApi`: `today`, `cancel`, `parse`, `searchLinks`; every task call accepts `timeZone`.
- `TaskRepository`, `RemoteTaskRepository`, `TaskController`, `TaskControllerState`, `TaskClock`, `TaskTicker`,
  `deviceDueAt`, `isOverdue`, `dayFor`, `TaskStage`, `NoticeAction`, `TaskPrefs`, `StageTime`, `stageTimes`,
  `currentStage`, `stageOf`, `deadlineToken`, `noticeId`, `fnv1a31`, `inQuietHours`, `kNoticeCategory`.
  All of these are implemented.
- Stage schedule: `stageTimes` (device zone, each stage with `last` and `sendAt`), `stageTimesFor(userId:)`,
  `currentStage` and `stageOf` (optional `userId`), `isSendableNow`, `kMaxLeadMinutes`. A date-only task with no
  `dueAt` is scheduled from the device's end of day (another user's: mornings only).
- `RemoteTaskRepository`: device date and zone on every read, `due_at` only for a timed task, `watchOpen()` after
  `refresh()` and writes. `TaskController`: `states` replays the current state; optimistic `complete`, `undo`,
  `refreshDerived` (moves a task that became overdue from `today` to `overdue`; `load` reads every page). `ZoneReporter`: reports a changed zone once, retries after a failure.
- `TaskLabels` gains priority, stage and action strings; `CaptureLabels`, `SettingsLabels`.
- `TaskLabels`: `remindDefault` reads "Use my default"; new strings `noPriority`, `links`, `linkHint`, `removeLink`,
  `todayEmpty`, `laneEmpty`, `anytime`, `dueMarker`, `overdueMarker`, `markerText()`. `CaptureLabels`: `itemTitle`,
  `removeItem`, `noDate`, `searchLink`, `searchLinkHint`, `kindSwitch`. `SettingsLabels`: `invalidTime`, `sameTimes`,
  `invalidLead`.
- Review fixes: `RemoteTaskRepository` lets only the newest re-read emit and reads once for the first listener of
  `watchOpen()`. `TaskController`: only the newest `load` applies and it leaves out tasks completed since it began;
  `undo` waits for an in-flight `complete`; a second `complete(id)` shares the running call; a task that left the
  open stream without this screen completing it triggers one debounced `load` (`reloadDelay`, default 500 ms,
  cancelled by `dispose`) so counts like `doneToday` refresh. Malformed "HH:MM" prefs read as 08:00 / 17:00.
  `make test` runs in `America/Los_Angeles`.
- `sectionTasks(open, nowUtc, ...)`: the day sections derived on the device (overdue; undated; today = every other
  open task whose day is today or earlier; a later day is in none). `TaskController` uses it on load, on each
  open-list emission and in `refreshDerived`; a failed `complete` restores only that task.
- Stage times for a date-only task with a known `dueAt` count the morning slots and the morning close from the
  device-local date of `dueAt` (the dueDate string only when `dueAt` is unknown).
- `CaptureLabels`: `droppedOne`, `droppedMany`, `droppedNotice(n)` (the inline note when the server discarded items) and
  `titleRequired`.
- Removed: `DemoJobsApi.notices()` and `noticesPath` (the old reminder route is gone; `runDueJobs` stays).
  `RemoteTaskRepository` sends `today` only when it has no time zone (the server derives the day from now and `time_zone`).
- `ParseResult.dropped` (default 0): items the model returned that the server discarded (key `dropped`, sent only above zero).
- `TaskCandidate.copyWith` and `EventCandidate.copyWith` (with `clear*` flags) for the capture review.
- New dependency: `crypto` (sha256 for `noticeId`).

## 0.1.0 - unreleased
- `Task` (the `TaskItem` wire shape, exactly its keys), `ChecklistItem`, `TaskLink`, `TaskStatus`, `MirrorStatus`,
  `kRemindNone` (-2) and `kRemindMorningOf` (-1). Due date and time stay `YYYY-MM-DD` / `HH:MM` strings.
- `TaskDraft` (create body, `validate()` for title, title length (`kTaskTitleMaxLength` 255) and time-needs-date) and `TaskPatch` with `Present<T>`:
  an omitted field stays, `Present(null)` clears `notes`, `due_date`, `due_time` or `assigned_user_id`.
- `TaskFilters` (query map), `TaskPage`, `TaskSummary`, `TaskLabels` (English defaults, including a 1 minute reminder).
- `TasksApi(ApiClient, {prefix = '/tasks'})`: list, summary, get, create, update, complete, reopen, delete,
  setChecklistItem; an optional `today` query on the calls that return a task.
- `DemoJobsApi`: `POST /jobs/tick` and `GET /tasks/notices`, fake-mode only, kept apart from `TasksApi`.
- Dropped from the seed: the LLM `parse` call, contact and loan candidate models, per-app exception types
  (the `bond_api` family is used).
