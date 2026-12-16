"""CALIBRATION ONLY: detect keypoints in the ULTRASOUND, search the MRI for each.
Proxy truth: the MRI point x with ref_warp(x) = y, found by fixed-point iteration."""
import sys, pathlib, json
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "backend"))
import numpy as np
from scipy import ndimage
from anchor import realmatch as rm
from anchor.data import load_case, list_cases
from anchor.registration import reference_warp

over = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
for k, v in over.items(): setattr(rm, k, v)
hits, ident, ratios = [], [], []
for c in [c for c in list_cases() if int(c[4:]) % 2 == 0]:
    case = load_case(c); vol = rm.load_volumes(c, "FLAIR"); ref = reference_warp(case)
    Dm, Du = rm.mind(vol.mri), rm.mind(vol.us)
    R = rm._structure(vol.us); R[~vol.fov] = 0
    size = int(round(rm.KP_SPACING_MM / rm.GRID_MM)) * 2 + 1
    pk = (R == ndimage.maximum_filter(R, size=size)) & (R > 0)
    kp = np.argwhere(pk)[np.argsort(-R[pk])][:rm.KP_CANDIDATES]
    full = np.ones_like(vol.fov)
    rows = []
    for g in kp:
        ijk, cost = rm.match_keypoint(Du, Dm, full, g, 5)          # template from US, search MRI
        if len(cost) < 2: continue
        y = vol.to_world(g); x = y.copy()
        for _ in range(20): x = y - ref.displacement(x)[0]          # invert the expert field
        d = np.linalg.norm(vol.to_world(ijk) - x, axis=1)
        rows.append(([(d[:k] <= 3).any() for k in (1, 2, 3, 5)], np.linalg.norm(x - y) <= 3, cost[0] / cost[1]))
    rows.sort(key=lambda r: r[2]); rows = rows[:rm.KP_POOL] if over.get("ratio", True) else rows[:rm.KP_POOL]
    hits += [r[0] for r in rows]; ident += [r[1] for r in rows]
print(over, "n", len(hits), "hit@1,2,3,5", np.mean(hits, 0).round(3).tolist(), "no-motion", round(float(np.mean(ident)), 3))
