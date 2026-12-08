"""The sweep under a StagePolicy (SQLite): snooze, late ticks, endless series, grandfather, retention, outbox."""
from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select
from support_policy import (
    DUE,
    LA,
    POLICY,
    PLedger,
    POutbox,
    PTask,
    add_task,
    keys,
    policy_factory,
    rows,
    sweep,
)
from support_sweep import FakeChannel, FakeInbox

from bond_tasks_py import StagePolicy
from bond_tasks_py.outbox import deliver_pending
from bond_tasks_py.retention import prune_ledger
from bond_tasks_py.stages import stage_times


@pytest.fixture
def pol_factory():
    return policy_factory()


def Z(*parts):
    return datetime(*parts)


CLOSE, DUE_STAGE = ("close", 0), ("due", 0)


def run(session, start, end, step=timedelta(minutes=1), **kwargs):
    """Sweep at every step from start to end inclusive; returns the number of rows claimed."""
    clock, total = start, 0
    while clock <= end:
        total += sweep(session, clock, **kwargs).claimed
        session.commit()
        clock += step
    return total


def test_case6_snooze_silences_the_stages_before_it(pol_factory):
    with pol_factory() as session:
        task = add_task(session)
        assert sweep(session, Z(2026, 12, 4, 21)).claimed == 1
        assert sweep(session, Z(2026, 12, 4, 22)).claimed == 1
        task.snoozed_until = Z(2026, 12, 5, 8)
        session.commit()
        assert run(session, Z(2026, 12, 4, 22, 21), Z(2026, 12, 4, 23, 59)) == 0
        assert sweep(session, Z(2026, 12, 6, 1)).claimed == 1
        assert keys(session) == [CLOSE, DUE_STAGE, ("past", 1)]


def test_case9_late_tick_claims_the_current_stage_with_quiet_none(pol_factory):
    with pol_factory() as session:
        add_task(session)
        for hour in (21, 22, 23):
            sweep(session, Z(2026, 12, 4, hour))
        sweep(session, Z(2026, 12, 5, 23))
        assert sweep(session, Z(2026, 12, 6, 1, 3)).claimed == 1
        assert keys(session)[-1] == ("past", 1)


def test_case9_same_timeline_with_quiet_all_claims_nothing(pol_factory):
    quiet = replace(POLICY, quiet_hours="all")
    with pol_factory() as session:
        add_task(session)
        for hour in (21, 22, 23):
            sweep(session, Z(2026, 12, 4, hour), policy=quiet)
        sweep(session, Z(2026, 12, 5, 23), policy=quiet)
        assert sweep(session, Z(2026, 12, 6, 1, 3), policy=quiet).claimed == 0
        assert ("past", 1) not in keys(session)


def test_case10_a_sweep_that_was_down_claims_due_late_then_past(pol_factory):
    with pol_factory() as session:
        add_task(session)
        assert sweep(session, Z(2026, 12, 4, 21, 50)).claimed == 1
        assert sweep(session, Z(2026, 12, 4, 22, 40)).claimed == 1
        assert keys(session) == [CLOSE, DUE_STAGE]
        assert sweep(session, Z(2026, 12, 4, 23)).claimed == 1
        assert keys(session)[-1] == ("past", 0)


def test_case11_completed_task_claims_nothing_afterwards(pol_factory):
    with pol_factory() as session:
        task = add_task(session)
        sweep(session, Z(2026, 12, 4, 21))
        sweep(session, Z(2026, 12, 4, 22))
        task.status = "done"
        session.commit()
        assert run(session, Z(2026, 12, 4, 22, 10), Z(2026, 12, 7, 23), step=timedelta(minutes=30)) == 0
        assert keys(session) == [CLOSE, DUE_STAGE]


def test_case12_deadline_edit_after_past_1_restarts_under_the_new_token(pol_factory):
    with pol_factory() as session:
        task = add_task(session)
        run(session, Z(2026, 12, 4, 21), Z(2026, 12, 6, 1, 30), step=timedelta(minutes=30))
        assert keys(session) == [CLOSE, DUE_STAGE, ("past", 0), ("past", 1)]
        old = {r.deadline_token for r in session.execute(select(PLedger)).scalars()}
        assert len(old) == 1
        task.due_date, task.due_time, task.due_at = date(2026, 12, 7), "10:00", Z(2026, 12, 7, 18)
        session.commit()
        assert sweep(session, Z(2026, 12, 6, 2)).claimed == 0
        for instant in (Z(2026, 12, 7, 17), Z(2026, 12, 7, 18), Z(2026, 12, 7, 19), Z(2026, 12, 9, 1)):
            assert sweep(session, instant).claimed == 1, instant
        assert sweep(session, Z(2026, 12, 8, 1)).claimed == 0
        assert sweep(session, Z(2026, 12, 9, 1)).claimed == 0
        new = [r for r in session.execute(select(PLedger)).scalars() if r.deadline_token not in old]
        assert sorted((r.stage, r.seq) for r in new) == [("close", 0), ("due", 0), ("past", 0), ("past", 1)]
        assert len({r.deadline_token for r in new}) == 1
        assert len([r for r in session.execute(select(PLedger)).scalars() if r.deadline_token in old]) == 4


def test_case13_remind_minus_2_with_none_silences_all(pol_factory):
    with pol_factory() as session:
        add_task(session, remind=-2)
        assert run(session, Z(2026, 12, 4, 20), Z(2026, 12, 7, 12), step=timedelta(minutes=30)) == 0
        assert rows(session) == []


def test_case13_without_none_silences_all_the_due_and_past_stages_go(pol_factory):
    with pol_factory() as session:
        add_task(session, remind=-2)
        run(session, Z(2026, 12, 4, 20), Z(2026, 12, 6, 2), step=timedelta(minutes=30), policy=replace(
            POLICY, none_silences_all=False))
        assert keys(session) == [DUE_STAGE, ("past", 0), ("past", 1)]


def _two_tasks(session):
    add_task(session, "a", due_at=Z(2026, 12, 4, 19), due_time="11:00")
    add_task(session, "b", due_at=Z(2026, 12, 4, 21), due_time="13:00")


def test_case16_grandfather_cut_off_is_a_filter_when_there_is_no_end(pol_factory):
    with pol_factory() as session:
        _two_tasks(session)
        cut = Z(2026, 12, 4, 20)
        run(session, Z(2026, 12, 4, 18), Z(2026, 12, 7, 3), step=timedelta(hours=1), grandfather_before=cut)
        assert rows(session, task_id="a") == []
        assert keys(session, task_id="b") == [CLOSE, DUE_STAGE, ("past", 0), ("past", 1), ("past", 2)]
        assert {r[0] for r in rows(session)} == {"b"}


def test_x5_dropping_the_cut_off_later_makes_old_tasks_candidates(pol_factory):
    with pol_factory() as session:
        _two_tasks(session)
        run(session, Z(2026, 12, 4, 18), Z(2026, 12, 7, 3), step=timedelta(hours=1), grandfather_before=Z(2026, 12, 4, 20))
        assert sweep(session, Z(2026, 12, 7, 3)).claimed == 1
        assert keys(session, task_id="a") == [("past", 2)]


def test_grandfather_with_an_integer_max_past_writes_the_policy_instants(pol_factory):
    policy = replace(POLICY, max_past=3)
    with pol_factory() as session:
        add_task(session)
        result = sweep(session, Z(2026, 12, 4, 23, 30), policy=policy, grandfather_before=Z(2026, 12, 5))
        assert (result.claimed, result.skipped) == (0, 6)
        got = sorted((r.stage, r.seq, r.stage_at, r.status) for r in session.execute(select(PLedger)).scalars())
        assert got == [("close", 0, Z(2026, 12, 4, 21), "skipped"), ("due", 0, Z(2026, 12, 4, 22), "skipped"),
                       ("past", 0, Z(2026, 12, 4, 23), "skipped"), ("past", 1, Z(2026, 12, 6, 1), "skipped"),
                       ("past", 2, Z(2026, 12, 7, 1), "skipped"), ("past", 3, Z(2026, 12, 8, 1), "skipped")]


def test_case20_one_past_row_per_day_and_recipient_and_retention(pol_factory):
    inbox = FakeInbox()
    with pol_factory() as session:
        task = add_task(session, owner="boss", assigned="worker")
        instants = [s.at for s in stage_times(task, LA, "UTC", DUE, policy=POLICY, through=Z(2026, 12, 15, 12))]
        for instant in instants:
            sweep(session, instant, transactional=[inbox])
            session.commit()
        for user in ("boss", "worker"):
            past = sorted(r[3] for r in rows(session) if r[1] == user and r[2] == "past")
            assert past == list(range(11)), user
        now = Z(2026, 12, 16, 0, 30)
        before = sorted(session.execute(select(PLedger.user_id, PLedger.stage, PLedger.seq, PLedger.claimed_at)).all())
        expect = {(u, s, q) for u, s, q, c in before if s == "past" and (q == 10 or c >= now - timedelta(days=2))}
        assert len(expect) == 4  # the newest past row and one more, for each recipient
        prune_ledger(session, task_model=PTask, ledger_model=PLedger, outbox_model=POutbox, now=now)
        left = {(r[1], r[2], r[3]) for r in rows(session)}
        assert left == expect
        assert sweep(session, now, transactional=[inbox]).claimed == 0
        assert sweep(session, instants[-1], transactional=[inbox]).claimed == 0


def test_x3_a_cleared_snooze_makes_the_unclaimed_current_stage_claimable(pol_factory):
    with pol_factory() as session:
        task = add_task(session)
        sweep(session, Z(2026, 12, 4, 21))
        sweep(session, Z(2026, 12, 4, 22))
        task.snoozed_until = Z(2026, 12, 5, 8)
        session.commit()
        assert sweep(session, Z(2026, 12, 4, 23, 10)).claimed == 0
        task.snoozed_until = None
        session.commit()
        assert sweep(session, Z(2026, 12, 4, 23, 20)).claimed == 1
        assert sweep(session, Z(2026, 12, 4, 23, 30)).claimed == 0
        task.snoozed_until = Z(2026, 12, 5, 8)
        session.commit()
        task.snoozed_until = None
        assert sweep(session, Z(2026, 12, 4, 23, 40)).claimed == 0
        assert keys(session) == [CLOSE, DUE_STAGE, ("past", 0)]


def _deliver(session, channel, now):
    return deliver_pending(session, ledger_model=PLedger, outbox_model=POutbox, notifiers={"chat": channel}, now=now,
                           commit=session.commit, task_model=PTask)


def test_x4_a_queued_notice_before_the_snooze_is_not_delivered(pol_factory):
    with pol_factory() as session:
        task = add_task(session)
        assert sweep(session, DUE, channels=["chat"]).queued == 1
        session.commit()
        task.snoozed_until = Z(2026, 12, 5, 8)
        session.commit()
        channel = FakeChannel()
        result = _deliver(session, channel, DUE + timedelta(minutes=5))
        assert (result.sent, result.superseded) == (0, 1) and channel.sent == []


def test_x4_control_without_a_snooze_the_notice_is_delivered(pol_factory):
    with pol_factory() as session:
        add_task(session)
        assert sweep(session, DUE, channels=["chat"]).queued == 1
        session.commit()
        channel = FakeChannel()
        result = _deliver(session, channel, DUE + timedelta(minutes=5))
        assert (result.sent, result.superseded) == (1, 0) and len(channel.sent) == 1


def test_candidate_window_follows_max_past(pol_factory):
    old = Z(2026, 10, 5, 22)  # 60 days before the sweep
    now = Z(2026, 12, 4, 20)
    with pol_factory() as session:
        add_task(session, due_at=old)
        assert sweep(session, now, policy=StagePolicy()).claimed == 0  # five mornings: not loaded
        assert sweep(session, now, max_past=None).claimed == 1
        assert keys(session) == [("past", 59)]
