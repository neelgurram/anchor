# Anchor: paper plan

Goal: publish Anchor as a peer-reviewed paper, with Neel Gurram as first author, and aim as high as the evidence allows.

## 1. What the paper can honestly claim today

| Claim | Evidence | Status |
|---|---|---|
| Brain-shift landmark-match selection can be written as a max-weight-clique QUBO | `qubo.py`, CHARTER.md | Done |
| The consistency step fixes bad matching on real neurosurgical data | 264 paired RESECT instances: naive 5.57 mm → exact clique 2.19 mm held-out TRE | Done |
| QAOA / digitized anneal reach the exact optimum's accuracy in simulation | QAOA 2.17 mm, paired diff −0.02 ± 0.06 mm | Done |
| It runs on real quantum hardware | 48 runs on IBM ibm_fez; best shot = exact optimum in 42/48 | Done, but a small sample |
| The soft QUBO beats adaptive RANSAC | −0.078 mm [−0.136, −0.034], 720 held-out instances, pre-registered (Amendment A) | Done |
| Quantum / annealing solvers reach the soft optimum | SA: all 720. QAOA / digitized anneal: tie RANSAC at 2048 shots; match exact and beat RANSAC (−0.026 mm) at 8192 shots (Amendment B) | Done 2026-12-15 |
| A hide-one confidence map flags bad corrections | 66% of bad maps caught, 84% of good maps left alone (held-out patients) | Done |

**What a reviewer will attack:**
1. **No quantum advantage.** Exact classical max clique solves every instance in milliseconds.
2. ~~RANSAC beats the clique formulation by 0.17 ± 0.12 mm.~~ Fixed: the soft QUBO now beats adaptive RANSAC (Amendment A).
3. **Candidate matches are simulated** around real expert landmarks. There is no real ultrasound feature matcher.
4. **Hardware sample is small:** two instances, four sizes, one device, one night. Raw vs DD is confounded by drift.
5. **Instances are small** (≤ 24 variables). A clinical case is 50–200 candidates.

Today's results support a solid conference paper. A high-impact journal needs gaps 2, 3 and 5 closed.

## 2. Venue ladder

| Tier | Venue | Deadline | Fit |
|---|---|---|---|
| Now | **arXiv preprint** | Any time | Timestamps the work and is citable. Post alongside any submission. |
| Fast | **IEEE QSys 2027** (Dallas–Fort Worth, May 24–27 2027) | **Dec 20 2026** per EasyChair/trackers; confirm on the official site | 10 pages including references, IEEE template, double-blind, IEEE Xplore. Notification is about Feb 8 2027, in time for science fair and applications. Today's results are enough. |
| Strong | **IEEE Quantum Week (QCE) 2027** | Not posted. 2025 and 2026 were late March / mid-April | The main applied-quantum conference. Submit the upgraded version (§3). |
| Strong | ECCV/CVPR **QCVML workshop** (quantum computer vision) | Check qcvml.github.io | The exact community doing quantum correspondence and registration. |
| Journal | IEEE Transactions on Quantum Engineering · Quantum Machine Intelligence · EPJ Quantum Technology | Rolling | Extended version with the §3 upgrades (a journal extension needs substantial new content). |
| Clinical journal | Int. J. Computer Assisted Radiology and Surgery (IJCARS) | Rolling | Only once real ultrasound matches (§3 item 2) replace simulated ones. |

Not realistic with this work: Nature, Science, PRX Quantum, npj Quantum Information, IEEE TMI, Medical Image Analysis. Those need a new algorithm, a demonstrated advantage, or a clinical-grade method.

## 3. Upgrades, ranked by how much they lift the paper

1. **DONE 2026-12-10: RANSAC gap closed, and RANSAC beaten** (CHARTER.md Amendment A).
   - The soft-consistency QUBO beats adaptive RANSAC by 0.078 mm [−0.136, −0.034] on held-out patients; it was pre-registered.
   - The original plan below (higher-order HUBO terms) was not needed: graded pairwise penalties plus displacement coherence did it, and the QUBO stays quadratic.

   Original plan: **Close the RANSAC gap with higher-order consistency.**
   - Add triplet or rigid-fit terms: HUBO, quadratized to QUBO.
   - If the formulation beats RANSAC on the same 264 instances, the paper has a new method result, not just a mapping.
   - This is the largest scientific upgrade, and it is pure code.
2. **DONE 2026-12-16: real ultrasound matches (Amendment C).** Soft QUBO beats adaptive RANSAC on held-out patients with real block-matching candidates: −0.50 mm [−0.83, −0.23].

   Original plan: **Real ultrasound matches instead of simulated decoys.**
   - RESECT ships the intra-op ultrasound volumes.
   - Detect and describe 3D keypoints in the MRI and US volumes, and build the candidate list from real descriptor matches.
   - This removes reviewer objection 3 and opens clinical venues.
3. **Clinical-scale instances on D-Wave Advantage2 at FAU** (contact: Robert Loredo, FAU Center for Quantum Technologies).
   - 50–200 variables, which gate hardware cannot reach.
   - Would give the first annealer run of a neurosurgical registration problem at realistic size, compared head-to-head with IBM gate-model results.
4. **A proper hardware study.**
   - More instances.
   - Raw and DD+twirling interleaved in one session, to remove the drift confound.
   - Report error bars.
5b. **DONE 2026-12-16: stronger baselines (Amendment E).** Soft beats RANSAC, MAGSAC++ and max clique by 1.1–1.7 mm on 26 test patients; the scaling prediction failed.

5. **DONE 2026-12-16: second dataset (BITE, Amendment D).** Soft beats RANSAC (−0.40 mm [−0.74, −0.12]); the matcher does not transfer, so no method beats "no correction" there. ReMIND has no MRI–US landmarks.

   Original: **A second dataset** (BITE or ReMIND) to show the method generalizes beyond RESECT.

## 4. Related work to cite (verify each before citing)

- Golyanik & Theobalt, "A Quantum Computational Approach to Correspondence Problems on Point Sets," CVPR 2020 (arXiv:1912.12296).
- Doan et al., "A Hybrid Quantum-Classical Algorithm for Robust Fitting," CVPR 2022.
- Outlier-robust multi-model fitting on quantum annealers (arXiv:2504.13836, 2025).
- D-Wave max-clique QUBO formulations (arXiv:1801.08649).
- Max-clique algorithm review: classical, AI and quantum (arXiv:2403.09742).
- Yang, Shi & Carlone, TEASER++ (max-clique inlier selection for registration, IEEE T-RO 2020). Classical counterpart.
- Chrisochoides et al., "Comparison of physics-based deformable registration methods for image-guided neurosurgery," Front. Digit. Health 2023 (PMC10740151). Brain shift, mentions quantum computing.
- Physics-based non-rigid brain-shift registration and quantum (arXiv:2309.03336).
- Xiao et al., the RESECT dataset (Medical Physics 2017).
- Fischler & Bolles, RANSAC (1981). Farhi et al., QAOA (2014).

**Novelty check:** no prior quantum work on ultrasound–MRI brain-shift match selection was found. Re-check on arXiv and Google Scholar before submitting.

**Possible senior collaborator:** the Chrisochoides group (Old Dominion University) works on brain-shift registration and has written about quantum computing for it. A senior co-author raises both acceptance odds and credibility.

## 5. Paper outline (QSys version, 10 pages)

1. **Introduction.** Brain shift; why trusting matches matters; contributions (list 3–4, each tied to a number).
2. **Related work.** Quantum correspondence and robust fitting, max-clique registration, brain-shift correction.
3. **Problem formulation.** Consistency graph, tolerance rule, weights, QUBO and penalty.
4. **Methods.** Solvers: naive, RANSAC, exact, SA, QAOA (CVaR, linear ramp), digitized anneal. TPS warp. Hide-one confidence map.
5. **Experimental setup.** RESECT (22 patients), simulated candidate matches (stated plainly), the pre-registered charter, metrics.
6. **Results.** TRE table, paired differences, per-shot optimum rates, noise study, IBM hardware, confidence-map validation.
7. **Discussion.** No advantage at this size; the RANSAC gap and why it happens (pairwise vs rigid consistency); the hardware threshold (`revisit_trigger`); path to clinical scale.
8. **Limitations and conclusion.**

Strengths to lead with: a **pre-registered benchmark charter** (rare in quantum application papers), held-out patients, paired statistics, and negative results reported openly.

## 6. Timeline

| When | Step |
|---|---|
| Dec 15 | DONE: Amendment B run; manuscript kit in `paper/` (skeleton, refs, numbers, methods facts, figures, checklist). |
| Dec 15–18 | Neel writes the full draft in Overleaf from `paper/`. Intro and discussion in his own words. |
| Dec 18 | One outside read (Dr. Krill for clarity; Loredo if he has time). |
| Dec 19 | Fix, anonymize, check page count (10 pages incl. references), submit on EasyChair. Make the repo private until Feb 8. |
| Feb 8 2027 | Decision. If accepted: de-anonymize, make the repo public, post to arXiv with the IEEE notice. |
| Jan–Mar 2027 | Upgrades 1, 3, 4 (higher-order QUBO, D-Wave at FAU, hardware study). |
| ~Apr 2027 | Submit the upgraded version to QCE 2027, or as a journal extension. |
