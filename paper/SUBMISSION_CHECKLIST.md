# QSys 2027 submission checklist

Checked 2026-12-15 against the EasyChair CFP (https://easychair.org/cfp/qsys2027) and the official site (https://clouds.cis.unimelb.edu.au/qsys2027/).

## The rules
| Item | Rule |
|---|---|
| Deadline | **Dec 20 2026.** No timezone is given, so **submit by Dec 19.** There is no separate abstract deadline. |
| Where | EasyChair: https://easychair.org/conferences/?conf=qsys2027 |
| Length | **10 pages maximum, references included**, US letter. |
| Template | IEEE conference template (IEEEtran, `\documentclass[conference]{IEEEtran}`). `paper/main.tex` already uses it. |
| Review | **Double-blind.** |
| Originality | Must not be published or under review anywhere else. |
| Topic fit | Two listed subtopics match word for word: "Quantum optimisation, annealing, and simulation" and "Quantum applications in healthcare…". |
| Decisions | Notification Feb 8 2027; camera-ready Mar 23 2027; conference May 24–27 2027, Dallas–Fort Worth (with IEEE CCGrid). |
| Preprints | QSys says nothing. IEEE allows posting a submitted paper with the line "This work has been submitted to the IEEE for possible publication…". **Post to arXiv after Feb 8**, so a reviewer can't find a named copy during review. |

## Must-do before you press submit

### 1. AI disclosure (IEEE policy, required)
IEEE requires that AI-generated content (text, figures, code) be disclosed in the **acknowledgments**: name the AI system, which parts it helped with, and how much.
- In this project, AI (Claude) helped write code, analysis scripts and figures.
- **You write the paper's text yourself.** Then the honest disclosure is short: e.g. *"An AI assistant (Claude, Anthropic) was used to help write analysis code and plotting scripts; all text, experimental design decisions and interpretations are the author's."* Adjust it so it is exactly true.
- In the double-blind version the acknowledgments can say "[removed for review]", except the AI disclosure. Keep that in.

### 2. Anonymity
- **Your public GitHub repo is findable by searching for the topic**, and it shows your name and the same numbers. That is the only directly matching result on the web. Options:
  1. **Make the repo private until Feb 8** (recommended; it takes one click, and you make it public again after the decision).
  2. Leave it public. Many double-blind venues tolerate this, but it is a risk.
- Do **not** link the repo in the paper. For code, upload `paper/anonymous_code.zip` as supplementary material if EasyChair allows it, or write "Code will be released upon acceptance."
  - Build the zip with `python scripts/make_anonymous.py`. It strips names and checks for any left over.
- No names, school, FAU, hackathon or competition win anywhere in the PDF.
- **Check the PDF's metadata.** In Overleaf it is clean by default. Don't set `\hypersetup{pdfauthor=...}`.
- Write about your own earlier work in the third person, or leave it out.
- Naming the IBM backend `ibm_fez` is fine. Do not name your IBM account, hub or instance.

### 3. Paper
- [ ] 10 pages or fewer, references included.
- [ ] Every number matches `paper/NUMBERS.md`.
- [ ] Every figure is from `paper/figures/` (PDF versions).
- [ ] Limitations stated plainly: simulated matcher, small instances, no quantum speed-up, few hardware runs.
- [ ] One person who isn't you has read it (Dr. Krill for clarity is fine).
- [ ] Compiles cleanly in Overleaf with `refs.bib`.

### 4. After you submit
- Save the EasyChair confirmation email.
- Tell Loredo you submitted.
- Feb 8: if accepted, de-anonymize, make the repo public again, post to arXiv with the IEEE notice.
