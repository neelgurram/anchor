"""Amendment E: harder problems (k up to 10, N up to 20) and stronger baselines (MAGSAC++, max clique).

  python scripts/run_amendment_e.py --calib          # RESECT even cases, every knob value
  python scripts/run_amendment_e.py --select         # pick knobs + abstain thresholds -> frozen.json
  python scripts/run_amendment_e.py --test           # RESECT odd + BITE, frozen knobs + defaults, run once
  python scripts/run_amendment_e.py --analyse        # endpoints E1-E4 from the test CSV

Rows store each method's raw selection size, so the abstain rule (fewer than m_min matches ->
leave the map uncorrected) is applied afterwards without re-running anything.
"""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sys
import time
import warnings
from concurrent.futures import ProcessPoolExecutor

warnings.filterwarnings("ignore")
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

import numpy as np  # noqa: E402

OUT = ROOT / "results" / "amendment_e"
NS, KS, SEEDS = (12, 16, 20), (5, 8, 10), (0, 1, 2)
GRID = {
    "ransac": [0.75, 1.0, 1.5, 2.0],
    "magsac": [0.75, 1.0, 1.5, 2.0],
    "maxclique": [0.75, 1.0, 1.5, 2.0],
    "soft": [0.05, 0.25, 0.5, 1.0],
}
DEFAULT = {"ransac": 1.0, "magsac": 1.0, "maxclique": 1.0, "soft": 0.05}
M_MIN = [0, 3, 4, 5, 6]
LEVEL = 98.75                                  # Bonferroni over E1-E4
FIELDS = ["dataset", "case_id", "n_used", "k", "seed", "method", "knob", "tre", "n_selected",
          "proxy_hit_rate", "proxy_correct", "tre_uncorrected", "wall_time", "status"]


def _setup():
    from anchor import realmatch as rm
    rm.KP_POOL, rm.CAND_PAD = 30, True


def _load(dataset: str, cid: str):
    from anchor import realmatch as rm
    if dataset == "BITE":
        import run_bite as B
        return B.bite_case(cid.replace("BITE", "")), B.bite_match(cid, k_max=max(KS))
    from anchor.data import load_case
    return load_case(cid), rm.match_patient(cid, k_max=max(KS))


def _solve(method: str, knob: float, p, seed: int):
    from anchor.soft import build_soft_qubo, solve_qubo_exact
    from anchor.qubo import weights
    from anchor.solvers.classical import solve_ransac_adaptive
    from anchor.solvers.robust import make_instance_fast, solve_magsac, solve_maxclique
    t0 = time.perf_counter()
    if method == "soft":
        sel = solve_qubo_exact(build_soft_qubo(p, weights(p, knob), disp=True))
        return np.asarray(sel, bool), time.perf_counter() - t0
    inst = make_instance_fast(p)
    f = {"ransac": lambda: solve_ransac_adaptive(inst, seed=seed, thr_scale=knob),
         "magsac": lambda: solve_magsac(inst, seed=seed, thr_scale=knob),
         "maxclique": lambda: solve_maxclique(inst, tol_scale=knob)}[method]
    r = f()
    return np.asarray(r.selection, bool), time.perf_counter() - t0


def run_task(task: dict) -> list[dict]:
    from anchor import realmatch as rm
    from run_soft_quantum import safe_eval
    _setup()
    case, pm = _load(task["dataset"], task["case_id"])
    unc = float(np.linalg.norm(case.mri - case.us, axis=1).mean())
    rows = []
    n = task["n_used"]
    for k in KS:
        for seed in SEEDS:
            base = {"dataset": task["dataset"], "case_id": task["case_id"], "n_used": n, "k": k, "seed": seed,
                    "tre_uncorrected": unc}
            try:
                p = rm.make_real_problem(case, pm, n, k, seed)
            except ValueError:
                rows.append({**base, "method": "skipped", "status": "skipped"})
                continue
            hit = float(np.mean([p.cand_true[p.cand_landmark == li].any() for li in range(n)]))
            for method, knobs in task["knobs"].items():
                for knob in knobs:
                    sel, wt = _solve(method, knob, p, seed)
                    tre, _, _, deg = safe_eval(case, p, sel, None)
                    rows.append({**base, "method": method, "knob": knob, "tre": tre, "n_selected": int(sel.sum()),
                                 "proxy_hit_rate": hit, "proxy_correct": int((sel & p.cand_true).sum()),
                                 "wall_time": round(wt, 4), "status": "degenerate" if deg else "ok"})
    return rows


def _write(rows, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def _read(path) -> list[dict]:
    rows = []
    for r in csv.DictReader(open(path)):
        if r["method"] == "skipped":
            continue
        for k in ("n_used", "k", "seed", "n_selected", "proxy_correct"):
            r[k] = int(r[k])
        for k in ("knob", "tre", "tre_uncorrected", "proxy_hit_rate", "wall_time"):
            r[k] = float(r[k])
        rows.append(r)
    return rows


def effective(rows, method, knob, m_min) -> dict:
    """Instance key -> TRE for one configuration, with the abstain rule applied."""
    out = {}
    for r in rows:
        if r["method"] == method and abs(r["knob"] - knob) < 1e-9:
            key = (r["case_id"], r["n_used"], r["k"], r["seed"])
            out[key] = r["tre_uncorrected"] if r["n_selected"] < m_min else r["tre"]
    return out


def run_split(tasks, path, workers):
    rows, t0 = [], time.time()
    with ProcessPoolExecutor(workers) as ex:
        for t, rs in zip(tasks, ex.map(run_task, tasks)):
            rows += rs
            print(f"  {t['case_id']} N={t['n_used']} done ({len(rs)} rows, {time.time() - t0:.0f} s)", flush=True)
    _write(rows, path)
    return rows


def select(rows) -> dict:
    frozen = {}
    for method, knobs in GRID.items():
        best = None
        for knob in knobs:
            for m in M_MIN:
                v = float(np.mean(list(effective(rows, method, knob, m).values())))
                is_default = knob == DEFAULT[method] and m == 0
                cand = (round(v, 6), not is_default, knob, m)
                if best is None or cand < best:
                    best = cand
        frozen[method] = {"knob": best[2], "m_min": best[3], "calib_mean_tre": best[0]}
        d = float(np.mean(list(effective(rows, method, DEFAULT[method], 0).values())))
        frozen[method]["calib_mean_tre_default"] = round(d, 4)
    return frozen


def clustered(A: dict, B: dict, level=LEVEL, n=10000, seed=0):
    by = {}
    for k in A:
        if k in B:
            by.setdefault(k[0], []).append(A[k] - B[k])
    d = np.concatenate(list(by.values()))
    rng = np.random.default_rng(seed)
    pats = list(by)
    means = [np.mean(np.concatenate([by[p] for p in rng.choice(pats, len(pats))])) for _ in range(n)]
    a = (100 - level) / 2
    lo, hi = np.percentile(means, [a, 100 - a])
    verdict = "beats" if hi < 0 else ("loses" if lo > 0 else "ties")
    return {"mean_diff_mm": round(float(d.mean()), 4), f"ci{level}_patient_clustered": [round(float(lo), 4), round(float(hi), 4)],
            "verdict": verdict, "n": int(len(d)), "patients": len(pats),
            "better": int((d < -1e-9).sum()), "worse": int((d > 1e-9).sum()), "same": int((np.abs(d) <= 1e-9).sum())}


def scaling(A: dict, B: dict, level=LEVEL, n=10000, seed=0):
    """(mean A-B at k=10) - (mean A-B at k=5), patients resampled."""
    by = {}
    for key in A:
        if key in B and key[2] in (5, 10):
            by.setdefault(key[0], {5: [], 10: []})[key[2]].append(A[key] - B[key])
    pats = [p for p in by if by[p][5] and by[p][10]]
    stat = lambda ps: (np.mean(np.concatenate([by[p][10] for p in ps])) -  # noqa: E731
                       np.mean(np.concatenate([by[p][5] for p in ps])))
    rng = np.random.default_rng(seed)
    bs = [stat(rng.choice(pats, len(pats))) for _ in range(n)]
    a = (100 - level) / 2
    lo, hi = np.percentile(bs, [a, 100 - a])
    return {"contrast_mm": round(float(stat(pats)), 4), f"ci{level}_patient_clustered": [round(float(lo), 4), round(float(hi), 4)],
            "verdict": "gap grows" if hi < 0 else ("gap shrinks" if lo > 0 else "no clear change"), "patients": len(pats)}


def analyse(rows, frozen) -> dict:
    eff = {m: effective(rows, m, frozen[m]["knob"], frozen[m]["m_min"]) for m in GRID}
    dflt = {m: effective(rows, m, DEFAULT[m], 0) for m in GRID}
    unc = {(r["case_id"], r["n_used"], r["k"], r["seed"]): r["tre_uncorrected"] for r in rows}
    sub = lambda d, f: {k: v for k, v in d.items() if f(k)}  # noqa: E731
    bite = lambda k: k[0].startswith("BITE")  # noqa: E731
    out = {
        "mean_tre_tuned": {m: round(float(np.mean(list(v.values()))), 4) for m, v in eff.items()},
        "mean_tre_default": {m: round(float(np.mean(list(v.values()))), 4) for m, v in dflt.items()},
        "mean_tre_uncorrected": round(float(np.mean([unc[k] for k in eff["soft"]])), 4),
        "E1_soft_vs_ransac": clustered(eff["soft"], eff["ransac"]),
        "E2_soft_vs_magsac": clustered(eff["soft"], eff["magsac"]),
        "E3_soft_vs_maxclique": clustered(eff["soft"], eff["maxclique"]),
        "E4_scaling_soft_minus_ransac_k10_vs_k5": scaling(eff["soft"], eff["ransac"]),
        "secondary": {},
    }
    s = out["secondary"]
    for name, f in (("RESECT", lambda k: not bite(k)), ("BITE", bite)):
        for b in ("ransac", "magsac", "maxclique"):
            s[f"{name}_soft_vs_{b}"] = clustered(sub(eff["soft"], f), sub(eff[b], f), level=95)
    for k in KS:
        s[f"k{k}_soft_vs_ransac"] = clustered(sub(eff["soft"], lambda x, k=k: x[2] == k), sub(eff["ransac"], lambda x, k=k: x[2] == k), level=95)
    for n in NS:
        s[f"N{n}_soft_vs_ransac"] = clustered(sub(eff["soft"], lambda x, n=n: x[1] == n), sub(eff["ransac"], lambda x, n=n: x[1] == n), level=95)
    for b in ("ransac", "magsac", "maxclique"):
        s[f"default_soft_vs_default_{b}"] = clustered(dflt["soft"], dflt[b], level=95)
    for m in GRID:
        s[f"{m}_vs_uncorrected"] = clustered(eff[m], unc, level=95)
        mm = frozen[m]["m_min"]
        s[f"{m}_abstain_rate"] = round(float(np.mean([r["n_selected"] < mm for r in rows
                                                      if r["method"] == m and abs(r["knob"] - frozen[m]["knob"]) < 1e-9])), 4)
        s[f"{m}_mean_wall_s"] = round(float(np.mean([r["wall_time"] for r in rows
                                                     if r["method"] == m and abs(r["knob"] - frozen[m]["knob"]) < 1e-9])), 3)
    pats = sorted({k[0] for k in eff["soft"]})
    s["patients_soft_better_than"] = {
        b: sum(np.mean([v for k, v in eff["soft"].items() if k[0] == p]) < np.mean([v for k, v in eff[b].items() if k[0] == p])
               for p in pats) for b in ("ransac", "magsac", "maxclique")}
    s["n_patients"] = len(pats)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    for f in ("--calib", "--select", "--test", "--analyse"):
        g.add_argument(f, action="store_true")
    ap.add_argument("--workers", type=int, default=7)
    a = ap.parse_args()
    from anchor.data import list_cases
    if a.calib:
        cases = [c for c in list_cases() if int(c[4:]) % 2 == 0]
        tasks = [{"dataset": "RESECT", "case_id": c, "n_used": n, "knobs": GRID} for c in cases for n in NS]
        run_split(tasks, OUT / "calibration_runs.csv", a.workers)
    elif a.select:
        frozen = select(_read(OUT / "calibration_runs.csv"))
        (OUT / "frozen.json").write_text(json.dumps(frozen, indent=1))
        print(json.dumps(frozen, indent=1))
    elif a.test:
        import run_bite as B
        if (OUT / "test_runs.csv").exists():
            raise SystemExit("test already run once; refusing to run again")
        frozen = json.loads((OUT / "frozen.json").read_text())
        knobs = {m: sorted({frozen[m]["knob"], DEFAULT[m]}) for m in GRID}
        cases = [("RESECT", c) for c in list_cases() if int(c[4:]) % 2 == 1] + \
                [("BITE", f"BITE{c}") for c in B.bite_cases()]
        tasks = [{"dataset": d, "case_id": c, "n_used": n, "knobs": knobs} for d, c in cases for n in NS]
        tasks.sort(key=lambda t: -t["n_used"])          # longest first
        run_split(tasks, OUT / "test_runs.csv", a.workers)
    else:
        frozen = json.loads((OUT / "frozen.json").read_text())
        s = analyse(_read(OUT / "test_runs.csv"), frozen)
        s["frozen"] = frozen
        (OUT / "test_summary.json").write_text(json.dumps(s, indent=1, default=str))
        print(json.dumps({k: s[k] for k in s if k != "secondary"}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
