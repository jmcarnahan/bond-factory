"""Edges of the sweep under a policy: the outbox snooze boundary and the candidate window."""
from datetime import timedelta

import pytest
from support_policy import DUE, PLedger, POutbox, PTask, add_task, keys, policy_factory, sweep
from support_sweep import FakeChannel

from bond_tasks_py import StagePolicy
from bond_tasks_py.outbox import deliver_pending


@pytest.fixture
def pol_factory():
    return policy_factory()


def _deliver(session, channel, now):
    return deliver_pending(session, ledger_model=PLedger, outbox_model=POutbox, notifiers={"chat": channel}, now=now,
                           commit=session.commit, task_model=PTask)


@pytest.mark.parametrize(("offset", "delivered"), [(timedelta(0), 1), (timedelta(minutes=1), 0)])
def test_snooze_boundary_at_delivery(pol_factory, offset, delivered):
    with pol_factory() as session:
        task = add_task(session)
        assert sweep(session, DUE, channels=["chat"]).queued == 1
        task.snoozed_until = DUE + offset  # equal to stage_at: delivered; a minute later: dropped
        session.commit()
        channel = FakeChannel()
        result = _deliver(session, channel, DUE + timedelta(minutes=5))
        assert (result.sent, result.superseded) == (delivered, 1 - delivered) and len(channel.sent) == delivered


LONG = StagePolicy(overdue_after_minutes=10080, due_window_minutes=60, max_past=0, quiet_hours="none")


def test_a_long_overdue_offset_omits_past_zero_so_nothing_is_current(pol_factory):
    """past 0 (due + 7 days) is not before past 1 (the next morning), so it is omitted and never claimed."""
    with pol_factory() as session:
        add_task(session)
        assert sweep(session, DUE + timedelta(days=7), policy=LONG).claimed == 0
        assert keys(session) == []


def test_candidate_window_drops_a_task_past_it(pol_factory):
    with pol_factory() as session:
        add_task(session)
        assert sweep(session, DUE + timedelta(days=10), policy=LONG).claimed == 0
        assert keys(session) == []


WIDE = StagePolicy(overdue_after_minutes=10080, due_window_minutes=10080, max_past=0, quiet_hours="none")


def test_candidate_window_covers_a_long_due_window(pol_factory):
    with pol_factory() as session:
        add_task(session)
        result = sweep(session, DUE + timedelta(days=4), policy=WIDE)  # the first sweep: "due" is still current
        assert result.claimed == 1 and keys(session) == [("due", 0)]
    with pol_factory() as session:
        add_task(session)
        assert sweep(session, DUE + timedelta(days=8), policy=WIDE).claimed == 0  # the window ended at 7 days
