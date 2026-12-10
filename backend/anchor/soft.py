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
