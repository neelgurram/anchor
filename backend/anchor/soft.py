"""Soft-consistency QUBO (CHARTER.md, Amendment A).

The max-clique QUBO bans every pair that breaks the distance tolerance. Real tissue
stretches, so a true match whose distance to one other true match drifts just past the
tolerance gets thrown out. That costs recall, and it is why RANSAC won.

A QUBO does not have to ban: it can charge. Here each pair pays a cost that grows with
how badly it breaks two checks:

  v = |d_MRI - d_US| / (2.5 + 0.03 d)        distance preserved (rotation-invariant)
  u = ||Δ_i - Δ_j|| / (3.0 + 0.065 d)         nearby tissue moves together (Δ = US - MRI)

  charge(z) = 0 if z <= 1;  γ (z - 1) if z <= 2;  P beyond.

The displacement check is first-order sensitive to a decoy pushed out of the plane of
the other landmarks, which the distance check sees only at second order.

    minimise  -Σ w_i x_i + Σ_{i<j} c_ij x_i x_j
"""
from __future__ import annotations

import numpy as np

from .candidates import Problem
from .graph import TAU_MM, TAU_REL

GAMMA = 0.5
V_HARD = 2.0
DISP_MM = 3.0       # 95th-percentile line of true-pair displacement differences,
DISP_REL = 0.065    # calibration (even-numbered) patients, expert landmarks only


def _charge(z: np.ndarray, P: float) -> np.ndarray:
    return np.where(z <= 1, 0.0, np.where(z <= V_HARD, GAMMA * (z - 1), P))


def pair_costs(problem: Problem, w: np.ndarray, disp: bool = True) -> np.ndarray:
    a, b = problem.cand_mri, problem.cand_pos
    d_mri = np.linalg.norm(a[:, None] - a[None], axis=2)
    d_us = np.linalg.norm(b[:, None] - b[None], axis=2)
    P = 2.0 * float(w.max())
    C = _charge(np.abs(d_mri - d_us) / (TAU_MM + TAU_REL * d_mri), P)
    if disp:
        D = b - a
        C = C + _charge(np.linalg.norm(D[:, None] - D[None], axis=2) / (DISP_MM + DISP_REL * d_mri), P)
    C = np.minimum(C, P)
    C[problem.cand_landmark[:, None] == problem.cand_landmark[None]] = P
    np.fill_diagonal(C, 0.0)
    return C


def build_soft_qubo(problem: Problem, w: np.ndarray, disp: bool = True) -> np.ndarray:
    """Upper-triangular Q with E(x) = x^T Q x, same convention as qubo.build_qubo."""
    Q = np.triu(pair_costs(problem, w, disp), 1)
    Q[np.diag_indices(len(w))] = -w
    return Q


def solve_qubo_exact(Q: np.ndarray) -> np.ndarray:
    """Exact minimum of a QUBO whose off-diagonal terms are all >= 0, by MILP (HiGHS).
    Each product x_i x_j becomes y_ij >= x_i + x_j - 1, y_ij >= 0; minimisation pushes y down."""
    from scipy.optimize import Bounds, LinearConstraint, milp
    m = len(Q)
    iu = np.triu_indices(m, 1)
    nz = Q[iu] != 0
    I, J, C = iu[0][nz], iu[1][nz], Q[iu][nz]
    if (C < 0).any():
        raise ValueError("solve_qubo_exact expects non-negative couplings")
    n_y = len(C)
    c = np.concatenate([np.diag(Q), C])
    A = np.zeros((n_y, m + n_y))
    r = np.arange(n_y)
    A[r, I] = 1
    A[r, J] = 1
    A[r, m + r] = -1
    res = milp(c, constraints=LinearConstraint(A, -np.inf, 1),
               integrality=np.r_[np.ones(m), np.zeros(n_y)], bounds=Bounds(0, 1))
    if not res.success:
        raise RuntimeError(f"MILP failed: {res.message}")
    return res.x[:m] > 0.5


def solve_qubo_exact_sparse(Q: np.ndarray, time_limit: float | None = None, groups: np.ndarray | None = None) -> tuple[np.ndarray, dict]:
    """Same optimum as solve_qubo_exact, formulated for scale (Amendment F):
    * sparse constraint matrix;
    * a pair whose coupling is >= the maximum (the hard penalty P = 2 max w) can never be fully
      selected in an optimum: dropping either member lowers the energy by at least P - w > 0. Such
      pairs become x_i + x_j <= 1 with no product variable;
    * every other positive coupling gets y_ij >= x_i + x_j - 1 as before;
    * optional `groups` (candidate -> keypoint) adds sum_{group} x <= 1, a standard clique tightening.
    Returns (selection, info) where info has status, proven optimality, objective, bound and time."""
    import time as _t
    from scipy.optimize import Bounds, LinearConstraint, milp
    from scipy.sparse import coo_matrix, vstack
    t0 = _t.perf_counter()
    m = len(Q)
    w = -np.diag(Q)
    P = 2.0 * float(w.max())
    iu = np.triu_indices(m, 1)
    C = Q[iu]
    hard = C >= P - 1e-9
    soft_ = (C > 0) & ~hard
    Ih, Jh = iu[0][hard], iu[1][hard]
    Is, Js, Cs = iu[0][soft_], iu[1][soft_], C[soft_]
    n_y = len(Cs)
    nh = len(Ih)
    A1 = coo_matrix((np.ones(2 * nh), (np.repeat(np.arange(nh), 2), np.c_[Ih, Jh].ravel())), shape=(nh, m + n_y))
    r = np.arange(n_y)
    A2 = coo_matrix((np.r_[np.ones(2 * n_y), -np.ones(n_y)],
                     (np.r_[r, r, r], np.r_[Is, Js, m + r])), shape=(n_y, m + n_y))
    blocks = [A1, A2]
    if groups is not None:                       # valid tightening: at most one candidate per keypoint
        g = np.asarray(groups)
        blocks.append(coo_matrix((np.ones(m), (g, np.arange(m))), shape=(int(g.max()) + 1, m + n_y)))
    A = vstack(blocks).tocsr()
    opts = {"time_limit": float(time_limit)} if time_limit else {}
    res = milp(np.r_[np.diag(Q), Cs], constraints=LinearConstraint(A, -np.inf, 1),
               integrality=np.r_[np.ones(m), np.zeros(n_y)], bounds=Bounds(0, 1), options=opts)
    x = (res.x[:m] > 0.5) if res.x is not None else np.zeros(m, bool)
    info = {"status": int(res.status), "optimal": res.status == 0, "message": str(res.message),
            "objective": float(res.fun) if res.fun is not None else None,
            "bound": float(getattr(res, "mip_dual_bound", np.nan) or np.nan),
            "gap": float(getattr(res, "mip_gap", np.nan) or np.nan),
            "n_vars": m + n_y, "n_hard_pairs": int(nh), "n_soft_pairs": int(n_y),
            "time_s": _t.perf_counter() - t0}
    return x, info
