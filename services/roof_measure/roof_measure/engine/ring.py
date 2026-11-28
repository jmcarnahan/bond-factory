"""Ring filter: returns beside the building that cannot be roof (tree crowns, a neighbour's wall) are dropped before plane
detection, so 150 stray points at 1 m cannot turn a pitched roof flat or stretch the outline. Metres, building frame."""

from __future__ import annotations

from typing import Any

import numpy as np
import shapely
from scipy.spatial import cKDTree
from shapely.geometry import Polygon

from .params import EngineParams


def ring_filter(crop: np.ndarray, wall: Polygon, p: EngineParams, diag: dict[str, Any]) -> np.ndarray:
    """Drop returns of the ring outside the footprint that cannot be roof: (1) higher than the roof just inside the
    footprint (the highest of its ``ring_k`` nearest inside returns) by more than ``ring_above_m`` (a tree crown or a
    neighbour's wall); (2) whose returns within ``ring_span_r_m`` (plan view) span more than ``ring_span_m`` in height (a
    wall or a crown: a roof has one height per place; each return's own neighbourhood, so no lattice decides). Points inside the footprint are never touched."""
    if not p.ring_filter or len(crop) < 20:
        return crop
    outside = ~shapely.contains_xy(wall.buffer(p.ring_guard_m), crop[:, 0], crop[:, 1])  # only beyond the guard
    inside = shapely.contains_xy(wall, crop[:, 0], crop[:, 1])
    if inside.sum() < p.ring_k or not outside.any():
        return crop
    tree = cKDTree(crop[inside, :2])
    k = min(p.ring_k, int(inside.sum()))
    _, nn = tree.query(crop[outside, :2], k=k)
    zmax = crop[inside, 2][np.atleast_2d(nn.reshape(int(outside.sum()), -1))].max(1)
    drop = np.zeros(len(crop), bool)
    drop[np.nonzero(outside)[0][crop[outside, 2] > zmax + p.ring_above_m]] = True
    out_idx = np.nonzero(outside)[0]
    near = cKDTree(crop[:, :2]).query_ball_point(crop[out_idx, :2], p.ring_span_r_m)  # always holds the point itself
    cnt = np.fromiter((len(v) for v in near), int, len(near))
    zs = crop[np.concatenate(near).astype(int), 2]
    starts = np.r_[0, np.cumsum(cnt)[:-1]]
    span = np.maximum.reduceat(zs, starts) - np.minimum.reduceat(zs, starts)
    span_drop = np.zeros(len(crop), bool)
    span_drop[out_idx[span > p.ring_span_m]] = True
    drop |= span_drop & outside
    diag["ring_dropped"] = int(drop.sum())
    return crop[~drop]
