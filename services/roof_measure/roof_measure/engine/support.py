"""How much roof a set of returns covers, measured without a lattice: a triangulation of the returns themselves.

A count of occupied grid cells depends on where the cells fall (a 0.35 m lattice moves a 13 m2 plane by 10-15 % as its
phase moves) and on the density (a third of the cells are empty at 8 pts/m2, so the count reads 20-25 % low; 55 % at
4 pts/m2). Here the returns are triangulated (Delaunay, plan view); a triangle belongs to the support when its longest
side is at most ``support_tri_k`` point spacings (a gap wider than that, under a chimney or between two separate patches,
is not covered); the spacing is the set's own, from the median triangle (a triangulation of n even returns has about
2n triangles, so a triangle holds half a return's share of the area). The outermost returns stand on average half a
spacing inside the true edge, so the support reaches ``support_edge_spacings`` (half) a spacing past the triangles'
boundary: area = triangles + that allowance x boundary length, and the inscribed radius = the largest distance of a
return to the boundary + that allowance. Neither needs an anchor or a grid; they are exact in the roof's own frame, where
the engine calls them (far from the origin Qhull loses precision at about 1e6 m, so the returns must be in the local
frame and finite). Metres, plan view.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import shapely
from scipy.spatial import Delaunay, QhullError
from shapely.geometry import Polygon

from .params import EngineParams


@dataclass(frozen=True)
class Support:
    """The covered region of a set of returns: area (m2), boundary length (m), point spacing (m) and the triangulation
    data the inscribed radius needs."""

    area: float
    perimeter: float
    spacing: float
    edge_m: float  # m: how far past the boundary a return's share of the roof reaches (support_edge_spacings x spacing)
    xy: np.ndarray  # (n, 2) the returns
    inner: np.ndarray  # indices of the returns that are corners of a kept triangle
    boundary: np.ndarray  # (m, 2) index pairs: the sides of kept triangles that no other kept triangle shares

    def radius(self) -> float:
        """Largest inscribed radius (m): the largest distance of a covered return to the boundary, plus the edge allowance."""
        if len(self.boundary) == 0 or len(self.inner) == 0:
            return 0.0
        a, b = self.xy[self.boundary[:, 0]], self.xy[self.boundary[:, 1]]
        ab = b - a
        ll = np.maximum((ab * ab).sum(1), 1e-18)
        best = 0.0
        pts = self.xy[self.inner]
        for k in range(0, len(pts), 512):  # chunks keep the (points x sides) array small
            c = pts[k:k + 512, None, :]
            t = np.clip(((c - a) * ab).sum(2) / ll, 0.0, 1.0)
            d = np.hypot(*(c - (a + t[..., None] * ab)).transpose(2, 0, 1)).min(1)
            best = max(best, float(d.max()))
        return best + self.edge_m


_EMPTY = np.zeros((0, 2), int)


def support_of(xy: np.ndarray, p: EngineParams) -> Support:
    """The support of the returns ``xy`` (n, >= 2); zero area for fewer than three returns or returns on one line."""
    xy = np.asarray(xy, float)[:, :2]
    none = Support(0.0, 0.0, 0.0, 0.0, xy, np.zeros(0, int), _EMPTY)
    if len(xy) < 3:
        return none
    try:
        tri = Delaunay(xy)
    except QhullError:  # all on one line (or fewer than three distinct returns): no area
        return none
    s = tri.simplices
    a, b, c = xy[s[:, 0]], xy[s[:, 1]], xy[s[:, 2]]
    side = np.stack([np.hypot(*(b - a).T), np.hypot(*(c - b).T), np.hypot(*(a - c).T)], 1)
    area = 0.5 * np.abs((b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0])
    spacing = float(np.sqrt(2.0 * np.median(area)))
    keep = side.max(1) <= p.support_tri_k * spacing
    if spacing <= 0.0 or not keep.any():
        return Support(0.0, 0.0, spacing, 0.0, xy, np.zeros(0, int), _EMPTY)
    sk = s[keep]
    kept = np.append(keep, False)  # a neighbour index of -1 (the hull) reads the appended False
    open_side = ~kept[tri.neighbors[keep]]  # side j (opposite corner j) has no kept triangle across it
    boundary = np.concatenate([sk[open_side[:, j]][:, [(j + 1) % 3, (j + 2) % 3]] for j in range(3)])
    per = float(np.hypot(*(xy[boundary[:, 0]] - xy[boundary[:, 1]]).T).sum())
    edge = p.support_edge_spacings * spacing
    return Support(float(area[keep].sum()) + edge * per, per, spacing, edge, xy, np.unique(sk), boundary)


def roof_support_area(q: np.ndarray, wall: Polygon, p: EngineParams) -> float:
    """Area (m2) the roof points ``q`` cover within the wall line grown by ``support_buffer_m`` (the quality's roof cover
    of the outline): the support of those returns, as for a plane."""
    q = q[shapely.contains_xy(wall.buffer(p.support_buffer_m), q[:, 0], q[:, 1])] if len(q) else q
    return support_of(q, p).area
