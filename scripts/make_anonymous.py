"""Build a double-blind copy of the code for review: paper/anonymous_code.zip.

Keeps the method, scripts, tests and result files; drops the demo, slides, app front end,
submission notes and git history; replaces identifying words. Upload the zip as
supplementary material, or point anonymous.4open.science at the public repo with the same
term list (TERMS below).

    python scripts/make_anonymous.py
"""
from __future__ import annotations

import pathlib
import re
import subprocess
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "paper" / "anonymous_code.zip"
KEEP_PREFIX = ("backend/", "scripts/", "results/", "notebooks/", "data/README", "requirements.txt",
               "CHARTER.md", "LIMITATIONS.md")
DROP = ("results/screens/", "results/hardware_rehearsal/", "scripts/record_demo.py", "scripts/cut_demo.py",
        "scripts/shoot.py", "scripts/make_anonymous.py")
TERMS = [r"Neel Gurram", r"Neel's", r"Neel", r"Gurram", r"neelgurram", r"Miami-Dade College", r"Miami-Dade",
         r"Qiskit Fall Fest 2026", r"Fall Fest", r"FAU", r"Florida Atlantic University", r"Loredo",
         r"DeepStation", r"hackathon"]
TEXT = {".py", ".md", ".json", ".csv", ".txt", ".ipynb", ".log", ".tag"}


def scrub(s: str) -> str:
    for t in TERMS:
        # all-caps acronyms (FAU) match case-sensitively; names match any case
        s = re.sub(rf"\b{re.escape(t)}\b", "[anonymous]", s, flags=0 if t.isupper() else re.I)
    return s


def main():
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    files += [str(p.relative_to(ROOT)).replace("\\", "/") for p in (ROOT / "results").rglob("*") if p.is_file()]
    files = sorted({f for f in files if f.startswith(KEEP_PREFIX) and not f.startswith(DROP)})
    OUT.parent.mkdir(exist_ok=True)
    hits = 0
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            p = ROOT / f
            if not p.is_file():
                continue
            if p.suffix in TEXT:
                raw = p.read_text(encoding="utf-8", errors="replace")
                new = scrub(raw)
                hits += raw != new
                z.writestr(f"anchor/{f}", new)
            else:
                z.write(p, f"anchor/{f}")
        z.writestr("anchor/README.md", "# Anonymous code for review\n\nSee CHARTER.md for the pre-registered "
                   "protocol and scripts/ for every experiment. `pip install -r requirements.txt`, then e.g. "
                   "`python scripts/run_soft.py` and `python scripts/run_soft_quantum.py`.\n")
    # verify
    bad = []
    with zipfile.ZipFile(OUT) as z:
        for n in z.namelist():
            if pathlib.Path(n).suffix in TEXT:
                t = z.read(n).decode("utf-8", "replace")
                if re.search(r"\b(neel|gurram|loredo|miami-dade)\b", t, re.I):
                    bad.append(n)
    print(f"wrote {OUT} ({len(files)} files, {hits} scrubbed); leftover identifiers: {bad or 'none'}")


if __name__ == "__main__":
    main()
