"""``python -m tools.roof_eval check``: did my engine change break anything? One command, four stages, stop at the first failure.

1 engine tests, 2 synthetic gate (gate 9), 3 the tuning split twice against the current frozen baseline (identical runs,
comparison passes, every failing gate is listed in ``gates/known_failing.txt``), 4 the stability run. Stages 3 and 4 need
``$ROOF_EVAL_DATA`` and are skipped with a clear line when it is not set (CI, other machines).
"""

from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from . import engines, runner, stability, synth

GATES_DIR = Path(__file__).resolve().parent / "gates"
BASELINE_FILE = GATES_DIR / "current_baseline.txt"  # one line: the newest frozen baseline; the maintainer changes it
KNOWN_FAILING = GATES_DIR / "known_failing.txt"  # gate-name prefixes that fail by owner decision; one per line
KNOWN_FAILING_SYNTH = GATES_DIR / "known_failing_synth.txt"  # synthetic cases that fail at the frozen baseline; one per line
TEST_GLOBS = ("tests/test_engine_*.py", "tests/test_pipeline_engine.py", "tests/test_synth_points.py")


def _sub(cmd: list[str], log: Path) -> bool:
    with log.open("w") as fh:
        return subprocess.run(cmd, cwd=engines.PKG_ROOT, stdout=fh, stderr=subprocess.STDOUT, check=False).returncode == 0


def _synth_stage(template: str, out: Path) -> tuple[bool, str]:
    known = set(KNOWN_FAILING_SYNTH.read_text().split()) if KNOWN_FAILING_SYNTH.is_file() else set()
    cfg = runner.Config(root=Path("."), out_dir=out / "synth", engine=template, jobs=4, gates_file=GATES_DIR / "synth.json")
    _, _, gates = synth.run(cfg, [])
    bad = sorted(g["case"] for g in gates if not g["pass"] and g["case"] not in known)
    fixed = sorted(known & {g["case"] for g in gates if g["pass"]})
    note = f"{sum(g['pass'] for g in gates)}/{len(gates)} cases pass; failing beyond the known {len(known)}: {bad or 'none'}"
    return not bad, note + (f"; now passing, remove from known_failing_synth.txt: {fixed}" if fixed else "") + f"; {out / 'synth' / 'synth.md'}"


def _eval_stage(root: Path, engine: str, baseline: str, out: Path, jobs: int) -> tuple[bool, str]:
    known = [s for s in KNOWN_FAILING.read_text().splitlines() if s.strip()] if KNOWN_FAILING.is_file() else []
    cfgs = [runner.Config(root=root, out_dir=out / n, engine=engine, split="tuning", jobs=jobs, baseline=baseline,
                          gates_file=GATES_DIR / "tuning.json") for n in ("eval", "eval-2")]
    s1, s2 = (runner.evaluate(c) for c in cfgs)
    bad = [g["name"] for g in s1["gates"] if not g["passed"] and not any(g["name"].startswith(k) for k in known)]
    cmp_ = s1["compare"]
    notes = [f"runs {'identical' if s1['digest'] == s2['digest'] else 'DIFFERENT'}",
             (f"compare vs {baseline}: {cmp_['n_flagged']} of {cmp_['n_paired']} houses flagged (limit 5%), "
              f"median area change {cmp_['median_abs_area_pct'] or 0:.2f}%"),
             f"gates failing beyond the known {known}: {bad or 'none'}"]
    if cmp_["n_flagged"]:
        notes.append(f"flagged houses: {out / 'eval' / 'summary.json'} (summary.compare.flagged); look at one with "
                     f"`python -m tools.roof_eval sweep` or the facets in {out / 'eval' / 'results'}/<id>.json")
    ok = s1["digest"] == s2["digest"] and cmp_["pass"] and not bad
    return ok, "; ".join(notes)


def check(engine: str | None, baseline: str | None, out: Path, jobs: int) -> int:
    out.mkdir(parents=True, exist_ok=True)
    name, template = engines.resolve_engine(engine or f'{sys.executable} -m roof_measure.engine.cli {{house_dir}} {{out_json}}')
    baseline = baseline or BASELINE_FILE.read_text().strip()
    tests = sorted(str(p) for g in TEST_GLOBS for p in engines.PKG_ROOT.glob(g))
    root_env = os.environ.get("ROOF_EVAL_DATA", "")
    root = Path(root_env).expanduser() if root_env else None
    have_data = bool(root and root.is_dir())

    def stability_stage() -> tuple[bool, str]:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = stability.stability(root=root, split="tuning", engine=template, out_dir=out / "stability", jobs=jobs,
                                     timeout_s=engines.DEFAULT_TIMEOUT_S, houses=None, gates_file=None)
        (out / "stability.log").write_text(buf.getvalue())
        return rc == 0, buf.getvalue().strip().splitlines()[-1] + f" (tables: {out / 'stability' / 'stability.md'})"

    stages: list[tuple[str, bool, Callable[[], tuple[bool, str]]]] = [
        ("1 engine tests", False, lambda: (_sub([sys.executable, "-m", "pytest", "-q", *tests], out / "tests.log"), f"log {out / 'tests.log'}")),
        ("2 synthetic gate", False, lambda: _synth_stage(template, out)),
        ("3 tuning split twice vs baseline", True, lambda: _eval_stage(root, template, baseline, out, jobs)),
        ("4 stability", True, stability_stage)]
    t_all, results = time.monotonic(), []
    for label, needs_data, fn in stages:
        if needs_data and not have_data:
            print(f"SKIP {label}: no data: skipped (set ROOF_EVAL_DATA)")
            results.append((label, "skipped"))
            continue
        t0 = time.monotonic()
        try:
            ok, note = fn()
        except (Exception, SystemExit) as exc:  # noqa: BLE001  a crashed stage is a failed stage
            ok, note = False, f"{type(exc).__name__}: {exc}"
        print(f"{'PASS' if ok else 'FAIL'} {label} ({time.monotonic() - t0:.0f}s): {note}", flush=True)
        results.append((label, "pass" if ok else "fail"))
        if not ok:
            break
    verdict = "FAIL" if any(r[1] == "fail" for r in results) else "PASS"
    print(f"roof-check: {verdict} in {time.monotonic() - t_all:.0f}s ({', '.join(f'{a.split()[0]} {b}' for a, b in results)}); engine {name}")
    return 1 if verdict == "FAIL" else 0
