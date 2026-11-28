"""Plane detection, the partition and the facets and edges run in the roof's own frame: coordinates relative to the roof's anchor, rounded to a micrometre.

Both are full of discrete decisions (the order in which equal-curvature seeds grow, which of two equally near returns
is a neighbour, a polygon valid or not, two vertices one node or two, which of two equal-area staircase corners a
simplifier drops). Fed the same roof moved by a few metres, floating point gives its
inputs differences of about 1e-14 m, and those decisions sit exactly on knife edges (snapped vertices that coincide by
construction): a pure translation changed the facet count of a third of the tuning houses. Here every input is moved to
the anchor (``Ctx.anchor``) and rounded (points and offsets to ``local_grid_m``, gradients to ``local_slope``), so a
translated roof gives bit-identical inputs and therefore the identical partition; the result is moved back. The rounding
is far below anything the LiDAR resolves (a micrometre against centimetres of noise). Every absolute lattice inside the
partition (``set_precision``, a union's ``grid_size``) thereby hangs on the anchor too.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import shapely
from shapely.geometry import Polygon

from .params import EngineParams
from .partition import PartitionRun
from .types import Edge, Facet


def _xy_in(xy: np.ndarray, anchor: tuple[float, float], p: EngineParams) -> np.ndarray:
    return np.round((xy - np.asarray(anchor)) / p.local_grid_m) * p.local_grid_m


def cell_index(coord: np.ndarray, origin: float, cell: float, p: EngineParams) -> np.ndarray:
    """Index of the ``cell``-wide cell (on ``origin``) each coordinate lies in, by integer micrometre arithmetic: a
    coordinate that sits on a cell edge (a whole-centimetre return on a 0.22 m voxel) lands in the same cell wherever the
    roof is, where ``floor((c - origin) / cell)`` on floats is decided by the last bit of ``c - origin``."""
    um = np.round((np.asarray(coord, float) - origin) / p.local_grid_m).astype(np.int64)
    return um // round(cell / p.local_grid_m)


def points_in(pts: np.ndarray, anchor: tuple[float, float], p: EngineParams) -> np.ndarray:
    """(n, >= 2) points in the local frame (z and any further columns unchanged)."""
    out = np.array(pts, float, copy=True)
    out[:, :2] = _xy_in(out[:, :2], anchor, p)
    return out


def polygon_in(poly: Polygon, anchor: tuple[float, float], p: EngineParams) -> Polygon:
    return shapely.transform(poly, lambda c: _xy_in(c, anchor, p))


def planes_in(planes: list, anchor: tuple[float, float], p: EngineParams) -> list:
    """``z = a x + b y + c`` in the local frame: same gradient, offset ``c + a ax + b ay`` (both rounded)."""
    out = []
    for pl in planes:
        a, b = np.round(np.asarray(pl[:2], float) / p.local_slope) * p.local_slope
        c = np.round((pl[2] + pl[0] * anchor[0] + pl[1] * anchor[1]) / p.local_grid_m) * p.local_grid_m
        out.append(np.array([a, b, c]))
    return out


def planes_out(planes: list, anchor: tuple[float, float]) -> list:
    """Planes found in the local frame, in the building frame."""
    ax, ay = anchor
    return [np.array([pl[0], pl[1], pl[2] - pl[0] * ax - pl[1] * ay]) for pl in planes]


def run_out(run: PartitionRun, anchor: tuple[float, float]) -> PartitionRun:
    """A partition made in the local frame, back in the building frame."""
    ax, ay = anchor
    items = [[label, shapely.transform(g, lambda c: c + np.array([ax, ay]))] for label, g in run.items]
    planes = planes_out(run.planes, anchor)
    minx, miny, h = run.origin
    return replace(run, items=items, planes=planes, origin=(minx + ax, miny + ay, h))


def facet_out(f: Facet, anchor: tuple[float, float]) -> Facet:
    ax, ay = anchor
    poly = shapely.transform(f.polygon, lambda c: c + np.array([ax, ay]))
    return replace(f, polygon=poly, plane=tuple(float(v) for v in planes_out([f.plane], anchor)[0]))


def edge_out(e: Edge, anchor: tuple[float, float]) -> Edge:
    ax, ay = anchor
    return replace(e, p0=(e.p0[0] + ax, e.p0[1] + ay, e.p0[2]), p1=(e.p1[0] + ax, e.p1[1] + ay, e.p1[2]))
