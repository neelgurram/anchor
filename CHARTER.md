# Benchmark charter (written before any quantum run)

Fixed on 2026-11-05, before any QAOA, digitized-anneal, IBM or D-Wave result was looked at. Changes after this date are listed at the bottom, each with its reason.

| Field | Entry |
|---|---|
| **Problem, in one sentence** | During brain surgery, decide which ultrasound-to-MRI landmark matches the navigation system should trust when it corrects the map for brain shift. |
| **Problem type** | Optimization: maximum-weight clique on a consistency graph, written as a QUBO. |
| **Who has it** | Neurosurgeons and surgical-navigation vendors. Patients carry the risk: a stale or wrongly corrected map can lead to cutting the wrong tissue. |
| **Current method** | Feature matching followed by robust fitting (RANSAC-style outlier rejection), or simply trusting the matcher's top match. |
| **Classical baseline and metric** | Baselines: naive top-match, RANSAC rigid fit, exact maximum clique (networkx), simulated annealing. Headline metric: **target registration error (TRE) on held-out expert landmarks, in mm**. Solver metrics: approximation ratio, P(optimal), P(feasible), wall time, QPU time, transpiled 2-qubit depth. |
| **Instance sizes** | 22 RESECT patients. n_used ∈ {4, 6, 8, 10, 12} matched landmarks × k = 2 candidates each gives 8–24 binary variables (qubits). Outlier rate ∈ {0, 0.2, 0.4}. 5 seeds. |
| **Fixed parameters** | Consistency tolerance \|d_MRI − d_US\| ≤ 2.5 mm + 0.03·d_MRI. Chosen from the RESECT landmark geometry alone: the classical exact solution reaches 0.99 inlier precision and 0.94 recall. It is a property of the problem, not of any solver. Weights w = 1 + 0.05·score. Penalty P = 2·max(w). |
| **Success criteria for the prototype** | (1) The pipeline lowers held-out TRE vs no correction on real patients. (2) The consistency step beats naive matching when outliers are present. (3) Every quantum solver returns valid selections whose TRE is reported next to the classical optimum. (4) Simulator vs noise-model vs hardware comparison for the IBM runs. |
| **What we build** | The full pipeline (data → matches → graph → QUBO → solvers → warp → error), a live web demo with a 3D brain, a benchmark harness, and a small set of hardware runs. |
| **What we do not build** | A real ultrasound feature detector (matches are simulated around real expert landmarks). Patient-specific brain meshes (display uses a template brain). Anything clinical. |
| **What we will not claim** | Any quantum speedup or advantage. Exact classical maximum clique solves these sizes in milliseconds. |
| **Evidence that would stop the work** | If the consistency step did not beat naive matching on real data, the problem would not be worth solving with any solver, classical or quantum. Checked: it does (5.5 mm → 2.0 mm mean TRE at 30% outliers, n_used = 8). |

## Changes after the charter date

Each change applies identically to every solver. None changes which solver wins.

| Date | Change | Reason |
|---|---|---|
| 2026-11-05 | Thin-plate-spline warp now uses smoothing = 100 (was 0, exact interpolation). | With exact interpolation, one wrong match bent the surface by up to 148 mm. Measured at n_used = 8 with 30% outliers across 22 patients × 3 seeds (`summary.json → smoothing_check`), smoothing 0 → 100 moved TRE: naive 5.45 → 5.10 mm, exact max clique 2.02 → 1.87 mm, oracle 1.69 → 1.57 mm. Every method improves and the ranking is unchanged. Chosen on the classical solvers before the quantum benchmark. |
| 2026-11-05 | QAOA settings set to p = 3, CVaR α = 0.5, starting from a linear-ramp schedule (Δ = 1.0). First tried: p = 2, α = 0.25. | The first settings were tuning choices, not fixed in the charter. They were weak on 16-qubit instances, and the final ones are standard published defaults (CVaR-QAOA, linear-ramp start). The benchmark reports the final settings for every instance. |
| 2026-11-05 | Added a confidence map and alarm (`confidence.py`), after the benchmark. | New output, not a change to any solver or metric. The rule (hide each trusted match, predict it from the others; alarm if the mean miss exceeds a threshold or fewer than 5 matches are trusted) was written before the validation sweep. The threshold was then chosen on even-numbered patients only (it came out at 3 mm, the same as the "bad map" line) and tested on odd-numbered patients. A worst-miss variant was compared on the calibration patients only and gave the same test accuracy, so the pre-written mean rule was kept. |
| 2026-11-05 | The 3D view caps on-screen movement at 30 mm after the ×2 exaggeration. | Display only. Metrics are computed on the uncapped warp in patient space. The UI states the cap. |

## Amendment A: soft-consistency QUBO vs RANSAC (pre-registered 2026-12-10, before any test-patient run)

**Why:** on the original benchmark, RANSAC beat exact max clique by 0.17 ± 0.12 mm. A diagnosis on the existing runs (no new formulation involved) showed the gap is **recall, not precision**:
- exact clique keeps 95.2% of true matches, RANSAC 99.4%;
- precision is 0.988 vs 0.995;
- the hard pairwise rule drops a true match whenever one of its distances stretches past tolerance.

**Design was done on calibration patients only (even case numbers).** All exploration used those 10 patients. No odd-numbered patient was run with any new formulation before this amendment was committed.

**Formulation (fixed):** E(x) = −Σ wᵢxᵢ + Σ_{i<j} cᵢⱼxᵢxⱼ, with w unchanged (1 + 0.05·score), P = 2·max(w).
- Distance violation v = |d_MRI − d_US| / (2.5 + 0.03·d_MRI). This is the original tolerance, unchanged.
- Displacement violation u = ‖Δᵢ − Δⱼ‖ / (3.0 + 0.065·d_MRI), with Δ = US − MRI. The tolerance is the 95th-percentile line of true-pair displacement differences on calibration patients. That was measured from expert landmarks plus the simulator's 0.5 mm jitter only, with no decoys and no solver.
- For each violation z ∈ {v, u}, the pair is charged: 0 if z ≤ 1, then γ·(z − 1) if z ≤ 2, then P. Here γ = 0.5. Same-landmark pairs are always charged P.
- Variants reported: **soft** (distance only) and **soft+disp** (both). Each is solved exactly (MILP, scipy/HiGHS).
- These are ordinary QUBOs, so every quantum solver can run them unchanged. A hard clique cannot express graded penalties, which is the point.

**Baselines:**
- exact max clique (original);
- RANSAC (500 iterations, original);
- **RANSAC-adaptive:** iterations N = ⌈log 0.01 / log(1 − k⁻³)⌉, i.e. 99% confidence of drawing one all-inlier 3-sample when 1 in k candidates is true. This is the fair, standard RANSAC budget. Without it, RANSAC collapses at large k for budget reasons alone.

**Test sweep (odd case numbers, 12 patients):**
- k ∈ {2, 3, 5, 10} candidates per landmark;
- outlier rate ∈ {0.2, 0.4};
- n_used ∈ {4, 6, 8}, with {6, 8} only for k ≥ 5;
- seeds {0, 1, 2}.

**Endpoints:**
- **Primary:** paired held-out TRE difference **soft+disp − RANSAC-adaptive**, pooled over all test instances, with a 95% bootstrap CI.
  - "Beats RANSAC" if the CI's upper end is below 0.
  - "Ties" if the CI spans 0.
  - "Loses" if the lower end is above 0.
- **Secondary:** the same difference broken down by k; soft vs exact clique; recall and precision; the oracle (true matches only) as the ceiling.
- Every result is reported whatever it shows.
- *Correction, 2026-12-10:* the split was first written as 11 and 11 patients. It is 10 calibration (even) and 12 test (odd) of the 22 RESECT cases. The rule (even vs odd) is unchanged.

### Result of Amendment A (2026-12-10, test patients)

Run with `python scripts/run_soft.py`. Files: `results/soft/test_summary.json`, `results/soft/test_runs.csv`.

**Primary endpoint: soft+disp beats RANSAC-adaptive.**
- Paired held-out TRE difference **−0.078 mm**, 95% CI [−0.136, −0.034] over 720 instances.
- Patient-clustered bootstrap: CI [−0.146, −0.029].
- Better on average for 10 of 12 test patients.

| Mean held-out TRE (mm) | naive | exact clique | RANSAC | RANSAC-adaptive | soft | **soft+disp** | oracle |
|---|---|---|---|---|---|---|---|
| All test instances | 8.85 | 2.23 | 2.44 | 2.17 | 2.16 | **2.09** | 1.91 |
| Gap to oracle | 6.94 | 0.32 | 0.53 | 0.26 | 0.26 | **0.18** | 0 |
| Recall of true matches | 0.71 | 0.96 | 0.92 | 0.98 | 0.99 | **0.99** | 1 |

By k, soft+disp minus RANSAC-adaptive:

| k | Difference | 95% CI | Verdict |
|---|---|---|---|
| 2 | −0.006 | [−0.022, 0.007] | ties |
| 3 | −0.035 | [−0.063, −0.011] | beats |
| 5 | −0.191 | [−0.436, −0.030] | beats |
| 10 | −0.138 | [−0.273, −0.021] | beats |

With the old fixed 500-iteration budget, RANSAC falls to 3.55 mm at k = 10.

**Calibration patients** (where the design was chosen, shown for transparency): −0.036 mm, CI [−0.076, −0.003]. The effect is larger on the held-out test patients, so overfitting to the calibration patients does not explain it.

**What this does and does not show:**
- Soft+disp closes about 30% of RANSAC-adaptive's remaining gap to the oracle.
- It is still a simulated-matcher study: candidates are generated around real expert landmarks.
- Wins are largest when each landmark has many candidates, as a real descriptor matcher produces. That is also where QUBOs get large: k = 10 with 8 landmarks gives 80 variables.

## Amendment B: sampling and quantum solvers on the soft QUBO (pre-registered 2026-12-15, before any test-patient run)

**Why:** Amendment A solved the soft+disp QUBO exactly with a classical MILP. Every quantum result so far (QAOA, digitized anneal, IBM hardware) was on the original max-clique QUBO. This amendment asks whether the solvers a quantum computer runs reach the soft QUBO's optimum, and whether the map they produce keeps the win over RANSAC.

**Settings are the original charter's, unchanged.** Nothing was tuned for this amendment. The calibration patients (even case numbers) were run first only to check the pipeline end to end.

**Solvers:**
- **QAOA:** p = 3, CVaR α = 0.5, COBYLA (maxiter 80, rhobeg 0.2), starting from linear-ramp angles with Δ = 1.0, 2048 shots, ideal statevector simulator.
- **Digitized anneal (LR-QAOA):** fixed linear ramp. (p, Δ) is chosen from p ∈ {3, 5, 8} and Δ ∈ {0.4, 0.7, 1.0, 1.3} by lowest mean energy on the simulator. This uses energy only, never labels. 2048 shots.
- **SA:** dwave-samplers, 200 reads.
- **Random floor:** 2048 uniform random bitstrings.

**Selection rule (all samplers):**
1. Take the lowest-energy shot.
2. Apply greedy single-bit descent on the same QUBO until no flip lowers the energy.

This is the soft-QUBO counterpart of the clique solvers' repair step. The raw shot (step 1 only) is also reported. **Random + descent is the control:** if it matches the quantum solvers, the descent did the work, and the paper says so.

**Scoring a selection the warp cannot fit.** A raw shot can select points the thin-plate spline cannot fit (for example, coplanar points). The first calibration run crashed on one such shot. Rule, fixed before the test run: score that selection with a translation-only warp (the mean displacement of the selected matches), and count it as "degenerate" in the results.

**Instances:** the Amendment A test sweep, unchanged (12 odd-numbered patients, 720 instances, 8–80 variables).
- QAOA and digitized anneal run on every instance with ≤ 18 qubits. That is k = 2 (all n_used) and k = 3 with n_used ∈ {4, 6}: 360 instances. Statevector simulation limits the size.
- SA and the random floor run on all 720.

**Endpoints** (paired held-out TRE, 95% bootstrap CI; a patient-clustered CI is reported alongside):
- **B1 (equivalence):** QAOA − exact soft+disp, and digitized anneal − exact soft+disp, on the 360 gate instances. "Matches the exact optimum" if the CI lies inside ±0.05 mm.
- **B2:** QAOA − RANSAC-adaptive, and digitized anneal − RANSAC-adaptive, on the same 360. Beats / ties / loses, as in Amendment A.
  - *Stated in advance:* on these small instances (k ≤ 3), Amendment A's exact effect was small (k = 2 tie, k = 3 −0.035 mm). B2 may therefore tie even if B1 holds.
- **B3:** SA − RANSAC-adaptive on all 720.

**Secondary:**
- the random + descent control;
- raw-shot TRE (no descent);
- by size: the share of instances whose best shot is the exact optimum, and the per-shot optimum rate;
- exact soft+disp − RANSAC-adaptive restricted to the 360 gate instances, for context.

**Noise leg (descriptive, no hypothesis test):**
- Instances: test patients, outlier rate 0.4, seed 0, (k, n_used) ∈ {(2, 4), (2, 6), (3, 4)}, i.e. 8 and 12 qubits; 36 instances.
- Schedules: QAOA p = 1, anneal p = 2, and anneal deep (best of p = 3 or 5). Each is fixed on the ideal simulator, then run unchanged on the IBM Heron noise model (FakeMarrakesh).
- Reported: per-shot optimum rate (ideal vs noisy vs random), best-shot-optimal rate, and TRE raw and after descent.

**Interpretation rule, fixed now:** a quantum solver contributes beyond post-processing only where its per-shot optimum rate is above the random floor at the same size. Every result is reported whatever it shows.

**Calibration run (even patients, 600 instances, 300 gate instances), shown for transparency.** These results were seen before this amendment was committed. No setting was changed because of them.
- SA matched the exact soft optimum on all 600 instances.
- The gate solvers' best shot was the exact optimum:
  - on every instance at 8–12 qubits;
  - at 16 / 18 qubits, QAOA 78% / 63% of instances and digitized anneal 98% / 70%.
- The per-shot optimum rate at 18 qubits was about 0.05%. At 2048 shots that means roughly one optimal shot per run.
- B1 on calibration: digitized anneal was equivalent to the exact optimum (+0.023 mm); QAOA was not (+0.044 mm, CI [0.021, 0.071]).
- Random + descent was 0.65 mm worse than exact, so the descent alone does not explain the gate solvers' results.

**One secondary added because of this (not a change to the primary):** the same tuned circuits, with no re-optimisation, are also re-sampled at 8192 shots (random floor too). This gives B1/B2 at 8192 shots. The primary endpoints stay at the charter's 2048 shots.

### Result of Amendment B (2026-12-15, test patients)

Run with `python scripts/run_soft_quantum.py`. Files: `results/soft_quantum/test_summary.json`, `test_runs.csv`. 720 instances; 360 gate instances.

**Primary endpoints (2048 shots):**

| Endpoint | Difference (mm) | 95% CI | Verdict |
|---|---|---|---|
| B1 QAOA − exact soft | +0.050 | [0.010, 0.108] | **not shown equivalent** (±0.05 margin) |
| B1 digitized anneal − exact soft | +0.041 | [0.016, 0.070] | **not shown equivalent** |
| B2 QAOA − RANSAC-adaptive | +0.024 | [−0.021, 0.084] | ties |
| B2 digitized anneal − RANSAC-adaptive | +0.014 | [−0.017, 0.048] | ties |
| **B3 SA − RANSAC-adaptive (all 720)** | **−0.078** | **[−0.133, −0.035]** | **beats** (patient-clustered [−0.142, −0.028]; 10 of 12 patients) |

- SA reached the exact soft optimum on all 720 instances, up to 80 variables.
- The gate solvers matched the exact selection on 348 of 360 instances. The 12 misses are all at 16–18 qubits, where the best shot was the optimum for:
  - QAOA: 72% (16 q) and 53% (18 q) of instances;
  - digitized anneal: 97% and 56%.
- Per-shot optimum rate at 18 qubits: QAOA 0.035%, digitized anneal 0.043%, random 0 (none in 2048 shots). The gate solvers are above the random floor at every size.

**Secondary:**

| Comparison | Difference (mm) | 95% CI | Verdict |
|---|---|---|---|
| QAOA, 8192 shots − exact soft | +0.001 | [−0.004, 0.006] | equivalent |
| Digitized anneal, 8192 shots − exact soft | 0.000 | [0, 0] | equivalent (identical on all 360) |
| **QAOA, 8192 shots − RANSAC-adaptive** | **−0.026** | **[−0.043, −0.009]** | **beats** |
| **Digitized anneal, 8192 shots − RANSAC-adaptive** | **−0.027** | **[−0.043, −0.011]** | **beats** |
| Exact soft − RANSAC-adaptive, gate subset | −0.027 | [−0.043, −0.011] | beats |
| Random + descent, 2048 shots − exact soft | +0.467 | [0.257, 0.687] | — |
| Random + descent, 8192 shots − exact soft | +0.104 | [0.050, 0.166] | — |
| QAOA raw shot (no descent) − exact soft | +0.097 | [0.045, 0.163] | — |
| Digitized anneal raw shot − exact soft | +0.047 | [0.014, 0.085] | — |

**What this shows:**
- At the pre-registered 2048 shots, gate-model QAOA and digitized anneal do **not** reliably reach the soft optimum at 16–18 qubits, so they only tie RANSAC there. This is the primary result, and it is reported as such.
- Re-sampling the same circuits at 8192 shots fixes it: both then match the exact optimum and beat adaptive RANSAC on the gate-size instances. Random bitstrings with the same cleanup and 8192 shots do not (+0.10 mm). The quantum sampler is doing the work, not the descent.
- The number of shots needed grows quickly with size: the per-shot optimum rate falls about 10× from 12 to 16 qubits.
- SA, the classical counterpart of a quantum annealer, reaches the optimum at every size up to 80 variables. There it carries the full win over RANSAC.
- Noise leg (Heron noise model, 8 and 12 qubits, `results/soft_quantum/noise_summary.json`): both digitized-anneal schedules stay above the random floor under noise; the deep one drops about 4× at 12 qubits. QAOA p = 1 sits at or below the random floor, ideal or noisy.
- Nothing here is a quantum speed-up. The exact MILP takes 81 ms and adaptive RANSAC 581 ms per instance. The simulated QAOA takes 23 s and the digitized anneal 8 s.

Run with `python scripts/run_soft_quantum.py` (and `--calib`) and `python scripts/run_soft_noise.py`.

## Amendment C: real ultrasound–MRI matches (stage 1 pre-registered 2026-12-16, before any real-match run)

**Why:** every result so far uses simulated candidate matches (the true match plus decoys). Amendment C asks whether the soft QUBO still beats adaptive RANSAC when the candidates come from real image features.

**Data:**
- RESECT NIfTI volumes, pre-resection ultrasound plus T1 and FLAIR MRI, from the official archive (DOI 10.11582/2017.00004, CC BY 4.0).
- Every file was checked against the archive's MD5 checksum.
- The volumes are not in git; `scripts/fetch_resect_volumes.sh` re-fetches them.

**How candidates are built:**
1. Keypoints are detected automatically in the MRI, inside the ultrasound field of view.
2. Each MRI keypoint is matched by image descriptor to its top-k ultrasound keypoints. The search is limited to a window around the same world position, because RESECT's MRI and ultrasound already share the navigation frame.
3. **The expert landmarks are never used to build or select candidates.** All of them are held out and used only to score TRE.

**Two-stage pre-registration:**
- **Stage 1 (this text)** fixes:
  - the split: calibration = even case numbers, test = odd, as in A and B;
  - the endpoints and the statistics.
- **Design happens on calibration patients only:** the detector, the descriptor, the search window, and any change to Amendment A's tolerances.
- **Stage 2** is a separate commit that freezes every matcher setting **before any odd-numbered patient is run**. A change to Amendment A's tolerances is allowed only if calibration shows the simulated values do not fit real keypoint error. Any such change is stated in that commit.

**Instances:** per test patient:
- N ∈ {6, 8, 12} MRI keypoints, using the most distinctive ones in the field of view;
- k ∈ {2, 3, 5} candidates per keypoint;
- 3 random keypoint subsets (seeds 0–2) per (N, k) cell.

This gives 27 instances per patient and 324 in all.

**Endpoints (test patients):**
- **C1, primary:** exact soft QUBO (MILP) − adaptive RANSAC, TRE on all expert landmarks.
  - Paired. 95% CI from a bootstrap clustered by patient, because there are only 12 patients.
  - Verdict: "beats" if the upper CI bound < 0; "ties" if the CI contains 0; "loses" if the lower bound > 0.
- **C2:** the same comparison per k.
- **C3:** SA − exact soft (equivalence, ±0.05 mm), so the annealing result carries over to real matches.
- **Secondary:** no correction (navigation alignment only), naive top-1 match, and the patients-better count.

**Design log (calibration patients only, 2026-12-16).** No odd-numbered patient has been loaded by the matcher.
- **Keypoints chosen by MRI structure:** the best candidate was right for about 26% of keypoints, against 34% for "assume no motion". At the expert landmarks themselves, the same descriptor was right 70% of the time. So the descriptor works, but corner-style detectors pick points ultrasound does not show.
  - Requiring structure in both scans did not help.
  - Detecting in the ultrasound instead did not help.
- **Block matching on a regular 8 mm grid** (the standard ultrasound–MRI approach), ranked by MIND texture and then by a best-vs-runner-up ratio test: the best candidate was right for 62–65% of keypoints, against 32–37% for no motion. This is the design carried forward.
- Calibration end to end (255 instances; 15 skipped because the patient had too few keypoints with 5 candidates). Mean TRE: uncorrected 4.74, naive 4.21, RANSAC-adaptive 3.74, soft QUBO 3.36, SA 3.36 mm.
  - C1: −0.38 mm, patient-clustered CI [−0.77, −0.05], soft better for 7 of 10 patients.
  - C2: k = 2 +0.16 [0.01, 0.32] (loses); k = 3 −0.62 [−1.42, 0.03] (ties); k = 5 −0.74 [−1.34, −0.27] (beats).
  - C3: SA identical to exact on all 255 instances.
- A bug found here was fixed before the freeze. MIND_SIGMA had been read once at import, so sweeps that "changed" it used 1.0. 1.0 is the value kept.

**Stage 2: settings frozen (2026-12-16, before any odd-numbered patient is run).** The test run uses the code in the commit that adds this paragraph, unchanged:
- `backend/anchor/realmatch.py`, `scripts/run_realmatch.py`, and Amendment A's soft QUBO (`soft.py`), RANSAC and solvers as they were.
- Matcher settings: grid 1.0 mm; MRI sequence FLAIR; MIND sigma 1.0; field-of-view erosion 6 mm; block-matching grid 8 mm, ranked by texture (top 60), then by ratio test (top 20); search ±12 mm; patch ±8 mm; candidates ≥ 3 mm apart.
- Amendment A's tolerances are unchanged (2.5 mm + 3% and 3.0 mm + 6.5%).
- Instances: N ∈ {6, 8, 12} × k ∈ {2, 3, 5} × seeds 0–2. An instance is skipped only if the patient has too few keypoints with k candidates; skips are counted.
- Verdicts use the patient-clustered 95% CI.
- Command: `python scripts/run_realmatch.py`, which runs the odd-numbered patients only.

**Stated in advance:**
- Real descriptor matches may often miss the correct match in the top k. If so, both methods can fail together and C1 may tie.
- Whatever C1 shows is reported, including a tie or a loss.

### Result of Amendment C (2026-12-16, test patients, real matches)

Run with `python scripts/run_realmatch.py` on the frozen code (8991e73). Files: `results/realmatch/test_summary.json`, `test_runs.csv`. 288 instances on 12 patients; 36 skipped (too few keypoints with k candidates). Runtime 44 s.

| Method | Mean TRE (mm) |
|---|---|
| No correction | 5.74 |
| Naive top-1 | 4.21 |
| Adaptive RANSAC | 3.25 |
| **Soft QUBO (exact)** | **2.75** |
| SA on the soft QUBO | 2.75 |

| Endpoint | Difference (mm) | Patient-clustered 95% CI | Verdict |
|---|---|---|---|
| **C1 soft − RANSAC-adaptive** | **−0.50** | **[−0.83, −0.23]** | **beats**; 9 of 12 patients; 64 better / 41 worse / 183 same |
| C2, k = 2 | −0.29 | [−0.64, −0.02] | beats |
| C2, k = 3 | −0.36 | [−0.60, −0.15] | beats |
| C2, k = 5 | −1.02 | [−2.33, −0.17] | beats |
| C3 SA − exact soft | 0.00 | [0, 0] | equivalent (identical on all 288) |
| Soft − no correction | −2.99 | [−4.83, −1.19] | beats |
| RANSAC − no correction | −2.49 | [−4.35, −0.69] | beats |

- **Robustness:** leaving out any one patient, C1 stays below zero. The worst case, without Case25, is −0.40 [−0.68, −0.16].
- **Proxy match quality (diagnostics only):** the soft QUBO keeps slightly more matches (6.7 vs 6.5 per instance) with slightly higher proxy precision (0.75 vs 0.73).
- **Where correction hurts:** in Case1 and Case7 the brain barely moved (1.8 mm). There both methods are worse than no correction: Case1 soft 4.25 vs RANSAC 5.01; Case7 2.07 vs 2.07. A real system would need a "don't update" rule; the confidence alarm in `confidence.py` is the candidate.
- **Calibration vs test:** the test effect (−0.50) is a little larger than calibration (−0.38). At k = 2, calibration lost (+0.16) but test won (−0.29), so the per-k pattern is not stable across the two splits. Only the pooled C1 is claimed as robust.


## Amendment D: external test on BITE (pre-registered 2026-12-16, before the BITE archive was unpacked or any BITE file was read)

**Why:** Amendment C was designed and tested on one hospital's data (RESECT, Trondheim). A journal will ask whether the result carries over to another site, scanner and team. ReMIND was checked first. It has no MRI–ultrasound landmark pairs, so TRE cannot be scored on it, and it was dropped.

**Data:** BITE Group 2 (Mercier et al., Med Phys 2012; Montreal Neurological Institute):
- 14 patients with pre-operative MRI (gadolinium T1) and pre-resection 3D ultrasound, both in MNI Talairach-like space through a rigid transform, so millimetres are preserved;
- expert homologous landmarks from 2 experts, plus a third expert for the first 6 patients.

Scoring uses the combined file `NN_all.tag`, with every landmark held out.

**Rule: pure external test, no tuning on BITE.**
- All 14 patients are test patients.
- The Amendment C stage-2 code and settings (8991e73) are used unchanged, with one forced exception: the MRI sequence is T1, because BITE has no FLAIR. On RESECT calibration, T1 matched worse than FLAIR, so a tie is a real possibility.
- If a file cannot be read, or a patient has too few keypoints, that patient or instance is skipped and counted. No setting is changed to rescue it.

**Instances:** as in C. N ∈ {6, 8, 12} × k ∈ {2, 3, 5} × seeds 0–2, so 27 per patient and 378 in all.

**Endpoints (patient-clustered 95% CI, as in C):**
- **D1, primary:** exact soft QUBO − adaptive RANSAC, TRE on all landmarks.
- **D2:** the same per k.
- **D3:** SA − exact soft (equivalence, ±0.05 mm).
- **Secondary:** no correction, naive, and the patients-better count.

**Stated in advance:** with 14 patients the CI will be wide. A same-direction effect whose CI includes 0 is reported as "ties, same direction", not as a win.

### Result of Amendment D (2026-12-16, BITE, all 14 patients, run once)

Run with `python scripts/run_bite.py` on the frozen Amendment C code; readers in d012f94. Files: `results/bite/test_summary.json`, `test_runs.csv`. 375 instances; 3 skipped (BITE12, too few keypoints); no patient failed.
- Four MRIs (patients 4, 7, 8, 9) were MINC2. `h5py` was installed so that all 14 could be read, before the run. The volume and landmark geometry was checked on every patient before matching, and no result was seen before the run.

| Method | Mean TRE (mm) |
|---|---|
| No correction | 4.18 |
| Naive top-1 | 10.54 |
| Adaptive RANSAC | 5.74 |
| **Soft QUBO** | **5.33** |
| SA on the soft QUBO | 5.33 (identical on all 375) |

| Endpoint | Difference (mm) | Patient-clustered 95% CI | Verdict |
|---|---|---|---|
| **D1 soft − RANSAC-adaptive** | **−0.40** | **[−0.74, −0.12]** | **beats**; 10 of 14 patients; 95 better / 75 worse / 205 same |
| D2, k = 2 | −0.09 | [−0.46, 0.23] | ties |
| D2, k = 3 | −0.22 | [−0.59, 0.15] | ties |
| D2, k = 5 | −0.92 | [−1.71, −0.28] | beats |
| D3 SA − exact soft | 0.00 | [0, 0] | equivalent |
| Soft − no correction | +1.15 | [−0.20, 2.56] | ties |
| RANSAC − no correction | +1.56 | [0.25, 3.03] | **loses** |
| Naive − no correction | +6.36 | [2.54, 11.10] | loses |

**What this shows:**
- **The comparison carries over to a second site.** Soft QUBO beats adaptive RANSAC on BITE as on RESECT, and stays below zero when any one patient is left out (worst −0.30 [−0.59, −0.06]).
- **The matcher does not carry over.** It was frozen on RESECT FLAIR and is run here on T1, with a different ultrasound system and Talairach-resampled images. Its best candidate was right for only 43% of keypoints (61% on RESECT). With these matches, every correction is worse than no correction on average: RANSAC significantly, the soft QUBO not significantly.
- So on BITE the soft QUBO's advantage is **robustness to a bad matcher** (less harm), not a better map. The paper must say this plainly. A matcher designed for T1 and this ultrasound system, plus a "don't update" rule, are the obvious next steps. Neither was tried, because Amendment D forbids tuning on BITE.

## Amendment E: harder problems and stronger baselines (stage 1 pre-registered 2026-12-16, before any Amendment E comparison run)

**Why:** C and D show that the soft QUBO beats adaptive RANSAC, and that the gap was largest at the most candidates per keypoint (k = 5). A journal reviewer will ask two things:
- does the advantage grow as the matching gets more ambiguous?
- does it hold against the strongest robust methods, not only plain RANSAC?

**Prediction, stated before any run:** the soft QUBO beats adaptive RANSAC, MAGSAC++ and maximum clique, and its gap over RANSAC is larger at k = 10 than at k = 5. Whatever happens is reported.

**New code (none of it touches the C/D results; with the new settings off, the matcher output on RESECT is bit-identical):**
- `backend/anchor/solvers/robust.py`:
  - **MAGSAC++** (Barath et al., CVPR 2020), written from the paper for the same rigid model and 3-sample budget as adaptive RANSAC. It scores by the marginalised MAGSAC++ loss, then refines with σ-consensus++ (10 IRLS steps). OpenCV has no 3-D rigid version.
  - **Maximum-weight clique** on the distance-consistency graph, solved exactly by MILP. This is the inlier-selection step of TEASER++ (Yang et al., T-RO 2021) and the hard version of our QUBO. It was checked equal to the existing exact enumerator on calibration instances.
- `realmatch.CAND_PAD`: the matcher keeps its local minima first, unchanged and in the same order, then pads up to k with the lowest-cost positions more than 3 mm from every chosen one. The frozen matcher yields only about 2–5 local minima per keypoint, so k = 8–10 is impossible without this.
- `KP_POOL = 30` (was 20). The ratio-ranked pool is a superset, needed for N = 20.

**Design log (calibration patients only, `scripts/realmatch_e_survey.py`, proxy truth):**
- Hit@k (the true match among the k candidates):
  - ranks 1–12: 0.69 at k = 5, 0.73 at k = 10;
  - ranks 13–20: 0.59 at k = 5, 0.62 at k = 10;
  - ranks 21–30: 0.49 at k = 5, 0.54 at k = 10.
- So doubling k adds about 4 points of recall and about twice as many wrong candidates. Larger k is a genuinely harder, more ambiguous problem.
- Timing on Case2 at N = 20, k = 10: RANSAC 1.4 s, MAGSAC++ 1.2 s, max-clique MILP 15 s, soft MILP 14 s.

**Data:**
- **Calibration:** RESECT even-numbered cases only.
- **Test:** RESECT odd-numbered cases (12) plus BITE Group 2 (14), so 26 patients.
- **Disclosure:** these test patients were used in C and D at N ≤ 12, k ≤ 5, with a 20-keypoint pool. The sizes, padding, pool and two baselines here have never been run on them.
- BITE uses T1 MRI and the Amendment D readers.

**Instances:** N ∈ {12, 16, 20} × k ∈ {5, 8, 10} × seeds 0–2, so 27 per patient and 702 in all. Instances the matcher cannot fill are skipped and counted.

**Methods and their one tuned knob each (chosen on calibration only):**

| Method | Knob | Grid (default in bold) |
|---|---|---|
| Adaptive RANSAC | inlier threshold × | 0.75, **1**, 1.5, 2 |
| MAGSAC++ | outer threshold × | 0.75, **1**, 1.5, 2 |
| Max-weight clique | consistency tolerance × | 0.75, **1**, 1.5, 2 |
| Soft QUBO (exact MILP) | match-score weight α in w = 1 + α·score | **0.05**, 0.25, 0.5, 1.0 |

- **Abstain rule, same for every method:** if a method keeps fewer than m_min matches, the map is left uncorrected. m_min ∈ {**0** (off), 3, 4, 5, 6} is chosen per method on calibration.
- **Selection rule:** for each method, take the knob and m_min with the lowest mean TRE over all calibration instances. A tie goes to the default.
- **Stage 2:** the chosen values and the code commit are written here and committed before the test run. The test is then run once.
- The untuned (default) version of every method is also reported, as a secondary.
- SA and the quantum samplers are not part of E. At up to 200 variables they are outside the gate-simulator range, and B already covers them.

**Endpoints (tuned vs tuned; TRE on all expert landmarks; patient-clustered bootstrap over the 26 test patients; Bonferroni over E1–E4, so 98.75% CIs):**
- **E1:** soft − adaptive RANSAC.
- **E2:** soft − MAGSAC++.
- **E3:** soft − max-weight clique.
- **E4, scaling:** (soft − RANSAC at k = 10) − (soft − RANSAC at k = 5). Below 0 means the gap grows with ambiguity.

The verdict is "beats" if the whole CI is below 0, "loses" if above 0, otherwise "ties". As in D, a same-direction CI that includes 0 is "ties, same direction", not a win.

**Secondary:**
- each endpoint per dataset (RESECT, BITE), per k and per N;
- untuned versions;
- every method vs no correction;
- abstention rates and wall time.

**Stage 2 freeze (2026-12-16, after calibration, before any test-patient run).** Code at fa85964; `results/amendment_e/frozen.json`. Calibration covered 270 instances, none skipped; mean TRE uncorrected 4.82 mm.

| Method | Chosen knob | m_min | Calib. TRE tuned | Calib. TRE default |
|---|---|---|---|---|
| Adaptive RANSAC | threshold × 1.5 | 0 (off) | 3.49 | 3.59 |
| MAGSAC++ | threshold × 1.5 | 6 | 3.51 | 4.11 |
| Max-weight clique | tolerance × 1.5 | 0 (off) | 3.40 | 3.77 |
| Soft QUBO | α = 1.0 | 0 (off) | 2.97 | 3.28 |

- Soft's α = 1.0 lies at the edge of the pre-registered grid; the grid is not extended.
- The test is run once, with `--test`, which refuses to overwrite an existing test file.

### Result of Amendment E (2026-12-16, 26 test patients, run once)

Run with `python scripts/run_amendment_e.py --test`, then `--analyse`, on the frozen code (37f3129). Files: `results/amendment_e/test_runs.csv`, `test_summary.json`, `test_log.txt`. 702 instances, none skipped, no errors; 1594 s.

**Mean TRE (mm), tuned settings:**

| | No correction | RANSAC | MAGSAC++ | Max clique | **Soft QUBO** |
|---|---|---|---|---|---|
| All 26 patients | 4.94 | 4.76 | 4.64 | 5.27 | **3.56** |
| RESECT (12) | 5.84 | 3.21 | 3.43 | 3.30 | **2.41** |
| BITE (14) | 4.18 | 6.08 | 5.69 | 6.95 | **4.55** |

**Pre-registered endpoints (98.75% patient-clustered CI):**

| Endpoint | Difference (mm) | CI | Verdict |
|---|---|---|---|
| **E1 soft − RANSAC** | **−1.19** | **[−1.98, −0.58]** | **beats**; 26 of 26 patients; 446 better / 150 worse / 106 same |
| **E2 soft − MAGSAC++** | **−1.08** | **[−1.70, −0.57]** | **beats**; 24 of 26 patients |
| **E3 soft − max clique** | **−1.71** | **[−3.14, −0.66]** | **beats**; 24 of 26 patients |
| E4 gap at k = 10 − gap at k = 5 | +0.27 | [−0.35, 1.04] | **no clear change**; the prediction that the gap grows was **not** supported |

**Secondary (95% CIs):**
- **Each dataset on its own:** soft beats all three baselines on both datasets.
  - RESECT: −0.80 vs RANSAC, −1.02 vs MAGSAC++, −0.89 vs max clique.
  - BITE: −1.53 vs RANSAC, −1.14 vs MAGSAC++, −2.40 vs max clique.
- **Per k:** soft − RANSAC is −1.33 at k = 5, −1.19 at k = 8, −1.06 at k = 10. All beat, so the gap is large and roughly constant, not growing.
- **Per N:** −1.13 at N = 12, −1.44 at N = 16, −1.01 at N = 20. All beat.
- **Untuned versions:** soft still beats every untuned baseline: −1.34 vs RANSAC, −2.17 vs MAGSAC++, −1.65 vs max clique.
- **Against no correction (pooled):**
  - soft −1.38 [−2.84, 0.05], ties, same direction;
  - RANSAC −0.19, MAGSAC++ −0.30, max clique +0.33, all ties.
- **Against no correction per dataset (exploratory, not pre-registered):**
  - RESECT: soft −3.43 [−5.30, −1.67], beats.
  - BITE: soft +0.38 [−1.19, 2.18], ties. On BITE the soft QUBO is the only method that comes close to no correction; every baseline is 1.5–2.8 mm worse than no correction.
- **Abstain rule:** chosen only for MAGSAC++, which abstained on 7.8% of instances.
- **Mean wall time:** RANSAC 0.81 s, MAGSAC++ 0.85 s, max clique 1.71 s, soft 3.37 s.

**What this shows:**
- **The soft QUBO beats the strongest robust-matching methods,** not only plain RANSAC. That holds against MAGSAC++ and against TEASER++-style maximum clique (the hard version of our own formulation), on two hospitals' data, with every method tuned the same way on separate patients.
- **The margin is about 1 mm everywhere, but it does not grow with ambiguity.** The scaling prediction (E4) failed and is reported as failed.
- **The win comes from tuning and size together.** The extra problem size and the soft method's tuned score weight both contributed. Untuned against untuned, the gap is still −1.3 to −2.2 mm.
- **BITE still needs a site-specific matcher;** no method beats leaving the map uncorrected there.

## Amendment F, part 1: where does classical solving stop being easy? (pre-registered 2026-12-17, before the sweep)

**Why:** a quantum reviewer will ask why anyone would use a quantum solver when the exact MILP solved every Amendment E instance (up to 200 variables) in seconds. This part finds the problem size at which the best available free classical solvers stop meeting a surgical time budget. Above that size, comparing heuristic and quantum solvers is a meaningful question. If no such size appears, the paper says that, and the quantum section is framed as forward-looking.

**No accuracy claim and no test patient.** Only four calibration patients are used: Case2, Case4, Case6 and Case8, the four lowest-numbered even cases.

**Classical solvers, made as strong as is free and available:**
- **Exact MILP (HiGHS)** with `soft.solve_qubo_exact_sparse`:
  - a sparse matrix;
  - hard-penalty pairs written as x_i + x_j ≤ 1. This is exact: a pair carrying the penalty P = 2·max w is never fully selected in an optimum;
  - one "at most one per keypoint" constraint per keypoint.

  It gave the same energies as the Amendment E solver on 12 calibration instances. The original dense solver would need tens of GB above about 400 variables, so it is not used. Commercial solvers (Gurobi, CPLEX) are not used, because they need a licence. The paper says so.
- **Simulated annealing** (dwave-samplers): 100 reads, default schedule.
- **Tabu search** (dwave-samplers): 10 reads × 1 s.

**Design log (calibration, Case4, seed 0, α = 1.0):**
- Sparse MILP time: 0.04 s at 60 variables, 1–2 s at 128, 5–20 s at 200, 49–54 s at 300.
- The keypoint constraint changes the time by 5–10%.

**Sweep:**
- N ∈ {20, 30, 40, 60} keypoints × k ∈ {5, 10, 15, 20} candidates, from 100 to 1200 variables.
- Seed 0, α = 1.0 (the Amendment E frozen value).
- Keypoint pool of 60, padded candidates as in E.
- MILP time limit 300 s.

**Reported per size:**
- median and maximum MILP time;
- fraction proven optimal within 300 s;
- fraction proven optimal within the **60 s budget**;
- SA and tabu time;
- how often each method reaches the best energy found by any of them;
- mean TRE of each method's answer.

**Decision rules, stated now:**
- Exact classical solving is called **insufficient at a size** if the median MILP time is over 60 s, or if at least 25% of instances are not proven optimal within 300 s.
- The **quantum-relevant regime** is the set of sizes where exact solving is insufficient. Within it, if SA and tabu both reach the best known energy on every instance, the heuristics are already adequate and any quantum solver competes only as another heuristic. The paper says so plainly.

## Result against the charter (2026-11-05 benchmark)
- **Criteria 1 and 2 are met.** On 264 paired instances, held-out TRE goes from 5.36 mm uncorrected and 5.57 mm naive to 2.19 mm exact max clique.
- **Criterion 3 is met on the simulator.** QAOA and digitized anneal reach the same TRE as exact (paired difference −0.02 ± 0.06 mm).
- **Criterion 4 is met (2026-11-08).** The 24 noise-study circuits ran on IBM ibm_fez, raw and with DD + twirling (48 runs). Hardware reached 83% of the noise model's consistent-shot rate and 6× random. In 42 of 48 runs the best shot was the exact optimum, with the same map error as exact. Error suppression did not help (85% of raw); the jobs ran hours apart, so drift is a confound. Details: `results/hardware/analysis.json`, `results/figures/hardware.png`.
- **A finding we did not expect, and report as-is:** RANSAC (rigid-fit inlier test) beats exact max clique by 0.17 ± 0.12 mm (paired). The reason is that pairwise-distance consistency is looser than a global rigid check, so the largest consistent set sometimes admits a decoy that happens to fit. The QUBO solves its problem optimally; the problem definition is what leaves this gap. The obvious next step is adding triplet or rigid-fit terms, which turns the QUBO into a higher-order (HUBO) problem.

