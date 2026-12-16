"""Real ultrasound-MRI candidate matches (CHARTER.md, Amendment C).

Replaces the simulated decoys with candidates from the images themselves:

1. Resample the pre-resection ultrasound and the MRI onto one world grid (RESECT's MRI and
   ultrasound already share the neuronavigation frame; brain shift is what is left).
2. Describe both with MIND (modality-independent neighbourhood descriptor, Heinrich et al.
   2012): each voxel is described by how similar its patch is to its six neighbours' patches,
   which survives the different contrast of MRI and ultrasound.
3. Detect distinctive keypoints in the MRI, inside the ultrasound field of view.
4. For each MRI keypoint, search a window of the ultrasound and keep the k best local
   matches of the descriptor patch. Those k are the keypoint's candidates.

The expert landmarks are never used here. `proxy_truth` labels candidates against the
expert-landmark field for DIAGNOSTICS ONLY (hit rates, oracle); no solver sees it.

All settings below are designed on calibration patients (even case numbers) only.
"""
from __future__ import annotations

import pathlib
from dataclasses import dataclass

import numpy as np
from scipy import ndimage
from scipy.signal import fftconvolve

from .candidates import Problem
from .data import Case
from .io import nifti

VOL_DIR = pathlib.Path(__file__).resolve().parents[2] / "data" / "resect_volumes"

# ---- settings (calibration patients only; frozen in the Amendment C stage-2 commit) ----
GRID_MM = 1.0          # common grid spacing
MRI_SEQ = "FLAIR"      # which MRI sequence to describe ("T1", "FLAIR")
MIND_SIGMA = 1.0       # patch weighting (voxels) inside MIND
FOV_ERODE_MM = 6.0     # keypoints and candidates must sit this far inside the ultrasound cone
KP_SIGMA = 1.5         # structure-tensor smoothing for keypoint detection (voxels)
KP_SPACING_MM = 8.0    # minimum distance between MRI keypoints
KP_POOL = 20           # most distinctive keypoints kept per patient
KP_MODE = "grid"       # "mri": MRI structure; "both": MRI and ultrasound structure; "grid": block matching
KP_RANK = "ratio"      # "response": structure strength; "ratio": best match clearly beats runner-up
KP_CANDIDATES = 60     # detections passed to the ratio ranking
SEARCH_MM = 12.0       # half-width of the ultrasound search window
PATCH_MM = 8.0         # half-width of the descriptor patch compared
CAND_SPACING_MM = 3.0  # candidates of one keypoint must be at least this far apart
CAND_PAD = False      # Amendment E only: pad beyond the local minima (off = frozen Amendment C/D matcher)
PROXY_TOL_MM = 3.0     # diagnostics only: a candidate within this of the expert field is "true"


@dataclass
class Volumes:
    case_id: str
    origin: np.ndarray      # world position (mm) of grid voxel (0, 0, 0)
    us: np.ndarray          # resampled ultrasound
    mri: np.ndarray         # resampled MRI
    fov: np.ndarray         # bool, eroded ultrasound field of view

    def to_world(self, ijk: np.ndarray) -> np.ndarray:
        return self.origin + np.asarray(ijk, float) * GRID_MM

    def to_grid(self, xyz: np.ndarray) -> np.ndarray:
        return (np.asarray(xyz, float) - self.origin) / GRID_MM


def _resample(vol: np.ndarray, aff: np.ndarray, world: np.ndarray, spacing: np.ndarray) -> np.ndarray:
    """Sample `vol` at world points (N, 3); anti-alias first when the source is finer than the grid."""
    sig = np.maximum(0.0, (GRID_MM / np.asarray(spacing) - 1.0) / 2.0)
    src = ndimage.gaussian_filter(vol, sig) if (sig > 0.3).any() else vol
    ijk = nifti.world_to_voxel(aff, world).T
    return ndimage.map_coordinates(src, ijk, order=1, mode="constant", cval=0.0)


def load_volumes(case_id: str, seq: str = MRI_SEQ, directory: pathlib.Path = VOL_DIR) -> Volumes:
    us = nifti.load(directory / case_id / "US" / f"{case_id}-US-before.nii.gz")
    mr = nifti.load(directory / case_id / "MRI" / f"{case_id}-{seq}.nii.gz")
    return volumes_from(case_id, us, mr)


def volumes_from(case_id: str, us_loaded: tuple, mr_loaded: tuple) -> Volumes:
    """Build the common grid from (volume, affine, header) tuples of any reader (NIfTI, MINC)."""
    us, ua, uh = us_loaded
    mr, ma, mh = mr_loaded
    # bounding box of the ultrasound volume in world space
    corners = np.array([[i, j, k] for i in (0, us.shape[0] - 1) for j in (0, us.shape[1] - 1)
                        for k in (0, us.shape[2] - 1)], float)
    cw = (ua @ np.c_[corners, np.ones(8)].T).T[:, :3]
    lo, hi = cw.min(0), cw.max(0)
    shape = tuple(int(np.ceil(s)) + 1 for s in (hi - lo) / GRID_MM)
    g = np.stack(np.meshgrid(*[np.arange(n) for n in shape], indexing="ij"), -1).reshape(-1, 3)
    world = lo + g * GRID_MM
    U = _resample(us, ua, world, uh["spacing"]).reshape(shape)
    M = _resample(mr, ma, world, mh["spacing"]).reshape(shape)
    cone = ndimage.binary_fill_holes(ndimage.binary_closing(U > 0, iterations=2))
    fov = ndimage.binary_erosion(cone, iterations=int(round(FOV_ERODE_MM / GRID_MM)))
    return Volumes(case_id, lo, _norm(U, cone), _norm(M, cone), fov)


def _norm(v: np.ndarray, mask: np.ndarray) -> np.ndarray:
    lo, hi = np.percentile(v[mask], [1, 99]) if mask.any() else (v.min(), v.max())
    return np.clip((v - lo) / max(hi - lo, 1e-6), 0, 1).astype(np.float32)


# ---- MIND descriptor ----
_SHIFTS = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]


def mind(v: np.ndarray, sigma: float | None = None) -> np.ndarray:
    """(6, X, Y, Z) MIND-SSC-style descriptor, each voxel's vector normalised to max 1."""
    sigma = MIND_SIGMA if sigma is None else sigma
    D = np.stack([ndimage.gaussian_filter((v - np.roll(v, s, axis=(0, 1, 2))) ** 2, sigma) for s in _SHIFTS])
    V = D.mean(0)
    V = np.clip(V, 1e-3 * V.mean() + 1e-8, 1e3 * V.mean() + 1e-8)
    m = np.exp(-D / V)
    return (m / m.max(0, keepdims=True)).astype(np.float32)


# ---- keypoints ----
def _structure(v: np.ndarray) -> np.ndarray:
    """Förstner-style response det(T)/tr(T) of the structure tensor: high only where
    intensity varies in all three directions (a corner/blob, not an edge or a flat region)."""
    v = ndimage.gaussian_filter(v, 0.7)
    gr = np.gradient(v)
    T = np.empty((3, 3) + v.shape, np.float32)
    for a in range(3):
        for b in range(a, 3):
            T[a, b] = T[b, a] = ndimage.gaussian_filter(gr[a] * gr[b], KP_SIGMA)
    Tm = np.moveaxis(T, (0, 1), (-2, -1))
    return np.linalg.det(Tm) / (np.trace(Tm, axis1=-2, axis2=-1) + 1e-6)


def keypoints(vol: Volumes, pool: int | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Distinctive MRI points inside the ultrasound field of view, non-maximum suppressed at
    KP_SPACING_MM. With KP_MODE "both" a point also needs structure near the same spot in the
    ultrasound (within the search window, since tissue has shifted). Returns grid ijk, response."""
    pool = pool or (KP_CANDIDATES if KP_RANK == "ratio" else KP_POOL)
    if KP_MODE == "grid":     # regular lattice of block centres in the field of view, ranked by MRI texture
        st = int(round(KP_SPACING_MM / GRID_MM))
        g = np.stack(np.meshgrid(*[np.arange(st // 2, n, st) for n in vol.fov.shape], indexing="ij"), -1).reshape(-1, 3)
        g = g[vol.fov[tuple(g.T)]]
        tex = ndimage.uniform_filter(vol.mri ** 2, 2 * st // 2 + 1) - ndimage.uniform_filter(vol.mri, 2 * st // 2 + 1) ** 2
        t = tex[tuple(g.T)]
        order = np.argsort(-t)[:pool]
        return g[order], t[order]
    R = _structure(vol.mri)
    R = R / (np.percentile(R[vol.fov], 99) + 1e-12)
    if KP_MODE == "both":
        Ru = _structure(vol.us)
        Ru = Ru / (np.percentile(Ru[vol.fov], 99) + 1e-12)
        near = ndimage.maximum_filter(Ru, size=int(round(SEARCH_MM / GRID_MM)) | 1)
        R = np.sqrt(np.clip(R, 0, None) * np.clip(near, 0, None))
    R[~vol.fov] = 0
    size = int(round(KP_SPACING_MM / GRID_MM)) * 2 + 1
    peaks = (R == ndimage.maximum_filter(R, size=size)) & (R > 0)
    ijk = np.argwhere(peaks)
    order = np.argsort(-R[peaks])[:pool]
    return ijk[order], R[peaks][order]


# ---- matching ----
def _patch(D: np.ndarray, c: np.ndarray, r: int) -> np.ndarray | None:
    sl = tuple(slice(int(x) - r, int(x) + r + 1) for x in c)
    p = D[(slice(None),) + sl]
    return p if p.shape[1:] == (2 * r + 1,) * 3 else None


def match_keypoint(Dm: np.ndarray, Du: np.ndarray, fov: np.ndarray, c: np.ndarray, k: int):
    """Top-k ultrasound positions (grid ijk) for MRI keypoint `c`, with SSD costs (low = similar)."""
    r = int(round(PATCH_MM / GRID_MM))
    s = int(round(SEARCH_MM / GRID_MM))
    tmpl = _patch(Dm, c, r)
    if tmpl is None:
        return np.empty((0, 3), int), np.empty(0)
    win = _patch(Du, c, s + r)
    if win is None:
        return np.empty((0, 3), int), np.empty(0)
    # SSD(y) = Σ (Du(y+p) - T(p))^2 = Σ Du² box - 2 corr(Du, T) + Σ T²
    box = np.ones((2 * r + 1,) * 3, np.float32)
    ssd = np.zeros((2 * s + 1,) * 3, np.float32)
    for ch in range(Du.shape[0]):
        w = win[ch]
        e2 = fftconvolve(w * w, box, mode="valid")
        cor = fftconvolve(w, tmpl[ch][::-1, ::-1, ::-1], mode="valid")
        ssd += e2 - 2 * cor + float((tmpl[ch] ** 2).sum())
    ssd /= box.size * Du.shape[0]
    offs = np.argwhere(np.ones_like(ssd, bool)) - s
    pos = c + offs
    ok = np.all((pos >= 0) & (pos < np.array(fov.shape)), axis=1)
    ok[ok] = fov[tuple(pos[ok].T)]
    cost = np.where(ok.reshape(ssd.shape), ssd, np.inf)
    sp = int(round(CAND_SPACING_MM / GRID_MM)) * 2 + 1
    minima = (cost == ndimage.minimum_filter(cost, size=sp, mode="nearest")) & np.isfinite(cost)
    idx = np.argwhere(minima)
    vals = cost[minima]
    order = np.argsort(vals)[:k]
    idx, vals = idx[order], vals[order]
    if CAND_PAD and len(idx) < k:
        # Amendment E: keep the local minima (same order), then pad with the lowest-cost positions
        # that are more than the candidate spacing (Chebyshev, as in the minimum filter) from all chosen
        half = sp // 2
        flat = np.argsort(cost, axis=None)
        chosen = [tuple(v) for v in idx]
        extra_i, extra_v = [], []
        for f in flat:
            v = cost.flat[f]
            if not np.isfinite(v) or len(chosen) >= k:
                break
            q = np.array(np.unravel_index(f, cost.shape))
            if all(np.abs(q - np.array(cc)).max() > half for cc in chosen):
                chosen.append(tuple(q)); extra_i.append(q); extra_v.append(v)
        if extra_i:
            idx = np.vstack([idx.reshape(-1, 3), np.array(extra_i)])
            vals = np.concatenate([vals, extra_v])
    return c + (idx - s), vals


@dataclass
class PatientMatches:
    case_id: str
    kp_world: np.ndarray        # (P, 3) MRI keypoints, mm
    kp_response: np.ndarray     # (P,)
    cand_world: list            # per keypoint: (k_max, 3) ultrasound candidates, mm, best first
    cand_cost: list             # per keypoint: (k_max,) descriptor SSD


def match_patient(case_id: str, k_max: int = 5, seq: str = MRI_SEQ, vol: Volumes | None = None) -> PatientMatches:
    vol = vol if vol is not None else load_volumes(case_id, seq)
    Dm, Du = mind(vol.mri), mind(vol.us)
    kp, resp = keypoints(vol)
    cw, cc, rank = [], [], []
    for c in kp:
        ijk, cost = match_keypoint(Dm, Du, vol.fov, c, max(k_max, 2))
        cw.append(vol.to_world(ijk[:k_max]))
        cc.append(cost[:k_max])
        # ratio test: a keypoint is trustworthy when its best match clearly beats the runner-up
        rank.append(cost[0] / cost[1] if len(cost) >= 2 and cost[1] > 0 else np.inf)
    keep = np.arange(len(kp))
    if KP_RANK == "ratio":
        keep = np.argsort(rank)[:KP_POOL]
        keep = keep[np.isfinite(np.asarray(rank)[keep])]
    return PatientMatches(case_id, vol.to_world(kp[keep]), resp[keep],
                          [cw[i] for i in keep], [cc[i] for i in keep])


def proxy_truth(case: Case, kp_world: np.ndarray) -> np.ndarray:
    """DIAGNOSTICS ONLY: where the expert-landmark field says each MRI keypoint moved to."""
    from .registration import reference_warp
    return reference_warp(case)(kp_world)


def make_real_problem(case: Case, pm: PatientMatches, n_used: int, k: int, seed: int) -> Problem:
    """Same Problem shape the solvers already use. used_idx is empty: no expert landmark is
    used; held_idx = all of them, for TRE. cand_true is the diagnostics-only proxy label."""
    rng = np.random.default_rng(seed)
    valid = [i for i in range(len(pm.kp_world)) if len(pm.cand_cost[i]) >= k]
    if len(valid) < n_used:
        raise ValueError(f"{case.case_id}: only {len(valid)} keypoints have {k} candidates")
    pick = np.sort(rng.choice(valid, size=n_used, replace=False))
    target = proxy_truth(case, pm.kp_world[pick])
    lm, pos, cost, true = [], [], [], []
    for li, i in enumerate(pick):
        for j in range(k):
            p = pm.cand_world[i][j]
            lm.append(li); pos.append(p); cost.append(pm.cand_cost[i][j])
            true.append(np.linalg.norm(p - target[li]) <= PROXY_TOL_MM)
    cost = np.asarray(cost)
    score = 1.0 - (cost - cost.min()) / max(np.ptp(cost), 1e-9)      # best match -> 1
    perm = rng.permutation(len(pos))
    return Problem(
        case_id=case.case_id, seed=seed, n_used=n_used, k=k, outlier_rate=float("nan"),
        used_idx=np.empty(0, int), held_idx=np.arange(case.n), mri_used=pm.kp_world[pick],
        cand_landmark=np.asarray(lm)[perm], cand_pos=np.asarray(pos)[perm],
        cand_true=np.asarray(true)[perm], cand_score=score[perm], cand_kind=["real"] * len(pos),
    )
