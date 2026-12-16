"""Amendment D: external test of the frozen Amendment C pipeline on BITE Group 2 (14 patients).

  python scripts/run_bite.py

Uses run_realmatch.run_patient / summarise unchanged; only the data loading is swapped for
BITE's MINC volumes and combined expert tags. MRI sequence = T1 (the only one BITE has).
"""
from __future__ import annotations

import csv
import json
import pathlib
import re
import sys
import time
import warnings
from concurrent.futures import ProcessPoolExecutor

warnings.filterwarnings("ignore")
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

import numpy as np  # noqa: E402

import run_realmatch as R  # noqa: E402
from anchor import realmatch as rm  # noqa: E402
from anchor.data import Case, parse_tag  # noqa: E402
from anchor.io import minc  # noqa: E402

BITE = ROOT / "data" / "bite"
_MATCH = rm.match_patient            # the frozen matcher; run_patient's call is redirected to bite_match
OUT = ROOT / "results" / "bite"


def bite_cases() -> list[str]:
    return sorted({m.group(1) for p in BITE.rglob("*_all.tag") if (m := re.match(r"(\d+)_all\.tag$", p.name))})


def _find(pattern: str) -> pathlib.Path:
    hits = sorted(BITE.rglob(pattern))
    if not hits:
        raise FileNotFoundError(pattern)
    return hits[0]


def tag_order(path: pathlib.Path) -> tuple[bool, str]:
    """True if the tag file lists the MRI volume first (from its header comments)."""
    head = path.read_text(errors="replace").split("Points", 1)[0].lower()
    i_mr, i_us = head.find("_mr"), head.find("_us")
    if i_mr >= 0 and i_us >= 0:
        return i_mr < i_us, "header"
    return True, "assumed (no volume names in header)"


def bite_case(cid: str) -> Case:
    tag = _find(f"{cid}_all.tag")
    a, b = parse_tag(tag.read_text(errors="replace"))
    mr_first, _ = tag_order(tag)
    mri, us = (a, b) if mr_first else (b, a)
    return Case(f"BITE{cid}", mri, us)


def bite_match(case_id: str, k_max: int = 5, **_):
    cid = case_id.replace("BITE", "")
    us = minc.load(_find(f"{cid}*_us_tal.mnc"))
    mr = minc.load(_find(f"{cid}_mr_tal.mnc"))
    vol = rm.volumes_from(case_id, us, mr)
    return _MATCH(case_id, k_max=k_max, vol=vol)


def _init():
    R.load_case = lambda case_id: bite_case(case_id.replace("BITE", ""))
    R.rm.match_patient = bite_match


def main() -> int:
    _init()
    cases = [f"BITE{c}" for c in bite_cases()]
    t0 = time.time()
    rows, failed = [], {}
    with ProcessPoolExecutor(7, initializer=_init) as ex:
        futs = {c: ex.submit(R.run_patient, c) for c in cases}
        for c, fu in futs.items():
            try:
                rs = fu.result()
                rows += rs
                print(f"  {c} done ({len(rs)} rows)", flush=True)
            except Exception as e:                      # pre-registered: skip and count
                failed[c] = f"{type(e).__name__}: {e}"
                print(f"  {c} FAILED {failed[c]}", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    fields = sorted({k for r in rows for k in r})
    with open(OUT / "test_runs.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    ok_cases = [c for c in cases if c not in failed]
    s = R.summarise(rows, "bite_external", ok_cases)
    s.update({"failed_patients": failed, "mri_sequence": "T1 (gadolinium), BITE has no FLAIR",
              "runtime_s": round(time.time() - t0)})
    (OUT / "test_summary.json").write_text(json.dumps(s, indent=1, default=str))
    print(json.dumps({k: s[k] for k in ("mean_tre", "primary", "C3_sa_vs_exact_soft", "instances_run",
                                         "failed_patients")}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
