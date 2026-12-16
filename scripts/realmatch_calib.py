"""Amendment C design diagnostics, CALIBRATION PATIENTS ONLY (even case numbers).
Reports how often a keypoint's top-k real candidates contain the proxy-true match."""
import sys, pathlib, time, json
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "backend"))
import numpy as np
from anchor import realmatch as rm
from anchor.data import load_case, list_cases

CALIB = [c for c in list_cases() if int(c[4:]) % 2 == 0]


def diag(seq, **over):
    for k, v in over.items(): setattr(rm, k, v)
    rows = []
    for c in CALIB:
        case = load_case(c); pm = rm.match_patient(c, k_max=5, seq=seq)
        tgt = rm.proxy_truth(case, pm.kp_world)
        for i in range(len(pm.kp_world)):
            d = np.linalg.norm(pm.cand_world[i] - tgt[i], axis=1) if len(pm.cand_cost[i]) else np.array([])
            shift = np.linalg.norm(tgt[i] - pm.kp_world[i])
            rows.append((c, shift, [bool((d[:k] <= rm.PROXY_TOL_MM).any()) for k in (1, 2, 3, 5)],
                         float(d.min()) if len(d) else np.inf))
    ident = float(np.mean([r[1] <= rm.PROXY_TOL_MM for r in rows]))
    hits = np.array([r[2] for r in rows]); nk = {c: sum(r[0] == c for r in rows) for c in CALIB}
    return {"keypoints": len(rows), "per_patient": nk,
            "hit@1,2,3,5": hits.mean(0).round(3).tolist(),
            "median_best_dist_mm": round(float(np.median([r[3] for r in rows])), 2),
            "median_shift_mm": round(float(np.median([r[1] for r in rows])), 2), "no_motion_hit": round(ident, 3)}


if __name__ == "__main__":
    seq = sys.argv[1] if len(sys.argv) > 1 else "FLAIR"
    over = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    t = time.time(); r = diag(seq, **over); r["seconds"] = round(time.time() - t)
    print(seq, over, json.dumps(r))
