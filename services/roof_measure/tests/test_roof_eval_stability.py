"""The stability run (tools/roof_eval/stability.py): variants, classification, tables, gates; synthetic input only."""

import copy
import json
import shlex
import sys

import numpy as np
import pytest
from shapely.geometry import Polygon

from tools.roof_eval import stability as S

OUTLINE = Polygon([(0, 0), (12, 0), (12, 8), (0, 8)])  # 96 m2, counter-clockwise
PTS = np.array([[1.0, 1.0, 3.0], [5.0, 4.0, 3.5], [11.0, 7.0, 3.0]])
WIDE = np.array([[1.0, 1.0, 3.0, 1], [-4.0, 2.0, 0.0, 2]])


def variants(outline=OUTLINE):
    return S.make_variants(PTS, WIDE, outline)


# ---- the variant builder ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name,vec", [("move_a", (0.07, 0.13)), ("move_b", (12.3, -7.7)), ("move_c", (500000.0, 250000.0))])
def test_pure_translation_moves_points_wide_points_and_outline_by_the_same_vector(name, vec):
    v = variants()[name]
    d = np.array([vec[0], vec[1], 0.0])
    assert np.allclose(v.points, PTS + d, atol=1e-9)
    assert np.allclose(v.wide[:, :3], WIDE[:, :3] + d, atol=1e-9) and np.array_equal(v.wide[:, 3], WIDE[:, 3])
    assert np.allclose(np.array(v.ring), np.array(OUTLINE.exterior.coords) + vec[:2], atol=1e-9)


@pytest.mark.parametrize("name,vec", [("shift_x", (0.2, 0.0)), ("shift_y", (0.0, 0.2))])
def test_shift_moves_only_the_outline(name, vec):
    v = variants()[name]
    assert np.array_equal(v.points, PTS) and np.array_equal(v.wide, WIDE)
    assert np.allclose(np.array(v.ring), np.array(OUTLINE.exterior.coords) + vec, atol=1e-12)


def test_buffer_changes_the_outline_area_by_the_expected_sign_and_amount():
    v = variants()
    grown, shrunk = Polygon(v["buf+0.1"].ring), Polygon(v["buf-0.1"].ring)
    assert grown.area == pytest.approx(12.2 * 8.2) and shrunk.area == pytest.approx(11.8 * 7.8)  # mitre: exact rectangles
    assert np.array_equal(v["buf+0.1"].points, PTS) and np.array_equal(v["buf-0.1"].wide, WIDE)


def test_buffer_keeps_the_winding_of_the_input_outline():
    cw = Polygon(list(OUTLINE.exterior.coords)[::-1])
    assert not cw.exterior.is_ccw
    for name in ("buf+0.1", "buf-0.1"):
        assert not Polygon(variants(cw)[name].ring).exterior.is_ccw


def test_a_buffer_that_leaves_no_polygon_is_none():
    assert variants(Polygon([(0, 0), (0.1, 0), (0.1, 0.1), (0, 0.1)]))["buf-0.1"] is None


def test_write_variant_writes_the_three_engine_files(tmp_path):
    src = tmp_path / "src" / "h-1"
    src.mkdir(parents=True)
    (src / "meta.json").write_text('{"frame": 1}')
    d = S.write_variant(variants()["move_a"], src, tmp_path / "dst" / "h-1")
    assert np.allclose(np.load(d / "points.npy"), PTS + [0.07, 0.13, 0])
    assert np.load(d / "points_wide.npy").shape == (2, 4)
    assert len(json.loads((d / "footprint.json").read_text())["polygon"]) == 5
    assert json.loads((d / "meta.json").read_text()) == {"frame": 1}


# ---- classification -------------------------------------------------------------------------------------------------

def run(area=2000.0, er=100.0, rh=50.0, valley=0.0, step=0.0, wall=0.0, facets=10):
    return {"ok": True, "facets": facets, "totals": {"area_sqft": area, "eave_rake_ft": er, "ridge_hip_ft": rh,
                                                     "valley_ft": valley, "step_flashing_ft": step, "wall_flashing_ft": wall}}


def house(base, **changed):
    """Base plus the four outline runs; ``changed`` maps a variant to its run (the rest repeat base)."""
    runs = {n: copy.deepcopy(base) for n in S.VARIANTS}
    runs.update(changed)
    return {"house": "h-x", "runs": runs}


def stable(base, other):
    h = house(base, **{"buf+0.1": other})
    return S.is_stable(S.spreads(h["runs"]), base)


@pytest.mark.parametrize("key,base_kw,inside,outside", [
    ("area", {"area": 2000.0}, 2029.0, 2031.0),  # 1.5% of 2000 = 30
    ("eave_rake small roof", {"er": 100.0}, 102.9, 103.1),  # max(3, 1.5) = 3
    ("eave_rake large roof", {"er": 400.0}, 405.9, 406.1),  # max(3, 6) = 6
    ("ridge_hip small roof", {"rh": 50.0}, 53.9, 54.1),  # max(4, 2) = 4
    ("ridge_hip large roof", {"rh": 200.0}, 207.9, 208.1),  # max(4, 8) = 8
])
def test_each_limit_just_inside_is_stable_and_just_outside_is_not(key, base_kw, inside, outside):
    name = {"area": "area", "eave_rake": "er", "ridge_hip": "rh"}[key.split()[0]]
    field = {"area": "area_sqft", "er": "eave_rake_ft", "rh": "ridge_hip_ft"}[name]
    base = run(**base_kw)
    assert stable(base, {**base, "totals": {**base["totals"], field: inside}})
    assert not stable(base, {**base, "totals": {**base["totals"], field: outside}})


def test_flashing_limit_is_step_plus_wall_six_feet():
    base = run(step=10.0, wall=10.0)
    assert stable(base, run(step=12.0, wall=13.9))  # +5.9 in total
    assert not stable(base, run(step=12.0, wall=14.1))  # +6.1 in total


def test_a_facet_count_change_is_counted_but_does_not_make_a_house_unstable_by_itself():
    base = run()
    h = house(base, shift_x=run(facets=11))
    t = S.outline_table([h])
    assert t["stable"] == 1 and t["facet_change"] == 1 and t["stats"]["facets"]["max"] == 1


def test_a_failed_outline_run_is_unstable_and_a_failed_base_is_left_out_and_counted():
    base = run()
    bad = house(base, shift_y={"ok": False, "error": "timeout"})
    assert S.spreads(bad["runs"]) is None
    t = S.outline_table([bad, house({"ok": False, "error": "x"})])
    assert (t["n"], t["stable"], t["base_failed"], len(t["worst"])) == (1, 0, 1, 1)


def test_missing_total_keys_read_as_zero_not_as_an_error():
    base = {"ok": True, "facets": 3, "totals": {"area_sqft": 1000.0}}
    assert S.outline_table([house(base)])["stable"] == 1


# ---- translation ----------------------------------------------------------------------------------------------------

def test_translation_table_flags_a_006_ft_difference_and_not_a_004():
    base = run()
    near = house(base, move_a={**base, "totals": {**base["totals"], "ridge_hip_ft": 50.04}})
    far = {**house(base, move_b={**base, "totals": {**base["totals"], "ridge_hip_ft": 50.06}}), "house": "h-far"}
    t = S.translation_table([near, far])
    assert [f["house"] for f in t["flagged"]] == ["h-far"] and t["flagged"][0]["key"] == "ridge_hip_ft"


def test_translation_tolerances_by_unit_and_counts_are_exact():
    base = run()
    t = lambda **kw: S.translation_diff(base, {**base, "totals": {**base["totals"], **kw}})
    assert t(area_sqft=2000.4) is None and t(area_sqft=2000.6)[0] == "area_sqft"
    assert t(chimney_count=1)[0] == "chimney_count"
    assert S.translation_diff(base, {**base, "facets": 11})[0] == "facets"


def test_a_failed_translation_run_is_reported_and_counted_never_dropped():
    base = run()
    h = house(base, move_a={"ok": False, "error": "timeout"})
    t = S.translation_table([h])
    assert t["failed_runs"] == 1 and t["flagged"][0]["key"] == "failed"
    assert "failed runs (all variants): 1" in S.render(t, S.outline_table([h]), [])


def test_a_key_missing_from_one_run_is_a_difference():
    base = run()
    other = copy.deepcopy(base)
    del other["totals"]["valley_ft"]
    assert S.translation_diff(base, other)[0] == "valley_ft"


# ---- gates ----------------------------------------------------------------------------------------------------------

def test_a_null_gate_never_fails_and_a_number_does():
    tr = {"flagged": [{"house": "h"}], "failed_runs": 0}
    ol = {"share": 0.5, "base_failed": 0}
    g = {g["name"]: g for g in S.evaluate_gates({"translation_exact": {"max_houses": None}, "outline_stable_share": {"min": None}}, tr, ol)}
    assert g["translation_exact"]["passed"] and g["outline_stable_share"]["passed"]
    g = {g["name"]: g for g in S.evaluate_gates({"translation_exact": {"max_houses": 0}, "outline_stable_share": {"min": 0.6}}, tr, ol)}
    assert not g["translation_exact"]["passed"] and not g["outline_stable_share"]["passed"]
    g = {g["name"]: g for g in S.evaluate_gates({"translation_exact": {"max_houses": 1}, "outline_stable_share": {"min": 0.5}}, tr, ol)}
    assert g["translation_exact"]["passed"] and g["outline_stable_share"]["passed"]


def test_the_shipped_gate_file_has_both_gates():
    spec = json.loads(S.GATES_FILE.read_text())
    assert spec["translation_exact"] == {"max_houses": 0} and "min" in spec["outline_stable_share"]
    assert spec["failed_runs"] == {"max": 0} and spec["base_failed"] == {"max": 0}


# ---- a dead engine fails ---------------------------------------------------------------------------------------------

DEAD = {"ok": False, "error": "crashed"}
ALL_GATES = {"translation_exact": {"max_houses": 0}, "failed_runs": {"max": 0}, "base_failed": {"max": 0}, "outline_stable_share": {"min": None}}


def _gates(recs):
    tr, ol = S.translation_table(recs), S.outline_table(recs)
    return {g["name"]: g for g in S.evaluate_gates(ALL_GATES, tr, ol)}, tr, ol


def test_a_house_whose_base_run_failed_counts_as_different_in_the_translation_table():
    base = run()
    h = {"house": "h-x", "runs": {**house(base)["runs"], "base": copy.deepcopy(DEAD), "move_a": copy.deepcopy(DEAD)}}
    t = S.translation_table([h])
    assert [f["key"] for f in t["flagged"]] == ["base failed"]


def test_every_run_failing_fails_the_failed_run_and_base_gates():
    recs = [{"house": "h-x", "runs": {n: copy.deepcopy(DEAD) for n in S.VARIANTS}}]
    g, tr, ol = _gates(recs)
    assert tr["failed_runs"] == len(S.VARIANTS) and ol["n"] == 0
    assert not g["failed_runs"]["passed"] and not g["base_failed"]["passed"] and not g["translation_exact"]["passed"]


def test_a_base_that_ran_with_one_variant_failing_fails_with_the_count():
    g, tr, _ = _gates([house(run(), move_b=copy.deepcopy(DEAD))])
    assert tr["failed_runs"] == 1 and g["failed_runs"]["value"] == 1 and not g["failed_runs"]["passed"]
    assert g["base_failed"]["passed"] and g["base_failed"]["value"] == 0


def test_a_clean_run_passes_the_failure_gates():
    g, _, _ = _gates([house(run())])
    assert all(x["passed"] for x in g.values())


def test_a_dead_engine_ends_with_fail_no_house_measured(tmp_path, capsys):
    root = tmp_path / "root"
    hd = root / "houses" / "h-1"
    hd.mkdir(parents=True)
    np.save(hd / "points.npy", PTS)
    (hd / "footprint.json").write_text(json.dumps({"polygon": [list(p) for p in OUTLINE.exterior.coords]}))
    (root / "manifest.json").write_text(json.dumps([{"id": "h-1", "split": "tuning"}]))
    rc = S.stability(root=root, split="tuning", engine="false {house_dir} {out_json}", out_dir=tmp_path / "out", jobs=1,
                     timeout_s=30, houses=None, gates_file=None)
    assert rc == 1 and capsys.readouterr().out.strip().splitlines()[-1] == "stability: FAIL no house measured"


# ---- end to end through the real engine -------------------------------------------------------------------------------

def test_end_to_end_on_two_synthetic_roofs_through_the_real_engine_cli(tmp_path):
    sp = pytest.importorskip("roof_measure.engine.synth_points")
    root = tmp_path / "root"
    rows = []
    for name, roof in (("h-gable", sp.gable()), ("h-hip", sp.hip())):
        pts = sp.simulate(roof, density=6, seed=3)
        hd = root / "houses" / name
        hd.mkdir(parents=True)
        np.save(hd / "points_wide.npy", pts.astype(np.float32))
        np.save(hd / "points.npy", pts[pts[:, 3] == 1][:, :3].astype(np.float32))
        (hd / "footprint.json").write_text(json.dumps({"polygon": [list(p) for p in roof.wall_outline]}))
        rows.append({"id": name, "split": "tuning"})
    (root / "manifest.json").write_text(json.dumps(rows))
    gates = tmp_path / "g.json"
    gates.write_text(json.dumps({"translation_exact": {"max_houses": None}, "outline_stable_share": {"min": None}}))  # no failure gates: a clean run needs none
    engine = f"{shlex.quote(sys.executable)} -m roof_measure.engine.cli {{house_dir}} {{out_json}}"
    rc = S.stability(root=root, split="tuning", engine=engine, out_dir=tmp_path / "out", jobs=2, timeout_s=300,
                     houses=None, gates_file=gates)
    recs = [json.loads(line) for line in (tmp_path / "out" / "stability.jsonl").read_text().splitlines()]
    assert rc == 0 and [r["house"] for r in recs] == ["h-gable", "h-hip"]
    for r in recs:
        assert set(r["runs"]) == set(S.VARIANTS) and all(v["ok"] and v["facets"] > 0 for v in r["runs"].values()), r["runs"]
        assert r["runs"]["base"]["totals"]["area_sqft"] > 500
    md = (tmp_path / "out" / "stability.md").read_text()
    assert "TRANSLATION" in md and "OUTLINE" in md
    # --houses narrows the run
    S.stability(root=root, split="tuning", engine=engine, out_dir=tmp_path / "one", jobs=2, timeout_s=300, houses=["h-hip"], gates_file=gates)
    assert (tmp_path / "one" / "stability.jsonl").read_text().count("\n") == 1


def test_translation_split_counts_material_between_and_noise_houses():
    base = run()
    def moved(**kw):
        return {**base, "totals": {**base["totals"], **kw}}
    recs = [{**house(base, move_a=moved(ridge_hip_ft=51.5)), "house": "h-mat"},  # 1.5 ft: material
            {**house(base, move_a=moved(ridge_hip_ft=50.5)), "house": "h-mid"},  # 0.5 ft: between
            {**house(base, move_a=moved(ridge_hip_ft=50.1)), "house": "h-noise"},  # 0.1 ft: noise
            {**house(base, move_b=moved(area_sqft=2030.0)), "house": "h-area"},  # 1.5%: material
            {**house(base, move_b={**base, "facets": 11}), "house": "h-facet"}]  # facet count: material
    t = S.translation_table(recs)
    assert t["split"] == {"material": 3, "between": 1, "noise": 1}
    assert "material" in S.render(t, S.outline_table(recs), []) and "noise" in S.render(t, S.outline_table(recs), [])
