# A06 – Evidence pack for writing Research.pdf

**This is a working document for the two of us. It is not part of the submission.**

- The template asks for the report "in your own words". The guidelines grade "student-owned design" and "independent research decisions and their justification".
- This file therefore lists the facts, numbers, file paths and open decisions per template section. It contains no prose to paste.
- Every number below can be traced to a file under `A06_26i-7815_26i-7827/Results/` (paths relative to that folder) or to a test.
- **Before using a number, re-run** `python run_experiments.py --only <ID>`, or open the CSV, and check the number yourself.

---

## 0. Title, IDs
- **Project:** A06.
- **Group:**
  - Muhammad Usaid Javaid (26i-7815);
  - Syed Muhammad Rayyan (26i-7827).
- **Refined title: YOUR DECISION.** It should name:
  - the stop-time objective (finish/makespan, not residual at a fixed deadline);
  - budgeted dirty-rate uncertainty;
  - online (observation-based) allocation.

---

## 1. Background and initial direction

**Mechanism to explain:**
- pre-copy live migration: iterative rounds, then stop-and-copy;
- dirty pages, the writable working set (WWS), downtime;
- why concurrent migrations share one link.

**The assigned brief.** Allocate the shared bandwidth B among VMs whose dirty rates are uncertain, with a guarantee.

**Worked scenario (recommended).** The hand case in `Simulation/tests/test_stopping.py::test_brief_style_case_by_hand`:
- VM A: M=5, W=1, d∈[0,2], θ=1;
- VM B: M=3, W=1, d∈[0,1], θ=0;
- B=2 pages per step, T=4, Γ=1;
- the online optimum is 4; every fixed plan gives 5.
- **Explain it yourselves, step by step.** It is the clearest single picture of why observing progress helps. The defence may ask you to redo it on paper.

**Also from the brief.** The fixed-horizon examples in `tests/test_hand_cases.py`:
- equal 4/4 split → residuals (11,9), (10,6), (9,3), (8,1);
- 6/2 split → residuals (9,11), (6,10), (3,9), (3,8).

---

## 2. Literature and problem refinement

**Source:** `../Literature_Notes.md`, §1–§5 (per-paper notes, comparison table, gap).

**Closest work.** Distinguish direct overlap from background:

| Paper | Venue and details | Relation to our work |
|---|---|---|
| GeoMig | conference: IC2EW 2016; journal: Cerroni & Esposito, IEEE TCC 6(4):1096–1109, 2018 | Closest. Known constant dirty rate, uncapped D·T, no re-allocation. **Sec. 2 of the journal version names our direction as future work.** Quote it exactly from your own reading. |
| VMbuddies | Liu & He, TPDS 26(4), 2015 | Point-estimates dirty rates over a window and equalizes projected outcomes. No worst-case guarantee. |
| COMMA | Zheng et al., VEE '14, pp. 153–164 | Gives each VM bandwidth equal to its estimated maximal dirty rate. Coordinates finish times. |
| Ayoub et al. | JOCN 9(3), 2017 | Inter-DC routing and bandwidth assignment. Related background. |
| Sun et al. | TSC 11(2):279–291, 2018 | Different problem. **Abstract only:** say so. |
| Singh & Singh | FGCS 130, 2022 | Partial overlap, static rates. **Model section not verified: we had no access.** Say so, or get access through the library and read it. |
| Singh & Singh | SIMPAT 2021 | Optimization with compression. |

**How the problem changed.** This is the core of §2→§3 and must be your own argument:
1. **P1 (box uncertainty).** Online = open-loop = clairvoyant(d_max), in both formulations. Observation has no worst-case value. Evidence: X2 (200/200 instances), plus the monotonicity argument.
2. **Fixed-horizon residual is degenerate.**
   - Every reasonable policy hits the DB VM's d_max in the last step.
   - X3: adapting helped in 0/280 (instance, Γ) cases.
   - The motivating evidence is in `raw/X3`, the figure `x3_value_of_adaptation.png` and the X5 table (all policies tie under the budget at the stop-and-copy residual).
3. **Reformulation: the controller stops each VM when its residual ≤ θ.** Objective: worst-case makespan under a burst budget Γ. X3S shows that observation now helps:

   | Γ | 0 | 1 | 2 | 3 | 4 | box |
   |---|---|---|---|---|---|---|
   | instances where online beats open-loop (of 100) | 0 | 14 | 11 | 2 | 1 | 0 |

   - Sum of completion times: 0/600.
   - In 19 of the 28 helped cases, open-loop misses the deadline cap while online meets it.
   - Source: `raw/X3S/stop_time_minimax.csv`, `figures/x3s_value_of_observation.png`.

- **Documenting the reformulation:** guidelines §3 ask you to "document why the changes were made", and p. 5 asks you to record "any change in the research scope". Explain why you moved to the stop-time formulation. Guidelines p. 1, §3 and p. 10 recommend *discussing* substantial scope changes with the instructor, but they don't require approval. If you did discuss it, you may mention that.

---

## 3. Consolidated problem

**Elements to state, in your own words:**
- **Gap:** no published method allocates concurrent pre-copy bandwidth online, with re-allocation, against bounded and budgeted dirty-rate uncertainty, with a worst-case finish-time objective and a WWS cap.
- **Objective:** worst-case makespan (stop time of the last VM).
- **Scope:** count-based model, discrete steps, a single shared link, budgeted uncertainty.

**Propositions and hypotheses.** Formulate them yourselves. Candidates the evidence supports:

| Candidate | Status |
|---|---|
| P1: under box uncertainty, observation has no worst-case value (both formulations) | Proof sketch exists: the state is monotone in δ, so always-d_max is a worst case for every plan. Write it up formally. |
| P2: under a budget, observation can strictly help; the gap is largest at small Γ relative to the slack and vanishes at Γ = 0 and in the box case | Empirical (X3S). The hand case is a constructive proof of "strictly". |
| H1: a one-step rule using the remaining-budget bound comes close to the online optimum | Empirical (X4). |
| H2: at scale it beats estimate-driven and proportional baselines on worst-case makespan | Empirical (X5S, X7, X9). |

---

## 4. Contribution

**Rule:** RCF v2 in `Simulation/policies/ours.py`. The docstring has the steps, the reasons and the evidence.

**You must be able to explain each part without notes:**
1. G, the upper bound on the remaining budget, and why it is conservative: the budget is charged on the chosen δ, but we observe the realized dirtying, which the WWS cap can lower.
2. finish_need, and why binary search is valid (monotone in b).
3. τ (robust standalone time).
4. The all-can-finish packing step.
5. The priority order:
   - closed-last;
   - commit;
   - τ;
   - hostage;
   - tie-breaks.
6. The useful-pages pass.

**Design history.** Honest reporting is required. The negative steps are evidence too:

| Step | What happened | Evidence |
|---|---|---|
| Candidates on tiny instances | equal 244/300; longest-first 266; finish-packing 274; robust longest-first 282 | Prototype runs, design seeds 2 and 7 |
| Hostage and sticky tie-breaks | Fixed the hand case: 5 → 4 | |
| X4 instance 387 | Two mistakes found. Useful-pages pass adopted. "Force" rule rejected: −9 to −13 per 300. | `../Project_Plan.md` |
| v1 → v2 | v1 lost to proportional at calibrated scale. Cause: v1 kept all VMs open, re-sending 152k pages vs proportional's 101k. Fix: closed-last + commit, with the hostage exception. Pure commit fails the hand case. | `../Project_Plan.md` |

**Held-out protocol.**
- Design seeds: 2, 7, 11, the calibrated scenario, and X4's seed 2024.
- Retired held-out seeds:
  - 99: used once as an accept/reject check;
  - 777: v1's held-out set.
- v2's held-out seed is 31415, chosen after the freeze and run once.

**What was adopted vs developed.**
- **Adopted:**
  - the count model idea (pre-copy literature);
  - budgeted uncertainty (Bertsimas & Sim style; cite it if you use the name);
  - the baselines' ideas (VMbuddies, COMMA).
- **Developed:**
  - the stop-time minimax formulation;
  - the exact solvers;
  - RCF;
  - the stop-aware adversaries.

**Formal results. DECIDED:** prove P1 and P2 (§3). State the rule's performance (H1/H2) as a conjecture with evidence. No lower bound, and no optimality claim for the rule.
- **P1 (box: observation has no worst-case value).** Prove it in the stop-time model, using the definitions the code uses (`solvers/stopping.py`):
  - In a fixed plan, a stopped VM's share is wasted, not redistributed (line 98). So under a fixed plan the VMs evolve independently, and per-VM monotonicity is enough.
  - Lemma to prove: for one VM with fixed per-step bandwidth, a larger δ never lowers the residual. Check that this holds under the WWS cap and the transfer order. `tests/test_solvers.py` has the sketch to start from.
  - Then: always-d_max is a worst case for every fixed plan. Against always-d_max an online policy learns nothing, so online ≥ open-loop; and online ≤ open-loop always.
  - Evidence: X2, 200/200; `tests/test_stopping.py`.
- **P2 (budget: observation can strictly help).** Existence proof using the hand case in `tests/test_stopping.py::test_brief_style_case_by_hand`:
  - online = 4 (give the strategy);
  - every fixed plan = 5 (argue that any plan commits the one page of slack in advance and the adversary hits the other VM; if the case analysis gets long, cite the exhaustive enumeration as computer-assisted and say what it enumerates).
  - Supporting evidence: X3S, where adapting helps in 28 cases.
- **Conjecture (rule performance).** Report:
  - within 1 step of the online optimum in 799/800 tiny instances, with the 1 instance 2 steps off (instance 387);
  - optimal in 114/127 held-out instances where the optimum finishes;
  - best worst-case makespan at calibrated scale (X5S, X7, X9), where the worst case is a heuristic lower bound.

### 4a. Where RCF is and is not optimal (X4, both sets)
- **Count instances where the optimum finishes.** In 525/800 X4 instances the online optimum itself is "unfinished" (T+1). A policy that also fails matches it trivially, so the all-instance counts look closer than they are.

  | Set | Instances where the optimum finishes | RCF optimal | Best baseline (VMbuddies-like) | proportional | static_robust |
  |---|---|---|---|---|---|
  | held out (31415) | 127 | **114 (90%)** | 65 (51%) | 57 | 19 |
  | design (2024) | 148 | 132 | 94 | 72 | 23 |

- **No clean subclass where RCF is always optimal.** By number of VMs, Γ and wws_order, every cell has misses:
  - 2 VMs: 75/78 to 92/95 across the cells;
  - 3 VMs: 38/41 to 53/54.

  By hostage count at t=0:

  | Hostages at t=0 | 0 | 1 | 2 | 3 |
  |---|---|---|---|---|
  | RCF optimal | 20/23 | 161/170 | 442/457 | 148/150 |

- **So a "RCF is optimal when …" theorem is not supported by an obvious condition.** Realistic proof targets:
  - P1, formally;
  - the hand case, as a constructive proof that observation strictly helps under a budget;
  - a single-VM statement, e.g. that the full-link rule is optimal for n=1 (simple, but proves the mechanics);
  - a lower bound on any policy's makespan: the first copy plus the unavoidable re-sends (not pursued, by decision).

  Check any conjecture with `policy_worst_stop` vs `online_stop` before trying to prove it.

---

## 5. Model and validation

**Model:**
- **State per VM:** unsent U and dirty D.
- **Step order:** allocate → transfer (unsent first, then dirty) → dirtying.
- **Dirtying:** counts distinct sent-and-clean WWS pages, so D ≤ W.
- **Stop rule:** residual ≤ θ at the start of a step; the VM is then frozen and its bandwidth freed. Unfinished VMs are charged T+1.

**Validation evidence:**

| Check | Result | Source |
|---|---|---|
| Count model vs independent page-level simulator | 29,923 steps, 0 mismatches | X1, `raw/X1` |
| Pruned exact solver vs brute force | Agree on random instances, both objectives | `tests/test_stopping.py::CrossCheck` |
| Hand-solved cases | Single VM makespan 3; brief examples; WWS-last case | `tests/test_hand_cases.py`, `tests/test_stopping.py` |
| Policy legality and replay agreement | Exact worst-case sequence replayed through the simulator gives the same value | `tests/test_ours.py` |
| Heuristic adversaries | Brute-force check of block_cost; never exceed a policy's exact worst case | `tests/test_stop_adversaries.py` |
| Invariants and edge cases | – | `tests/test_model.py` |

- 43 tests pass. Log: `Results/test_logs/test_log.txt`.

**Baselines and why:**
- equal;
- proportional (to observed dirtying);
- static_robust: a constant split against d_max. **Weak:** it is not work-conserving. Say so, and don't lean on it.
- vmbuddies_like and comma_like: simplified re-implementations of the papers' allocation ideas. **The simplifications are listed in the docstring of `policies/literature.py`. Report them.**

---

## 6. Methodology

**Two evidence types:**
- **Exact, tiny instances** (X3S, X4): the true worst case via exhaustive minimax.
- **Heuristic, calibrated scale** (X5S–X9): worst over a fixed adversary set (front_load, blocker, last_blocker, end_burst, late_burst), which is a **lower bound on the true worst case**. Random adversary: 30 paired seeds, mean ± 95% CI.

**Calibration:** `Simulation/configs/x5_calibrated.json`, with a source for each value.

| Parameter | Value | Source |
|---|---|---|
| Link | B = 8192 pages/s (256 Mbit/s) | COMMA §4.6 |
| Memory | 1 GB per VM | COMMA Table 4 |
| WWS | 63 / 96 / 502 MB | VMbuddies Table 2 |
| d_max | 2 / 2 / 15 MB/s | COMMA Table 4 |
| d_min | 25% of d_max | **ASSUMPTION** |
| θ | 2457 pages (300 ms) | **ASSUMPTION** |
| Γ | fraction of the maximum total excess | **ASSUMPTION** |
| Horizon | 150 s | **ASSUMPTION** |

- X9 varies the assumed values.

**Software:** Python 3.13.5, standard library only (matplotlib 3.10.0 for figures), Windows 11. `meta.json` in each `raw/<ID>/` records the config and environment.

---

## 7. Results

The numbers are from `experiments_log.txt` and the CSVs.

### X4: exact, tiny instances

**Held-out set (seed 31415):**

| Policy | At the optimum (of 400) | Where the optimum finishes (of 127) | Notes |
|---|---|---|---|
| **RCF** | **387** | **114** | 12 one step off, 1 two steps off; mean gap 0.035; beats the best fixed plan in 25/260 two-VM instances |
| VMbuddies-like | 338 | 65 | |
| COMMA-like | 336 | 63 | |
| equal | 334 | 61 | |
| proportional | 330 | 57 | |
| static_robust | 292 | 19 | |

- **Lead with the "where the optimum finishes" column.** See §4a.

**Design-informed set (seed 2024):** RCF 384/400.

- Source: `raw/X4/policies_vs_optimum.csv`, `figures/x4_policies_vs_optimum.png`.

### X5S: calibrated, worst makespan over adversaries (s)

| Γ | 0 | 2% | 5% | 10% | 20% | box |
|---|---|---|---|---|---|---|
| **RCF** | **101** | **103** | **107** | **113** | **124** | 151 |
| proportional | 105 | 107 | 110 | 116 | 127 | 151 |
| VMbuddies-like | 112 | 119 | 130 | 148 | 151 | 151 |
| equal | 112 | 119 | 130 | 148 | 151 | 151 |
| COMMA-like | 112 | 119 | 130 | 149 | 151 | 151 |
| static_robust | 151 | 151 | 151 | 151 | 151 | 151 |

- **Strongest adversary:** Blocker, for every policy whenever Γ > 0.
- **Box:** 151 (unfinished) for all, because the DB VM's d_max of 3840 exceeds θ. **Explain why this is a model property, not a policy failure.**
- **Lower bound at Γ = 0:** the first copy alone takes 786432/8192 = 96 s. RCF re-sends 40,960 pages (5 s).
- **Paired, random adversary** (RCF − proportional): −3.2 to −8.2 s, with 95% CI at most ±0.31 s. RCF − others: −8 to −26 s. Source: `raw/X5S/paired_differences.csv`.
- Figures: `x5s_calibrated_worst_makespan.png`, `x5s_random_boxplots.png`.

### X6: a quiet VM starts bursting (Γ 10%)
- **Burst on db starting at 0–30 s:** RCF 109–110 (nominal 101); proportional 112; VMbuddies-like 120.
- **Burst starting at ≥ 45 s:** RCF is back to 101. Proportional peaks at 114 for a start at 45 s.
- **Burst on web:** small effects (±2 s).
- **Interpret honestly:** the estimate-driven baselines degrade by about 8 s, RCF by up to 9 s. RCF's advantage comes from its lower nominal makespan, not from estimation robustness. **State this.**
- Source: `raw/X6`, `figures/x6_wrong_estimates.png`.

### X7: failure regimes
- **Ratio:** worst makespan divided by the first-copy time.
- **More VMs:** RCF stays at about 1.10–1.12 from n=3 to 24.
  - Equal and COMMA-like leave a VM unfinished from n=12.
  - VMbuddies-like goes from 1.40 to 1.81 at n=24.
- **Load ρ = Σd_max/B:**
  - ρ = 3.8 (40 Mbit/s): **every policy fails** (cap reached). Report this as the failure regime.
  - ρ = 0.95: RCF 1.21 vs proportional 1.27.
  - ρ = 0.148 (1 Gbit/s): RCF 1.12; equal 1.79. Re-sends dominate relative to the short copy.
- Source: `raw/X7`, `figures/x7_failure_regimes.png`.

### X8: overhead (mean ms per decision)

| n VMs | 3 | 100 | 1000 |
|---|---|---|---|
| RCF | 0.21 | 6.2 | 67 |
| proportional | 0.008 | 0.13 | 1.15 |
| VMbuddies-like | 9 | – | – |

- VMbuddies-like reaches 113 ms per decision at n=30.
- **Exact solver:** about 0.87 s for the whole game at n=3, T=6, and exponential growth.
- **Timings vary between machines and runs:** report them as indicative only.

### X9: sensitivity
RCF has the best (or tied best) worst makespan in every row:
- θ: 150 / 300 / 600 ms;
- wws_order: first / last;
- d_min: 10 / 25 / 50% of d_max;
- Γ: 5% / 10%.

- At θ=150 ms and Γ=10%, all policies fail (151).
- With wws_order=last, RCF ties with proportional.
- Source: `raw/X9/sensitivity.csv`.

### Contradictory or inconclusive evidence (the template requires this)
- **RCF is not optimal:**
  - 13/400 held-out instances miss the optimum; 13/127 where the optimum finishes;
  - X4 instance 387 is a known miss (needs lookahead);
  - v2 is slightly worse than v1 on seed 2024 (384 vs 387).
- **X6 does not support** "RCF is more robust to wrong estimates". It supports "RCF has the lower makespan in every row".
- **At scale, the worst cases are heuristic lower bounds**, not true worst cases.
- **Value of observation at scale:** shown exactly only on tiny instances (X3S, X4). No fixed-plan replay at scale.

---

## 8. Conclusions and limitations
- **Answer the question with the right qualifiers:**
  - "exact on tiny instances";
  - "against these adversaries";
  - "in this count model".
- **Limitations:**
  - no real hypervisor;
  - residual pages and model seconds, not real downtime;
  - single link;
  - integer steps;
  - dirtying only on sent WWS pages;
  - an assumed θ and d_min;
  - no compression or deduplication;
  - the bound is not proved.
- **Further work:**
  - lookahead (the instance-387 move);
  - a proved bound;
  - multi-link / WAN;
  - validation against real traces.

## 9. References, reproducibility, contributions, AI
- **References:** verify every DOI and page range yourselves.
- **Reproducibility:** point to `README.md`; every table above has its path.
- **Contributions per member: YOU WRITE THIS.**
- **AI assistance, to be stated honestly.** Source: the log in `../Literature_Notes.md` §10.
  - Claude (Claude Code) wrote:
    - most of the simulator, solvers, tests and experiment code;
    - the policy prototypes;
    - the RCF design iterations.
  - Claude in Chrome extracted paper content.
  - List the checks you performed. "We re-ran all tests and experiments" only counts if you did, and the same goes for "we re-derived the hand case by hand" and "we read the cited sections".

---

## Defence preparation (both of us, each question)
1. Walk through one model step on the hand case, including where the WWS cap binds.
2. Why is P1 true? Sketch the monotonicity argument.
3. Why is the fixed-horizon residual degenerate? Why does stopping at θ fix it?
4. What is G? Why is it an upper bound, and when is it loose?
5. Explain each RCF rule with an example where removing it hurts:
   - hostage: the hand case;
   - commit / closed-last: the calibrated re-send count;
   - useful-pages: instance 387 at t=3.
6. Why was the "force" rule rejected?
7. What does the held-out protocol protect against? Why were seeds 99 and 777 retired?
8. Why is the worst case at scale only a lower bound? Which adversary is strongest, and why?
9. Why does every policy fail under box uncertainty in the calibrated scenario?
10. **Live tasks:** change θ (or Γ) in `configs/x5_calibrated.json` and rerun `--only X5S`; run a single test; change a VM's d_max and predict the effect before running.
