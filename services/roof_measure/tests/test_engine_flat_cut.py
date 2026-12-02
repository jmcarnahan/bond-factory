"""The flat cut sits at 1.5/12: "round the pitch numerator first, then flat if under 2" is the same as rise < 1.5 (rise per 12,
strict, never Python round()). Synthetic roofs only."""

from __future__ import annotations

import math

import numpy as np
import pytest
from shapely.geometry import Polygon

from roof_measure.engine import measure_roof, synth_points
from roof_measure.engine.facets import facet_stats
from roof_measure.engine.finish import _borderline
from roof_measure.engine.load import roof_points_from_arrays
from roof_measure.engine.params import DEFAULT

CUT = 1.5


def _measure(pitch: float, seed: int = 3):
    roof = synth_points.gable(pitch=pitch)
    pts = synth_points.simulate(roof, density=8, seed=seed)
    wall = roof.wall_polygon()
    res = measure_roof(roof_points_from_arrays(pts[pts[:, 3] == 1][:, :3], wall, pts), wall, outline_source="county", context=pts)
    assert not res.refused
    return res


def _facet_at(rise: float):
    """One facet whose plane has exactly ``rise`` per 12 (gradient rise/12 along x), through facet_stats."""
    g = rise / 12.0
    poly = Polygon([(0, 0), (6, 0), (6, 5), (0, 5)])
    xs, ys = np.meshgrid(np.linspace(0.2, 5.8, 12), np.linspace(0.2, 4.8, 10))
    q = np.c_[xs.ravel(), ys.ravel(), g * xs.ravel() + 3.0]
    return facet_stats([(0, poly)], [np.array([g, 0.0, 3.0])], q, DEFAULT)[0]


def test_the_cut_is_one_and_a_half_over_twelve():
    assert DEFAULT.flat_cut_rise == CUT


@pytest.mark.parametrize("rise,kind", [(1.4, "flat"), (1.49, "flat"), (1.5, "pitched"), (1.6, "pitched"), (1.9, "pitched"), (2.0, "pitched")])
def test_facet_class_is_strict_below_the_cut(rise, kind):
    assert _facet_at(rise).roof_type == kind


@pytest.mark.parametrize("pitch", [1.6, 1.9])
def test_a_plane_between_the_old_and_new_cut_is_pitched_with_eaves_and_rakes(pitch):
    res = _measure(pitch)
    assert all(f.roof_type == "pitched" for f in res.facets), [f.pitch_rise for f in res.facets]
    types = {e.type for e in res.edges}
    assert "eave" in types and "flat_edge" not in types
    assert res.totals["eave_ft"] > 0 and res.totals["flat_edge_ft"] == 0
    assert res.totals["roofing_flat_sqft"] == 0 and res.totals["roofing_pitched_sqft"] > 0


@pytest.mark.parametrize("pitch", [1.4, 1.2])
def test_a_plane_under_the_new_cut_is_flat_with_flat_edges(pitch):
    res = _measure(pitch)
    assert all(f.roof_type == "flat" for f in res.facets), [f.pitch_rise for f in res.facets]
    types = {e.type for e in res.edges}
    assert "eave" not in types and "rake" not in types and "flat_edge" in types
    assert res.totals["eave_ft"] == 0 and res.totals["rake_ft"] == 0 and res.totals["flat_edge_ft"] > 0
    assert res.totals["roofing_pitched_sqft"] == 0


def _borderline_for(fit: float, sigma: float = 0.05):
    f = _facet_at(2.5)
    f.pitch_fit, f.pitch_sigma = fit, sigma
    return _borderline([f], DEFAULT), f


def test_the_borderline_band_is_two_sigma_around_the_new_cut():
    assert DEFAULT.borderline_sigma == 2.0
    assert _borderline_for(CUT)[0]
    assert _borderline_for(CUT + 0.09)[0] and _borderline_for(CUT - 0.09)[0]
    assert not _borderline_for(CUT + 0.15)[0] and not _borderline_for(CUT - 0.15)[0]
    assert not _borderline_for(2.0)[0]  # the old cut no longer asks


def test_a_gable_at_the_cut_is_flagged_for_confirmation():
    res = _measure(CUT, seed=3)
    flagged = [f for f in res.facets if f.borderline]
    assert flagged and res.totals["low_slope_confirm_sqft"] == pytest.approx(sum(f.area_sqft for f in flagged), abs=0.1)
    assert math.isclose(DEFAULT.flat_cut_rise, CUT)
