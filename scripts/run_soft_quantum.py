"""Amendment B benchmark: sampling solvers on the soft+disp QUBO (CHARTER.md).

Same instances as Amendment A (same patients, k, outlier rates, n_used, seeds), so every row
pairs with the Amendment A results. Gate-model solvers (QAOA, digitized anneal) run on the
ideal statevector simulator for instances with <= GATE_MAX qubits; SA and the random floor
run on every instance.

    python scripts/run_soft_quantum.py           # test patients (odd): the pre-registered run
    python scripts/run_soft_quantum.py --calib   # calibration patients (even)

Writes results/soft_quantum/<split>_runs.csv and <split>_summary.json.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import pathlib
import sys
import time
from concurrent.futures import ProcessPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("OMP_NUM_THREADS", "1")

import numpy as np  # noqa: E402

OUT = ROOT / "results" / "soft_quantum"
GATE_MAX = 18
MARGIN_MM = 0.05     # equivalence margin vs the exact optimum (pre-registered)
CLASSICAL = ["naive", "ransac_adaptive", "soft_disp"]
SAMPLERS = ["sa", "random", "qaoa", "danneal"]


def safe_eval(case, p, sel, grid):
    """evaluate(), except that a selection the thin-plate spline cannot fit (two candidates for
    one landmark, or coplanar points) falls back to a translation-only warp. Only raw shots and
    the random floor can produce such selections; the flag is recorded and counted."""
    from anchor.registration import evaluate
    try:
        ev = evaluate(case, p, sel, grid)
        return ev.tre, ev.precision, ev.recall, 0
    except np.linalg.LinAlgError:
        sel = np.asarray(sel, bool)
        held = p.held_idx
        t = (p.cand_pos[sel] - p.cand_mri[sel]).mean(0) if sel.any() else np.zeros(3)
        tre = float(np.linalg.norm(case.mri[held] + t - case.us[held], axis=1).mean())
        tp = int((sel & p.cand_true).sum())
        return tre, tp / max(1, int(sel.sum())), tp / max(1, int(p.cand_true.sum())), 1


def run(task: dict) -> list[dict]:
    from anchor.candidates import make_problem
    from anchor.data import load_case
    from anchor.registration import evaluate, oracle_warp, region_grid
    from anchor.solvers import make_instance
    from anchor.solvers.registry import LIVE
    from anchor.solvers import soft_quantum as sq

    case = load_case(task["case_id"])
    grid = region_grid(case)
    p = make_problem(case, n_used=min(task["n_used"], case.n - 3), k=task["k"],
                     outlier_rate=task["outlier_rate"], seed=task["seed"])
    inst = make_instance(p)
    held = p.held_idx
    oracle = float(np.linalg.norm(oracle_warp(case, p)(case.mri[held]) - case.us[held], axis=1).mean())
    Q, x_opt, E_opt = sq.soft_problem(inst, disp=True)
    base = {**task, "n_used": p.n_used, "qubits": inst.m, "tre_oracle": oracle}
    rows = []
    for s in CLASSICAL:
        res = LIVE[s](inst, seed=task["seed"])
        ev = evaluate(case, p, res.selection, grid)
        rows.append({**base, "solver": s, "tre": ev.tre, "tre_raw": ev.tre, "precision": ev.precision,
                     "recall": ev.recall, "raw_opt": "", "final_opt": "", "p_opt": "",
                     "wall_time": res.wall_time, "degenerate": 0, "degenerate_raw": 0,
                     "tre_hi": ev.tre, "raw_opt_hi": "", "final_opt_hi": ""})
    fns = {"sa": sq.sa_soft, "random": sq.random_soft, "qaoa": sq.qaoa_soft, "danneal": sq.danneal_soft}
    for s in SAMPLERS:
        if s in ("qaoa", "danneal") and inst.m > GATE_MAX:
            continue
        r = fns[s](Q, E_opt, seed=task["seed"]) if s == "sa" else fns[s](Q, E_opt, seed=task["seed"], hi_shots=sq.HI_SHOTS)
        tre, prec, rec, deg = safe_eval(case, p, r.selection, grid)
        tre_raw, _, _, deg_raw = safe_eval(case, p, r.raw_best, grid)
        hi = r.extra.get("hi")
        hi_fields = {"tre_hi": safe_eval(case, p, hi.selection, grid)[0], "raw_opt_hi": int(hi.raw_is_optimal),
                     "final_opt_hi": int(hi.final_is_optimal)} if hi else {"tre_hi": tre, "raw_opt_hi": int(r.raw_is_optimal),
                                                                          "final_opt_hi": int(r.final_is_optimal)}
        rows.append({**base, "solver": s, "tre": tre, "tre_raw": tre_raw, "precision": prec,
                     "recall": rec, "raw_opt": int(r.raw_is_optimal), "final_opt": int(r.final_is_optimal),
                     "p_opt": r.p_optimal, "wall_time": r.wall_time, "degenerate": deg, "degenerate_raw": deg_raw, **hi_fields})
    return rows


def tasks_for(cases):
    out = []
    for c in cases:
        for k in (2, 3, 5, 10):
            for o in (0.2, 0.4):
                for n in ((4, 6, 8) if k < 5 else (6, 8)):
                    for s in (0, 1, 2):
                        out.append({"case_id": c, "k": k, "outlier_rate": o, "n_used": n, "seed": s})
    # gate-model instances are the slow ones: start them first
    return sorted(out, key=lambda t: -(t["k"] * t["n_used"] if t["k"] * t["n_used"] <= GATE_MAX else 0))


def boot(d: np.ndarray, n: int = 2000, seed: int = 0):
    rng = np.random.default_rng(seed)
    means = d[rng.integers(0, len(d), (n, len(d)))].mean(1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(d.mean()), float(lo), float(hi)


def cluster_boot(rows_a, rows_b, n: int = 2000, seed: int = 0):
    """Patient-clustered bootstrap of the paired mean difference."""
    rng = np.random.default_rng(seed)
    by = {}
    for k, v in rows_a.items():
        by.setdefault(k[0], []).append(v - rows_b[k])
    pats = list(by)
    means = []
    for _ in range(n):
        pick = rng.choice(pats, len(pats))
        means.append(np.mean(np.concatenate([by[p_] for p_ in pick])))
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(lo), float(hi)


def key(r):
    return (r["case_id"], r["k"], r["outlier_rate"], r["n_used"], r["seed"])


def paired(rows, a, b, field="tre", margin=None, **where):
    sel = [r for r in rows if all(r[k] == v for k, v in where.items())]
    A = {key(r): r[field] for r in sel if r["solver"] == a}
    B = {key(r): r["tre"] for r in sel if r["solver"] == b}
    common = [k for k in A if k in B]
    if not common:
        return None
    A = {k: A[k] for k in common}
    d = np.array([A[k] - B[k] for k in common])
    m, lo, hi = boot(d)
    clo, chi = cluster_boot(A, B)
    out = {"mean_diff_mm": round(m, 4), "ci95": [round(lo, 4), round(hi, 4)],
           "ci95_patient_clustered": [round(clo, 4), round(chi, 4)], "n": int(len(d)),
           "better": int((d < -1e-9).sum()), "worse": int((d > 1e-9).sum()), "same": int((np.abs(d) <= 1e-9).sum())}
    if margin is None:
        out["verdict"] = "beats" if hi < 0 else ("loses" if lo > 0 else "ties")
    else:
        out["verdict"] = "equivalent" if (lo > -margin and hi < margin) else "not shown equivalent"
    return out


def summarise(rows, split, cases, n_tasks):
    def mean(s, f="tre", **where):
        v = [r[f] for r in rows if r["solver"] == s and r[f] != "" and all(r[k] == x for k, x in where.items())]
        return round(float(np.mean(v)), 4) if v else None

    gate = {"max_qubits": GATE_MAX}
    small = lambda r: r["qubits"] <= GATE_MAX  # noqa: E731
    srows = [r for r in rows if small(r)]
    summ = {
        "split": split, "patients": cases, "instances": n_tasks,
        "gate_instances": len({key(r) for r in srows}), **gate,
        "primary": {
            "B1_qaoa_vs_exact_soft": paired(srows, "qaoa", "soft_disp", margin=MARGIN_MM),
            "B1_danneal_vs_exact_soft": paired(srows, "danneal", "soft_disp", margin=MARGIN_MM),
            "B2_qaoa_vs_ransac_adaptive": paired(srows, "qaoa", "ransac_adaptive"),
            "B2_danneal_vs_ransac_adaptive": paired(srows, "danneal", "ransac_adaptive"),
            "B3_sa_vs_ransac_adaptive_all": paired(rows, "sa", "ransac_adaptive"),
        },
        "secondary": {
            "exact_soft_vs_ransac_adaptive_gate_subset": paired(srows, "soft_disp", "ransac_adaptive"),
            "exact_soft_vs_ransac_adaptive_all": paired(rows, "soft_disp", "ransac_adaptive"),
            "random_vs_exact_soft_gate_subset": paired(srows, "random", "soft_disp", margin=MARGIN_MM),
            "qaoa_raw_vs_exact_soft": paired(srows, "qaoa", "soft_disp", field="tre_raw", margin=MARGIN_MM),
            "danneal_raw_vs_exact_soft": paired(srows, "danneal", "soft_disp", field="tre_raw", margin=MARGIN_MM),
            "random_raw_vs_exact_soft": paired(srows, "random", "soft_disp", field="tre_raw", margin=MARGIN_MM),
            "sa_vs_exact_soft_all": paired(rows, "sa", "soft_disp", margin=MARGIN_MM),
            "qaoa_8192shots_vs_exact_soft": paired(srows, "qaoa", "soft_disp", field="tre_hi", margin=MARGIN_MM),
            "danneal_8192shots_vs_exact_soft": paired(srows, "danneal", "soft_disp", field="tre_hi", margin=MARGIN_MM),
            "random_8192shots_vs_exact_soft": paired(srows, "random", "soft_disp", field="tre_hi", margin=MARGIN_MM),
            "qaoa_8192shots_vs_ransac_adaptive": paired(srows, "qaoa", "ransac_adaptive", field="tre_hi"),
            "danneal_8192shots_vs_ransac_adaptive": paired(srows, "danneal", "ransac_adaptive", field="tre_hi"),
        },
        "mean_tre_gate_subset": {s: round(float(np.mean([r["tre"] for r in srows if r["solver"] == s])), 4)
                                 for s in CLASSICAL + SAMPLERS} | {
            "oracle": round(float(np.mean([r["tre_oracle"] for r in srows if r["solver"] == "naive"])), 4)},
        "mean_tre_all": {s: mean(s) for s in CLASSICAL + ["sa", "random"]} | {"oracle": mean("naive", "tre_oracle")},
        "by_qubits": {},
        "by_k_sa_vs_ransac_adaptive": {k: paired(rows, "sa", "ransac_adaptive", k=k) for k in (2, 3, 5, 10)},
    }
    for m in sorted({r["qubits"] for r in rows}):
        d = {}
        for s in SAMPLERS:
            rs = [r for r in rows if r["solver"] == s and r["qubits"] == m]
            if not rs:
                continue
            d[s] = {"n": len(rs),
                    "best_shot_optimal": round(float(np.mean([r["raw_opt"] for r in rs])), 4),
                    "after_descent_optimal": round(float(np.mean([r["final_opt"] for r in rs])), 4),
                    "per_shot_optimal_mean": float(f"{np.mean([r['p_opt'] for r in rs]):.3g}"),
                    "mean_tre": round(float(np.mean([r["tre"] for r in rs])), 4),
                    "mean_tre_raw": round(float(np.mean([r["tre_raw"] for r in rs])), 4),
                    "mean_wall_s": round(float(np.mean([r["wall_time"] for r in rs])), 3),
                    "best_shot_optimal_8192": round(float(np.mean([r["raw_opt_hi"] for r in rs])), 4),
                    "after_descent_optimal_8192": round(float(np.mean([r["final_opt_hi"] for r in rs])), 4),
                    "mean_tre_8192": round(float(np.mean([r["tre_hi"] for r in rs])), 4),
                    "degenerate_final": int(sum(r["degenerate"] for r in rs)),
                    "degenerate_raw": int(sum(r["degenerate_raw"] for r in rs))}
        summ["by_qubits"][m] = d
    return summ


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--calib", action="store_true")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    args = ap.parse_args()
    from anchor.data import list_cases
    split = "calibration" if args.calib else "test"
    cases = [c for c in list_cases() if (int(c.replace("Case", "")) % 2 == 0) == args.calib]
    tasks = tasks_for(cases)
    t0 = time.time()
    rows = []
    with ProcessPoolExecutor(args.workers) as ex:
        for i, rs in enumerate(ex.map(run, tasks, chunksize=1)):
            rows.extend(rs)
            if (i + 1) % 50 == 0:
                print(f"  {i + 1}/{len(tasks)}  {time.time() - t0:.0f}s", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0])
    with open(OUT / f"{split}_runs.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    summ = summarise(rows, split, cases, len(tasks))
    summ["runtime_s"] = round(time.time() - t0)
    summ["generated"] = time.strftime("%Y-%m-%d %H:%M")
    (OUT / f"{split}_summary.json").write_text(json.dumps(summ, indent=2))
    print(json.dumps({k: summ[k] for k in ("primary", "mean_tre_gate_subset", "mean_tre_all")}, indent=1))


if __name__ == "__main__":
    main()
