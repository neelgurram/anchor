"""Amendment A benchmark: soft-consistency QUBO vs RANSAC (CHARTER.md).

    python scripts/run_soft.py           # test patients (odd case numbers): the pre-registered run
    python scripts/run_soft.py --calib   # calibration patients (even), for transparency

Writes results/soft/<split>_runs.csv and results/soft/<split>_summary.json.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import pathlib
import sys
from concurrent.futures import ProcessPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("OMP_NUM_THREADS", "1")

import numpy as np  # noqa: E402

OUT = ROOT / "results" / "soft"
SOLVERS = ["naive", "exact", "ransac", "ransac_adaptive", "soft", "soft_disp"]
PRIMARY = ("soft_disp", "ransac_adaptive")


def run(task: dict) -> list[dict]:
    from anchor.candidates import make_problem
    from anchor.data import load_case
    from anchor.registration import evaluate, oracle_warp, region_grid
    from anchor.solvers import make_instance
    from anchor.solvers.registry import LIVE

    case = load_case(task["case_id"])
    grid = region_grid(case)
    p = make_problem(case, n_used=min(task["n_used"], case.n - 3), k=task["k"],
                     outlier_rate=task["outlier_rate"], seed=task["seed"])
    inst = make_instance(p)
    held = p.held_idx
    oracle = float(np.linalg.norm(oracle_warp(case, p)(case.mri[held]) - case.us[held], axis=1).mean())
    rows = []
    for s in SOLVERS:
        res = LIVE[s](inst, seed=task["seed"])
        ev = evaluate(case, p, res.selection, grid)
        rows.append({**task, "n_used": p.n_used, "qubits": inst.m, "solver": s, "tre": ev.tre,
                     "tre_oracle": oracle, "tre_uncorrected": ev.tre_uncorrected,
                     "precision": ev.precision, "recall": ev.recall, "wall_time": res.wall_time})
    return rows


def boot(d: np.ndarray, n: int = 2000, seed: int = 0) -> tuple[float, float, float]:
    rng = np.random.default_rng(seed)
    means = d[rng.integers(0, len(d), (n, len(d)))].mean(1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(d.mean()), float(lo), float(hi)


def paired(rows, a, b, **where):
    key = lambda r: (r["case_id"], r["k"], r["outlier_rate"], r["n_used"], r["seed"])
    sel = [r for r in rows if all(r[k] == v for k, v in where.items())]
    A = {key(r): r["tre"] for r in sel if r["solver"] == a}
    B = {key(r): r["tre"] for r in sel if r["solver"] == b}
    d = np.array([A[k] - B[k] for k in A])
    m, lo, hi = boot(d)
    return {"mean_diff_mm": round(m, 3), "ci95": [round(lo, 3), round(hi, 3)], "n": int(len(d)),
            "verdict": "beats" if hi < 0 else ("loses" if lo > 0 else "ties")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--calib", action="store_true")
    args = ap.parse_args()
    from anchor.data import list_cases
    split = "calibration" if args.calib else "test"
    want_even = args.calib
    cases = [c for c in list_cases() if (int(c.replace("Case", "")) % 2 == 0) == want_even]
    tasks = []
    for c in cases:
        for k in (2, 3, 5, 10):
            for o in (0.2, 0.4):
                for n in ((4, 6, 8) if k < 5 else (6, 8)):
                    for s in (0, 1, 2):
                        tasks.append({"case_id": c, "k": k, "outlier_rate": o, "n_used": n, "seed": s})
    with ProcessPoolExecutor() as ex:
        rows = [r for rs in ex.map(run, tasks, chunksize=2) for r in rs]
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / f"{split}_runs.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    def mean(s, key="tre", **where):
        v = [r[key] for r in rows if r["solver"] == s and all(r[k] == x for k, x in where.items())]
        return round(float(np.mean(v)), 3)

    summary = {
        "split": split, "patients": cases, "instances": len(tasks),
        "primary": {"comparison": f"{PRIMARY[0]} - {PRIMARY[1]}", **paired(rows, *PRIMARY)},
        "mean_tre": {s: mean(s) for s in SOLVERS} | {"oracle": mean("naive", "tre_oracle")},
        "recall": {s: mean(s, "recall") for s in SOLVERS},
        "precision": {s: mean(s, "precision") for s in SOLVERS},
        "by_k": {k: {"soft_disp-ransac_adaptive": paired(rows, *PRIMARY, k=k),
                     "soft_disp-ransac": paired(rows, "soft_disp", "ransac", k=k),
                     "soft-exact": paired(rows, "soft", "exact", k=k),
                     "mean_tre": {s: mean(s, k=k) for s in SOLVERS} | {"oracle": mean("naive", "tre_oracle", k=k)}}
                 for k in (2, 3, 5, 10)},
        "secondary": {"soft-exact": paired(rows, "soft", "exact"),
                      "soft_disp-exact": paired(rows, "soft_disp", "exact"),
                      "soft_disp-soft": paired(rows, "soft_disp", "soft"),
                      "ransac_adaptive-oracle": paired(rows, "ransac_adaptive", "naive")},
        "wall_time_ms": {s: round(1000 * mean(s, "wall_time"), 2) for s in SOLVERS},
    }
    # oracle gap per solver (paired vs ceiling)
    key = lambda r: (r["case_id"], r["k"], r["outlier_rate"], r["n_used"], r["seed"])
    orc = {key(r): r["tre_oracle"] for r in rows if r["solver"] == "naive"}
    summary["gap_to_oracle_mm"] = {s: round(float(np.mean([r["tre"] - orc[key(r)] for r in rows if r["solver"] == s])), 3)
                                   for s in SOLVERS}
    del summary["secondary"]["ransac_adaptive-oracle"]
    (OUT / f"{split}_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps({k: summary[k] for k in ("primary", "mean_tre", "gap_to_oracle_mm", "recall")}, indent=1))
    for k, v in summary["by_k"].items():
        print(k, v["soft_disp-ransac_adaptive"], v["mean_tre"])


if __name__ == "__main__":
    main()
