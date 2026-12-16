"""CALIBRATION ONLY diagnostic: run the matcher AT expert MRI landmarks (which are visible in
both scans) and check whether its candidates land on the expert ultrasound landmark.
Separates 'descriptor can't match across modalities' from 'detector picks bad points'."""
import sys, pathlib, json
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "backend"))
import numpy as np
from anchor import realmatch as rm
from anchor.data import load_case, list_cases

seq = sys.argv[1]; over = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
for k, v in over.items(): setattr(rm, k, v)
hits, ident, dists = [], [], []
for c in [c for c in list_cases() if int(c[4:]) % 2 == 0]:
    case = load_case(c); vol = rm.load_volumes(c, seq)
    Dm, Du = rm.mind(vol.mri), rm.mind(vol.us)
    full = np.ones_like(vol.fov)                      # don't let the FOV mask hide landmark matches
    for m, u in zip(case.mri, case.us):
        g = vol.to_grid(m).round().astype(int)
        ijk, cost = rm.match_keypoint(Dm, Du, full, g, 5)
        if not len(cost): continue
        d = np.linalg.norm(vol.to_world(ijk) - u, axis=1)
        hits.append([(d[:k] <= 3).any() for k in (1, 2, 3, 5)]); dists.append(d[0])
        ident.append(np.linalg.norm(m - u) <= 3)
print(seq, over, "n", len(hits), "hit@1,2,3,5", np.mean(hits, 0).round(3).tolist(),
      "no-motion", round(float(np.mean(ident)), 3), "median top-1 err", round(float(np.median(dists)), 2))
