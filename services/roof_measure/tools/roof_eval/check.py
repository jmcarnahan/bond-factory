"""``python -m tools.roof_eval check``: did my engine change break anything? One command, four stages, stop at the first failure.

1 the library's whole test suite (no test is marked slow), 2 synthetic gate (gate 9), 3 the tuning split twice against the
current frozen baseline (identical runs, comparison passes, every failing gate is listed in ``gates/known_failing.txt``),
4 the stability run. Stages 3 and 4 need ``$ROOF_EVAL_DATA`` and are skipped with a clear line when it is not set (CI,
other machines); the last line names the skipped stages.

``known_failing.txt`` and ``known_failing_synth.txt``: one entry per line, ``entry  # reason``; a line starting with ``#``
is a comment. A gate is matched on its id, the first word of its name (``3h``, ``6``), exactly.
"""

from __future__ import annotations

import contextlib
import io
import os
import shlex
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from . import engines, runner, stability, synth

GATES_DIR = Path(__file__).resolve().parent / "gates"
BASELINE_FILE = GATES_DIR / "current_baseline.txt"  # one line: the newest frozen baseline; the maintainer changes it
KNOWN_FAILING = GATES_DIR / "known_failing.txt"  # ids of gates that fail by owner decision; ``id  # reason`` per line
KNOWN_FAILING_SYNTH = GATES_DIR / "known_failing_synth.txt"  # synthetic cases that fail at the frozen baseline; ``case  # reason``


def read_known(path: Path) -> dict[str, str]:
    """``{entry: reason}`` of a known-failing file: one ``entry  # reason`` per line, ``#`` lines and blank lines are comments.
    An entry without a reason is an error (a failure that nobody can explain is not a known one)."""
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for n, raw in enumerate(path.read_text().splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        entry, _, reason = line.partition("#")
        if len(entry.split()) != 1 or not reason.strip():
            raise ValueError(f"{path.name}:{n}: expected `entry  # reason`, got {raw!r}")
        out[entry.strip()] = reason.strip()
    return out


def gate_id(name: str) -> str:
    """The id of a gate: the first word of its name (``3h``, ``6``)."""
    return name.split()[0]


def _sub(cmd: list[str], log: Path) -> bool:
    with log.open("w") as fh:
        return subprocess.run(cmd, cwd=engines.PKG_ROOT, stdout=fh, stderr=subprocess.STDOUT, check=False).returncode == 0


def _synth_stage(template: str, out: Path, jobs: int) -> tuple[bool, str]:
    known = set(read_known(KNOWN_FAILING_SYNTH))
    cfg = runner.Config(root=Path("."), out_dir=out / "synth", engine=template, jobs=jobs, gates_file=GATES_DIR / "synth.json")
    _, _, gates = synth.run(cfg, [])
    bad = sorted(g["case"] for g in gates if not g["pass"] and g["case"] not in known)
    fixed = sorted(known & {g["case"] for g in gates if g["pass"]})
    note = f"{sum(g['pass'] for g in gates)}/{len(gates)} cases pass; failing beyond the known {len(known)}: {bad or 'none'}"
    return not bad, note + (f"; now passing, remove from known_failing_synth.txt: {fixed}" if fixed else "") + f"; {out / 'synth' / 'synth.md'}"


def _baseline_name(baseline: str | None) -> str:
    """The baseline to compare with: the one asked for, else the maintainer's current one (read only when stage 3 runs)."""
    if baseline:
        return baseline
    if not BASELINE_FILE.is_file() or not BASELINE_FILE.read_text().strip():
        raise SystemExit(f"no baseline to compare with: {BASELINE_FILE} is missing or empty; pass --baseline NAME")
    return BASELINE_FILE.read_text().strip()


def _eval_stage(root: Path, engine: str, baseline: str | None, out: Path, jobs: int) -> tuple[bool, str]:
    baseline = _baseline_name(baseline)
    known = list(read_known(KNOWN_FAILING))
    cfgs = [runner.Config(root=root, out_dir=out / n, engine=engine, split="tuning", jobs=jobs, baseline=baseline,
                          gates_file=GATES_DIR / "tuning.json") for n in ("eval", "eval-2")]
    s1, s2 = (runner.evaluate(c) for c in cfgs)
    bad = [g["name"] for g in s1["gates"] if not g["passed"] and gate_id(g["name"]) not in known]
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


def _stage_numbers(labels: list[str]) -> str:
    """``stages 3-4`` for the skipped stage labels (``3 tuning split ...``, ``4 stability``); ``stage 3`` for one."""
    nums = [int(label.split()[0]) for label in labels]
    run = nums[0] + len(nums) - 1 == nums[-1]  # consecutive
    return f"stage {nums[0]}" if len(nums) == 1 else f"stages {nums[0]}-{nums[-1]}" if run else "stages " + ", ".join(map(str, nums))


def final_line(results: list[tuple[str, str]], seconds: float, engine_name: str) -> str:
    """``roof-check: PASS (stages 3-4 skipped: no data) in 95s; engine cmd``."""
    verdict = "FAIL" if any(r[1] == "fail" for r in results) else "PASS"
    skipped = [a for a, b in results if b == "skipped"]
    note = f" ({_stage_numbers(skipped)} skipped: no data)" if skipped else ""
    return f"roof-check: {verdict}{note} in {seconds:.0f}s; engine {engine_name}"


def check(engine: str | None, baseline: str | None, out: Path, jobs: int) -> int:
    out.mkdir(parents=True, exist_ok=True)
    name, template = engines.resolve_engine(engine or f'{shlex.quote(sys.executable)} -m roof_measure.engine.cli {{house_dir}} {{out_json}}')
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
        ("1 library tests", False, lambda: (_sub([sys.executable, "-m", "pytest", "-q"], out / "tests.log"), f"log {out / 'tests.log'}")),
        ("2 synthetic gate", False, lambda: _synth_stage(template, out, jobs)),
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
    print(final_line(results, time.monotonic() - t_all, name))
    return 1 if any(r[1] == "fail" for r in results) else 0
