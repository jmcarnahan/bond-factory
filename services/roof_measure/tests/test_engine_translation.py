"""Points and wall moved together change nothing: every stage's output moves with the input, exactly.

Written before the first run. Every grid, voxel and bin of the engine hangs on the roof's anchor (``Ctx.anchor``, the
median of the roof returns), plane detection, the partition and the facets and edges run in the roof's own frame
(``localframe.py``: coordinates relative to the anchor, rounded to a micrometre), and the plane support is a
triangulation (``support.py``), so a translation of the input reaches no decision. Moving a synthetic roof, its wall
and its wide cloud by a sub-cell offset and by a few metres must therefore give, per stage: the same crop (ring filter
and voxel thinning), the same planes, the same outline, the same facet polygons and edges to 1e-6 m, and identical
totals. One roof has trees (the ring filter drops their returns), one is thinned (the voxel lattice), one is rotated
(the building frame).
"""

from __future__ import annotations

import math

import numpy as np
import pytest
import shapely
from shapely import affinity

from roof_measure.engine.load import roof_points_from_arrays
from roof_measure.engine.measure import measure_stages
from roof_measure.engine.params import DEFAULT
from roof_measure.engine.synth_points import cases

OFFSETS = [(0.07, 0.13), (12.3, -7.7)]
TOL_M = 1e-6
ROOFS = ["gable_d8", "hip_d8_trees", "l_shape_d8_trees", "complex_hip_d8", "t_shape_d8_rot17", "cross_gable_d16"]
THINNED = DEFAULT.replace(thin_above_pts=500, thin_voxel_m=0.5)  # forces the voxel thinning on a house-sized synthetic roof


def _run(name: str, dx: float, dy: float, params=DEFAULT):
    c = {c.name: c for c in cases()}[name]
    pts = c.points().copy()
    wall = affinity.translate(c.roof.wall_polygon(), dx, dy)
    pts[:, 0] += dx
    pts[:, 1] += dy
    rp = roof_points_from_arrays(pts[pts[:, 3] == 1][:, :3], wall, pts)
    return measure_stages(rp, wall, params=params, deadline=None, outline_source="county", parcel_match="given", context=pts)


def _frame_shift(st, dx: float, dy: float) -> np.ndarray:
    """The world offset (dx, dy) in the building frame."""
    a = math.radians(-st.frame_deg)
    return np.array([dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)])


def _same_polygon(a, b, d) -> bool:
    return shapely.equals_exact(shapely.normalize(a), shapely.normalize(affinity.translate(b, -d[0], -d[1])), TOL_M)


def _assert_stages_move_with_the_input(name: str, params) -> None:
    res0, st0 = _run(name, 0.0, 0.0, params)
    for dx, dy in OFFSETS:
        res, st = _run(name, dx, dy, params)
        d = _frame_shift(st0, dx, dy)
        assert st.frame_deg == pytest.approx(st0.frame_deg, abs=1e-9)
        crop = st.crop.copy()
        crop[:, :2] -= d
        assert len(crop) == len(st0.crop), (dx, dy, "crop")
        assert np.abs(np.sort(crop, axis=0) - np.sort(st0.crop, axis=0)).max() <= TOL_M, (dx, dy, "crop")
        assert len(st.planes) == len(st0.planes), (dx, dy, "planes")
        for p0, p1 in zip(st0.planes, st.planes, strict=True):
            assert np.abs(np.asarray(p0[:2]) - np.asarray(p1[:2])).max() <= 1e-9
            assert abs(p0[2] - (p1[2] + p1[0] * d[0] + p1[1] * d[1])) <= TOL_M
        assert np.array_equal(st.plab, st0.plab), (dx, dy, "plane labels")
        assert _same_polygon(st0.outline, st.outline, d), (dx, dy, "outline")
        assert len(res.facets) == len(res0.facets), (dx, dy, "facets")
        for f0, f1 in zip(res0.facets, res.facets, strict=True):  # the result is in the world frame
            assert _same_polygon(f0.polygon, f1.polygon, (dx, dy)), (dx, dy, f0.id)
        assert [(e.type, round(e.length_ft, 6)) for e in res.edges] == [(e.type, round(e.length_ft, 6)) for e in res0.edges]
        assert res.totals == res0.totals, (dx, dy)


@pytest.mark.parametrize("name", ROOFS)
def test_every_stage_moves_with_the_input(name):
    _assert_stages_move_with_the_input(name, DEFAULT)


def test_the_voxel_thinning_moves_with_the_input():
    _res, full = _run("hip_d8_trees", 0.0, 0.0)
    _res, thin = _run("hip_d8_trees", 0.0, 0.0, THINNED)
    assert len(thin.crop) < 0.9 * len(full.crop)  # the voxel lattice is really in play
    _assert_stages_move_with_the_input("hip_d8_trees", THINNED)


QUANT_OFFSETS = [(12.3, -7.7), (0.07, 0.13), (500000.0, 250000.0)]  # whole centimetres, as the source LiDAR is delivered
QUANT_THIN = DEFAULT.replace(thin_above_pts=500)  # the default 0.22 m voxel: a whole number of centimetres, so a voxel edge meets many points


def _run_quantised(name: str, dx: float, dy: float, params=QUANT_THIN):
    """Like ``_run`` with every world coordinate a whole centimetre (as delivered point clouds are), before and after the move.
    The county outline is a few millimetres off the centimetre lattice, as a real one is: a synthetic wall exactly on the
    lattice puts returns exactly on the edge finder's strip borders, which no real roof does."""
    c = {c.name: c for c in cases()}[name]
    pts = c.points().copy()
    pts[:, :3] = np.round(pts[:, :3], 2)
    pts[:, 0] = np.round(pts[:, 0] + dx, 2)
    pts[:, 1] = np.round(pts[:, 1] + dy, 2)
    wall = affinity.translate(c.roof.wall_polygon(), dx + 0.0037, dy + 0.0021)
    rp = roof_points_from_arrays(pts[pts[:, 3] == 1][:, :3], wall, pts)
    return measure_stages(rp, wall, params=params, deadline=None, outline_source="county", parcel_match="given", context=pts)


@pytest.mark.parametrize("dx,dy", QUANT_OFFSETS)
def test_voxel_thinning_of_centimetre_points_is_exact_under_translation(dx, dy):
    """A 0.22 m voxel edge falls exactly on a centimetre point, so which voxel it joins must not hang on the last float bit
    of ``x - anchor`` (a move of 12.3 m flipped about 0.7% of the points): the thinned crop is the same set of points,
    moved, even at coordinates of 5e5 m. Only the crop is compared: returns that sit EXACTLY on a centimetre lattice in the
    engine's own frame also tie on later decisions (strip borders, equal distances), and exact ties are broken by the
    platform's arithmetic; a real cloud reaches the engine through a rotation and is never on such a lattice. The totals
    of ordinary (unquantised) clouds are compared in the tests above."""
    _, st0 = _run_quantised("hip_d8_trees", 0.0, 0.0)
    _, st = _run_quantised("hip_d8_trees", dx, dy)
    assert len(st0.crop) < len(_run_quantised("hip_d8_trees", 0.0, 0.0, DEFAULT)[1].crop)  # the thinning really ran
    d = _frame_shift(st0, dx, dy)
    crop = st.crop.copy()
    crop[:, :2] -= d
    assert len(crop) == len(st0.crop)
    assert np.abs(np.sort(crop, axis=0) - np.sort(st0.crop, axis=0)).max() <= 1e-6
