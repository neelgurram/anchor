"""Amendment B (CHARTER.md): sampling solvers on the soft-consistency QUBO.

Amendment A showed the soft+disp QUBO, solved exactly, beats adaptive RANSAC. This module
asks whether the solvers a quantum computer would run (QAOA, digitized anneal) and the
classical sampler a quantum annealer is compared against (SA) find that optimum, and whether
the map they produce is as accurate.

Selection rule (fixed before the test run): take the lowest-energy shot, then apply greedy
single-bit descent on the same QUBO until no flip lowers the energy. This is the soft-QUBO
counterpart of the clique solvers' repair step; it is classical and cheap (≤ m² work), and
the raw shot (no descent) is reported too, so the descent's share of the result is visible.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np

from ..qubo import energies, energy
from ..soft import build_soft_qubo, solve_qubo_exact


@dataclass
class SoftResult:
    solver: str
    selection: np.ndarray        # after greedy descent
    raw_best: np.ndarray         # lowest-energy shot, untouched
    raw_is_optimal: bool         # lowest-energy shot already has the exact optimum energy
    final_is_optimal: bool       # selection has the exact optimum energy
    p_optimal: float             # fraction of shots at the exact optimum energy
    wall_time: float
    extra: dict


def soft_problem(inst, disp: bool = True) -> tuple[np.ndarray, np.ndarray, float]:
    Q = build_soft_qubo(inst.problem, inst.w, disp=disp)
    x = solve_qubo_exact(Q)
    return Q, x, energy(Q, x)


def greedy_descent(Q: np.ndarray, x: np.ndarray, max_rounds: int = 1000) -> np.ndarray:
    """Flip the single bit that lowers x^T Q x the most; stop at a 1-flip local minimum."""
    x = np.asarray(x, bool).copy()
    S = Q + Q.T - np.diag(np.diag(Q))       # symmetric couplings, diagonal = linear terms
    for _ in range(max_rounds):
        xf = x.astype(float)
        # ΔE for flipping i: (1 - 2 x_i) * (Q_ii + Σ_{j≠i} S_ij x_j)
        field = S @ xf - np.diag(S) * xf
        delta = (1 - 2 * xf) * (np.diag(Q) + field)
        i = int(np.argmin(delta))
        if delta[i] >= -1e-12:
            break
        x[i] = ~x[i]
    return x


def _finish(name, Q, E_opt, X, c, t0, **extra) -> SoftResult:
    X = np.asarray(X, bool)
    c = np.asarray(c, float)
    E = energies(Q, X)
    raw = X[int(E.argmin())]
    sel = greedy_descent(Q, raw)
    opt = np.isclose(E, E_opt, atol=1e-9)
    return SoftResult(
        solver=name, selection=sel, raw_best=raw,
        raw_is_optimal=bool(np.isclose(energy(Q, raw), E_opt, atol=1e-9)),
        final_is_optimal=bool(np.isclose(energy(Q, sel), E_opt, atol=1e-9)),
        p_optimal=float(c[opt].sum() / c.sum()), wall_time=time.perf_counter() - t0, extra=extra,
    )


def sa_soft(Q: np.ndarray, E_opt: float, num_reads: int = 200, seed: int = 0) -> SoftResult:
    import dimod
    from dwave.samplers import SimulatedAnnealingSampler
    t0 = time.perf_counter()
    m = len(Q)
    bqm = dimod.BinaryQuadraticModel.from_qubo({(i, j): Q[i, j] for i in range(m) for j in range(i, m) if Q[i, j] != 0})
    ss = SimulatedAnnealingSampler().sample(bqm, num_reads=num_reads, seed=seed).aggregate()
    X = np.array([[s.get(i, 0) for i in range(m)] for s in ss.samples()], dtype=bool)
    return _finish("sa", Q, E_opt, X, ss.record.num_occurrences, t0, num_reads=num_reads)


HI_SHOTS = 8192   # secondary: the same circuit re-sampled with more shots (no re-tuning)


def qaoa_soft(Q: np.ndarray, E_opt: float, p: int = 3, shots: int = 2048, maxiter: int = 80,
              alpha: float = 0.5, init_delta: float = 1.0, seed: int = 0, hi_shots: int | None = None) -> SoftResult:
    """Same settings as the original charter's QAOA (p=3, CVaR α=0.5, COBYLA, linear-ramp start)."""
    from scipy.optimize import minimize
    from .quantum import counts_to_arrays, cvar, lr_params, run_local
    t0 = time.perf_counter()
    n_eval = [0]

    def objective(th):
        n_eval[0] += 1
        return cvar(Q, run_local(Q, p, th, shots=shots, seed=seed), alpha)

    res = minimize(objective, lr_params(p, init_delta), method="COBYLA",
                   options={"maxiter": maxiter, "rhobeg": 0.2})
    X, c = counts_to_arrays(run_local(Q, p, res.x, shots=shots, seed=seed + 1))
    out = _finish("qaoa", Q, E_opt, X, c, t0, layers=p, evaluations=n_eval[0],
                  params=[round(float(v), 5) for v in res.x])
    if hi_shots:
        Xh, ch = counts_to_arrays(run_local(Q, p, res.x, shots=hi_shots, seed=seed + 2))
        out.extra["hi"] = _finish("qaoa", Q, E_opt, Xh, ch, t0)
    return out


def danneal_soft(Q: np.ndarray, E_opt: float, shots: int = 2048, seed: int = 0, hi_shots: int | None = None) -> SoftResult:
    """Linear-ramp digitized anneal; schedule (p, Δ) picked by mean energy on the simulator (no labels)."""
    from .quantum import counts_to_arrays, lr_params, run_local, tune_anneal
    t0 = time.perf_counter()
    p, d = tune_anneal(Q, seed=seed)
    X, c = counts_to_arrays(run_local(Q, p, lr_params(p, d), shots=shots, seed=seed + 1))
    out = _finish("danneal", Q, E_opt, X, c, t0, layers=p, delta=d)
    if hi_shots:
        Xh, ch = counts_to_arrays(run_local(Q, p, lr_params(p, d), shots=hi_shots, seed=seed + 2))
        out.extra["hi"] = _finish("danneal", Q, E_opt, Xh, ch, t0)
    return out


def random_soft(Q: np.ndarray, E_opt: float, shots: int = 2048, seed: int = 0, hi_shots: int | None = None) -> SoftResult:
    """Floor: uniform random bitstrings through the same selection rule."""
    t0 = time.perf_counter()
    rng = np.random.default_rng(seed)
    X = rng.random((shots, len(Q))) < 0.5
    out = _finish("random", Q, E_opt, X, np.ones(shots), t0)
    if hi_shots:
        Xh = rng.random((hi_shots, len(Q))) < 0.5
        out.extra["hi"] = _finish("random", Q, E_opt, Xh, np.ones(hi_shots), t0)
    return out
