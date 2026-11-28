"""The partition does not change when the building outline moves by centimetres (slice c of the roof-accuracy plan).

Limits, written before the first run (from the geometry of the roofs, never from output):

* the wall polygon buffered by +0.1 m and -0.1 m (mitre) and shifted 0.2 m in x and in y is a county outline that is
  wrong by up to 20 cm; the roof, the points and the exact answer do not move;
* the facet count must not change (a facet is a plane the roof has or has not);
* ridge + hip and valley may change by at most ``max(2 ft, 1.5 % of the roof's ridge + hip + valley)``: moving every
  eave 0.1 m (0.33 ft) lengthens each hip or valley that ends on an eave by up to 0.1 m x sqrt(2) = 0.46 ft, and a
  roof has about one such line end per 10 ft of hip and valley; 1.5 % of the total is that allowance, and 2 ft is the
  floor for a small roof (the brief's limit).
"""

from __future__ import annotations

import numpy as np
import pytest
import shapely
from shapely import affinity

from roof_measure.engine.anchor import anchor_of
from roof_measure.engine.errors import Ctx
from roof_measure.engine.load import roof_points_from_arrays
from roof_measure.engine.measure import measure_stages
from roof_measure.engine.params import DEFAULT
from roof_measure.engine.raster import label_raster
from roof_measure.engine.synth_points import cases

# Roofs that do NOT hold yet. Each entry is a strict xfail: the slice that fixes the named cause must delete the entry.
KNOWN = {
    "l_shape_d8_trees": "the ridge's end, typed from canopy: with the wall buffered -0.1 m the last 7.7 ft of the f3/f4 boundary run diagonally to "
                        "the roof corner where the planes are 0.64 m apart and the returns beside it are tree (39-55 % of a side's returns on "
                        "its own plane, 98-100 % on every real step of the three accuracy houses): it is typed a 7.7 ft wall_flashing, so "
                        "ridge + hip is 83.7 ft against 86.9 (limit 2.0) and the piece adds 7.7 ft to exposed_edge_ft and eave_rake_ft. A rule "
                        "on that support share (or dropping the crease piece) separates this case but changes 34-47 of the 160 houses "
                        "(hips and valleys too, not shown false), so it is parked"}
# complex_hip_d8 holds since two disagreeing strips no longer set a side; the small-facet threshold still has no hysteresis.
HOLD = ["complex_hip_d8", "gable_d8", "hip_d8", "l_shape_d8", "t_shape_d8", "cross_gable_d8", "dutch_gable_d8", "gable_d8_trees", "hip_d8_trees",
        "hip_d8_rot17", "l_shape_d8_rot45"]
ROOFS = [pytest.param(n, marks=pytest.mark.xfail(strict=True, reason=KNOWN[n])) for n in KNOWN] + HOLD
MOVES = {"buffer+0.1": lambda w: w.buffer(0.1, join_style=2), "buffer-0.1": lambda w: w.buffer(-0.1, join_style=2),
         "shift x 0.2": lambda w: affinity.translate(w, 0.2, 0.0), "shift y 0.2": lambda w: affinity.translate(w, 0.0, 0.2)}
FLOOR_FT, SHARE = 2.0, 0.015


def _case(name: str):
    return {c.name: c for c in cases()}[name]


def _run(name: str, wall):
    c = _case(name)
    pts = c.points()
    rp = roof_points_from_arrays(pts[pts[:, 3] == 1][:, :3], wall, pts)
    return measure_stages(rp, wall, params=DEFAULT, deadline=None, outline_source="county", parcel_match="given", context=pts)


def _totals(res) -> tuple[float, float]:
    t = res.totals
    return float(t["ridge_hip_ft"]), float(t["valley_ft"])


@pytest.mark.parametrize("name", ROOFS)
def test_the_facets_and_the_line_lengths_hold_when_the_wall_moves(name):
    wall = _case(name).roof.wall_polygon()
    base, _ = _run(name, wall)
    rh0, val0 = _totals(base)
    limit = max(FLOOR_FT, SHARE * (rh0 + val0))
    for move, f in MOVES.items():
        res, _ = _run(name, f(wall))
        rh, val = _totals(res)
        assert len(res.facets) == len(base.facets), (move, len(res.facets), len(base.facets))
        assert abs(rh - rh0) <= limit, (move, "ridge+hip", rh, rh0, limit)
        assert abs(val - val0) <= limit, (move, "valley", val, val0, limit)


def _labelling_inputs(name: str):
    _res, st = _run(name, _case(name).roof.wall_polygon())
    ok = st.plab >= 0
    return st.outline, st.crop[ok], st.plab[ok], st.planes, st.run.origin[2], st.run.beta


def test_the_label_lattice_follows_the_points_not_the_frame():
    """Moving the points and the outline together moves the raster with them and changes no label (to float noise: at most
    1 cell in 1000, where two planes cost the same)."""
    outline, q, qlab, planes, h, beta = _labelling_inputs("hip_d8")
    anchor = tuple(anchor_of(q))
    a, org_a = label_raster(outline, q, qlab, planes, h, beta, Ctx(DEFAULT, None, anchor))
    d = np.array([0.037, 0.021])
    q2 = q.copy()
    q2[:, :2] += d
    moved = Ctx(DEFAULT, None, (anchor[0] + d[0], anchor[1] + d[1]))  # the roof's anchor moves with its points
    b, org_b = label_raster(affinity.translate(outline, *d), q2, qlab, planes, h, beta, moved)
    # the planes are (a, b, c) of z = a x + b y + c: a shifted frame changes c only
    assert a.shape == b.shape
    assert np.mean(a != b) <= 0.001
    assert np.allclose(np.array(org_b[:2]) - np.array(org_a[:2]), d, atol=1e-9)


def test_labels_deep_inside_the_outline_do_not_depend_on_where_the_outline_edge_is():
    outline, q, qlab, planes, h, beta = _labelling_inputs("l_shape_d8")
    ctx = Ctx(DEFAULT, None)
    base, org = label_raster(outline, q, qlab, planes, h, beta, ctx)
    ny, nx = base.shape
    gx, gy = np.meshgrid(org[0] + (np.arange(nx) + 0.5) * h, org[1] + (np.arange(ny) + 0.5) * h)
    deep = shapely.contains_xy(outline.buffer(-0.6), gx, gy)
    for d in (0.1, -0.1):
        moved, org2 = label_raster(outline.buffer(d, join_style=2), q, qlab, planes, h, beta, ctx)
        assert org2 == org  # the lattice is the points', not the outline's
        assert moved.shape == base.shape
        assert np.mean(moved[deep] != base[deep]) <= 0.005, d  # the data cost reaches 1.2 m: only the edge cells may differ


# ---- small-facet merges are decided by the planes' own returns, not by clutter inside a neighbour (stable-canopy)
# Unit geometry (written before any run): plane A = 0.5 x and plane B = 6 - 0.5 x meet along x = 6; returns on a regular
# 0.35 m grid, noise free. The facet under test is A's at x 3..6, y 0..3 (9 m2, under the 12 m2 limit): a real face of
# its own (its returns are on A, 0 to 3 m off B), meeting B on the crease along x = 6 (3 m) and B's other piece off the
# crease along y = 3 (3 m), so its crease share is 0.5 and the keep rule does not hold it. Clutter: returns 9 m high
# (plane C, z = 9) inside B's big facet, 6 to 8 m off B: a crown over B whose top a far plane took.
_A, _B, _C = np.array([0.5, 0.0, 0.0]), np.array([-0.5, 0.0, 6.0]), np.array([0.0, 0.0, 9.0])


def _grid_pts(x0, x1, y0, y1, plane, lab):
    xs, ys = np.meshgrid(np.arange(x0 + 0.175, x1, 0.35), np.arange(y0 + 0.175, y1, 0.35))
    x, y = xs.ravel(), ys.ravel()
    return np.c_[x, y, plane[0] * x + plane[1] * y + plane[2]], np.full(x.size, lab)


def _merge_case(n_clutter: int, small_on: np.ndarray, small_lab: int):
    from shapely.geometry import box

    from roof_measure.engine.cleanup import merge_small_facets

    parts = [_grid_pts(3.0, 6.0, 0.0, 3.0, small_on, small_lab), _grid_pts(6.0, 12.0, 0.0, 9.0, _B, 1),
             _grid_pts(3.0, 6.0, 3.0, 9.0, _B, 1)]
    q, qlab = np.vstack([p[0] for p in parts]), np.concatenate([p[1] for p in parts])
    rng = np.random.default_rng(0)
    clutter = np.c_[rng.uniform(8.0, 10.0, n_clutter), rng.uniform(4.0, 6.0, n_clutter), np.full(n_clutter, 9.0)]
    q, qlab = np.vstack([q, clutter]), np.concatenate([qlab, np.full(n_clutter, 2)])
    items = [[0, box(3.0, 0.0, 6.0, 3.0)], [1, box(6.0, 0.0, 12.0, 9.0)], [1, box(3.0, 3.0, 6.0, 9.0)]]
    return merge_small_facets(items, [_A, _B, _C], q, qlab, Ctx(DEFAULT, None))


@pytest.mark.parametrize("n_clutter", [0, 10, 40])
def test_a_small_face_of_its_own_stays_whatever_clutter_its_neighbour_holds(n_clutter):
    """Its returns are 0 to 3 m off B (rms 1.7 m): absorbing them raises B's own rms far over 0.045 m, with or without
    clutter in B's polygon (before: 40 clutter returns made B's rms 2.2 m, so adding A's returns LOWERED it: merged)."""
    items, n = _merge_case(n_clutter, _A, 0)
    assert n == 0 and sorted(lab for lab, _ in items) == [0, 1, 1]


@pytest.mark.parametrize("n_clutter", [0, 40])
def test_a_small_piece_whose_returns_lie_on_the_neighbour_still_merges(n_clutter):
    """The piece drawn as A but its returns on B (and B's): B's rms does not rise at all, so it merges, clutter or not."""
    items, n = _merge_case(n_clutter, _B, 1)
    assert n == 1 and sorted(lab for lab, _ in items) == [1, 1]


# ---- two pieces of one plane are one facet only when they share an edge (stable-canopy)
# A valley pair that meets the ridge at one point cuts a slope into two faces that touch at that point only. Whether the
# raster's cells there touch (one facet) or not (two) was decided by a cell at the junction, i.e. by the outline's
# position: on an accuracy house 6 or 7 facets under a 0.1 m nudge. Geometry: 3 m squares, written before any run.
@pytest.mark.parametrize(("second", "expected"), [
    ((3.0, 3.0, 6.0, 6.0), 2),  # touch at the corner point (3, 3) only: two faces
    ((3.01, 3.01, 6.0, 6.0), 2),  # 1.4 cm apart at the corner: two faces (as before)
    ((3.0, 0.0, 6.0, 3.0), 1),  # share the 3 m edge x = 3: one facet
    ((3.0, 2.4, 6.0, 5.4), 1),  # share 0.6 m of edge (more than the 0.5 m a join needs): one facet
])
def test_pieces_of_one_plane_join_only_along_an_edge(second, expected):
    from shapely.geometry import box

    from roof_measure.engine.cleanup import clean_facets

    items = [[0, box(0.0, 0.0, 3.0, 3.0)], [0, box(*second)]]
    out = clean_facets(items, box(-1.0, -1.0, 7.0, 7.0), Ctx(DEFAULT, None))
    assert len(out) == expected
    assert abs(sum(p.area for _, p in out) - 9.0 - box(*second).area) < 1e-3
