"""CALIBRATION ONLY: end-to-end TRE with real candidates (naive, RANSAC-adaptive, soft QUBO)."""
import sys, pathlib, json, warnings
warnings.filterwarnings("ignore")
ROOT = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "backend")); sys.path.insert(0, str(ROOT / "scripts"))
import numpy as np
from anchor import realmatch as rm
from anchor.data import load_case, list_cases
from anchor.solvers import make_instance
from anchor.solvers.classical import solve_naive, solve_ransac_adaptive, solve_soft_disp
from run_soft_quantum import safe_eval

over = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
for k, v in over.items(): setattr(rm, k, v)
SOLVERS = {"naive": solve_naive, "ransac_adaptive": solve_ransac_adaptive, "soft_disp": solve_soft_disp}
res = {s: [] for s in SOLVERS}; unc = []; per = {}
for c in [c for c in list_cases() if int(c[4:]) % 2 == 0]:
    case = load_case(c); pm = rm.match_patient(c, k_max=5, seq=over.get("seq", "FLAIR"))
    u = float(np.linalg.norm(case.mri - case.us, axis=1).mean())
    for n in (6, 8, 12):
        for k in (2, 3, 5):
            for seed in range(3):
                try: p = rm.make_real_problem(case, pm, n, k, seed)
                except ValueError: continue
                inst = make_instance(p); unc.append(u)
                for s, f in SOLVERS.items():
                    r = f(inst, seed=seed); tre = safe_eval(case, p, r.selection, None)[0]
                    res[s].append(tre); per.setdefault((c, s), []).append(tre - u)
print(over, "instances", len(unc), "uncorrected", round(np.mean(unc), 3),
      {s: round(float(np.mean(v)), 3) for s, v in res.items()})
d = np.array(res["soft_disp"]) - np.array(res["ransac_adaptive"])
print("  soft - RANSAC mean", round(d.mean(), 3), "better/worse/same", int((d < -1e-9).sum()), int((d > 1e-9).sum()), int((abs(d) <= 1e-9).sum()))
print("  per patient soft-uncorrected:", {c: round(float(np.mean(v)), 2) for (c, s), v in per.items() if s == "soft_disp"})
