"""Amendment C: real ultrasound-MRI matches. Soft QUBO vs adaptive RANSAC on held-out patients.

  python scripts/run_realmatch.py --calib     # even case numbers (design only)
  python scripts/run_realmatch.py             # odd case numbers (test; only after the stage-2 freeze)

Per patient: N in {6, 8, 12} keypoints x k in {2, 3, 5} candidates x seeds 0-2 = 27 instances.
TRE is scored on ALL expert landmarks; the matcher never sees them.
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

from anchor import realmatch as rm  # noqa: E402
from anchor.data import list_cases, load_case  # noqa: E402
from anchor.qubo import energy  # noqa: E402
from anchor.solvers import make_instance  # noqa: E402
from anchor.solvers import soft_quantum as sq  # noqa: E402
from anchor.solvers.classical import solve_naive, solve_ransac_adaptive, solve_soft_disp  # noqa: E402
from run_soft_quantum import paired, safe_eval  # noqa: E402

OUT = ROOT / "results" / "realmatch"
NS, KS, SEEDS = (6, 8, 12), (2, 3, 5), (0, 1, 2)
MARGIN_MM = 0.05
SETTINGS = ["GRID_MM", "MRI_SEQ", "MIND_SIGMA", "FOV_ERODE_MM", "KP_MODE", "KP_RANK", "KP_SPACING_MM",
            "KP_POOL", "KP_CANDIDATES", "KP_SIGMA", "SEARCH_MM", "PATCH_MM", "CAND_SPACING_MM", "PROXY_TOL_MM"]


def run_patient(case_id: str) -> list[dict]:
    case = load_case(case_id)
    pm = rm.match_patient(case_id, k_max=max(KS))
    unc = float(np.linalg.norm(case.mri - case.us, axis=1).mean())
    rows = []
    for n in NS:
        for k in KS:
            for seed in SEEDS:
                base = {"case_id": case_id, "k": k, "outlier_rate": "", "n_used": n, "seed": seed,
                        "qubits": n * k, "tre_uncorrected": unc}
                try:
                    p = rm.make_real_problem(case, pm, n, k, seed)
                except ValueError:
                    rows.append({**base, "solver": "skipped", "tre": "", "proxy_hit_rate": ""})
                    continue
                inst = make_instance(p)
                hit = float(np.mean([p.cand_true[p.cand_landmark == li].any() for li in range(n)]))
                for name, f in (("naive", solve_naive), ("ransac_adaptive", solve_ransac_adaptive),
                                ("soft_disp", solve_soft_disp)):
                    r = f(inst, seed=seed)
                    tre, prec, _, deg = safe_eval(case, p, r.selection, None)
                    rows.append({**base, "solver": name, "tre": tre, "n_selected": int(r.selection.sum()),
                                 "proxy_precision": prec, "proxy_hit_rate": hit, "wall_time": r.wall_time})
                Q, x, E = sq.soft_problem(inst)
                s = sq.sa_soft(Q, E, seed=seed)
                tre, prec, _, _ = safe_eval(case, p, s.selection, None)
                rows.append({**base, "solver": "sa", "tre": tre, "n_selected": int(s.selection.sum()),
                             "proxy_precision": prec, "proxy_hit_rate": hit, "wall_time": s.wall_time,
                             "sa_optimal": int(s.final_is_optimal)})
                rows.append({**base, "solver": "uncorrected", "tre": unc})
    return rows


def pc(rows, a, b, margin=None, **where):
    """paired(), with the verdict taken from the PATIENT-CLUSTERED CI (Amendment C rule)."""
    out = paired(rows, a, b, margin=margin, **where)
    if out is None:
        return None
    lo, hi = out["ci95_patient_clustered"]
    if margin is None:
        out["verdict"] = "beats" if hi < 0 else ("loses" if lo > 0 else "ties")
    else:
        out["verdict"] = "equivalent" if (lo > -margin and hi < margin) else "not shown equivalent"
    out["verdict_rule"] = "patient-clustered CI"
    return out


def summarise(rows, split, cases):
    ok = [r for r in rows if r["solver"] != "skipped" and r["tre"] != ""]
    mean = lambda s, **w: round(float(np.mean([r["tre"] for r in ok if r["solver"] == s and  # noqa: E731
                                               all(r[a] == b for a, b in w.items())])), 4)
    solvers = ["uncorrected", "naive", "ransac_adaptive", "soft_disp", "sa"]
    pats = {}
    for c in cases:
        try:
            pats[c] = {s: mean(s, case_id=c) for s in solvers}
        except Exception:
            pats[c] = None
    return {
        "split": split, "patients": cases, "settings": {s: getattr(rm, s) for s in SETTINGS},
        "instances_run": len({(r["case_id"], r["n_used"], r["k"], r["seed"]) for r in ok}),
        "instances_skipped": sum(r["solver"] == "skipped" for r in rows),
        "mean_tre": {s: mean(s) for s in solvers},
        "primary": {"C1_soft_vs_ransac_adaptive": pc(ok, "soft_disp", "ransac_adaptive")},
        "C2_by_k": {k: pc(ok, "soft_disp", "ransac_adaptive", k=k) for k in KS},
        "C3_sa_vs_exact_soft": pc(ok, "sa", "soft_disp", margin=MARGIN_MM),
        "secondary": {
            "soft_vs_uncorrected": pc(ok, "soft_disp", "uncorrected"),
            "ransac_adaptive_vs_uncorrected": pc(ok, "ransac_adaptive", "uncorrected"),
            "naive_vs_uncorrected": pc(ok, "naive", "uncorrected"),
            "soft_vs_naive": pc(ok, "soft_disp", "naive"),
        },
        "patients_soft_better_than_ransac": sum(1 for v in pats.values() if v and v["soft_disp"] < v["ransac_adaptive"]),
        "per_patient_mean_tre": pats,
        "sa_reached_exact_optimum": round(float(np.mean([r["sa_optimal"] for r in ok if r["solver"] == "sa"])), 4),
        "proxy_hit_rate_mean": round(float(np.mean([r["proxy_hit_rate"] for r in ok if r["solver"] == "soft_disp"])), 4),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--calib", action="store_true")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--resummarise", action="store_true", help="rebuild the summary from the saved CSV")
    a = ap.parse_args()
    split = "calibration" if a.calib else "test"
    cases = [c for c in list_cases() if (int(c[4:]) % 2 == 0) == a.calib]
    t0 = time.time()
    if a.resummarise:
        with open(OUT / f"{split}_runs.csv") as f:
            rows = []
            for r in csv.DictReader(f):
                for k in ("k", "n_used", "seed", "qubits", "sa_optimal"):
                    if r.get(k, "") != "":
                        r[k] = int(r[k])
                for k in ("tre", "tre_uncorrected", "proxy_hit_rate", "proxy_precision", "wall_time"):
                    if r.get(k, "") != "":
                        r[k] = float(r[k])
                rows.append(r)
        s = summarise(rows, split, cases)
        s["runtime_s"] = json.loads((OUT / f"{split}_summary.json").read_text()).get("runtime_s")
        (OUT / f"{split}_summary.json").write_text(json.dumps(s, indent=1, default=str))
        print(json.dumps({k: s[k] for k in ("mean_tre", "primary", "C2_by_k")}, indent=1))
        return 0
    rows = []
    with ProcessPoolExecutor(a.workers) as ex:
        for c, rs in zip(cases, ex.map(run_patient, cases)):
            rows += rs
            print(f"  {c} done ({len(rs)} rows)", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    fields = sorted({k for r in rows for k in r})
    with open(OUT / f"{split}_runs.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    s = summarise(rows, split, cases)
    s["runtime_s"] = round(time.time() - t0)
    (OUT / f"{split}_summary.json").write_text(json.dumps(s, indent=1, default=str))
    print(json.dumps({k: s[k] for k in ("mean_tre", "primary", "C3_sa_vs_exact_soft", "instances_run")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
