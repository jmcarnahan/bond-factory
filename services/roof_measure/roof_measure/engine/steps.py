"""Names of a step between two roofs (plan 3.1, E4): the line where a higher roof stands over a lower one.

  * ``step_flashing`` (sidewall): the step line runs DOWN the lower roof's slope (within ``step_along_deg`` of its fall line);
  * ``wall_flashing`` (headwall): the line runs ACROSS the lower slope with the upper roof up-slope of it, or the lower roof is
    low-slope (flat): a wall that water runs up to;
  * ``level_change``: only a step between two low-slope facets.

The line test comes first (a step along the fall line is sidewall whatever stands beside it), then "is the upper roof up-slope
of the line" (the lower facet's fall direction points away from the upper roof). A step across the lower slope with the upper
roof DOWN-slope of it (a lower roof draining into a higher wall) is sidewall flashing too.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np

from .edge_measure import SIDE_FAR_M, SIDE_NEAR_M, into
from .params import EngineParams
from .plane_math import zat
from .types import Facet


def lower_upper(fa: Facet, fb: Facet, p0: np.ndarray, p1: np.ndarray) -> tuple[Facet, Facet]:
    """(lower, upper) facet of a step, by plane height at the middle of the line."""
    mid = (p0 + p1) / 2
    return (fa, fb) if zat(fa.plane, *mid) <= zat(fb.plane, *mid) else (fb, fa)


def step_name(low_plane: Sequence[float], low_flat: bool, up_flat: bool, line: np.ndarray, to_upper: np.ndarray,
              p: EngineParams) -> str:
    """The name of a step from the numbers alone: the lower facet's plane (``z = a x + b y + c``) and whether it and the upper
    one are low-slope, the unit direction of the step line, and the unit direction across the line towards the upper roof."""
    if low_flat:
        return "level_change" if up_flat else "wall_flashing"
    fall = -np.array(low_plane[:2], float)
    fall /= max(float(np.hypot(*fall)), 1e-12)
    if math.degrees(math.acos(min(1.0, abs(float(line @ fall))))) <= p.step_along_deg:
        return "step_flashing"
    return "wall_flashing" if float(to_upper @ fall) < -p.step_up_cos else "step_flashing"


def step_type(fa: Facet, fb: Facet, p0: np.ndarray, p1: np.ndarray, p: EngineParams) -> tuple[str, str]:
    """(edge type, id of the higher facet) of the step line p0-p1 between ``fa`` and ``fb``."""
    low, up = lower_upper(fa, fb, p0, p1)
    line = (p1 - p0) / max(float(np.hypot(*(p1 - p0))), 1e-12)
    return step_name(low.plane, low.roof_type == "flat", up.roof_type == "flat", line, -into(low, p0, p1), p), up.id


def gap_zero_m(fa: Facet, fb: Facet, p0: np.ndarray, p1: np.ndarray) -> float:
    """Plan distance (m) from the line p0-p1 to the point of its line where the two facets' planes meet: 0 when their gap changes
    sign along it, ``inf`` when the gap is the same all along (parallel planes, or a level line of both). The gap of two planes
    is linear along a line, so its two end values say it all."""
    g0, g1 = (zat(fa.plane, *pt) - zat(fb.plane, *pt) for pt in (p0, p1))
    if g0 * g1 <= 0:
        return 0.0
    ln = float(np.hypot(*(p1 - p0)))
    slope = (g1 - g0) / max(ln, 1e-12)
    if abs(slope) < 1e-9:
        return math.inf
    return min(abs(g0), abs(g1)) / abs(slope)


def wall_seen(fa: Facet, fb: Facet, p0: np.ndarray, p1: np.ndarray, q: np.ndarray | None, p: EngineParams) -> bool:
    """Do the returns say there is a wall at the step line p0-p1, rather than a crease of the two planes drawn in the wrong place?
    If the line were a misplaced crease, the true crease (where the planes meet) would lie on one side of it, and on that side,
    between the line and the true crease, the roof would be the OTHER facet's plane carried on. So look exactly there (from
    ``SIDE_NEAR_M`` out to the meeting line, at most ``SIDE_FAR_M``, inside the line's span): a wall is seen when the returns on
    that side's own plane (within ``fit_tol_m``, nearer it than the other) outnumber those on the other plane. None there: not seen."""
    if q is None or len(q) == 0:
        return False
    d = p1 - p0
    ln = float(np.hypot(*d))
    if ln < 1e-6:  # a point, not a line
        return False
    g0, g1 = (zat(fa.plane, *pt) - zat(fb.plane, *pt) for pt in (p0, p1))  # the gap g = zA - zB at the ends: linear along the line
    grad = np.array(fa.plane[:2], float) - np.array(fb.plane[:2], float)  # its gradient
    n_a = into(fa, p0, p1)
    x, y = (fa, fb) if (g0 + g1) * float(grad @ n_a) < 0 else (fb, fa)  # x: the side where the gap falls towards zero
    n = n_a if x is fa else -n_a
    rate = abs(float(grad @ n))
    if rate < 1e-9:  # the gap does not change across the line: no crease to misplace
        return False
    rel = q[:, :2] - p0
    along, across = rel @ (d / ln), rel @ n
    m = (along >= 0) & (along <= ln) & (across >= SIDE_NEAR_M)
    gap_line = np.abs(g0 + (g1 - g0) * along / ln)  # the gap on the line at each return's station
    m &= across <= np.minimum(SIDE_FAR_M, gap_line / rate)
    dx = np.abs(q[m, 2] - zat(x.plane, q[m, 0], q[m, 1]))
    dy = np.abs(q[m, 2] - zat(y.plane, q[m, 0], q[m, 1]))
    on_x = int(((dx <= p.fit_tol_m) & (dx < dy)).sum())
    on_y = int(((dy <= p.fit_tol_m) & (dy <= dx)).sum())
    return on_x > on_y
