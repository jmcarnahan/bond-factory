"""A step is a wall only where the two roofs do not meet (plan 2026-11-28, stable-steps). Two planes that form a ridge, hip or
valley across a step line and meet on it (or within ``step_gap_zero_m`` of its ends) are one roof folded: the partition drew
their crease in the wrong place, and the line is that crease, unless the returns between the line and where the planes meet
show a wall. Synthetic roofs only; every expected number is from the geometry written in the test, before the engine was run."""

from __future__ import annotations

import math

import numpy as np
import pytest
from shapely import affinity
from test_engine_edges import CTX, facet, points_on

from roof_measure.engine.edges import build_edges
from roof_measure.engine.params import DEFAULT
from roof_measure.engine.steps import gap_zero_m

M2FT = 1 / 0.3048
STEPS = ("level_change", "step_flashing", "wall_flashing")


def _between(edges, a, b):
    return [e for e in edges if set(e.facets) == {a, b}]


def _envelope_points(fn, box, density=10.0, seed=0, noise=0.02):
    """Returns of a roof whose TRUE surface is z = fn(x, y) over the box (x0, y0, x1, y1), whatever the facets say."""
    rng = np.random.default_rng(seed)
    x0, y0, x1, y1 = box
    n = int(density * (x1 - x0) * (y1 - y0))
    xy = np.c_[rng.uniform(x0, x1, n), rng.uniform(y0, y1, n)]
    return np.c_[xy, fn(xy[:, 0], xy[:, 1]) + rng.normal(0, noise, n)]


# ---- the gap between two planes along a line ---------------------------------------------------------------------------
def test_gap_zero_is_where_the_planes_meet_on_the_line_or_beyond_its_ends():
    a = facet("a", [(0, 0), (10, 0), (10, 5), (0, 5)], (0.08, 0, 0.4))  # gap a - b = 0.4 + 0.08 x along y = 5
    b = facet("b", [(0, 5), (10, 5), (10, 10), (0, 10)], (0, 0, 0))
    p0, p1 = np.array([0.0, 5.0]), np.array([10.0, 5.0])
    assert gap_zero_m(a, b, p0, p1) == pytest.approx(5.0)  # zero at x = -5: 5 m before p0
    assert gap_zero_m(a, b, p0 + [-8, 0], p1) == 0.0  # the line now crosses x = -5
    c = facet("c", [(0, 5), (10, 5), (10, 10), (0, 10)], (0.08, 0, -0.1))  # parallel to a: the gap is 0.5 everywhere
    assert gap_zero_m(a, c, p0, p1) == math.inf


# ---- (6) a ridge whose boundary was drawn 0.6 m off it: the crease, not a wall -------------------------------------------
# Two 12/12 planes meet in a level ridge at y = 5 (z = 5). The shared boundary follows it for 6 m, then runs diagonally to
# (10, 5.6): along that 4.04 m piece the planes are 0 to 1.2 m apart, so the points beside it honestly sit apart.
S_RING = [(0, 0), (10, 0), (10, 5.6), (6, 5), (0, 5)]
N_RING = [(0, 5), (6, 5), (10, 5.6), (10, 10), (0, 10)]
S_PLANE, N_PLANE = (0, 1.0, 0.0), (0, -1.0, 10.0)
RIDGE_FT = (6 + math.hypot(4, 0.6)) * M2FT  # the whole boundary, drawn level at the planes' mean height (5 m)


def _displaced_ridge():
    return facet("s", S_RING, S_PLANE), facet("n", N_RING, N_PLANE)


def test_a_ridge_drawn_off_its_line_is_a_ridge_not_a_wall(monkeypatch):
    from roof_measure.engine import edges

    s, n = _displaced_ridge()
    q = _envelope_points(lambda x, y: np.minimum(y, 10 - y), (0, 0, 10, 10))  # the true roof: the strip by the line is north's plane
    with monkeypatch.context() as m:
        m.setattr(edges, "_displaced_crease", lambda *a: None)
        off = build_edges([s, n], q, CTX)  # the rule left out: the typer's answer before it
    assert {e.type for e in _between(off, "s", "n")} & set(STEPS)  # (the case is real: the typer used to call the piece a wall)
    e = _between(build_edges([s, n], q, CTX), "s", "n")
    assert {x.type for x in e} == {"ridge"}, [(x.type, round(x.length_ft, 2)) for x in e]
    assert sum(x.length_ft for x in e) == pytest.approx(RIDGE_FT, rel=1e-3)
    assert all(x.jump_ft is None and x.upper is None for x in e)


def test_without_returns_the_planes_decide_the_crease():
    s, n = _displaced_ridge()
    e = _between(build_edges([s, n], None, CTX), "s", "n")
    assert {x.type for x in e} == {"ridge"} and sum(x.length_ft for x in e) == pytest.approx(RIDGE_FT, rel=1e-3)


def test_a_real_wall_rising_from_where_two_roofs_meet_stays_a_wall():
    """The same facets, but the returns follow each facet's own plane (the south roof really carries on to the diagonal, standing
    up to 1.2 m over the north one): the wall is seen. It is a headwall (it runs across the lower, north, roof's slope with the
    south roof up-slope of it) drawn at the north roof's height, 5 m falling to 4.4 m over 4.04 m of plan."""
    s, n = _displaced_ridge()
    q = np.vstack([points_on(s, 900, 1), points_on(n, 900, 2)])
    e = _between(build_edges([s, n], q, CTX), "s", "n")
    steps = [x for x in e if x.type in STEPS]
    assert [x.type for x in steps] == ["wall_flashing"] and steps[0].upper == "s"
    assert steps[0].length_ft == pytest.approx(math.hypot(math.hypot(4, 0.6), 0.6) * M2FT, rel=1e-3)
    assert {x.type for x in e if x not in steps} == {"ridge"}


# ---- (2) a constant gap between planes that crease across the line: a wall ----------------------------------------------
def test_an_offset_ridge_with_a_constant_gap_stays_a_wall():
    """Two 12/12 planes falling away from y = 5, the north one 0.5 m higher all along: they never meet, whatever their slopes."""
    s = facet("s", [(0, 0), (10, 0), (10, 5), (0, 5)], (0, 1.0, 0.0))
    n = facet("n", [(0, 5), (10, 5), (10, 10), (0, 10)], (0, -1.0, 10.5))
    q = np.vstack([points_on(s, 900, 1), points_on(n, 900, 2)])
    e = _between(build_edges([s, n], q, CTX), "s", "n")
    assert [x.type for x in e] == ["wall_flashing"] and e[0].upper == "n"
    assert e[0].length_ft == pytest.approx(10 * M2FT, rel=1e-3)
    assert e[0].jump_ft == pytest.approx(0.5 * M2FT, abs=0.3)


# ---- (3) a sidewall between roofs of different pitch: the gap grows but never reaches zero on the line --------------------
def test_a_sidewall_between_roofs_of_different_pitch_stays_step_flashing():
    """The lower roof rises 3/12 along x, the upper about 4/12 (0.33); both fall 0.1 away from the line y = 5 (so they crease across it).
    The gap is 0.4 + 0.08 x: 0.4 m to 1.2 m along the 10 m line, zero 5 m before its start. Drawn on the lower roof:
    z = 2 to 4.5 over 10 m."""
    low = facet("l", [(0, 0), (10, 0), (10, 5), (0, 5)], (0.25, 0.1, 1.5))  # z = 0.25 x + 0.1 (y - 5) + 2
    up = facet("u", [(0, 5), (10, 5), (10, 10), (0, 10)], (0.33, -0.1, 2.9))  # z = 0.33 x - 0.1 (y - 5) + 2.4
    q = np.vstack([points_on(low, 900, 1), points_on(up, 900, 2)])
    e = _between(build_edges([low, up], q, CTX), "l", "u")
    assert [x.type for x in e] == ["step_flashing"] and e[0].upper == "u"
    assert e[0].length_ft == pytest.approx(math.hypot(10, 2.5) * M2FT, rel=1e-3)
    assert e[0].jump_ft == pytest.approx(0.8 * M2FT, abs=0.3)


# ---- (4) a dormer cheek: the gap is zero at its top, where the dormer roof meets the main roof ---------------------------
@pytest.mark.parametrize("cross", [0.0, 0.1])
def test_a_dormer_cheek_stays_step_flashing(cross):
    """The main roof (x < 5) rises 6/12 to the north; a dormer (x > 5) rises 3/12 away from its cheek x = 5 from an eave at
    z = 4. Along the cheek (y = 0..4) the dormer stands 2 m to 0 m over the main roof. With ``cross`` = 0.1 the main roof also
    rises away from the cheek, so the two planes form a valley across it and the gap rule looks: the returns show the dormer."""
    main = facet("m", [(0, 0), (5, 0), (5, 4), (0, 4)], (-cross, 0.5, 2.0 + 5 * cross))  # z = 2 + 0.5 y + cross (5 - x)
    dormer = facet("d", [(5, 0), (8, 0), (8, 4), (5, 4)], (0.25, 0.0, 2.75))  # z = 4 + 0.25 (x - 5)
    q = np.vstack([points_on(main, 600, 1), points_on(dormer, 400, 2)])
    e = _between(build_edges([main, dormer], q, CTX), "m", "d")
    assert [x.type for x in e] == ["step_flashing"] and e[0].upper == "d"
    assert e[0].length_ft == pytest.approx(math.hypot(4, 2) * M2FT, rel=1e-3)  # on the main roof: z = 2 to 4 over 4 m


# ---- (1) the synthetic L-shaped roof under trees, outline buffered -0.1 m ------------------------------------------------
def test_the_tree_crown_piece_of_the_l_shape_is_a_ridge_not_a_wall():
    """The case that set this rule: under a tree crown the f3/f4 boundary leaves the ridge diagonally for the roof corner and was
    a 7.7 ft wall_flashing. The roof has no step at all."""
    from engine_cases import _cases

    from roof_measure.engine.load import roof_points_from_arrays
    from roof_measure.engine.measure import measure_stages

    c = _cases()["l_shape_d8_trees"]
    pts, wall = c.points(), c.roof.wall_polygon().buffer(-0.1, join_style=2)
    rp = roof_points_from_arrays(pts[pts[:, 3] == 1][:, :3], wall, pts)
    res, _ = measure_stages(rp, wall, params=DEFAULT, deadline=None, outline_source="county", parcel_match="given", context=pts)
    assert res.totals["step_flashing_ft"] + res.totals["wall_flashing_ft"] == 0.0
    assert not [e for e in res.edges if e.type in STEPS]
    assert {e.type for e in res.edges if len(e.facets) == 2} <= {"ridge", "hip", "valley"}


# ---- the typer of steps does not depend on where the frame is -----------------------------------------------------------
def _moved(facets, q, dx, dy):
    out = []
    for f in facets:
        c = f.plane[2] - f.plane[0] * dx - f.plane[1] * dy
        out.append(facet(f.id, list(affinity.translate(f.polygon, dx, dy).exterior.coords)[:-1], (f.plane[0], f.plane[1], c)))
    return out, (None if q is None else q + np.array([dx, dy, 0.0]))


def _cases_for_translation():
    s, n = _displaced_ridge()
    yield [s, n], _envelope_points(lambda x, y: np.minimum(y, 10 - y), (0, 0, 10, 10))  # the misplaced crease
    yield [s, n], np.vstack([points_on(s, 900, 1), points_on(n, 900, 2)])  # the wall rising from the ridge
    main = facet("m", [(0, 0), (5, 0), (5, 4), (0, 4)], (-0.1, 0.5, 2.5))
    dormer = facet("d", [(5, 0), (8, 0), (8, 4), (5, 4)], (0.25, 0.0, 2.75))
    yield [main, dormer], np.vstack([points_on(main, 600, 1), points_on(dormer, 400, 2)])  # the dormer cheek


@pytest.mark.parametrize("k", range(3))
@pytest.mark.parametrize("shift", [(0.07, 0.13), (12.3, -7.7)])
def test_steps_and_creases_are_the_same_when_the_roof_is_moved(k, shift):
    """edges, steps, ends and edge_measure: the roof moved as a whole (facets, planes, returns) gives the same edges."""
    facets, q = list(_cases_for_translation())[k]

    def summary(fs, qq):
        return sorted((e.type, round(e.length_ft, 6), e.jump_ft, e.upper, e.facets) for e in build_edges(fs, qq, CTX))

    assert summary(*_moved(facets, q, *shift)) == summary(facets, q)

