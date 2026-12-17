"""Amendment F, part 1: where does solving the soft QUBO classically stop being easy?

  python scripts/run_scaling.py            # sweep (calibration patients only)
  python scripts/run_scaling.py --analyse  # summary from the saved CSV

For each patient and size (N keypoints x k candidates), the soft QUBO (alpha = 1.0, the
Amendment E frozen value) is solved by
  * exact MILP (HiGHS, sparse, hard-pair and one-per-keypoint constraints) with a time limit,
  * simulated annealing (dwave-samplers, 100 reads),
  * tabu search (dwave-samplers, 10 reads x 1 s),
and each answer is scored by energy (vs the best known) and by TRE on the expert landmarks.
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

OUT = ROOT / "results" / "scaling"
PATIENTS = ("Case2", "Case4", "Case6", "Case8")      # the four lowest-numbered calibration cases
NS, KS = (20, 30, 40, 60), (5, 10, 15, 20)
ALPHA, SEED = 1.0, 0
TIME_LIMIT_S = 300.0
BUDGET_S = 60.0
FIELDS = ["case_id", "n_used", "k", "m", "solver", "energy", "time_s", "optimal", "gap", "tre",
          "n_selected", "n_hard_pairs", "n_soft_pairs", "status"]


def _bqm(Q):
    import dimod
    m = len(Q)
    I, J = np.nonzero(np.triu(Q, 1))
    return dimod.BinaryQuadraticModel(dict(enumerate(np.diag(Q))), {(int(i), int(j)): float(Q[i, j]) for i, j in zip(I, J)},
                                      0.0, dimod.BINARY), m


def _best(ss, m):
    s = ss.first.sample
    return np.array([s.get(i, 0) for i in range(m)], bool)


def run_task(task):
    from anchor import realmatch as rm
    from anchor.data import load_case
    from anchor.qubo import energy, weights
    from anchor.soft import build_soft_qubo, solve_qubo_exact_sparse
    from dwave.samplers import SimulatedAnnealingSampler, TabuSampler
    from run_soft_quantum import safe_eval
    rm.KP_POOL, rm.CAND_PAD = max(NS), True
    case = load_case(task["case_id"])
    pm = rm.match_patient(task["case_id"], k_max=max(KS))
    rows = []
    n = task["n_used"]
    for k in KS:
        base = {"case_id": task["case_id"], "n_used": n, "k": k, "m": n * k}
        try:
            p = rm.make_real_problem(case, pm, n, k, SEED)
        except ValueError as e:
            rows.append({**base, "solver": "skipped", "status": str(e)})
            continue
        Q = build_soft_qubo(p, weights(p, ALPHA))
        out = {}
        x, info = solve_qubo_exact_sparse(Q, time_limit=TIME_LIMIT_S, groups=p.cand_landmark)
        out["milp"] = (x, info["time_s"], int(info["optimal"]), info["gap"],
                       {"n_hard_pairs": info["n_hard_pairs"], "n_soft_pairs": info["n_soft_pairs"],
                        "status": info["message"][:60]})
        bqm, m = _bqm(Q)
        t0 = time.perf_counter()
        ss = SimulatedAnnealingSampler().sample(bqm, num_reads=100, seed=SEED)
        out["sa"] = (_best(ss, m), time.perf_counter() - t0, "", "", {})
        t0 = time.perf_counter()
        ss = TabuSampler().sample(bqm, num_reads=10, timeout=1000, seed=SEED)
        out["tabu"] = (_best(ss, m), time.perf_counter() - t0, "", "", {})
        for name, (sel, t, opt, gap, extra) in out.items():
            tre, _, _, _ = safe_eval(case, p, sel, None)
            rows.append({**base, "solver": name, "energy": float(energy(Q, sel)), "time_s": round(t, 3),
                         "optimal": opt, "gap": gap, "tre": tre, "n_selected": int(sel.sum()), **extra})
        print(f"  {task['case_id']} N={n} k={k} m={n * k}: milp {out['milp'][1]:.1f}s opt={out['milp'][2]}", flush=True)
    return rows


def analyse(rows):
    by = {}
    for r in rows:
        if r["solver"] != "skipped":
            by.setdefault((r["case_id"], int(r["n_used"]), int(r["k"])), {})[r["solver"]] = r
    sizes = sorted({(int(r["n_used"]), int(r["k"])) for r in rows}, key=lambda s: s[0] * s[1])
    table = []
    for n, k in sizes:
        inst = [v for (c, nn, kk), v in by.items() if (nn, kk) == (n, k) and "milp" in v]
        if not inst:
            table.append({"N": n, "k": k, "m": n * k, "instances": 0})
            continue
        best = [min(float(v[s]["energy"]) for s in ("milp", "sa", "tabu")) for v in inst]
        reach = lambda s: float(np.mean([abs(float(v[s]["energy"]) - b) < 1e-6 for v, b in zip(inst, best)]))  # noqa: E731
        mt = [float(v["milp"]["time_s"]) for v in inst]
        table.append({
            "N": n, "k": k, "m": n * k, "instances": len(inst),
            "milp_median_s": round(float(np.median(mt)), 2), "milp_max_s": round(max(mt), 2),
            "milp_proven_optimal": float(np.mean([int(v["milp"]["optimal"]) for v in inst])),
            "milp_within_budget": float(np.mean([t <= BUDGET_S and int(v["milp"]["optimal"]) for t, v in zip(mt, inst)])),
            "sa_median_s": round(float(np.median([float(v["sa"]["time_s"]) for v in inst])), 2),
            "tabu_median_s": round(float(np.median([float(v["tabu"]["time_s"]) for v in inst])), 2),
            "reach_best_milp": reach("milp"), "reach_best_sa": reach("sa"), "reach_best_tabu": reach("tabu"),
            "tre_milp": round(float(np.mean([float(v["milp"]["tre"]) for v in inst])), 3),
            "tre_sa": round(float(np.mean([float(v["sa"]["tre"]) for v in inst])), 3),
            "tre_tabu": round(float(np.mean([float(v["tabu"]["tre"]) for v in inst])), 3),
        })
    return {"time_limit_s": TIME_LIMIT_S, "budget_s": BUDGET_S, "alpha": ALPHA, "patients": PATIENTS,
            "by_size": table,
            "skipped": [{"case_id": r["case_id"], "N": r["n_used"], "k": r["k"]} for r in rows if r["solver"] == "skipped"]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--analyse", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if not a.analyse:
        tasks = [{"case_id": c, "n_used": n} for n in sorted(NS, reverse=True) for c in PATIENTS]
        rows, t0 = [], time.time()
        with ProcessPoolExecutor(a.workers) as ex:
            for t, rs in zip(tasks, ex.map(run_task, tasks)):
                rows += rs
                print(f"{t['case_id']} N={t['n_used']} done ({time.time() - t0:.0f} s)", flush=True)
        with open(OUT / "runs.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(rows)
    rows = list(csv.DictReader(open(OUT / "runs.csv")))
    s = analyse(rows)
    (OUT / "summary.json").write_text(json.dumps(s, indent=1))
    for r in s["by_size"]:
        print(r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
