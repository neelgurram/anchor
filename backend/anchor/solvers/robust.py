"""Stronger classical baselines for Amendment E.

* MAGSAC++ (Barath et al., CVPR 2020) for the same rigid-transform model RANSAC fits: hypotheses
  are scored by the MAGSAC++ loss (noise scale marginalised over [0, sigma_max]) instead of an
  inlier count, and the best one is refined by sigma-consensus++ (iteratively re-weighted Kabsch).
  Written here from the paper; OpenCV's USAC implementation does not cover 3-D rigid fits.
* Maximum-weight clique on the pairwise distance-consistency graph, solved exactly by MILP. This
  is the inlier-selection step of TEASER++ (Yang et al., T-RO 2021) and the hard version of our
  QUBO.

All take an Instance and return a SolveResult, like solvers.classical.
"""
from __future__ import annotations

import functools
import time

import numpy as np

from ..graph import TAU_MM, TAU_REL
from . import Instance, SolveResult
from .classical import _kabsch, _single, adaptive_iters

DOF = 3                                    # residual of a 3-D point match


@functools.lru_cache(maxsize=None)
def _magsac_tables(n: int = DOF, grid: int = 2000):
    """Weight w(r) and loss rho(r) for sigma ~ U(0, 1), residual r in units of sigma_max.

    P(r | sigma) is the chi density with n degrees of freedom; w(r) = E_sigma[P(r | sigma)] and
    rho(r) = integral_0^r x w(x) dx up to the cut-off k = chi_{0.99}(n), constant beyond.
    """
    from scipy.special import gammaln
    from scipy.stats import chi
    k = float(chi.ppf(0.99, n))
    r = np.linspace(0.0, k, grid)
    s = np.linspace(1e-3, 1.0, 400)[:, None]
    logc = -(n / 2 - 1) * np.log(2) - gammaln(n / 2)
    dens = np.exp(logc - n * np.log(s) + (n - 1) * np.log(np.maximum(r, 1e-12)) - r ** 2 / (2 * s ** 2))
    w = np.trapezoid(dens, s[:, 0], axis=0)
    rho = np.concatenate([[0.0], np.cumsum(0.5 * (r[1:] * w[1:] + r[:-1] * w[:-1]) * np.diff(r))])
    return k, r, w / w.max(), rho / rho[-1]


def _magsac_eval(res: np.ndarray, sigma_max: float):
    k, r, w, rho = _magsac_tables()
    z = res / sigma_max
    loss = np.where(z >= k, 1.0, np.interp(z, r, rho))
    wt = np.where(z >= k, 0.0, np.interp(z, r, w))
    return loss, wt


def _best_per_landmark(res: np.ndarray, L: np.ndarray, n: int) -> np.ndarray:
    idx = np.empty(n, int)
    for li in range(n):
        c = np.flatnonzero(L == li)
        idx[li] = c[np.argmin(res[c])]
    return idx


def solve_magsac(inst: Instance, seed: int = 0, thr_scale: float = 1.0, irls: int = 10, **_) -> SolveResult:
    """MAGSAC++ with the same 3-sample budget as adaptive RANSAC and the same outer threshold."""
    t0 = time.perf_counter()
    p = inst.problem
    rng = np.random.default_rng(seed)
    A, B, L = p.cand_mri, p.cand_pos, p.cand_landmark
    thr = thr_scale * (TAU_MM + TAU_REL * 20.0)
    k, *_ = _magsac_tables()
    sigma_max = thr / k                          # residuals beyond thr carry the full (outlier) loss
    iters = max(500, adaptive_iters(p.k))
    best, best_loss = None, np.inf
    for _ in range(iters):
        lms = rng.choice(p.n_used, size=3, replace=False)
        pick = [rng.choice(np.flatnonzero(L == li)) for li in lms]
        R, t = _kabsch(A[pick], B[pick])
        res = np.linalg.norm(A @ R.T + t - B, axis=1)
        j = _best_per_landmark(res, L, p.n_used)
        loss, _ = _magsac_eval(res[j], sigma_max)
        q = float(loss.sum())
        if q < best_loss:
            best_loss, best = q, (R, t)
    R, t = best
    for _ in range(irls):                        # sigma-consensus++ refinement
        res = np.linalg.norm(A @ R.T + t - B, axis=1)
        j = _best_per_landmark(res, L, p.n_used)
        _, wt = _magsac_eval(res[j], sigma_max)
        if (wt > 0).sum() < 3:
            break
        a, b, ww = A[j], B[j], wt
        ca, cb = (ww[:, None] * a).sum(0) / ww.sum(), (ww[:, None] * b).sum(0) / ww.sum()
        H = ((a - ca) * ww[:, None]).T @ (b - cb)
        U, _, Vt = np.linalg.svd(H)
        D = np.diag([1, 1, np.sign(np.linalg.det(Vt.T @ U.T))])
        R = Vt.T @ D @ U.T
        t = cb - R @ ca
    res = np.linalg.norm(A @ R.T + t - B, axis=1)
    j = _best_per_landmark(res, L, p.n_used)
    sel = np.zeros(inst.m, bool)
    sel[j[res[j] <= thr]] = True
    out = _single(inst, "magsac", sel, t0, method=f"MAGSAC++ rigid, {iters} iters, thr {thr:.1f} mm")
    return out


def solve_maxclique(inst: Instance, tol_scale: float = 1.0, **_) -> SolveResult:
    """Exact maximum-weight clique of the distance-consistency graph (TEASER++ inlier selection),
    by MILP: max sum w x  s.t.  x_i + x_j <= 1 for every non-adjacent pair."""
    from scipy.optimize import Bounds, LinearConstraint, milp
    from scipy.sparse import coo_matrix
    t0 = time.perf_counter()
    p = inst.problem
    a, b = p.cand_mri, p.cand_pos
    d_mri = np.linalg.norm(a[:, None] - a[None], axis=2)
    d_us = np.linalg.norm(b[:, None] - b[None], axis=2)
    same = p.cand_landmark[:, None] == p.cand_landmark[None]
    adj = (np.abs(d_mri - d_us) <= tol_scale * (TAU_MM + TAU_REL * d_mri)) & ~same
    m = inst.m
    I, J = np.triu_indices(m, 1)
    keep = ~adj[I, J]
    I, J = I[keep], J[keep]
    rows = np.repeat(np.arange(len(I)), 2)
    A_ = coo_matrix((np.ones(2 * len(I)), (rows, np.c_[I, J].ravel())), shape=(len(I), m))
    cons = [LinearConstraint(A_, -np.inf, 1.0)] if len(I) else []
    r = milp(-inst.w, constraints=cons, integrality=np.ones(m), bounds=Bounds(0, 1))
    sel = np.round(r.x).astype(bool) if r.x is not None else np.zeros(m, bool)
    return _single(inst, "maxclique", sel, t0, method=f"max-weight clique, MILP, tol x{tol_scale}")


def make_instance_fast(problem, lam: float | None = None) -> Instance:
    """make_instance() without the exact clique enumeration (too slow at 200 candidates).
    opt_weight is unknown (nan), so approximation ratios are not reported."""
    from ..graph import consistency_graph
    from ..qubo import build_qubo, weights
    adj = consistency_graph(problem)
    w = weights(problem) if lam is None else weights(problem, lam)
    return Instance(problem, adj, w, build_qubo(adj, w), np.zeros(len(w), bool), float("nan"))
