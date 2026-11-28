"""The plane support (``support.py``) measures real roof area, at any density, wherever the returns lie.

Limits written before the first run (the brief's acceptance numbers): on the clean facets of the synthetic roofs the
median area error is within 5 % at 8 pts/m2 and within 10 % at 4 pts/m2 (16 pts/m2: 5 %), facet by facet within 12 %
at 8 pts/m2 for facets of at least 10 m2; a translation of the returns changes the area by float noise only; the
inscribed radius of a 1.0 m wide strip is 0.5 m within half a spacing (the outermost returns stand anywhere up to a
spacing inside the edge and the estimate adds half a spacing back: 0.18 m at 8 pts/m2; a first limit of 0.1 m was
wrong, the strip reads 0.62); returns on one line cover nothing.
"""

from __future__ import annotations

import numpy as np
import pytest
import shapely

from roof_measure.engine.params import DEFAULT
from roof_measure.engine.support import support_of
from roof_measure.engine.synth_points import SHAPES, simulate


def _facet_errors(density: int, min_area: float = 10.0) -> list[float]:
    out = []
    for f in SHAPES.values():
        roof = f()
        pts = simulate(roof, density=density, seed=1)
        r = pts[pts[:, 3] == 1]
        for fc in roof.facets:
            poly = fc.polygon()
            if poly.area < min_area:
                continue
            xy = r[shapely.contains_xy(poly, r[:, 0], r[:, 1]), :2]
            out.append(support_of(xy, DEFAULT).area / poly.area - 1)
    return out


@pytest.mark.parametrize(("density", "median_tol"), [(16, 0.05), (8, 0.05), (4, 0.10)])
def test_the_support_is_the_real_area_at_any_density(density, median_tol):
    err = _facet_errors(density)
    assert len(err) >= 20
    assert abs(float(np.median(err))) <= median_tol, np.median(err)
    if density == 8:
        assert max(abs(e) for e in err) <= 0.12, max(err, key=abs)


def test_the_support_does_not_depend_on_where_the_returns_lie():
    rng = np.random.default_rng(4)
    xy = rng.uniform(0, 6, (300, 2))
    a = support_of(xy, DEFAULT)
    for d in ((0.07, 0.13), (12.3, -7.7), (5000.0, -700.0)):
        b = support_of(xy + np.array(d), DEFAULT)
        assert abs(b.area - a.area) <= 1e-6 and abs(b.radius() - a.radius()) <= 1e-6


def test_a_strip_is_thin():
    rng = np.random.default_rng(5)  # a jittered grid at 8 pts/m2, as the synthetic survey samples (synth_points)
    sp = 1 / np.sqrt(8)
    gx, gy = np.meshgrid(np.arange(0, 10.0, sp), np.arange(0, 1.0, sp))
    xy = np.c_[gx.ravel() + rng.uniform(0, sp, gx.size), gy.ravel() + rng.uniform(0, sp, gx.size)]
    xy = xy[(xy[:, 0] < 10.0) & (xy[:, 1] < 1.0)]
    s = support_of(xy, DEFAULT)
    assert abs(s.radius() - 0.5) <= 0.5 * sp, s.radius()
    assert abs(s.area - 10.0) <= 1.5, s.area


def test_returns_on_a_line_cover_nothing():
    xy = np.c_[np.linspace(0, 5, 20), np.linspace(0, 5, 20)]
    assert support_of(xy, DEFAULT).area == 0.0
    assert support_of(xy[:2], DEFAULT).area == 0.0
