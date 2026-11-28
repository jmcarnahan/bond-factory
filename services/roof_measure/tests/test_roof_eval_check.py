"""``roof-check``: the known-failing files, gate matching on the id token, lazy baseline, the final line, the engine command."""

from __future__ import annotations

import shlex
from pathlib import Path

import pytest

from tools.roof_eval import check

COMPARE = {"n_flagged": 0, "n_paired": 160, "median_abs_area_pct": 0.0, "pass": True}


def _gate(name: str, passed: bool) -> dict:
    return {"name": name, "passed": passed}


def _fake_evaluate(gates: list[dict]):
    return lambda cfg: {"gates": gates, "digest": "same", "compare": COMPARE}


# ---- the known-failing files ---------------------------------------------------------------------------------------

def test_known_files_ignore_comments_and_blank_lines_and_keep_the_reason(tmp_path):
    f = tmp_path / "k.txt"
    f.write_text("# header\n\n3h  # 0.80 at 0.6.0\n  6 # mean IoU 0.604  # and a second hash\n# 2f  # commented out\n")
    assert check.read_known(f) == {"3h": "0.80 at 0.6.0", "6": "mean IoU 0.604  # and a second hash"}


@pytest.mark.parametrize("line", ["3h", "3h  #", "3h 6  # two entries on a line"])
def test_a_known_entry_needs_one_id_and_a_reason(tmp_path, line):
    f = tmp_path / "k.txt"
    f.write_text(line + "\n")
    with pytest.raises(ValueError, match="entry  # reason"):
        check.read_known(f)


def test_a_missing_known_file_is_empty(tmp_path):
    assert check.read_known(tmp_path / "nope.txt") == {}


def test_the_shipped_known_files_parse_and_name_what_they_should():
    assert set(check.read_known(check.KNOWN_FAILING)) == {"2f", "3h", "6"}
    assert set(check.read_known(check.KNOWN_FAILING_SYNTH)) == {
        "complex_hip_d16", "complex_hip_d8", "dutch_gable_d8_rot17", "dutch_gable_d8_rot45", "gable_d8_banded", "l_shape_d8_trees"}


def test_the_gate_id_is_the_first_word_of_its_name():
    assert check.gate_id("3h facet count ratio within 0.5-2.0") == "3h" and check.gate_id("6 T2 shape: mean") == "6"


# ---- stage 3 matches gates on the id, exactly -----------------------------------------------------------------------

def _stage3(monkeypatch, tmp_path, gates, known_text):
    k = tmp_path / "known.txt"
    k.write_text(known_text)
    monkeypatch.setattr(check, "KNOWN_FAILING", k)
    monkeypatch.setattr(check.runner, "evaluate", _fake_evaluate(gates))
    return check._eval_stage(tmp_path, "engine {house_dir} {out_json}", "b1", tmp_path / "out", 1)


def test_a_known_gate_may_fail_and_an_unknown_one_may_not(monkeypatch, tmp_path):
    ok, note = _stage3(monkeypatch, tmp_path, [_gate("6 T2 shape", False), _gate("1 automation", True)], "6  # reason\n")
    assert ok and "none" in note


def test_a_known_6_does_not_mask_a_gate_named_6b(monkeypatch, tmp_path):
    ok, note = _stage3(monkeypatch, tmp_path, [_gate("6 T2 shape", False), _gate("6b something else", False)], "6  # reason\n")
    assert not ok
    assert "['6b something else']" in note
    assert "6 T2 shape" not in note


def test_a_known_3h_does_not_mask_a_gate_that_only_starts_like_it(monkeypatch, tmp_path):
    ok, _ = _stage3(monkeypatch, tmp_path, [_gate("3hh other", False)], "3h  # reason\n")
    assert not ok


# ---- the baseline is read when stage 3 runs ---------------------------------------------------------------------------

def test_a_missing_baseline_file_is_a_clear_error_only_when_it_is_needed(monkeypatch, tmp_path):
    monkeypatch.setattr(check, "BASELINE_FILE", tmp_path / "none.txt")
    assert check._baseline_name("given") == "given"  # asked for by name: the file is not read
    with pytest.raises(SystemExit, match="no baseline"):
        check._baseline_name(None)


def test_the_baseline_is_the_one_line_of_the_file(monkeypatch, tmp_path):
    f = tmp_path / "current.txt"
    f.write_text("lib-0.7.0\n")
    monkeypatch.setattr(check, "BASELINE_FILE", f)
    assert check._baseline_name(None) == "lib-0.7.0"


# ---- the last line, the default engine, the jobs -----------------------------------------------------------------------

def test_the_final_line_names_the_skipped_stages():
    done = [("1 library tests", "pass"), ("2 synthetic gate", "pass")]
    both = [*done, ("3 tuning split twice vs baseline", "skipped"), ("4 stability", "skipped")]
    assert check.final_line(both, 5.0, "e").startswith("roof-check: PASS (stages 3-4 skipped: no data) in 5s")
    assert check.final_line([*done, ("3 x", "skipped")], 5.0, "e").startswith("roof-check: PASS (stage 3 skipped: no data)")
    assert check.final_line(done, 5.0, "e") == "roof-check: PASS in 5s; engine e"
    assert check.final_line([("1 library tests", "fail")], 5.0, "e").startswith("roof-check: FAIL in 5s")


def test_a_check_without_data_skips_stages_3_and_4_and_says_so(monkeypatch, tmp_path, capsys):
    seen = {}
    monkeypatch.delenv("ROOF_EVAL_DATA", raising=False)
    monkeypatch.setattr(check, "_sub", lambda cmd, log: True)
    monkeypatch.setattr(check, "_synth_stage", lambda template, out, jobs: seen.update(jobs=jobs, engine=template) or (True, "ok"))
    assert check.check(None, None, tmp_path / "out", 3) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1].startswith("roof-check: PASS (stages 3-4 skipped: no data)")
    assert seen["jobs"] == 3  # stage 2 honours --jobs
    assert shlex.split(seen["engine"])[0] == __import__("sys").executable


def test_the_default_engine_quotes_an_interpreter_path_with_a_space(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.delenv("ROOF_EVAL_DATA", raising=False)
    monkeypatch.setattr(check.sys, "executable", "/tmp/with space/python")
    monkeypatch.setattr(check, "_sub", lambda cmd, log: True)
    monkeypatch.setattr(check, "_synth_stage", lambda template, out, jobs: seen.update(engine=template) or (True, "ok"))
    check.check(None, None, Path(tmp_path) / "out", 1)
    assert shlex.split(seen["engine"])[0] == "/tmp/with space/python"
