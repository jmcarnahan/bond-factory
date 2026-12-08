"""Stages of a task's notices: the ids and the stage current at an instant.

Rules: docs/decisions/2026-11-11-notify-ledger.md. The same cases run against the Dart side through
``fixtures/tasks/stage_times.json`` and ``notice_ids.json``.
"""

import calendar
import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from types import EllipsisType
from typing import Any
from zoneinfo import ZoneInfo

from bond_tasks_py.due import valid_zone
from bond_tasks_py.models import MORNING_OF, NO_REMINDER, USE_DEFAULT_REMINDER, TaskStatus, reminder_setting
from bond_tasks_py.policy import MAX_PAST_LIMIT, StagePolicy, resolve_policy
from bond_tasks_py.protocols import UserPrefs
from bond_tasks_py.quiet import next_work_start, sendable
from bond_tasks_py.timeutil import local_to_utc, to_naive_utc

FNV_OFFSET = 2166136261
FNV_PRIME = 16777619
DUE_WINDOW = timedelta(minutes=15)  # the default length of the due stage (``StagePolicy.due_window_minutes``)
MAX_LEAD_MINUTES = 10080  # a larger stored lead is accepted on input and treated as this when it is used


@dataclass(frozen=True)
class StageTime:
    stage: str  # close | due | past
    seq: int
    at: datetime  # naive UTC, when the stage starts
    last: bool = False  # the final past-due notice
    send_at: datetime | None = None  # when a sweep running every minute first claims it; None: never sent


def notice_id(task_id: str, user_id: str, stage: str, seq: int, token: str) -> str:
    """The one id on every delivery path across the ledger, the inbox, push and the local notification: sha256 of the key, first 32 hex characters."""
    return hashlib.sha256(f"{task_id}|{user_id}|{stage}|{seq}|{token}".encode()).hexdigest()[:32]


def fnv1a31(text: str) -> int:
    """FNV-1a 32-bit over the UTF-8 bytes, masked to 31 bits: the local notification id."""
    value = FNV_OFFSET
    for byte in text.encode("utf-8"):
        value = ((value ^ byte) * FNV_PRIME) % 2**32
    return value & 0x7FFFFFFF


def deadline_token(task: Any) -> str:
    """The part of a notice id that changes when the deadline moves: ``due_at`` in epoch minutes for a timed
    task, the ISO ``due_date`` for a date-only task, "" when undated.

    Epoch minutes come from ``calendar.timegm`` on the naive-UTC ``due_at``, never ``datetime.timestamp()`` (that
    reads a naive value as local time). A timed task whose ``due_at`` is None has token "" and no stages until
    ``due_at`` is known, the same as an undated task."""
    if getattr(task, "due_date", None) is None:
        return ""
    if getattr(task, "due_time", None):
        due_at = getattr(task, "due_at", None)
        if due_at is None:
            return ""
        return str(calendar.timegm(to_naive_utc(due_at).utctimetuple()) // 60)
    return task.due_date.isoformat()


def effective_zone(prefs: UserPrefs, tz: str) -> str:
    """The recipient's zone: their stored one when it is a known IANA name, else the app default."""
    return prefs.time_zone if prefs.time_zone and valid_zone(prefs.time_zone) else tz


def _lead(task: Any, prefs: UserPrefs) -> int | None:
    """Close-stage lead in minutes for the numeric settings (N, -3); None for none and for "morning of" (-1)."""
    setting = reminder_setting(task)
    if setting >= 0:
        lead = min(setting, MAX_LEAD_MINUTES)
    elif setting == USE_DEFAULT_REMINDER:
        lead = min(prefs.lead_minutes, MAX_LEAD_MINUTES)
    else:
        return None
    return lead if lead > 0 else None


LISTING_LOOKAHEAD = timedelta(days=7)  # the listing bound of an endless series without ``through``


class _Plan:
    """The stage geometry of one task for one recipient under one policy."""

    def __init__(self, task: Any, prefs: UserPrefs, zone: str, policy: StagePolicy) -> None:
        self.prefs, self.zone, self.policy = prefs, zone, policy
        self.max_past = policy.max_past
        self.overdue = timedelta(minutes=policy.overdue_after_minutes)
        self.window = timedelta(minutes=policy.due_window_minutes)
        self.daily = prefs.end_of_day if policy.daily_at == "end_of_day" else prefs.start_of_day
        self.due_at: datetime = to_naive_utc(task.due_at)
        self.local_due = self.due_at.replace(tzinfo=UTC).astimezone(ZoneInfo(zone)).date()
        self.close_at = self._close_at(task)
        snoozed = getattr(task, "snoozed_until", None)
        self.snoozed = None if snoozed is None else to_naive_utc(snoozed)
        self.first = 0 if self.past_at(0) < self.past_at(1) else 1  # past 0 is omitted when it is not before past 1

    def _close_at(self, task: Any) -> datetime | None:
        setting = reminder_setting(task)
        if setting == MORNING_OF:
            start = local_to_utc(self.local_due, self.prefs.start_of_day, self.zone)
            return start if start < self.due_at else None
        if setting == NO_REMINDER:
            return None
        lead = _lead(task, self.prefs)
        return None if lead is None else self.due_at - timedelta(minutes=lead)

    def past_at(self, seq: int) -> datetime:
        if seq == 0:
            return self.due_at + self.overdue
        return local_to_utc(self.local_due + timedelta(days=seq), self.daily, self.zone)

    def past_seq(self, now: datetime) -> int | None:
        """The largest existing k whose start instant ``past_at(k)`` is not after ``now``, or None before the first
        one: decided by instants, so a wall time inside a daylight-saving gap or overlap flips exactly at the
        listed time."""
        local = now.replace(tzinfo=UTC).astimezone(ZoneInfo(self.zone))
        seq = max((local.date() - self.local_due).days + 1, 0)
        while seq > 0 and self.past_at(seq) > now:
            seq -= 1
        while self.past_at(seq + 1) <= now:
            seq += 1
        if seq == 0 and (self.first == 1 or self.past_at(0) > now):
            return None
        return seq

    def at(self, now: datetime) -> StageTime | None:
        """The stage current at ``now`` (naive UTC), whether or not it may be sent. None in a gap, after the
        series ends, and for a stage that starts before ``snoozed_until``."""
        stage = self._raw_at(now)
        return None if stage is None or self.snoozed_over(stage) else stage

    def snoozed_over(self, stage: StageTime) -> bool:
        return self.snoozed is not None and stage.at < self.snoozed

    def _raw_at(self, now: datetime) -> StageTime | None:
        if now < self.due_at:
            if self.close_at is not None and now >= self.close_at:
                return StageTime("close", 0, self.close_at)
            return None
        if now < self.due_at + self.window:
            return StageTime("due", 0, self.due_at)
        seq = self.past_seq(now)
        if seq is None or (self.max_past is not None and seq > self.max_past):
            return None
        return StageTime("past", seq, self.past_at(seq), last=seq == self.max_past)

    def past_range(self, low: datetime, high: datetime | None) -> range:
        """The seqs that can start within [low, high] (a little more is fine: the caller filters exactly)."""
        low_day = low.replace(tzinfo=UTC).astimezone(ZoneInfo(self.zone)).date()
        first = max(self.first, 1, (low_day - self.local_due).days - 1)
        end = self.max_past
        if high is not None:
            last = (high.replace(tzinfo=UTC).astimezone(ZoneInfo(self.zone)).date() - self.local_due).days + 1
            end = last if end is None else min(end, last)
        if self.max_past is None:
            end = min(end if end is not None else first, first + MAX_PAST_LIMIT - 1)  # an endless listing stays finite
        return range(first, (end if end is not None else first - 1) + 1)


def _plan(task: Any, prefs: UserPrefs, tz: str, policy: StagePolicy) -> _Plan | None:
    if task.status != TaskStatus.OPEN.value or task.due_date is None or task.due_at is None:
        return None
    if policy.none_silences_all and reminder_setting(task) == NO_REMINDER:
        return None
    return _Plan(task, prefs, effective_zone(prefs, tz), policy)


def _with_send_at(task: Any, plan: _Plan, stage: StageTime) -> StageTime:
    """``send_at``: the stage start when it may be sent then, else the next start of the work day when the same
    stage and sequence is still current, else None (it is superseded and never sent)."""
    if sendable(task, stage.stage, plan.prefs, plan.zone, stage.at, seq=stage.seq, policy=plan.policy):
        send_at: datetime | None = stage.at
    else:
        later = next_work_start(plan.prefs, plan.zone, stage.at)
        again = plan.at(later)
        send_at = later if again and (again.stage, again.seq) == (stage.stage, stage.seq) else None
    return StageTime(stage.stage, stage.seq, stage.at, stage.last, send_at)


def current_stage(task: Any, prefs: UserPrefs, tz: str, now: datetime, *, policy: StagePolicy | None = None,
                  max_past: int | None | EllipsisType = ...) -> StageTime | None:
    """The one stage current for this recipient at ``now`` (naive UTC), or None. It is the stage regardless of
    quiet hours: ask ``quiet.sendable`` whether it may go out now. Which recipients get which stage is
    ``sweep.default_recipients``. ``max_past`` and ``policy`` must agree when both are given (``ValueError``);
    ``max_past=None`` alone means no end."""
    plan = _plan(task, prefs, tz, resolve_policy(policy, max_past))
    stage = plan.at(to_naive_utc(now)) if plan else None
    return _with_send_at(task, plan, stage) if plan and stage else None


def stage_times(task: Any, prefs: UserPrefs, tz: str, now: datetime, *, policy: StagePolicy | None = None,
                max_past: int | None | EllipsisType = ..., past_days: int = 7,
                through: datetime | None = None) -> list[StageTime]:
    """The stage starts of the task for the responsible user: close (if any), due, then the past series up to
    ``max_past``, each with when a sweep first sends it. Stages that start more than ``past_days`` before ``now``
    are left out (``past_days`` is a window, not a cap on the series), and so are stages after ``through``. An
    endless series (``max_past`` None) with no ``through`` stops 7 days after ``now``: a listing is always finite
    and only the seqs of that window are built, never more than 3660 past stages (the cap of ``max_past``,
    also when ``through`` is far). Stages that start before ``snoozed_until`` are left out. The "past 0" stage is left out when it does not start before the first daily one: it could never be current."""
    policy = resolve_policy(policy, max_past)
    plan = _plan(task, prefs, tz, policy)
    if plan is None:
        return []
    now = to_naive_utc(now)
    low = now - timedelta(days=past_days)
    high = to_naive_utc(through) if through is not None else None
    if through is None and policy.max_past is None:
        high = now + LISTING_LOOKAHEAD
    stages = []
    if plan.close_at is not None:
        stages.append(StageTime("close", 0, plan.close_at))
    stages.append(StageTime("due", 0, plan.due_at))
    if plan.first == 0:
        stages.append(StageTime("past", 0, plan.past_at(0), last=policy.max_past == 0))
    stages += [StageTime("past", seq, plan.past_at(seq), last=seq == policy.max_past)
               for seq in plan.past_range(low, high)]
    return [_with_send_at(task, plan, s) for s in stages
            if s.at >= low and (high is None or s.at <= high) and not plan.snoozed_over(s)]
