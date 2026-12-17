# Numbers for the manuscript

Every number you may quote, with the file it comes from. If a number isn't here, don't put it in the paper.

## Headline (the paper's main claim)
**The soft-consistency QUBO beats adaptive RANSAC on held-out patients.**
- Mean paired difference in held-out TRE: **−0.078 mm, 95% CI [−0.136, −0.034]** (720 instances, 12 test patients).
- Patient-clustered CI: [−0.146, −0.029].
- Better on average for 10 of 12 test patients.
- It was pre-registered, with the design done on calibration patients only.
- Source: `results/soft/test_summary.json`, CHARTER.md Amendment A.

**Say it precisely.** The win comes from the *formulation*: graded penalties that a hard clique can't express. In Amendment A it was solved by a classical exact solver (MILP). Quantum solvers *run* that formulation (Amendment B, below). They do not *beat* a classical solver of it. "Quantum beats classical" is a claim the data does not support. "A QUBO formulation, solvable on quantum hardware, beats the standard classical method (RANSAC)" is supported.

## Amendment A: test patients (12 odd-numbered, 720 instances)
| | Naive | Exact clique | RANSAC (500) | RANSAC-adaptive | Soft | **Soft+disp** | Oracle |
|---|---|---|---|---|---|---|---|
| Mean TRE (mm) | 8.85 | 2.231 | 2.435 | 2.169 | 2.164 | **2.091** | 1.909 |
| Gap to oracle (mm) | 6.941 | 0.322 | 0.527 | 0.261 | 0.255 | **0.183** | 0 |
| Recall of true matches | 0.71 | 0.959 | 0.917 | 0.976 | 0.987 | **0.993** | 1 |
| Precision | 0.71 | 0.988 | 0.938 | 0.984 | 0.987 | **0.995** | 1 |
| Mean solve time (ms) | 0 | 3 | 214 | 517 | 83 | 86 | — |

By k (soft+disp − RANSAC-adaptive):
| k | Diff (mm) | 95% CI | Verdict |
|---|---|---|---|
| 2 | −0.006 | [−0.022, 0.007] | ties |
| 3 | −0.035 | [−0.063, −0.011] | beats |
| 5 | −0.191 | [−0.436, −0.030] | beats |
| 10 | −0.138 | [−0.273, −0.021] | beats |

Other paired comparisons (all 720):
- soft − exact clique −0.067 [−0.127, −0.010];
- soft+disp − exact clique −0.139 [−0.220, −0.076];
- soft+disp − soft −0.072 [−0.132, −0.025].

More:
- RANSAC with the old fixed 500 iterations falls to 3.55 mm at k = 10. The budget matters, which is why the fair baseline is the adaptive one.
- Calibration patients (where the design was chosen): −0.036 [−0.076, −0.003]. The effect is *larger* on test patients, so it is not overfitting.
- Soft+disp closes about 30% of RANSAC-adaptive's remaining gap to the oracle (0.261 → 0.183 mm).
- Why the clique lost to RANSAC originally: recall, not precision (clique keeps 95.2% of true matches vs RANSAC 99.4%; precision 0.988 vs 0.995).
- Figures: `paper/figures/fig_soft_vs_ransac.pdf`, `fig_charge.pdf`.

## Amendment C: REAL ultrasound–MRI matches (test patients) — the journal headline
Source: `results/realmatch/test_summary.json`, CHARTER.md Amendment C. The settings were frozen in 8991e73 before the test run.
- **Candidates:** MIND-descriptor block matching between pre-resection ultrasound and FLAIR MRI on an 8 mm grid; no simulated decoys.
- **Scoring:** TRE on all expert landmarks; the matcher never sees them.
- **Size:** 288 instances, 12 held-out patients; N ∈ {6, 8, 12} keypoints, k ∈ {2, 3, 5} candidates.

| Method | Mean TRE (mm) |
|---|---|
| No correction | 5.74 |
| Naive top-1 | 4.21 |
| Adaptive RANSAC | 3.25 |
| **Soft QUBO** | **2.75** |
| SA on soft QUBO | 2.75 (identical on all 288) |

- **C1 soft − RANSAC: −0.50 mm, patient-clustered 95% CI [−0.83, −0.23], 9 of 12 patients.**
  - It holds when any single patient is left out (worst −0.40 [−0.68, −0.16]).
- **By k:** −0.29 (k = 2), −0.36 (k = 3), −1.02 (k = 5). All beat RANSAC on test.
  - On calibration, k = 2 lost (+0.16), so claim the pooled result, not the per-k pattern.
- **Calibration (even patients, used for design):** −0.38 [−0.77, −0.05]. The test effect is not smaller than the calibration effect, so there is no sign of overfitting the design.
- **The honest limit:** for the two test patients whose brain barely moved (1.8 mm), any correction made things worse. Say so, and point to the confidence alarm as the fix to study.

**How to say it:** "On real ultrasound–MRI matches from held-out patients, the soft-consistency QUBO reduced target registration error by 0.50 mm relative to adaptive RANSAC (95% CI 0.23–0.83 mm, clustered by patient), and simulated annealing on the same QUBO reached the exact optimum on every instance."

## Amendment E: stronger baselines, harder problems (26 test patients: RESECT odd + BITE) — the new headline
Source: `results/amendment_e/test_summary.json`, CHARTER.md Amendment E. Settings: N 12–20 keypoints, k 5–10 candidates. Every method had one knob plus an abstain rule tuned on RESECT even cases only.

| Mean TRE (mm) | No correction | RANSAC | MAGSAC++ | Max clique (TEASER++-style) | **Soft QUBO** |
|---|---|---|---|---|---|
| All 26 | 4.94 | 4.76 | 4.64 | 5.27 | **3.56** |
| RESECT | 5.84 | 3.21 | 3.43 | 3.30 | **2.41** |
| BITE | 4.18 | 6.08 | 5.69 | 6.95 | **4.55** |

- **Soft − RANSAC: −1.19 mm [−1.98, −0.58] (98.75% CI); better on 26 of 26 patients.**
- **Soft − MAGSAC++: −1.08 mm [−1.70, −0.57]; 24 of 26 patients.**
- **Soft − max clique: −1.71 mm [−3.14, −0.66]; 24 of 26 patients.**
- **Scaling (does the gap grow from k = 5 to k = 10?): no.** +0.27 [−0.35, 1.04]. The gap stays about 1.1–1.3 mm at every k.
- **Caveat:** on BITE, no method beats leaving the map uncorrected. Soft is the closest (+0.38, not significant); the baselines are 1.5–2.8 mm worse.

**How to say it:** "Against three robust-estimation baselines (adaptive RANSAC, MAGSAC++, and TEASER++-style maximum-clique inlier selection), each tuned on separate calibration patients, the soft-consistency formulation reduced target registration error by 1.1–1.7 mm (98.75% CIs exclude zero) across 26 held-out patients from two centres, and outperformed RANSAC in every patient."

## Amendment D: external test on BITE (second hospital, 14 patients, no tuning)
Source: `results/bite/test_summary.json`, CHARTER.md Amendment D. The pipeline was frozen on RESECT. BITE MRI is T1, because BITE has no FLAIR.

| Method | Mean TRE (mm) |
|---|---|
| No correction | 4.18 |
| Naive | 10.54 |
| Adaptive RANSAC | 5.74 |
| **Soft QUBO** | **5.33** |
| SA | 5.33 (identical on all 375) |

- **D1 soft − RANSAC: −0.40 mm [−0.74, −0.12] (patient-clustered), 10 of 14 patients.** It holds when any one patient is left out.
- **By k:** k = 5 beats (−0.92); k = 2 and k = 3 tie, same direction.
- **Caveat that must be in the paper:** the RESECT-tuned matcher transfers poorly. Its best candidate was right only 43% of the time. So on BITE every correction is worse than doing nothing on average (RANSAC +1.56 mm, significant; soft +1.15 mm, not significant). Here the soft QUBO wins by degrading less under bad matches.

**How to say it:** "In an external test on a second centre's data (BITE, 14 patients) with the pipeline frozen on RESECT, the soft-consistency QUBO again outperformed adaptive RANSAC (−0.40 mm, 95% CI −0.74 to −0.12). However, the RESECT-tuned matcher transferred poorly, and neither method improved on the uncorrected alignment, so site-specific matching remains necessary."

## Amendment B: quantum and sampling solvers on the soft QUBO (test patients)
Source: `results/soft_quantum/test_summary.json`, CHARTER.md Amendment B.
- Scope: 720 instances. QAOA and digitized anneal ran on the 360 instances with ≤ 18 qubits (ideal statevector simulator).
- Selection rule: best shot, then greedy single-flip descent.

**Primary (pre-registered, 2048 shots):**
| Endpoint | Diff (mm) | 95% CI | Verdict |
|---|---|---|---|
| B1 QAOA − exact soft | +0.050 | [0.010, 0.108] | not shown equivalent (±0.05) |
| B1 digitized anneal − exact soft | +0.041 | [0.016, 0.070] | not shown equivalent |
| B2 QAOA − RANSAC-adaptive | +0.024 | [−0.021, 0.084] | ties |
| B2 digitized anneal − RANSAC-adaptive | +0.014 | [−0.017, 0.048] | ties |
| **B3 SA − RANSAC-adaptive, all 720** | **−0.078** | **[−0.133, −0.035]** | **beats**; 10 of 12 patients |

**Secondary (same circuits re-sampled at 8192 shots, no re-tuning):**
| Comparison | Diff (mm) | 95% CI | Verdict |
|---|---|---|---|
| QAOA − exact soft | +0.001 | [−0.004, 0.006] | equivalent |
| Digitized anneal − exact soft | 0.000 | identical on all 360 | equivalent |
| **QAOA − RANSAC-adaptive** | **−0.026** | **[−0.043, −0.009]** | **beats** |
| **Digitized anneal − RANSAC-adaptive** | **−0.027** | **[−0.043, −0.011]** | **beats** |
| Random + descent − exact soft | +0.104 | [0.050, 0.166] | (control; 2048 shots: +0.467) |

**By size** (share of instances whose best shot is the exact optimum; per-shot optimum rate):

| Qubits | QAOA 2048 | QAOA 8192 | Anneal 2048 | Anneal 8192 | SA | Random 2048 | Per-shot QAOA / anneal / random |
|---|---|---|---|---|---|---|---|
| 8 | 100% | 100% | 100% | 100% | 100% | 100% | 7.6% / 8.7% / 0.46% |
| 12 | 100% | 100% | 100% | 100% | 100% | 100% | 0.80% / 1.1% / 0.08% |
| 16 | 72% | 97% | 97% | 100% | 100% | 0% | 0.11% / 0.18% / 0 |
| 18 | 53% | 97% | 56% | 97% | 100% | 0% | 0.035% / 0.043% / 0 |

- SA matches the exact optimum on all 720 instances, including 24–80 variables, where the soft QUBO's win over RANSAC is largest.
- Mean wall time per instance:
  - exact MILP 81 ms;
  - adaptive RANSAC 581 ms;
  - SA 0.19 s;
  - simulated QAOA 23 s;
  - simulated digitized anneal 8 s.
- Figure: `paper/figures/fig_soft_quantum.pdf`.

**How to say it (honest version):**
1. "At the pre-registered 2048 shots, gate-model solvers did not reliably reach the soft optimum at 16–18 qubits, and tied RANSAC."
2. "Re-sampling the same circuits at 8192 shots, they matched the exact optimum and beat RANSAC, while random sampling with the same post-processing did not. The quantum sampler, not the post-processing, carries the result."
3. "The shot budget needed grows quickly with size: the per-shot optimum rate falls by about 10× per 4 qubits."
4. "Simulated annealing, the classical analogue of a quantum annealer, reaches the optimum at every size up to 80 variables. This motivates annealing hardware for clinical-size instances."

**Noise leg** (`results/soft_quantum/noise_summary.json`, `paper/figures/fig_soft_noise.pdf`):
- Setup: FakeMarrakesh (IBM Heron r2) noise model; test patients, outlier rate 0.4, seed 0; 12 instances at 8 qubits and 24 at 12 qubits; 2000 shots.
- Per-shot optimum rate, ideal → noisy (random floor in brackets):

| Solver (2-qubit gates at 8 q / 12 q) | 8 qubits [random 0.30%] | 12 qubits [random 0.05%] |
|---|---|---|
| QAOA p = 1 (80 / 213) | 0.02% → 0.07% | 0.056% → 0.031% |
| Digitized anneal p = 2 (173 / 502) | 1.43% → 1.40% | 0.20% → 0.11% |
| Digitized anneal, deep (430 / 1313) | 4.65% → 2.15% | 0.66% → 0.16% |

- Best shot = optimum under noise:
  - deep anneal: 100% of instances at 8 q, 96% at 12 q;
  - shallow anneal: 100% at 8 q, 79% at 12 q;
  - QAOA p = 1: 50% at 8 q, 46% at 12 q.
- How to read it:
  - Under Heron noise, both annealing schedules stay above the random floor at 8 and 12 qubits.
  - The deep schedule loses about 4× at 12 qubits, against about 2× for the shallow one, so the gap narrows as circuits get deeper.
  - QAOA p = 1 is at or **below** random. Its optimised state concentrates on near-optimal but wrong bitstrings, and noise pushes it back toward uniform, which here slightly helps at 8 qubits.
  - Same pattern as the clique-QUBO hardware study: the annealing schedule is the right gate-model choice; one-layer QAOA is not.

**Calibration patients** (seen before the test run, for transparency):
- B1: digitized anneal +0.023 (equivalent); QAOA +0.044 [0.021, 0.071].
- B3: SA − RANSAC-adaptive −0.036 [−0.077, −0.005].

## Original benchmark (max-clique QUBO, Nov 2026; all 22 patients, 264 instances)
Source: `results/benchmark/summary.json`.
- Held-out TRE:
  - uncorrected 5.36 mm, naive 5.57 mm (±0.63);
  - RANSAC 2.02 (±0.08);
  - exact clique 2.19 (±0.15);
  - SA 2.19;
  - digitized anneal 2.19;
  - QAOA 2.17.
- Paired:
  - exact − naive −3.38 mm (±0.58);
  - QAOA − exact −0.02 (±0.06);
  - digitized anneal − exact 0.00 (±0.004);
  - exact − RANSAC +0.175 (±0.121). This is the gap Amendment A closed.
- Per-shot optimum probability: SA 0.78, QAOA about 0.07% (stated in the README). Use the `by_qubits` field if you need per-size values.
- Classical exact max clique timing: median 0.29 ms (16 nodes) to 39 ms (160 nodes, 40 landmarks).
- Hardware threshold (`revisit_trigger`, Heron median 2-qubit error 0.33%):
  - QAOA p = 1 at 12 qubits has 179 two-qubit gates; 55% of runs are error-free now; 50% needs ε ≤ 0.39%.
  - At 24 qubits: 909 gates; 5% error-free; needs ε ≤ 0.076%.
  - At 30 qubits: 1793 gates; 0.3% error-free; needs ε ≤ 0.039%.

## IBM hardware (Nov 8 2026; max-clique QUBO)
Source: `results/hardware/analysis.json`.
- Run: ibm_fez (Heron r2); 48 runs = 24 circuits × {raw, DD + twirling}; 2 patient instances × sizes 6, 8, 10, 12 qubits × 3 schedules.
- Hardware reached **83%** of the noise model's consistent-shot rate and **6.0×** random guessing.
- In **42 of 48** runs the best shot was the exact optimum, giving the same map error as exact (2.21 mm; best possible 2.20 mm; uncorrected 12.61 mm).
- DD + twirling reached **85%** of raw, so it did not help. The two jobs ran about 3 h apart, so calibration drift is a confound.

Consistent-shot rate by schedule:

| Schedule | Ideal | Noise model | ibm_fez raw | ibm_fez DD+tw | Random |
|---|---|---|---|---|---|
| QAOA p = 1 | 0.520 | 0.442 | 0.388 | 0.368 | 0.085 |
| Anneal p = 2 | 0.677 | 0.526 | 0.433 | 0.414 | 0.085 |
| Anneal deep | 0.761 | 0.428 | 0.370 | 0.290 | 0.085 |

- Job IDs: `dbnuils4148s7391lgkg` (DD+twirling), `dbnvsu8qtr0c73adohg0` (raw).
- Figure: `paper/figures/fig_hardware.pdf`.

## Confidence map (optional, one paragraph at most)
Source: `results/confidence/summary.json`.
- Hide-one alarm with a threshold of 3 mm, chosen on calibration patients. On test patients it:
  - catches 66% of bad maps (205 of 311);
  - leaves 84% of good maps alone.
- Spearman ρ between estimated and real error: 0.41.
- Median real error is 1.34 mm where spread is under 1 mm, and 3.49 mm where it is over 5 mm.
- The quantum alternative answers add nothing here. Don't pitch this as quantum.

## Novelty (from the 2026-12-15 literature check)
No published work applies QUBO, QAOA or annealing to MRI↔ultrasound registration, brain-shift correction, or landmark outlier rejection in medical imaging.

The closest work:
- **Chrisochoides et al. 2023:** quantum *edge detection* in a brain-shift pipeline, simulator only, fidelity lost beyond 5 qubits, no QUBO, no hardware.
- **Quantum robust fitting:** Chin 2020, Doan 2022, Yang 2024 (IonQ). Generic vision data only.
- **Annealer model fitting and correspondence:** Pandey 2025, Golyanik 2020. Non-medical.
- **Classical max-clique registration:** TEASER (Yang 2021).

Claim it as "first, to our knowledge".
