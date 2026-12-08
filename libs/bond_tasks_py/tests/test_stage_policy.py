"""StagePolicy: the shared fixture (16 cases), the sentinel rules, the caps and the defaults against stage_times.json."""
import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from support_sweep import FIXTURES, fmt_z, load_cases, parse_z, prefs_from_json, task_from_json

from bond_tasks_py import StagePolicy, UserPrefs, resolve_policy
from bond_tasks_py.quiet import sendable
from bond_tasks_py.stages import current_stage, effective_zone, stage_times
from bond_tasks_py.sweep import default_recipients, sweep_due

CASES = json.loads((FIXTURES / "stage_policy.json").read_text())
OLD = load_cases()
LA = UserPrefs(time_zone="America/Los_Angeles")


def test_fixture_has_16_cases():
    assert len(CASES) == 16


def _view(case):
    task = task_from_json(case["task"])
    if "snoozed_until" in case["task"]:
        task.snoozed_until = parse_z(case["task"]["snoozed_until"])
    return task, prefs_from_json(case["prefs"])


def _got(stages):
    return [{"stage": s.stage, "seq": s.seq, "at": fmt_z(s.at), "last": s.last, "send_at": fmt_z(s.send_at)}
            for s in stages]


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_fixture_case(case):
    task, prefs = _view(case)
    policy, tz = StagePolicy(**case["policy"]), case["app_tz"]
    zone = effective_zone(prefs, tz)
    assert zone == case["effective_zone"]
    through = parse_z(case.get("through"))
    assert _got(stage_times(task, prefs, tz, parse_z(case["now"]), policy=policy, through=through)) == case["stages"]
    for probe in case["probes"]:
        now = parse_z(probe["now"])
        current = current_stage(task, prefs, tz, now, policy=policy)
        expected = probe["current"]
        assert (None if current is None else {"stage": current.stage, "seq": current.seq}) == expected, probe["now"]
        ok = current is not None and sendable(task, current.stage, prefs, zone, now, seq=current.seq, policy=policy)
        assert ok is probe["sendable"], probe["now"]


@pytest.mark.parametrize("case", OLD, ids=[c["name"] for c in OLD])
def test_policy_with_the_legacy_max_past_gives_the_legacy_expected_results(case):
    """The 68 stage_times.json cases, run through StagePolicy(max_past=...), match their stored expectations."""
    task, prefs, now, user = task_from_json(case["task"]), prefs_from_json(case["prefs"]), parse_z(case["now"]), case["user_id"]
    tz, policy = case["app_tz"], StagePolicy(max_past=case["max_past"])
    zone = effective_zone(prefs, tz)
    stages = [s for s in stage_times(task, prefs, tz, now, policy=policy) if user in default_recipients(task, s.stage)]
    assert _got(stages) == case["stages"]
    current = current_stage(task, prefs, tz, now, policy=policy)
    if current is not None and user not in default_recipients(task, current.stage):
        current = None
    expected = case["current"]
    if expected is None:
        assert current is None and case["sendable"] is False
        return
    assert {"stage": current.stage, "seq": current.seq, "at": fmt_z(current.at), "last": current.last} == expected
    assert sendable(task, current.stage, prefs, zone, now, seq=current.seq, policy=policy) is case["sendable"]


def test_resolve_rules():
    assert resolve_policy(None) == StagePolicy()
    assert resolve_policy(None, 3) == StagePolicy(max_past=3)
    assert resolve_policy(None, None) == StagePolicy(max_past=None)
    assert resolve_policy(StagePolicy(max_past=3)) == StagePolicy(max_past=3)
    assert resolve_policy(StagePolicy(max_past=3), 3) == StagePolicy(max_past=3)
    assert resolve_policy(StagePolicy(max_past=None), None) == StagePolicy(max_past=None)
    with pytest.raises(ValueError, match=r"3.*5|5.*3"):
        resolve_policy(StagePolicy(max_past=3), 5)
    with pytest.raises(ValueError):
        resolve_policy(StagePolicy(max_past=None), 5)
    with pytest.raises(ValueError):
        resolve_policy(StagePolicy(), None)


def _task(due_at=datetime(2026, 12, 4, 22, 0), **extra):
    return SimpleNamespace(id="t", status="open", owner_user_id="u", assigned_user_id=None, due_date=due_at.date(),
                           due_time="14:00", due_at=due_at, remind_minutes_before=-3, title="x", priority=None, **extra)


def test_legacy_none_max_past_is_endless():
    task, due = _task(), datetime(2026, 12, 4, 22, 0)
    now = due + timedelta(days=100)
    current = current_stage(task, LA, "UTC", now, max_past=None)
    assert (current.stage, current.seq, current.last) == ("past", 100, False)
    assert current_stage(task, LA, "UTC", now, policy=StagePolicy(max_past=None)) == current
    assert current_stage(task, LA, "UTC", now) is None  # the default ends after 5 mornings
    listed = stage_times(task, LA, "UTC", now, max_past=None)
    assert listed and not any(s.last for s in listed) and len(listed) < 20
    assert listed == stage_times(task, LA, "UTC", now, policy=StagePolicy(max_past=None))
    with pytest.raises(ValueError):
        current_stage(task, LA, "UTC", now, policy=StagePolicy(max_past=3), max_past=5)
    with pytest.raises(ValueError):
        stage_times(task, LA, "UTC", now, policy=StagePolicy(max_past=3), max_past=5)


def test_sweep_conflict_raises_before_touching_the_session():
    with pytest.raises(ValueError):
        sweep_due(None, task_model=None, ledger_model=None, now=datetime(2026, 12, 4), prefs=None,
                  policy=StagePolicy(max_past=3), max_past=5)


@pytest.mark.parametrize("kwargs", [
    {"due_window_minutes": 20, "overdue_after_minutes": 15}, {"due_window_minutes": 0},
    {"overdue_after_minutes": 0, "due_window_minutes": 0}, {"overdue_after_minutes": 10081},
    {"max_past": -1}, {"max_past": 3661}, {"max_past": True}, {"daily_at": "noon"}, {"quiet_hours": "some"},
    {"overdue_after_minutes": 1.5}, {"max_past": "5"}], ids=str)
def test_caps_raise(kwargs):
    with pytest.raises(ValueError):
        StagePolicy(**kwargs)


def test_caps_accept_the_limits():
    StagePolicy(overdue_after_minutes=10080, due_window_minutes=10080, max_past=3660)
    StagePolicy(1, 1, max_past=0)


def test_overdue_longer_than_first_morning_omits_past_zero():
    policy = StagePolicy(2000, 60, "end_of_day", None, "none")
    task, now = _task(), datetime(2026, 12, 4, 22, 0)
    listed = stage_times(task, LA, "UTC", now, policy=policy, through=now + timedelta(days=4))
    assert [(s.stage, s.seq) for s in listed][:3] == [("close", 0), ("due", 0), ("past", 1)]
    assert current_stage(task, LA, "UTC", now + timedelta(hours=5), policy=policy) is None


@pytest.mark.parametrize("snooze", ["absent", None, "aware"])
def test_snooze_attribute_forms(snooze):
    task, due = _task(), datetime(2026, 12, 4, 22, 0)
    policy, probe = StagePolicy(60, 60, "end_of_day", None, "none"), due + timedelta(minutes=70)
    if snooze is None:
        task.snoozed_until = None
    elif snooze == "aware":
        from datetime import UTC
        task.snoozed_until = datetime(2026, 12, 5, 8, 0, tzinfo=UTC)
    current = current_stage(task, LA, "UTC", probe, policy=policy)
    if snooze == "aware":
        assert current is None
        assert current_stage(task, LA, "UTC", datetime(2026, 12, 6, 1, 0), policy=policy).seq == 1
    else:
        assert (current.stage, current.seq) == ("past", 0)


def test_sendable_forms():
    prefs, zone, night = LA, "America/Los_Angeles", datetime(2026, 12, 6, 7, 0)  # 23:00 local, quiet
    task = _task()
    assert sendable(task, "past", prefs, zone, night) is False  # the five-argument call
    assert sendable(task, "past", prefs, zone, night, policy=StagePolicy()) is False
    assert sendable(task, "past", prefs, zone, night, seq=3, policy=StagePolicy(quiet_hours="none")) is True
    assert sendable(task, "close", prefs, zone, night, policy=StagePolicy(quiet_hours="none")) is True


def test_window_must_fit_the_overdue_offset():
    with pytest.raises(ValueError):
        StagePolicy(overdue_after_minutes=5)  # the default 15-minute window is longer
    StagePolicy(overdue_after_minutes=5, due_window_minutes=5)


def test_max_past_zero_lists_one_past_notice_and_ends():
    task, due = _task(), datetime(2026, 12, 4, 22, 0)
    policy = StagePolicy(max_past=0)
    listed = stage_times(task, LA, "UTC", due, policy=policy)
    assert [(s.stage, s.seq, s.last) for s in listed] == [("close", 0, False), ("due", 0, False), ("past", 0, True)]
    assert current_stage(task, LA, "UTC", due + timedelta(days=2), policy=policy) is None


@pytest.mark.parametrize("bad", [-1, 3661, 5000])
def test_legacy_max_past_is_validated(bad):
    task, now = _task(), datetime(2026, 12, 4, 22, 0)
    with pytest.raises(ValueError):
        current_stage(task, LA, "UTC", now, max_past=bad)
    with pytest.raises(ValueError):
        stage_times(task, LA, "UTC", now, max_past=bad)
    with pytest.raises(ValueError):
        sweep_due(None, task_model=None, ledger_model=None, now=now, prefs=None, max_past=bad)


def test_endless_listing_is_clamped_to_the_policy_limit():
    task, due = _task(), datetime(2026, 12, 4, 22, 0)
    policy = StagePolicy(60, 60, "end_of_day", None, "none")
    listed = stage_times(task, LA, "UTC", due, policy=policy, through=due + timedelta(days=7300), past_days=7)
    assert len(listed) <= 3660 + 3
    assert [(s.stage, s.seq) for s in listed[:5]] == [("close", 0), ("due", 0), ("past", 0), ("past", 1), ("past", 2)]
    assert listed[-1].seq == 3660
