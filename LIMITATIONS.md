# Limitations

What this project does not do, and what we do not claim.

## No quantum advantage
Exact classical maximum clique solves every instance here in milliseconds. At the sizes current hardware can run (≤ 24 variables), the quantum solvers are slower and no better than the classical exact answer. We claim a **correct mapping**, an **honest benchmark**, and a **measured gap**: `results/benchmark/summary.json → revisit_trigger` gives the two-qubit error rate a Heron-class device would need before a run at a given size is mostly error-free.

The soft QUBO's win over RANSAC (Amendment A) comes from the **formulation**, solved by a classical exact MILP in about 80 ms. Gate-model solvers reproduce it only with enough shots:
- at the pre-registered 2048 shots they missed the optimum on 12 of 360 instances (16–18 qubits) and tied RANSAC;
- at 8192 shots they matched it (Amendment B).

The shots needed grow quickly with size. Gate-model results are ideal-simulator results up to 18 qubits; the larger instances (24–80 variables) were solved only by SA and the exact MILP.

## The ultrasound matcher is simulated
The landmarks are real. Each RESECT patient has expert-placed MRI and pre-resection ultrasound pairs. The **candidate matches** are generated around them:
- the true partner, with 0.5 mm jitter, plus decoys;
- a decoy is either a "swap" (another landmark's position) or "speckle" (4–15 mm away);
- with probability `outlier_rate`, a decoy outscores the true match.

A real system needs an ultrasound feature detector and descriptor matcher. We did not build one.

## Template brain, display only
The 3D brain is the fsaverage6 template (FreeSurfer), not the patient's anatomy. Each patient's landmarks are translated onto it, never rotated or scaled, only for display. Movement on screen is exaggerated ×2 and capped at 30 mm, and the UI says so. **Every error number is computed in the patient's own scanner space** on held-out expert landmarks.

## Small instances
- **Gate-based:** live simulation is capped at 20 qubits. The IBM hardware set is 6–12 qubits.
- **D-Wave:** goes up to 24 variables.

A clinical case could have 50–200 candidate matches: 20–50 landmarks × 4 candidates. See USE-CASE.md §6.

## Hardware runs are few and recorded
- **Budgets:** the IBM Open Plan gives 10 QPU minutes per 28 days; the D-Wave Leap trial gives 60 seconds.
- **The runs:** two IBM jobs on ibm_fez (24 circuits each, one with DD + twirling, one raw). They ran about three hours apart, so the raw vs suppressed comparison mixes in calibration drift. Two patient instances at four sizes is a small sample of one device on one night. The D-Wave series has not been run yet.
- **QPU time:** the runtime did not return per-job usage, so QPU seconds are not recorded in the file.
- **In the app:** the hardware runs are replayed from saved raw bitstrings and re-scored live. They are labelled "recorded" with job and problem IDs.

## Latency and the operating room
A cloud QPU call takes seconds to minutes in the queue. An intra-operative update has roughly a 1-second budget. Nothing here could run in surgery today, and the classical solver is what a product would ship.

## Data and regulation
RESECT is public and anonymized (CC BY 4.0), so sending it to a cloud QPU is fine. Real patient data could not go to a third-party cloud without a privacy and security review. Any clinical use would need regulatory clearance, for example FDA 510(k) for navigation software.

## The confidence map is a check, not a guarantee
The confidence map and alarm (`backend/anchor/confidence.py`) are computed from the matches alone, by hiding each trusted match and predicting it from the others. Measured on patients the alarm was not tuned on (`results/confidence`):
- it caught 66% of bad maps overall and 93% of bad naive maps, and left 84% of good maps alone;
- it rarely catches maps from the clique solvers that are bad. Most of those are bad because only 6 landmarks cover the region, not because a match is wrong, and no check on the matches can see shift where there are no landmarks;
- the solver's other near-best answers (from SA, QAOA or QPU samples) did not make the map more accurate than the hide-one check alone. The colours are not a quantum feature.

A product would need a much larger validation before a surgeon relied on it.

## Choices made after the charter date
Listed with reasons in CHARTER.md:
- TPS smoothing;
- the final QAOA settings;
- the on-screen movement cap;
- the confidence map and alarm, added after the benchmark.

Each applies identically to every solver.

## Warp model
A thin-plate spline fitted to 3–12 matched landmarks is a coarse model of brain deformation. It cannot capture:
- resection cavities;
- tissue that is removed;
- shift far from the landmarks.

Biomechanical models (FEM) do better and are out of scope.
