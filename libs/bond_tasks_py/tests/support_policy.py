"""Helpers of the stage-policy sweep tests: models with an app-owned ``snoozed_until`` column, a task builder, a
sweep wrapper and the policy of the plan's cases."""
from datetime import date, datetime

from sqlalchemy import Column, DateTime, create_engine, select
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool
from support_sweep import MapPrefs

from bond_tasks_py import NoticeLedgerMixin, NoticeOutboxMixin, StagePolicy, TasksMixin, UserPrefs
from bond_tasks_py.dialect import sqlite_savepoint_setup
from bond_tasks_py.sweep import sweep_due

PolicyBase = declarative_base()
LA = UserPrefs(time_zone="America/Los_Angeles")  # 08:00-17:00, lead 60
POLICY = StagePolicy(60, 60, "end_of_day", None, "none", none_silences_all=True)  # the plan's P
DUE = datetime(2026, 12, 4, 22, 0)  # Fri 14:00 Los Angeles
CREATED = datetime(2026, 12, 1)


class PTask(TasksMixin, PolicyBase):
    snoozed_until = Column(DateTime, nullable=True)  # app-owned: the module only reads it


class PLedger(NoticeLedgerMixin, PolicyBase):
    pass


class POutbox(NoticeOutboxMixin, PolicyBase):
    pass


def policy_factory():
    """A session factory on a fresh in-memory SQLite database with the policy models."""
    engine = sqlite_savepoint_setup(
        create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool))
    PolicyBase.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


def add_task(session, task_id="t1", *, model=PTask, owner="user-1", assigned=None, due_at=DUE, due_time="14:00",
             remind=-3, **extra):
    local = due_at.date() if due_time is None else date(due_at.year, due_at.month, due_at.day)
    if due_time is not None and due_at.hour < 8:  # a local date one day earlier than the UTC date
        local = date.fromordinal(local.toordinal() - 1)
    task = model(id=task_id, owner_user_id=owner, created_by=owner, assigned_user_id=assigned, title="Call the plumber",
                 due_date=local, due_time=due_time, due_at=due_at, status="open", remind_minutes_before=remind,
                 priority=2, created_at=CREATED, updated_at=CREATED, **extra)
    session.add(task)
    session.flush()
    return task


def sweep(session, now, *, models=(PTask, PLedger, POutbox), prefs=None, **kwargs):
    kwargs.setdefault("policy", POLICY)
    return sweep_due(session, task_model=models[0], ledger_model=models[1], outbox_model=models[2], now=now,
                     prefs=prefs or MapPrefs(default=LA), **kwargs)


def rows(session, ledger=PLedger, task_id=None):
    """(task, user, stage, seq) of every ledger row, sorted."""
    query = select(ledger.task_id, ledger.user_id, ledger.stage, ledger.seq)
    if task_id is not None:
        query = query.where(ledger.task_id == task_id)
    return sorted(tuple(r) for r in session.execute(query).all())


def keys(session, ledger=PLedger, task_id=None):
    """(stage, seq) of the ledger rows, sorted by stage start."""
    order = {"close": 0, "due": 1, "past": 2}
    return sorted({(r[2], r[3]) for r in rows(session, ledger, task_id)}, key=lambda k: (order[k[0]], k[1]))
