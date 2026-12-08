"""The endless series on PostgreSQL (skipped without BOND_TEST_POSTGRES_URL)."""
from datetime import datetime, timedelta

import pytest
from conftest import Ledger, Outbox, Task
from sqlalchemy.orm import Session
from support_policy import LA, POLICY, add_task, keys, rows
from support_sweep import MapPrefs

from bond_tasks_py.sweep import sweep_due

pytestmark = pytest.mark.postgres
MODELS = (Task, Ledger, Outbox)


def sweep(session, now, **kwargs):
    kwargs.setdefault("policy", POLICY)
    result = sweep_due(session, task_model=Task, ledger_model=Ledger, outbox_model=Outbox, now=now,
                       prefs=MapPrefs(default=LA), **kwargs)
    session.commit()
    return result


def test_case16_grandfather_cut_off_filters_old_tasks(pg_engine):
    with Session(pg_engine) as session:
        add_task(session, "a", model=Task, due_at=datetime(2026, 12, 4, 19), due_time="11:00")
        add_task(session, "b", model=Task, due_at=datetime(2026, 12, 4, 21), due_time="13:00")
        session.commit()
        clock = datetime(2026, 12, 4, 18)
        while clock <= datetime(2026, 12, 7, 3):
            sweep(session, clock, grandfather_before=datetime(2026, 12, 4, 20))
            clock += timedelta(hours=1)
        assert rows(session, Ledger, "a") == []
        assert keys(session, Ledger, "b") == [("close", 0), ("due", 0), ("past", 0), ("past", 1), ("past", 2)]


def test_endless_four_day_run(pg_engine):
    with Session(pg_engine) as session:
        add_task(session, model=Task)
        clock, claimed = datetime(2026, 12, 4, 20), 0
        while clock <= datetime(2026, 12, 8, 2):  # past 3 starts Mon 17:00 local = 2026-12-08T01:00Z
            claimed += sweep(session, clock).claimed
            clock += timedelta(minutes=30)
        assert keys(session, Ledger) == [("close", 0), ("due", 0), ("past", 0), ("past", 1), ("past", 2), ("past", 3)]
        assert claimed == 6
