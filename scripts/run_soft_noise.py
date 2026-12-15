"""Amendment B, noise leg: the soft+disp QUBO under an IBM Heron noise model (FakeMarrakesh).

Instances (fixed in CHARTER.md Amendment B): test patients, outlier rate 0.4, seed 0, and the
three sizes that fit the earlier hardware run: (k=2, n=4) -> 8 qubits, (k=2, n=6) -> 12,
(k=3, n=4) -> 12. Circuits are fixed on the IDEAL simulator first (QAOA p=1 angles, linear-ramp
anneal at p=2 and at the best of p=3/5), then run unchanged on the noise model, exactly as the
hardware run did. Uniform random bitstrings are the floor.

    python scripts/run_soft_noise.py     -> results/soft_quantum/noise_summary.json, results/figures/soft_noise.png
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import time
from concurrent.futures import ProcessPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))
os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np  # noqa: E402

OUT = ROOT / "results" / "soft_quantum"
SHOTS = 2000
SIZES = [(2, 4), (2, 6), (3, 4)]


def score(case, prob, Q, E_opt, X, c):
    from anchor.qubo import energies
    from anchor.solvers.soft_quantum import greedy_descent
    from run_soft_quantum import safe_eval
    X = np.asarray(X, bool)
    c = np.asarray(c, float)
    E = energies(Q, X)
    raw = X[int(E.argmin())]
    sel = greedy_descent(Q, raw)
    opt = np.isclose(E, E_opt, atol=1e-9)
    return {"p_optimal": float(c[opt].sum() / c.sum()),
            "mean_energy_gap": float(((E - E_opt) * c).sum() / c.sum()),
            "best_shot_optimal": bool(np.isclose(E.min(), E_opt, atol=1e-9)),
            "tre_raw": safe_eval(case, prob, raw, None)[0], "tre": safe_eval(case, prob, sel, None)[0],
            "degenerate_raw": safe_eval(case, prob, raw, None)[3]}


def job(task):
    from qiskit import transpile
    from qiskit_aer import AerSimulator
    from qiskit_ibm_runtime.fake_provider import FakeMarrakesh
    from anchor.candidates import make_problem
    from anchor.data import load_case
    from anchor.solvers import make_instance
    from anchor.solvers.quantum import build_circuit, counts_to_arrays, lr_params, run_local, tune_anneal
    from anchor.solvers.soft_quantum import qaoa_soft, soft_problem

    cid, k, n = task
    case = load_case(cid)
    prob = make_problem(case, n_used=n, k=k, outlier_rate=0.4, seed=0)
    inst = make_instance(prob)
    Q, _, E_opt = soft_problem(inst)
    q1 = qaoa_soft(Q, E_opt, p=1, maxiter=60, seed=0)
    _, d_sh = tune_anneal(Q, ps=(2,), seed=0)
    p_dp, d_dp = tune_anneal(Q, ps=(3, 5), seed=0)
    modes = {"qaoa_p1": (1, np.array(q1.extra["params"])),
             "anneal_shallow": (2, lr_params(2, d_sh)),
             "anneal_deep": (p_dp, lr_params(p_dp, d_dp))}
    fake = FakeMarrakesh()
    noisy = AerSimulator.from_backend(fake)
    out = {"case_id": cid, "k": k, "n_used": n, "qubits": inst.m, "methods": {}}
    rng = np.random.default_rng(0)
    out["random"] = score(case, prob, Q, E_opt, rng.random((SHOTS, inst.m)) < 0.5, np.ones(SHOTS))
    for name, (p, params) in modes.items():
        ideal = run_local(Q, p, params, shots=SHOTS, seed=7)
        qc = build_circuit(Q, p).assign_parameters(params)
        tqc = transpile(qc, fake, optimization_level=3, seed_transpiler=7)
        nc = noisy.run(tqc, shots=SHOTS, seed_simulator=7).result().get_counts()
        ops = tqc.count_ops()
        out["methods"][name] = {
            "layers": p, "two_qubit_gates": int(sum(v for kk, v in ops.items() if kk in ("cz", "ecr", "cx"))),
            "depth": int(tqc.depth()),
            "ideal": score(case, prob, Q, E_opt, *counts_to_arrays(ideal)),
            "noisy": score(case, prob, Q, E_opt, *counts_to_arrays(nc)),
        }
    print(f"  {cid} {inst.m}q done", flush=True)
    return out


def figure(rows, path):
    sys.path.insert(0, str(ROOT / "scripts"))
    from run_benchmark import BG, COLOR, INK, MUTED, style
    plt = style()
    panels = [("qaoa_p1", "QAOA, p = 1"), ("anneal_shallow", "Digitized anneal, p = 2"),
              ("anneal_deep", "Digitized anneal, deep")]
    sizes = sorted({r["qubits"] for r in rows})
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.3), sharey=True)
    rnd = [np.mean([r["random"]["p_optimal"] for r in rows if r["qubits"] == m]) for m in sizes]
    for ax, (key, title) in zip(axes, panels):
        for k2, lab, colr in [("ideal", "Ideal simulator", COLOR["exact"]), ("noisy", "Heron noise model", COLOR["danneal"])]:
            ys = [np.mean([r["methods"][key][k2]["p_optimal"] for r in rows if r["qubits"] == m]) for m in sizes]
            ax.plot(sizes, ys, color=colr, marker="o", markeredgecolor=BG, markeredgewidth=2, label=lab)
        ax.plot(sizes, rnd, color=MUTED, ls=(0, (4, 3)), lw=1.4, label="Random guessing")
        g = np.mean([r["methods"][key]["two_qubit_gates"] for r in rows if r["qubits"] == sizes[-1]])
        ax.set_title(f"{title}\n{g:.0f} two-qubit gates at {sizes[-1]} qubits", fontsize=11.5, color=INK)
        ax.set_xticks(sizes)
        ax.set_xlabel("Qubits")
        ax.set_yscale("log")
    axes[0].set_ylabel("Shots at the exact optimum")
    axes[0].legend(loc="lower left", fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def main():
    from anchor.data import list_cases
    cases = [c for c in list_cases() if int(c.replace("Case", "")) % 2 == 1]
    tasks = [(c, k, n) for c in cases for k, n in SIZES]
    t0 = time.time()
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as ex:
        rows = list(ex.map(job, tasks))
    agg = {}
    for m in sorted({r["qubits"] for r in rows}):
        rs = [r for r in rows if r["qubits"] == m]
        agg[m] = {"n": len(rs), "random_p_optimal": float(np.mean([r["random"]["p_optimal"] for r in rs])),
                  "random_best_shot_optimal": float(np.mean([r["random"]["best_shot_optimal"] for r in rs]))}
        for key in rs[0]["methods"]:
            for leg in ("ideal", "noisy"):
                v = [r["methods"][key][leg] for r in rs]
                agg[m][f"{key}_{leg}"] = {
                    "p_optimal": float(np.mean([x["p_optimal"] for x in v])),
                    "best_shot_optimal": float(np.mean([x["best_shot_optimal"] for x in v])),
                    "tre_raw": float(np.mean([x["tre_raw"] for x in v])),
                    "tre": float(np.mean([x["tre"] for x in v]))}
            agg[m][f"{key}_two_qubit_gates"] = float(np.mean([r["methods"][key]["two_qubit_gates"] for r in rs]))
    summary = {"generated": time.strftime("%Y-%m-%d %H:%M"), "shots": SHOTS,
               "noise_model": "AerSimulator.from_backend(FakeMarrakesh), IBM Heron r2 calibration snapshot",
               "by_qubits": agg, "instances": rows, "runtime_s": round(time.time() - t0)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "noise_summary.json").write_text(json.dumps(summary, indent=1))
    figure(rows, ROOT / "results" / "figures" / "soft_noise.png")
    print(json.dumps(agg, indent=1))


if __name__ == "__main__":
    main()
