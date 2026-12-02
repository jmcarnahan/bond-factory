"""The engine example envelope cannot go stale: ``make fixtures`` output equals the committed file, byte for byte, and the
keys that move with the code (engine parameters hash, jump, verifier shape) are what the code emits today."""

from __future__ import annotations

import json

from conftest import FIXTURES

from roof_measure import synth_envelopes
from roof_measure.engine.params import DEFAULT
from roof_measure.model import TOTALS_KEYS
from roof_measure.synth_envelopes import ENGINE_DIR, ENGINE_NAME

PATH = FIXTURES / ENGINE_DIR / f"{ENGINE_NAME}.json"


def test_the_committed_engine_example_is_what_the_generator_writes_now(tmp_path):
    synth_envelopes.generate_all(tmp_path)
    fresh = (tmp_path / ENGINE_DIR / f"{ENGINE_NAME}.json").read_bytes()
    assert fresh == PATH.read_bytes(), "run `make fixtures` in services/roof_measure and commit fixtures/roof_engine"


def test_the_example_carries_the_contract_07_keys_with_current_values():
    env = json.loads(PATH.read_text())
    m = env["model"]
    assert env["pipeline_version"] == "0.7.1" and env["method_used"] == "planes" and m["source"]["method"] == "planes"
    assert m["source"]["engine"] == "planes/1" and m["source"]["engine_params"] == DEFAULT.stable_hash()
    assert env["verification"]["skipped"] == "engine" and env["verification"]["verdict"] == "unverified"
    assert "verifier_unverified" not in env["warning_codes"]
    steps = [e for e in m["edges"] if e["type"] in ("level_change", "step_flashing", "wall_flashing")]
    assert steps and all(e["jump_ft"] > 0.3 / 0.3048 and e["upper"] in e["facets"] for e in steps)
    assert m["quality"]["engine"] == "planes/1" and m["quality"]["roof_part_missed_sqft"] == 0.0
    assert tuple(env["totals"]) == TOTALS_KEYS and {k: m["totals"][k] for k in TOTALS_KEYS} == env["totals"]  # one totals
    assert env["totals"]["roofing_flat_sqft"] > 0 and env["totals"]["roofing_pitched_sqft"] > 0
    assert sorted(o["kind"] for o in m["objects"]) == ["chimney", "lantern", "unit"] and [o["id"] for o in m["objects"]] == ["o1", "o2", "o3"]
    t = env["totals"]
    assert t["chimney_count"] == t["lantern_count"] == t["unit_count"] == 1 and t["exposed_edge_ft"] > 0
    assert t["lantern_sides_ft"] > 0 and t["lantern_hips_ft"] == next(o["hips_ft"] for o in m["objects"] if o["kind"] == "lantern")
    unit = next(o for o in m["objects"] if o["kind"] == "unit")
    assert next(f for f in m["facets"] if f["id"] == unit["facet"])["roof_type"] == "flat"  # the unit stands on the flat part


def test_the_example_origin_projects_back_to_its_frame_origin():
    from pyproj import Transformer

    env = json.loads(PATH.read_text())
    o = env["model"]["origin"]
    x, y = Transformer.from_crs(4326, o["epsg"], always_xy=True).transform(o["lng"], o["lat"])
    # the example's frame origin is the placeholder spot lat 0, lng 0 in its zone (synth_engine_envelope)
    x0, y0 = Transformer.from_crs(4326, 32631, always_xy=True).transform(0.0, 0.0)
    assert o["epsg"] == 32631 and abs(x - x0) < 0.01 and abs(y - y0) < 0.01


def test_no_facet_polygon_of_the_example_has_two_equal_consecutive_vertices():
    for f in json.loads(PATH.read_text())["model"]["facets"]:
        ring = f["polygon"]
        assert all(ring[i] != ring[i - 1] for i in range(1, len(ring))), f["id"]
