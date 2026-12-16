"""Amendment E design survey (CALIBRATION patients only): candidate hit rate vs keypoint rank and k,
with a 30-keypoint pool and padded candidates. Uses the diagnostics-only proxy truth."""
import pathlib
import sys
import warnings
from concurrent.futures import ProcessPoolExecutor

warnings.filterwarnings("ignore")
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import numpy as np  # noqa: E402

KS = (1, 2, 3, 5, 8, 10)


def survey(cid):
    from anchor import realmatch as rm
    from anchor.data import load_case
    rm.KP_POOL, rm.CAND_PAD = 30, True
    case = load_case(cid)
    pm = rm.match_patient(cid, k_max=10)
    tgt = rm.proxy_truth(case, pm.kp_world)
    out = {}
    for k in KS:
        h = [bool((np.linalg.norm(np.asarray(pm.cand_world[i][:k]) - tgt[i], axis=1) <= 3).any())
             for i in range(len(tgt))]
        out[k] = (np.mean(h[:12]), np.mean(h[12:20]), np.mean(h[20:30]))
    return cid, out


if __name__ == "__main__":
    from anchor.data import list_cases
    cases = [c for c in list_cases() if int(c[4:]) % 2 == 0]
    with ProcessPoolExecutor(7) as ex:
        res = list(ex.map(survey, cases))
    for k in KS:
        a = np.array([r[1][k] for r in res])
        print(f"hit@{k:>2}: rank 1-12 {a[:, 0].mean():.2f} | 13-20 {a[:, 1].mean():.2f} | 21-30 {a[:, 2].mean():.2f}")
    for cid, o in res:
        print(cid, "hit@5 top12", round(o[5][0], 2), "hit@10 top12", round(o[10][0], 2), "hit@10 21-30", round(o[10][2], 2))
