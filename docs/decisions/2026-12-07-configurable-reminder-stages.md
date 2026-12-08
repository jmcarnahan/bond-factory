# 2026-12-07 Configurable reminder stages

Status: accepted. Dated, append-only. Amends `2026-11-11-notify-ledger.md` (the stage table there is the default).

## Context

The stage model was fixed: `close`, then `due` for 15 minutes, then `past` 15 minutes after the due time, then one
`past` notice each morning at the start of the work day, 5 mornings at most. An adopter needs other timing: a longer
`due` window, a later first overdue notice, a daily reminder at the end of the day, no end to the series, no quiet
hours for the series, and a way to put reminders off until tomorrow. This record makes the timing one object and keeps
the old behaviour as the default. An app that passes nothing sees no change.

## Decisions

- **One `StagePolicy`**, with six fields. The defaults are today's values, and the Python and Dart objects hold the
  same fields (Dart enums carry `wire` strings equal to the Python literals).

| Field | Default | Allowed | What it changes |
|---|---|---|---|
| `overdue_after_minutes` | 15 | 1 to 10080 | offset of `past` seq 0 from the due time |
| `due_window_minutes` | 15 | 1 to `overdue_after_minutes` | how long `due` stays current |
| `daily_at` | `start_of_day` | `start_of_day`, `end_of_day` | the local instant of `past` seq 1 and later |
| `max_past` | 5 | `None`, or 0 to 3660 | the last past seq; `None` is no end |
| `quiet_hours` | `all` | `all`, `none` | `none` makes every notice sendable at its stage time |
| `none_silences_all` | false | true, false | true: a task with remind lead -2 has no stages at all |

  A value outside the caps, or an unknown literal, is refused when the policy is built (`ValueError` in Python, an
  assert in Dart). The caps keep close and due stages under 8 days, which the ledger retention assumes.
- **Due window and the gap.** `due` is current on `[due_at, due_at + due_window)`. When `due_window_minutes` is less than
  `overdue_after_minutes`, nothing is current between the end of the window and `past` seq 0. This is on purpose.
  Today the two are equal, so there is no gap. Dart ends `due` at the earlier of the next stage's start and the window's end.
- **Daily stage.** `past` seq k (1 or more) is at `daily_at` on the local due date plus k calendar days. Seq 0 is at
  `due_at + overdue_after_minutes`, and is left out when it is not strictly before seq 1. The listing and the current-stage lookup apply the same omission rule.
- **No end.** With `max_past=None`, `last` is never true and there is a stage for every later day. Listing is still
  bounded: it starts at the first seq inside the look-back window (`past_days`, default 7) and stops at `through`, or at
  7 days after now when `through` is not given. A task open for 400 days does not build 400 stages.
- **`max_past` not given.** In Python the default is a sentinel, not the number 5. A policy with `max_past` omitted, or
  an equal value, is fine. A policy with a different value raises `ValueError`. A call with `max_past=None` and no policy
  means no end (it used to raise `TypeError`). `sweep_due` keeps `max_past` as a named parameter. Dart: `TaskPrefs`
  takes `maxPast` or `policy`, not both (an assert). `TaskPrefs.maxPast` stays readable; `stagePolicy` is what the stage
  code reads.
- **Snooze.** An optional, app-owned `snoozed_until` on the task (naive UTC in Python, `Task.snoozedUntil` in Dart over
  `extras['snoozed_until']`). A stage that starts before it is handled: never current (`current_stage` returns `None`,
  not the earlier stage), not listed, never sent. A stage that starts at or after it behaves as before. The modules read
  it and never write it. It is not in `TASK_COLUMNS` and not in `kTaskItemKeys`.
- **Outbox.** A notice claimed just before a snooze is still queued. `deliver_pending` drops it as `superseded` when its
  ledger `stage_at` is before the task's `snoozed_until`. (This goes beyond the request.)
- **Grandfather with no end.** With an integer `max_past`, `grandfather_before` writes `skipped` rows as before. With
  `max_past=None` it is a query filter (`due_at >= it`) and writes nothing. The trap: if the cut-off is dropped from a
  later call, every old open task becomes a candidate with a current past stage. Keep it in the call for good.
- **Sweep cost.** With `max_past=None` the sweep drops the lower bound of its candidate window, so the rows read per
  sweep grow with the number of open dated tasks (one SELECT per 500 rows, no writes when idle, no per-task query).
  The cost on Postgres with a large open set is not measured.
- **`none_silences_all`** means a remind lead of exactly -2, in both languages. In Dart any other negative lead still
  means "no close stage", as before.
- **`horizon`** on the phone is `LocalTaskAlerts(horizon: Duration?)`. It is off by default (null, no limit): a default of
  3 days would stop today's scheduling of a task due in 5 days.
- **Alert budget ties.** With the daily stage at the end of the day, every overdue task wants the same instant. Past 60
  overdue tasks the phone budget picks by notice id. This is documented, not changed.
- **Retention is unchanged.** It keeps the newest past row of each deadline and rows claimed in the last 2 days, about
  3 rows per task and recipient with a daily series.
- **Sweep interval.** The sweep must run at least as often as the policy's `due_window_minutes`, or the `due` stage can
  be missed.

## Limits of the snooze

1. A deadline edit while snoozed keeps the snooze. The app clears `snoozed_until` when it changes a deadline.
2. A far-future `snoozed_until` silences later deadlines of the same task.
3. The column is per task, so it also silences the owner's copy.
4. An offline phone still fires alerts it had already scheduled.
5. "Tomorrow" is local midnight, computed by the app.
6. On a phone another user's end of day is unknown, so the device user's is used.
7. Times with seconds differ between Dart and Python (fixtures use whole minutes).

## Known limits found in review

- (a) A daily stage can start while `due` is still inside its window (only when the next day's daily time falls inside
  the window, for example a daily time just after midnight, or an overdue offset longer than a day). Python keeps `due`
  current for the whole window. Dart moves to the daily stage at its start. This difference predates the policy and is
  kept so no default result changes. With a snooze that began before the due time, Python then sends that daily notice
  late (after the window) where Dart schedules it on time.
- (b) A notice dropped at delivery because of a snooze stays claimed in the ledger, so it is not sent again when the
  snooze is cleared (the same as after a deadline edit).
- (c) A listing of an endless series is capped at 3,660 daily stages per call, however far `through` is.
- (d) Setting `overdue_after_minutes` below 15 without also setting `due_window_minutes` is rejected (the window may not
  exceed the offset): set both.
- (e) Quiet hours for a work day that spans midnight are the hours between its end and its start. Equal start and end
  mean no quiet hours. This rule is unchanged and is stated here because the policy text does not.

## Out of scope

Reading which notification button was pressed, new per-user setting columns, REST services, and any change to default
behaviour. Clearing `snoozed_until` on a deadline edit is the app's job.

## The rule one adopter asked for

Policy: `StagePolicy(60, 60, "end_of_day", None, "none", none_silences_all=True)` (Python; in Dart the same six values as named fields and enums, see `docs/migration/bond_tasks.md`) (overdue after 60 minutes, `due` for
60 minutes, daily at the end of the day, no end, no quiet hours). A task due Friday 14:00, remind lead 60 minutes:

| Stage | Seq | Starts |
|---|---|---|
| `close` | 0 | Friday 13:00 |
| `due` | 0 | Friday 14:00 (current until 15:00) |
| `past` | 0 | Friday 15:00 |
| `past` | 1 | Saturday 17:00 |
| `past` | 2 | Sunday 17:00 |
| `past` | k | 17:00 on each later day, weekends included, with no last notice |

A task with remind lead -2 has no stages. A task snoozed until Saturday 00:00 loses the three Friday stages and keeps
Saturday 17:00 onward. Shared cases: `fixtures/tasks/stage_policy.json`.
