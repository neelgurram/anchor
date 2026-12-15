# Methods facts for the manuscript

Every setting below is read from the code. Turn these into prose in your own words. The file and line each fact comes from is given, so a reviewer question can be checked.

## 1. Data
- **RESECT** (Xiao et al., Med. Phys. 2017; CC BY 4.0). 22 low-grade-glioma patients with expert-placed landmark pairs between pre-operative MRI and pre-resection 3D intra-operative ultrasound (`data/resect/CaseN-MRI-beforeUS.tag`).
- All distances are in the patient's own scanner space (mm). The template brain in the app is display only and never used for a number.
- **Split (pre-registered):** calibration = even case numbers (10 patients), test = odd case numbers (12 patients). Every design choice in Amendments A and B was made on calibration patients only.

## 2. Candidate matches (simulated matcher) — `backend/anchor/candidates.py`
- For each patient: shuffle landmarks; the first `n_used` are matched, the rest are **held out** and only used to measure error.
- For each used landmark: the true ultrasound partner with 0.5 mm Gaussian jitter (score ~ U(0.6, 1.0)), plus `k − 1` decoys.
- Decoy kinds: **swap** (another used landmark's ultrasound position + jitter, probability 0.5) or **speckle** (true position + random direction × U(4, 15) mm). Decoy score ~ U(0.2, 0.7).
- With probability `outlier_rate`, one decoy outscores the true match (score = true score + U(0.05, 0.2)). This is what breaks "trust the best match".
- Candidate order is shuffled so qubit index never leaks the answer. Ground truth is never shown to any solver.
- **Say plainly in the paper:** the landmarks are real; the matcher's output is simulated.

## 3. Formulations
**Weights** (`qubo.py`): wᵢ = 1 + 0.05 · scoreᵢ. The score only breaks ties; consistency decides.

**Max-weight clique QUBO** (original):
- Two candidates are consistent if |d_MRI − d_US| ≤ 2.5 mm + 0.03 · d_MRI (`graph.py`, tolerance fixed in the charter from landmark geometry alone). Two candidates for the same landmark are never consistent.
- E(x) = −Σ wᵢxᵢ + P Σ_{non-edges} xᵢxⱼ, with P = 2 · max(w).

**Soft-consistency QUBO** (Amendment A, `soft.py`): E(x) = −Σ wᵢxᵢ + Σ_{i<j} cᵢⱼ xᵢxⱼ.
- Distance violation v = |d_MRI − d_US| / (2.5 + 0.03 · d_MRI) (same tolerance as above).
- Displacement violation u = ‖Δᵢ − Δⱼ‖ / (3.0 + 0.065 · d_MRI), where Δ = US − MRI position. The 3.0 / 0.065 line is the 95th percentile of true-pair displacement differences on calibration patients (expert landmarks + 0.5 mm jitter only; no decoys, no solver).
- Charge for each violation z: 0 if z ≤ 1; γ(z − 1) if 1 < z ≤ 2 (γ = 0.5); P if z > 2. The pair's cost is the sum of both charges, capped at P. Same-landmark pairs always cost P.
- Why it matters: a hard clique can only allow or ban a pair. Tissue stretches, so a true pair that drifts just past the tolerance gets banned and recall drops. The soft QUBO charges instead of banning. It is still an ordinary (quadratic) QUBO, so every quantum solver runs it unchanged.

## 4. Solvers
| Solver | What it does | Settings | File |
|---|---|---|---|
| Naive | Trust each landmark's top-scoring candidate | — | `solvers/classical.py` |
| RANSAC | Rigid fit (Kabsch) to random 3-landmark samples; inliers within 3.1 mm (2.5 + 0.03·20); keep most inliers, then lowest residual | 500 iterations | `classical.py` |
| RANSAC-adaptive | Same, with the standard budget N = ⌈log 0.01 / log(1 − k⁻³)⌉ (99% confidence of one all-inlier sample), min 500 | — | `classical.py` |
| Exact clique | Enumerate maximal cliques (networkx), keep max weight | — | `qubo.py` |
| Exact soft | MILP linearisation yᵢⱼ ≥ xᵢ + xⱼ − 1 (all couplings ≥ 0), solved by HiGHS via scipy | — | `soft.py` |
| SA | dwave-samplers SimulatedAnnealingSampler | 200 reads | `soft_quantum.py` |
| QAOA | QAOAAnsatz, p = 3, CVaR objective α = 0.5, COBYLA (maxiter 80, rhobeg 0.2), start from linear-ramp angles Δ = 1.0, 2048 shots, ideal statevector (qiskit-aer) | — | `solvers/quantum.py`, `soft_quantum.py` |
| Digitized anneal (LR-QAOA) | Fixed linear-ramp schedule βᵢ = (1 − i/p)Δ, γᵢ = −(i+1)/p · Δ; (p, Δ) chosen from p ∈ {3, 5, 8}, Δ ∈ {0.4, 0.7, 1.0, 1.3} by lowest mean energy on the simulator (energy only, no labels). No optimizer loop. 2048 shots | — | `quantum.py` |
| Random floor | 2048 uniform random bitstrings | — | `soft_quantum.py` |

- **Ising mapping:** xᵢ = (1 − zᵢ)/2; coefficients normalised to max |c| = 1 (`qubo.to_ising`).
- **Selection rule for samplers (Amendment B, pre-registered):** take the lowest-energy shot, then greedy single-bit descent on the same QUBO until no flip lowers the energy. The raw shot is reported too. Random + descent is the control that shows how much the descent alone does.

## 5. Warp and metric — `registration.py`
- Correction = thin-plate spline (scipy RBFInterpolator, degree 1, smoothing 100) fitted to the selected matches (translation only if fewer than 5 are selected).
- **TRE** = mean distance between the warped MRI position of each **held-out** landmark and its expert ultrasound position.
- **Oracle** = the same TPS fitted to the true pairs of the used landmarks: the best any selection could do.
- Statistics: paired differences per instance; 95% bootstrap CI (2000 resamples); a patient-clustered bootstrap as a check. Amendment B also uses an equivalence margin of ±0.05 mm against the exact soft optimum.

## 6. Sweeps
- **Amendment A / B test sweep:** 12 test patients × k ∈ {2, 3, 5, 10} × outlier rate ∈ {0.2, 0.4} × n_used ∈ {4, 6, 8} ({6, 8} for k ≥ 5) × seeds {0, 1, 2} = 720 instances; 8 to 80 variables.
- **Gate-model subset (Amendment B):** instances with ≤ 18 qubits (k = 2 all; k = 3 with n_used 4 or 6) = 360 instances; statevector simulation is the limit.
- **Original benchmark (Nov 2026):** all 22 patients, n_used ∈ {4, 6, 8}, outlier ∈ {0.2, 0.4}, 2 seeds, k = 2 → 264 instances, max-clique QUBO.

## 7. Hardware and noise
- **IBM run (Nov 8 2026):** ibm_fez (Heron r2, 156 qubits). 24 circuits (2 patient instances × 4 sizes 6–12 qubits × 3 schedules: QAOA p = 1, anneal p = 2, anneal deep p = 3–5), run twice: raw and with dynamical decoupling + Pauli twirling. 48 runs. Circuits were fixed on the ideal simulator first. Job IDs are in `results/hardware/analysis.json`. Max-clique QUBO.
- **Noise model:** `AerSimulator.from_backend(FakeMarrakesh)` (IBM Heron r2 calibration snapshot), transpiled at optimization level 3.
- **Soft-QUBO noise leg (Amendment B):** test patients, outlier 0.4, seed 0, sizes 8 and 12 qubits; same three schedules; ideal vs noise model vs random.

## 8. Software
Python 3.12, Qiskit / qiskit-aer / qiskit-ibm-runtime, dwave-samplers + dimod, scipy (HiGHS MILP, RBFInterpolator), networkx, numpy. Versions: `requirements.txt` and `.venv`.
