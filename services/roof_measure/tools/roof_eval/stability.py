"""``python -m tools.roof_eval stability``: does the engine give the same roof when the INPUT is moved a little?

Per house eight runs of the same engine command as ``eval``: ``base``; the outline buffered +0.1 m and -0.1 m (mitre);
the outline alone shifted by (0.2, 0) and (0, 0.2) m; and three PURE translations (points, wide points and outline all
moved by the same vector; one far from the origin). A pure translation must change no total beyond the tolerance below
(the engine hangs every grid on a robust anchor of the points), so ``translation_exact`` allows no house to differ. A run
that failed fails the gates ``failed_runs`` and ``base_failed``: a dead engine is never a pass. The outline variants imitate a county outline that is 10-20 cm
different; the share of houses whose totals stay within the practical ordering tolerances below is ``outline_stable_share``.
Output: ``stability.jsonl`` (per house, every total per run), ``stability.md`` and the same text on stdout.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from shapely.geometry import MultiPolygon, Polygon

from . import data, engines

GATES_FILE = Path(__file__).resolve().parent / "gates" / "stability.json"
BUFFER_M = 0.1  # outline buffered in and out (mitre joins)
SHIFT_M = 0.2  # outline-only shifts along x and y
MOVES = {"move_a": (0.07, 0.13), "move_b": (12.3, -7.7), "move_c": (500000.0, 250000.0)}  # pure translations, metres
OUTLINE_VARIANTS = ("buf+0.1", "buf-0.1", "shift_x", "shift_y")
VARIANTS = ("base", *OUTLINE_VARIANTS, *MOVES)
# The practical ordering tolerances of the plan (a roof "is the same" when the numbers an estimator orders by agree this closely)
AREA_REL = 0.015  # area spread, share of base area
EAVE_RAKE_FT, EAVE_RAKE_REL = 3.0, 0.015  # eave+rake spread: the larger of the two
RIDGE_HIP_FT, RIDGE_HIP_REL = 4.0, 0.04  # ridge+hip spread: the larger of the two
FLASHING_FT = 6.0  # step + wall flashing spread
# Pure-translation tolerance per total: feet 0.05, square feet 0.5 (squares = sqft/100), counts exact; any other key like feet
TRANSLATION_TOL = {"_ft": 0.05, "_sqft": 0.5, "squares": 0.005}
SPREAD_KEYS = ("area_sqft", "eave_rake_ft", "ridge_hip_ft", "valley_ft", "flashing", "facets")
LIST_LIMIT = 30
MATERIAL_FT, MATERIAL_AREA_PCT = 1.0, 1.0  # a translation difference is material above this (any length / area %)
NOISE_FT, NOISE_AREA_PCT = 0.3, 0.1  # and rounding-level noise below this (every length / area %)


@dataclass
class Variant:
    points: np.ndarray
    wide: np.ndarray | None
    ring: list[list[float]]


def _largest(g) -> Polygon | None:
    if isinstance(g, MultiPolygon):
        g = max(g.geoms, key=lambda p: p.area)
    return g if isinstance(g, Polygon) and not g.is_empty else None


def _ring(poly: Polygon, like: Polygon) -> list[list[float]]:
    """The exterior of ``poly`` in the winding of ``like`` (a buffer must not flip the winding the engine was given)."""
    ext = poly.exterior if poly.exterior.is_ccw == like.exterior.is_ccw else poly.exterior.reverse()
    return [[float(x), float(y)] for x, y in ext.coords]


def _moved(arr: np.ndarray | None, dx: float, dy: float) -> np.ndarray | None:
    if arr is None:
        return None
    out = np.array(arr, float)
    out[:, 0] += dx
    out[:, 1] += dy
    return out


def make_variants(points: np.ndarray, wide: np.ndarray | None, outline: Polygon) -> dict[str, Variant | None]:
    """Every non-base variant; ``None`` for a buffer that leaves no polygon. Pure translations move points, wide points and
    outline by the same vector; shifts and buffers change the outline only."""
    pts, ring = np.asarray(points, float), [list(map(float, c)) for c in outline.exterior.coords]
    out: dict[str, Variant | None] = {}
    for name, d in (("buf+0.1", BUFFER_M), ("buf-0.1", -BUFFER_M)):
        poly = _largest(outline.buffer(d, join_style=2))
        out[name] = Variant(pts, wide, _ring(poly, outline)) if poly else None
    for name, (dx, dy) in (("shift_x", (SHIFT_M, 0.0)), ("shift_y", (0.0, SHIFT_M))):
        out[name] = Variant(pts, wide, [[x + dx, y + dy] for x, y in ring])
    for name, (dx, dy) in MOVES.items():
        out[name] = Variant(_moved(pts, dx, dy), _moved(wide, dx, dy), [[x + dx, y + dy] for x, y in ring])
    return out


def write_variant(v: Variant, src: Path, dst: Path) -> Path:
    """A house dir holding ``v`` (meta.json copied; the engine runner sanitises it again)."""
    dst.mkdir(parents=True)
    np.save(dst / "points.npy", v.points)
    if v.wide is not None:
        np.save(dst / "points_wide.npy", v.wide)
    (dst / "footprint.json").write_text(json.dumps({"polygon": v.ring}))
    if (src / "meta.json").is_file():
        shutil.copy(src / "meta.json", dst / "meta.json")
    return dst


def _numeric(totals: Any) -> dict[str, float]:
    return {k: float(v) for k, v in (totals or {}).items() if isinstance(v, (int, float)) and not isinstance(v, bool)}


def run_variant(template: str, hdir: Path, v: Variant | None, timeout_s: int, workdir: Path) -> dict[str, Any]:
    """One engine run on one variant (``v`` None: the real house, unchanged). Never raises; a failure is ``ok: False``."""
    with tempfile.TemporaryDirectory(prefix="stab_", dir=workdir) as tmp:
        tmp_p = Path(tmp)
        try:
            src = hdir if v is None else write_variant(v, hdir, tmp_p / hdir.name)
            run = engines.run_engine(template, src, tmp_p / "out.json", timeout_s)
            if run["status"] != "ok":
                return {"ok": False, "error": f"{run['status']}: {run['stderr_tail'][-200:]}"}
            res = json.loads((tmp_p / "out.json").read_text())
            return {"ok": True, "totals": _numeric(res.get("totals")), "facets": len(res.get("facets") or [])}
        except Exception as exc:  # noqa: BLE001  a bad variant is data, not a crash of the whole run
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def _house_inputs(hdir: Path) -> tuple[np.ndarray, np.ndarray | None, Polygon]:
    pts = np.load(hdir / "points.npy").astype(float)
    wide = np.load(hdir / "points_wide.npy").astype(float) if (hdir / "points_wide.npy").is_file() else None
    return pts, wide, data.parse_polygon(data.load_json(hdir / "footprint.json"))


def run_all(template: str, roots: dict[str, Path], jobs: int, timeout_s: int, workdir: Path) -> list[dict[str, Any]]:
    """One run per variant and house through a pool; one record per house in id order."""
    variants: dict[str, dict[str, Variant | None]] = {}
    failed_in: dict[str, str] = {}
    for hid, hdir in roots.items():
        try:
            variants[hid] = make_variants(*_house_inputs(hdir))
        except Exception as exc:  # noqa: BLE001
            failed_in[hid] = f"{type(exc).__name__}: {exc}"
    tasks = [(hid, name) for hid in roots for name in VARIANTS]

    def one(task: tuple[str, str]) -> dict[str, Any]:
        hid, name = task
        if hid in failed_in:
            return {"ok": False, "error": f"input: {failed_in[hid]}"}
        if name == "base":
            return run_variant(template, roots[hid], None, timeout_s, workdir)
        v = variants[hid][name]
        return {"ok": False, "error": "outline vanished"} if v is None else run_variant(template, roots[hid], v, timeout_s, workdir)

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
        results = list(ex.map(one, tasks))
    by_house: dict[str, dict[str, Any]] = {hid: {} for hid in roots}
    for (hid, name), r in zip(tasks, results):
        by_house[hid][name] = r
    return [{"house": hid, "runs": by_house[hid]} for hid in sorted(roots)]


# ---- translation -----------------------------------------------------------------------------------------------------

def tolerance(key: str) -> float:
    """Allowed |variant - base| of a total under a pure translation."""
    if key.endswith("_count"):
        return 0.0
    for suffix, tol in TRANSLATION_TOL.items():
        if key.endswith(suffix) or key == suffix:
            return tol
    return 0.05


def translation_diff(base: dict[str, Any], run: dict[str, Any]) -> tuple[str, float] | None:
    """(worst key, difference) when ``run`` differs from ``base`` beyond tolerance, else None. A run that failed when the base
    did not (or the reverse) is a difference, and so is a failed base (nothing to compare with); a key present in one only is
    an infinite one."""
    if not base["ok"]:
        return ("base failed", float("inf"))
    if not run["ok"]:
        return ("failed", float("inf"))
    a = {**base["totals"], "facets": float(base["facets"])}
    b = {**run["totals"], "facets": float(run["facets"])}
    worst: tuple[str, float, float] | None = None  # key, excess over tolerance, difference
    for k in sorted(set(a) | set(b)):
        d = abs(a[k] - b[k]) if k in a and k in b else float("inf")
        tol = 0.0 if k == "facets" else tolerance(k)
        if d > tol and (worst is None or d - tol > worst[1]):
            worst = (k, d - tol, d)
    return (worst[0], worst[2]) if worst else None


def grade(base: dict[str, Any], run: dict[str, Any]) -> str:
    """How much a translated run differs from base: 'material' (a length off by over MATERIAL_FT, area over MATERIAL_AREA_PCT,
    any count or facet count, a failed run), 'noise' (every length under NOISE_FT, area under NOISE_AREA_PCT, no count) or 'between'."""
    if not (base["ok"] and run["ok"]):
        return "material"
    a, b = {**base["totals"], "facets": float(base["facets"])}, {**run["totals"], "facets": float(run["facets"])}
    ft = pct = cnt = 0.0
    for k in set(a) | set(b):
        d = abs(a[k] - b[k]) if k in a and k in b else float("inf")
        if k.endswith("_ft"):
            ft = max(ft, d)
        elif k == "area_sqft":
            pct = max(pct, 100 * d / a[k] if a.get(k) else d)
        elif k.endswith("_count") or k == "facets":
            cnt = max(cnt, d)
    if ft > MATERIAL_FT or pct > MATERIAL_AREA_PCT or cnt > 0:
        return "material"
    return "noise" if ft < NOISE_FT and pct < NOISE_AREA_PCT else "between"


def translation_table(recs: list[dict[str, Any]]) -> dict[str, Any]:
    flagged, failed, split = [], 0, {"material": 0, "between": 0, "noise": 0}
    for r in recs:
        failed += sum(1 for v in r["runs"].values() if not v["ok"])
        diffs = [(m, d) for m in MOVES if (d := translation_diff(r["runs"]["base"], r["runs"][m]))]
        if diffs:
            m, (k, d) = max(diffs, key=lambda x: x[1][1])
            flagged.append({"house": r["house"], "variant": m, "key": k, "diff": d})
            order = ("material", "between", "noise")
            split[min((grade(r["runs"]["base"], r["runs"][m]) for m in MOVES), key=order.index)] += 1
    return {"n": len(recs), "flagged": flagged, "failed_runs": failed, "split": split}


# ---- outline ---------------------------------------------------------------------------------------------------------

def _value(run: dict[str, Any], key: str) -> float:
    t = run["totals"]
    if key == "facets":
        return float(run["facets"])
    if key == "flashing":
        return t.get("step_flashing_ft", 0.0) + t.get("wall_flashing_ft", 0.0)
    return t.get(key, 0.0)


def spreads(runs: dict[str, Any]) -> dict[str, float] | None:
    """max - min of each spread key over base + the four outline variants; None when any of those five runs failed."""
    five = [runs[n] for n in ("base", *OUTLINE_VARIANTS)]
    if not all(r["ok"] for r in five):
        return None
    out = {}
    for k in SPREAD_KEYS:
        vals = [_value(r, k) for r in five]
        out[k] = max(vals) - min(vals)
    return out


def is_stable(sp: dict[str, float], base: dict[str, Any]) -> bool:
    area, er, rh = _value(base, "area_sqft"), _value(base, "eave_rake_ft"), _value(base, "ridge_hip_ft")
    return (sp["area_sqft"] <= AREA_REL * area and sp["eave_rake_ft"] <= max(EAVE_RAKE_FT, EAVE_RAKE_REL * er)
            and sp["ridge_hip_ft"] <= max(RIDGE_HIP_FT, RIDGE_HIP_REL * rh) and sp["flashing"] <= FLASHING_FT)


def outline_table(recs: list[dict[str, Any]]) -> dict[str, Any]:
    """Houses whose base run failed are left out (counted); a house with a failed outline run is unstable."""
    rows, base_failed, stable, facet_change = [], 0, 0, 0
    for r in recs:
        base = r["runs"]["base"]
        if not base["ok"]:
            base_failed += 1
            continue
        sp = spreads(r["runs"])
        ok = bool(sp) and is_stable(sp, base)
        stable += ok
        facet_change += bool(sp is None or sp["facets"] > 0)
        rows.append({"house": r["house"], "stable": ok, "spreads": sp})
    n = len(rows)
    cols = {k: np.array([x["spreads"][k] for x in rows if x["spreads"]] or [0.0]) for k in SPREAD_KEYS}
    stats = {k: {"median": float(np.median(v)), "p90": float(np.percentile(v, 90)), "max": float(v.max())} for k, v in cols.items()}
    order = sorted(rows, key=lambda x: (-1 if x["spreads"] is None else 0, -sum(  # failed first, then by relative badness
        (x["spreads"] or {}).get(k, 0.0) / s for k, s in (("area_sqft", 25.0), ("eave_rake_ft", 3.0), ("ridge_hip_ft", 4.0), ("flashing", 6.0)))))
    return {"n": n, "base_failed": base_failed, "stable": stable, "share": stable / n if n else 0.0,
            "facet_change": facet_change, "stats": stats, "worst": [x for x in order if not x["stable"]][:15]}


# ---- gates and output ------------------------------------------------------------------------------------------------

def evaluate_gates(spec: dict[str, Any], tr: dict[str, Any], ol: dict[str, Any]) -> list[dict[str, Any]]:
    """A gate whose limit is null is report-only and never fails."""
    out = []
    mx = (spec.get("translation_exact") or {}).get("max_houses")
    out.append({"name": "translation_exact", "limit": mx, "value": len(tr["flagged"]),
                "passed": mx is None or len(tr["flagged"]) <= mx})
    mn = (spec.get("outline_stable_share") or {}).get("min")
    for name in ("failed_runs", "base_failed"):  # a dead engine fails: every run failing is not "no difference"
        mx = (spec.get(name) or {}).get("max")
        value = tr["failed_runs"] if name == "failed_runs" else ol["base_failed"]
        out.append({"name": name, "limit": mx, "value": value, "passed": mx is None or value <= mx})
    out.append({"name": "outline_stable_share", "limit": mn, "value": round(ol["share"], 4), "passed": mn is None or ol["share"] >= mn})
    return out


def render(tr: dict[str, Any], ol: dict[str, Any], gates: list[dict[str, Any]]) -> str:
    L = [f"# Stability ({tr['n']} houses x {len(VARIANTS)} runs)", "", "## TRANSLATION (move_a, move_b, move_c vs base; must agree within 0.05 ft / 0.5 sq ft, counts exactly)", "",
         f"houses that differ: {len(tr['flagged'])} of {tr['n']}; failed runs (all variants): {tr['failed_runs']}",
         (f"of those: material (a length over {MATERIAL_FT:g} ft, area over {MATERIAL_AREA_PCT:g}%, any count or facet count, a failure) "
         f"{tr['split']['material']}; between {tr['split']['between']}; noise (every length under {NOISE_FT:g} ft, area under "
         f"{NOISE_AREA_PCT:g}%) {tr['split']['noise']}"), ""]
    for f in sorted(tr["flagged"], key=lambda f: -f["diff"])[:LIST_LIMIT]:  # the worst first
        L.append(f"- {f['house']}: {f['variant']} {f['key']} off by {f['diff']:.3f}")
    if len(tr["flagged"]) > LIST_LIMIT:
        L.append(f"- ... and {len(tr['flagged']) - LIST_LIMIT} more (stability.jsonl has every run)")
    L += ["", "## OUTLINE (base + buf+0.1, buf-0.1, shift_x, shift_y)", "",
          f"houses run {ol['n']} (base failed: {ol['base_failed']}); stable {ol['stable']} = {ol['share']:.1%}; "
          f"facet-count change {ol['facet_change']} = {ol['facet_change'] / ol['n']:.1%}" if ol["n"] else "no houses", "",
          "| spread | median | p90 | max |", "|---|---|---|---|"]
    for k in SPREAD_KEYS:
        s = ol["stats"][k]
        L.append(f"| {k} | {s['median']:.2f} | {s['p90']:.2f} | {s['max']:.2f} |")
    L += ["", "least stable houses (spread = max - min; 'failed' = an outline run failed):", "",
          "| house | " + " | ".join(SPREAD_KEYS) + " |", "|---|" + "---|" * len(SPREAD_KEYS)]
    for x in ol["worst"]:
        sp = x["spreads"]
        L.append(f"| {x['house']} | " + " | ".join("failed" if sp is None else f"{sp[k]:.1f}" for k in SPREAD_KEYS) + " |")
    L += [""] + [f"gate {g['name']}: value {g['value']} limit {g['limit'] if g['limit'] is not None else 'report only'}: "
                 f"{'ok' if g['passed'] else 'FAIL'}" for g in gates]
    return "\n".join(L)


def stability(*, root: Path, split: str, engine: str | None, out_dir: Path, jobs: int, timeout_s: int,
              houses: list[str] | None, gates_file: Path | None) -> int:
    name, template = engines.resolve_engine(engine)
    if name in engines.TRUSTED or name in ("results-dir", "oracle"):
        raise SystemExit(f"stability needs a real engine command; {name!r} ignores the input it is given")
    rows = data.select_rows(data.load_manifest(root), split, [])
    ids = [r["id"] for r in rows]
    if houses:
        missing = [h for h in houses if h not in ids]
        if missing:
            raise SystemExit(f"houses not in split {split!r}: {', '.join(missing)}")
        ids = [h for h in ids if h in houses]
    if not ids:
        raise SystemExit(f"no houses in split {split!r} under {root}")
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="stab_work_") as work:
        recs = run_all(template, {h: data.house_dir(root, h) for h in ids}, jobs, timeout_s, Path(work))
    (out_dir / "stability.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in recs))
    tr, ol = translation_table(recs), outline_table(recs)
    gates = evaluate_gates(json.loads((gates_file or GATES_FILE).read_text()), tr, ol)
    text = render(tr, ol, gates)
    (out_dir / "stability.md").write_text(text + "\n")
    bad = [g for g in gates if not g["passed"]]
    print(text)
    if not ol["n"]:
        print("stability: FAIL no house measured")
        return 1
    print("stability: PASS" if not bad else "stability: FAIL " + "; ".join(f"{g['name']} {g['value']} vs {g['limit']}" for g in bad))
    return 1 if bad else 0
