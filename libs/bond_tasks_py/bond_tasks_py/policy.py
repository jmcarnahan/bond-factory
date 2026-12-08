"""The stage policy: how long the due stage lasts, when the past series starts and repeats, how far it goes.

Standard library only, so ``stages.py`` and ``quiet.py`` can both import it. Defaults are today's rules."""

from dataclasses import dataclass
from types import EllipsisType
from typing import Literal

MAX_MINUTES = 10080  # a week: retention assumes the close and due stages last under 8 days
MAX_PAST_LIMIT = 3660


def _whole(name: str, value: object, low: int, high: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"{name} must be a whole number from {low} to {high}, got {value!r}")


@dataclass(frozen=True)
class StagePolicy:
    overdue_after_minutes: int = 15  # offset of past 0 from the due time
    due_window_minutes: int = 15  # how long "due" stays current; the gap up to past 0 has no current stage
    daily_at: Literal["start_of_day", "end_of_day"] = "start_of_day"  # wall time of past 1, 2, ...
    max_past: int | None = 5  # None: no end, and no notice is ever "last"
    quiet_hours: Literal["all", "none"] = "all"  # "none": every stage is sendable at any hour
    none_silences_all: bool = False  # True: remind setting -2 means no stage at all, not only no close stage

    def __post_init__(self) -> None:
        _whole("overdue_after_minutes", self.overdue_after_minutes, 1, MAX_MINUTES)
        _whole("due_window_minutes", self.due_window_minutes, 1, self.overdue_after_minutes)
        if self.daily_at not in ("start_of_day", "end_of_day"):
            raise ValueError(f"daily_at must be start_of_day or end_of_day, got {self.daily_at!r}")
        if self.quiet_hours not in ("all", "none"):
            raise ValueError(f"quiet_hours must be all or none, got {self.quiet_hours!r}")
        if self.max_past is not None:
            _whole("max_past", self.max_past, 0, MAX_PAST_LIMIT)


def resolve_policy(policy: StagePolicy | None = None, max_past: int | None | EllipsisType = ...) -> StagePolicy:
    """The one policy for a call. ``max_past`` omitted (``...``) defers to the policy; given without a policy it
    builds one (``None`` = no end); given with a policy it must equal the policy's, else ``ValueError``."""
    if policy is None:
        return StagePolicy() if max_past is ... else StagePolicy(max_past=max_past)
    if max_past is ... or max_past == policy.max_past:
        return policy
    raise ValueError(f"max_past={max_past!r} conflicts with policy.max_past={policy.max_past!r}: pass one of them")
