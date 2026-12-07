# A06 – Project Plan
**Robust Bandwidth Allocation for Concurrent Live VM Migration**
Group: Muhammad Usaid Javaid (26i-7815), Syed Muhammad Rayyan (26i-7827)
Submission file: `A06_26i-7815_26i-7827.zip`. The deadline has not been announced, so this plan is in relative weeks; compress it once the date is known.

---

## 0. Where we are
- [x] Guidelines, brief, simulation guide and template studied
- [x] Closest work identified and read: GeoMig, VMbuddies, COMMA, Ayoub et al. (see `Literature_Notes.md`)
- [x] Gap and v0 problem statement drafted (`Literature_Notes.md` §5–6)

---

## Status update (first runs of the simulator)
- **P1 is proven and tested.** A short proof by monotonicity is in `Simulation/tests/test_solvers.py`. The exact solvers agree with it on 60 random instances in the test suite and on 30 of 30 in X2.
- **The budgeted-uncertainty hypothesis is NOT supported so far.** X3 (quick run, tiny instances) found 0 of 56 cases where adapting lowered the worst-case residual. A likely reason: the adversary can hold its budget back and burst in the last steps, after which the controller cannot react.
- **The fixed-horizon residual metric is degenerate on the calibrated scenario.** Every reasonable policy ends at max residual = 3840 pages under end_burst, which is just the DB VM's d_max dirtied in the final step. Equal share already reaches this floor.
- **Consequence:** the objective needs to change before designing `ours`. Candidate reformulations, to test with the exact solver first:
  1. **The controller chooses when to stop** (as real pre-copy does): each VM stops once its residual is at most a threshold, or at a deadline. Metric: worst-case completion time, or whether the deadline can be met. Waiting to burst at the end no longer works when the controller decides where the end is.
  2. **Dirtying with persistent phases**: the rate stays in a phase for at least k steps. Observing the phase then reveals something about the future.
  3. **Residual under a downtime budget per VM**: a different terminal objective, such as a weighted or fairness metric.
- Take this to the instructor together with the scope. This kind of narrowing is what guidelines §3 asks for.

### Reformulation 1 tested: the controller chooses when to stop (X3S, `solvers/stopping.py`)
Semantics: VM i stops once its residual is ≤ θ_i, so downtime is guaranteed by construction. Its bandwidth is then freed. The metric is the worst-case makespan or the worst-case sum of completion times, with T as a cap.

Results (exact solver, 100 random instances with 2 VMs and T = 4):
- **Box: 0/100.** Observation has no worst-case value. P1 carries over (same monotonicity argument; tested in `tests/test_stopping.py`).
- **Budgeted, makespan: observation strictly helps.** It helped in 14/100 instances at Γ=1, 11 at Γ=2, 2 at Γ=3, 1 at Γ=4 and 0 at Γ=0. So it helps when bursts are *scarce*, and disappears as Γ → 0 (no uncertainty) or as the budget grows towards the box.
  - In 19 of the 28 helped cases, the open-loop plan misses the cap while online meets it.
  - Every gain is 1 step: these instances are tiny.
- **Budgeted, sum of completion times: 0/600.** Observation never helped. Not yet explained; investigate before claiming anything.
- **Mechanism** (hand-verified case in `tests/test_stopping.py`): slack bandwidth must be committed in advance, and the adversary bursts on the VM that didn't get it. Online, the controller sees where the burst landed and moves the slack there. This is the brief's own example.
- **Validation:** the pruned solver agrees with brute force (no pruning) on 25 random instances for both objectives; the hand case is checked in both directions.

**Implication for `ours`:** a candidate contribution is now defined. Target the worst-case makespan under a burst budget with threshold stopping. Characterize when observation helps (small Γ relative to the slack), and design a scalable rule that reacts to where bursts land. Validate it against `online_stop` on small instances and measure it at scale.

### `ours` v1: robust critical-first (RCF), in `Simulation/policies/ours.py`

The rule runs each step over the VMs still running. G is the observed upper bound on the remaining burst budget.

1. **Finish need:** need_i is the smallest b_i that guarantees VM i stops next step even if it is hit with min(d_max, d_min + G).
2. **Robust standalone time:** τ_i is the number of steps VM i needs alone on the full link while the adversary front-loads its remaining budget onto it.
3. **All can finish:** if every running VM has a finish need and the needs fit in B, give each VM its need.
4. **Otherwise:** serve VMs in priority order, each up to its residual, so the rule is work-conserving. The priority order is:
   - larger τ;
   - hostage first: worst one-step dirt > θ_i;
   - sticky: the previous critical VM first;
   - larger d_min, then larger R − θ, then index.

**Evidence** (exact worst case via `policy_worst_stop` vs `online_stop`; tiny instances, 2–3 VMs, T=5, Γ 1–3):

| Policy | seed 2 (300) | seed 7 (300) | seed 11 (400, held out) |
|---|---|---|---|
| RCF | 286 | 293 | 382 |
| without the hostage and sticky tie-breaks | 282 | 285 | 372 |
| equal share | 244 | 257 | – |

- RCF is never more than 1 step from the optimum in any of these sets.
- **X4 result (held out; seed 2024, 400 instances):**

  | Policy | Optimal in | Mean gap | Max gap | Beats best fixed plan (2-VM) |
  |---|---|---|---|---|
  | RCF | 386/400 | 0.037 | **2** | 30 |
  | VMbuddies-like | 346 | 0.138 | – | 11 |
  | COMMA-like | 337 | – | – | 13 |
  | equal | 335 | – | – | 6 |
  | proportional | 324 | – | – | 6 |
  | static robust | 275 | – | – | 0 |
  | best fixed plan (2-VM only) | 234/268 | – | – | – |

  The "≤ 1 step" pattern does **not** hold in general: inspect the gap-2 instances before claiming any bound.

- **Instance 387 investigation:** X4's only gap-2 case. B=3, T=5, Γ=2, WWS order "last". VMs: v0 M2 W2 d[1,3]; v1 M3 W2 d[0,1]; v2 M4 W2 d[1,2]. θ = 1 for all three. Optimum 4; RCF 6. It reveals two separate mistakes:
  1. **t=0, the optimum forces a budget burn.** The optimum is (2,0,1). It sends small hostage v0's unsent pages, so v0 stops next step unless the adversary spends budget on it. RCF sends everything to v2, the VM with the largest τ. An unstarted VM costs the adversary nothing to hold. τ also counts the whole budget once per VM.
     - A "force" rule fixes the instance but loses 9–13 instances per 300 elsewhere, even when restricted to cases with two or more hostages. It is **not adopted**; this is a known limitation (the move needs lookahead).
  2. **t=3, a wasted leftover page.** A page went to v0, whose single page is re-dirtied every step (d_min = 1), instead of v1 (unsent pages).
     - **Fix adopted (useful-pages pass):** leftover pages go first only where they lower the residual under minimum dirtying.
     - Results: identical on seeds 2, 7 and 11; seed 2024 (X4) 387/400 with max gap 1; seed 99 (fresh) 383 vs 381. Instance 387 is now 5 vs 4.
     - Regression test: `tests/test_ours.py::test_x4_instance_387`.
- **X4 rerun with the fix:** RCF 387/400, mean gap 0.033, max gap 1; it beats the best fixed plan in 30/268 2-VM instances.
  - Because instance 387 informed the fix, X4 (seed 2024) is no longer fully held out.
  - Done: X4 now has a held-out set on seed 777 (below).
- **X4 now runs two sets, reported separately** (`set` column in `Results/raw/X4/policies_vs_optimum.csv`; grouped bars in `x4_policies_vs_optimum.png`):

  | Set | RCF optimal | Mean gap | Max gap | Beats best fixed plan (2-VM) | Best baseline |
  |---|---|---|---|---|---|
  | design_informed (seed 2024) | 387/400 | 0.033 | 1 | 30/268 | VMbuddies-like 346 |
  | held_out (seed 777) | **391/400** | 0.022 | 1 | 26/277 | VMbuddies-like 323 |
  | *(seed 99, superseded)* | 383/400 | 0.043 | 1 | 33/275 | equal / VMbuddies-like 330 |

  - **Held-out protocol:**
    - Seed 777 was chosen after RCF was frozen and was run exactly once.
    - It was not used anywhere before: no prototype, test or check.
    - Seed 99 is no longer the held-out set, because it served once as an accept/reject check of the useful-pages pass.
    - Seeds 2, 7 and 11 were used for design; 2024 informed the useful-pages pass.
  - Any further change to `ours.py` makes seed 777 design-informed too. Then pick a new untouched seed and record it here.
- It solves the hand-worked case (4, vs 5 for any fixed plan). This case is why the hostage tie-break was added.
- X4 (`run_experiments.py --only X4`, seed 2024, 400 instances) is the reportable version, run on instances not used for design.

**Open items:**
- A worst-case bound or proposition: at least a "≤ optimum + 1 under conditions X" claim, or a characterization of the instances where RCF is optimal.
- Measure RCF at calibrated scale, with stop-aware heuristic adversaries.
- Add an open-loop replay of RCF to measure the value of observation at scale.
- Note that the design was tuned on seeds 2 and 7; seed 11 and X4 are held out.

## 1. The key theoretical point to settle first

## 1. The key theoretical point to settle first

Our gap is to *guarantee* residual pages under **bounded** dirtying while *adapting* online. One trap must be checked before anything else.

**Hypothesis P1 (needs a proof; our own reasoning, not taken from a paper).**
- Suppose each VM's dirtying in each step is chosen independently from a box [d_min,i, d_max,i] (a *box uncertainty set*).
- Suppose also that the residual-page dynamics are **monotone**: dirtying more never leaves fewer residual pages. This still holds with the writable-working-set cap.
- Then the worst case for *every* policy is the same fixed sequence: always d_max.
- An online controller therefore learns nothing useful for the worst case. The best static split sized from d_max (Ayoub-style) is already minimax-optimal, and **observing progress has zero worst-case value**.

**Why it matters.**
- If P1 holds, "adaptive allocation under box uncertainty" cannot beat the static baseline on worst-case guarantees. A project built on it would show only a negative result.
- P1 also points to where adapting *does* help: **coupled uncertainty**, where the adversary cannot make every VM burst all the time. Example: a shared burst budget Γ, with Σ over VMs and time of (d − d_min) ≤ Γ, similar to budgeted uncertainty sets in robust optimization.
  - This matches the brief's own example, where VM 2 may burst *later*.
  - With a budget, the adversary has to choose *where* to burst. Observing where the bursts have gone tells the controller where they cannot come next, so adapting can strictly reduce the guaranteed residual.

**Proposed contribution (to confirm with the instructor):**
1. **Formal:** P1 (box uncertainty means adapting has no worst-case value), plus a characterization of when adapting helps under budgeted uncertainty: as a function of Γ, the slack B − Σ d_min, the number of VMs n, and the time horizon.
2. **Algorithmic:** an online allocation rule that minimizes the worst case reachable from the current state given the remaining budget, with a guaranteed residual bound. Its quality is checked against the exact minimax value on small instances.
3. **Empirical:** compare it with static-robust, VMbuddies-style, COMMA-style and simple baselines, using parameters calibrated from published data, and test what happens when estimates are wrong.

Also report a negative result if the gains turn out small. The guidelines explicitly accept that.

---

## 2. Model (minimum state, guidelines §4)

Discrete time t = 0 … T in unit steps (modelled time, not wall-clock). All quantities are in pages.

| Element | Definition |
|---|---|
| VM i | memory M_i, writable working set W_i ≤ M_i |
| State | U_i(t): pages never sent yet. D_i(t): pages already sent once but dirty again (always ≤ W_i) |
| Residual | R_i(t) = U_i(t) + D_i(t) |
| Controller action | integer b_i(t) ≥ 0 with Σ_i b_i(t) ≤ B, using only history up to t |
| Transfer | sends min(b_i, R_i). Policy choice to fix: send U first, then D (state it explicitly) |
| Dirtying | adversary picks δ_i(t) in the uncertainty set. New dirty pages = unique pages, capped so that D_i ≤ W_i. Pages that are already dirty or unsent add nothing |
| Stop | at horizon T (or when R_i ≤ threshold). Metric: residual R_i(T) at stop-and-copy |
| Uncertainty sets | **Box**: δ_i(t) ∈ [d_min,i, d_max,i]. **Budgeted**: box plus Σ_i Σ_t (δ_i(t) − d_min,i) ≤ Γ |
| Metrics | worst-case max_i R_i(T) and Σ_i R_i(T); on random workloads, mean, p95 and paired differences; bandwidth wasted; per-VM fairness; number of re-allocations |

**Invariants**, checked at every step: 0 ≤ D_i ≤ W_i; 0 ≤ U_i ≤ M_i; Σ b_i ≤ B; b_i ≥ 0; pages sent ≤ residual; no decision uses future dirtying (enforced by the API: the policy only receives history).

We do *not* claim real downtime. Downtime is mentioned only as a modelled quantity: residual pages ÷ link rate.

---

## 3. Independent validation (guidelines §4: "do not reuse the proposed algorithm as its only reference")

| Check | How |
|---|---|
| **Page-level reference simulator** | A separate implementation with an explicit bitmap per page. It dirties specific page IDs inside the writable working set and sends specific page IDs. On small instances it must match the count-based simulator exactly. |
| **Hand-solved cases** | The brief's example: 2 VMs, B = 8 pages/step, 12 pages each. Work through 3–4 steps by hand under equal share and under a skewed split, with fixed δ. Put the hand tables in the report. |
| **Exact minimax solver** | Game-tree search or dynamic programming over (state, remaining budget) for tiny instances (n = 2–3, T ≤ 6, small integers). Gives the true optimal online worst-case value, the best static value, and therefore the exact value of adapting. |
| **LP or solver reference** | The best static split against the d_max sequence, via SciPy `linprog` or brute force. Must agree with the minimax solver under box uncertainty (an empirical check of P1). |
| **Edge cases** | B < Σ d_min (no policy converges; report as infeasible); B exactly Σ d_max; one VM only; W_i = 0 (dirtying is harmless); Γ = 0 (deterministic case); T = 0; zero-memory VM. |
| **Proof check** | Write the P1 proof, then try to break it on random small instances with the minimax solver. Any counterexample means P1 is false: report it and revise. |

---

## 4. Policies to compare

| Policy | Information it uses | Source |
|---|---|---|
| Equal share | none | simple reference |
| Proportional to observed dirty rate | history | simple adaptive reference |
| Static robust: best fixed split against d_max | bounds | Ayoub '17, COMMA Eq. 3 |
| Predict-then-equalize (min max T_k on predicted rates, re-solved per window) | point estimate | VMbuddies Thm 1 / §3.4 |
| Max-rate allocation, re-estimated every Δ | estimated max | COMMA §3.4–3.5 |
| **Ours: budget-aware robust online** | bounds + history + remaining budget | our contribution |
| Exact minimax (small n, T only) | bounds + history | reference |
| Clairvoyant oracle (not implementable) | future dirtying | upper reference |

Fairness rule: every policy gets the same B, the same initial state and the same dirtying sequence (paired seeds), plus the information listed above and nothing more.

---

## 5. Experiments (each one tests a specific claim)

| ID | Question | What varies | Expected outcome / what would refute it |
|---|---|---|---|
| X1 Correctness | Do the simulators and solvers agree? | random small instances | 100% agreement; any mismatch is a bug |
| X2 P1 check | Under box uncertainty, is adapting worthless in the worst case? | box widths, n, T | adaptive minimax = static minimax on every instance; one counterexample refutes P1 |
| X3 Value of adapting | How much does adapting gain under budgeted uncertainty? | Γ, B − Σ d_min, n, T | gain > 0 at intermediate Γ, shrinking to 0 as Γ → 0 or Γ → full box |
| X4 Our rule vs exact | How close is our rule to optimal? | small instances | ratio to minimax; report worst instances |
| X5 Main comparison | Worst case and average across policies | calibrated workloads | ours meets its bound; estimate-driven baselines violate it when wrong |
| X6 Wrong estimates | How badly do the VMbuddies- and COMMA-style baselines degrade? | estimate error, burst timing | quantifies the cost of having no guarantee |
| X7 Failure regimes | Where does everything fail? | Σ d_max → B, many VMs, short horizon | all policies converge to the same bad value; report honestly |
| X8 Overhead | Cost of computing each decision | n up to e.g. 100–1000 | time per decision for our rule vs the minimax solver |

**Workload calibration** (cite the source):
- memory: 1 GB, i.e. 262,144 pages of 4 KB (COMMA Table 4);
- writable working set W: 63–818 MB (VMbuddies Table 2);
- maximum dirty rate: 2–15 MB/s (COMMA Table 4);
- link: 256 Mbps (COMMA), plus 40 Mbps and 1 Gbps for the sensitivity analysis.

Synthetic burst patterns cover the stress cases: alternating bursts, all VMs bursting together within the budget, and one VM bursting late.

**Statistics:** random experiments use at least 30 paired seeds per setting, report mean ± 95% CI and the paired difference against the static-robust baseline, and include box plots. Exhaustive experiments report the state space they cover. Tuning instances are kept separate from evaluation instances.

---

## 6. Repository layout (matches the submission rules)

```
A06_26i-7815_26i-7827/
├── Research.pdf
├── README.md                  # Python version, pip deps with versions, exact commands, quick mode
├── Simulation/
│   ├── run_tests.py           # all correctness checks (X1, invariants, hand cases, edge cases)
│   ├── run_experiments.py     # reproduces every figure/table; --quick flag
│   ├── model/
│   │   ├── state.py           # U, D, W, transfer, dirtying (count-based)
│   │   ├── pagelevel.py       # independent bitmap reference
│   │   └── uncertainty.py     # box and budgeted adversaries; random workloads
│   ├── policies/              # equal, proportional, static_robust, vmbuddies_like,
│   │                          # comma_like, ours, oracle
│   ├── solvers/
│   │   ├── minimax.py         # exact game-tree / DP for small instances
│   │   └── static_lp.py       # best static split (scipy)
│   ├── configs/               # one YAML/JSON per experiment, seeds included
│   └── tests/                 # unit tests called by run_tests.py
└── Results/
    ├── raw/                   # CSV/JSON per experiment + config copy + git hash
    ├── figures/               # generated only from raw/
    └── test_logs/
```

Dependencies: Python 3.13 (installed), numpy, scipy, matplotlib, pandas. Use a venv and don't include it in the ZIP. Keep the code in a git repository from day one.

---

## 7. Timeline (6 weeks; compress once the deadline is known)

| Week | Goals | Done when |
|---|---|---|
| **1** | Read the GeoMig TCC'18 journal version and Elsaid §5–9. Optionally discuss the v0 problem statement plus P1 with the instructor. Formalize the model (§2). Hand-solve the brief's example. Write the P1 proof sketch. | Scope written down; model written down; hand tables done |
| **2** | Count-based simulator, page-level reference, invariants, edge-case tests, `run_tests.py`. Minimax solver for tiny instances. | X1 passes; P1 checked on random instances (X2) |
| **3** | All baselines. Design our budget-aware robust rule and prove its guarantee. Compare it with minimax (X4). | Rule implemented; bound stated with its assumptions; X3 and X4 run |
| **4** | Calibrated workloads; X5–X8; `run_experiments.py` with a quick mode; figures generated from raw data. | All results reproducible from one command |
| **5** | Write `Research.pdf` (template §1–9). Add the hand-solved cases, proofs, figures, limitations and negative results. | Full draft reviewed by both members |
| **6** | README, reproducibility check on a clean machine, citation and DOI check, ZIP, defence rehearsal (each member explains everything and changes a parameter live). Optional: conference manuscript. | Submission ZIP built and tested |

---

## 8. Work split (both of us must be able to defend *everything*)

| Area | Lead | Reviewer |
|---|---|---|
| Simulator (count-based + page-level), invariants, `run_tests.py` | Rayyan | Usaid |
| Formal side: P1 proof, budgeted model, guarantee of our rule, minimax solver | Usaid | Rayyan |
| Baselines (VMbuddies-, COMMA-, static-robust-style) | Rayyan | Usaid |
| Our policy design | both | — |
| Experiments, figures, statistics | Usaid | Rayyan |
| Report §1–3 (background, literature, problem) | Rayyan | Usaid |
| Report §4–9 | both, split by section | the other member |
| README, reproducibility, ZIP | Rayyan | Usaid |

(This split is a suggestion; swap it as you like.) Once a week, each member re-runs and explains the other's part. That is practice for the individual defence (10%).

---

## 9. Mapping to the grading

| Component (weight) | Covered by |
|---|---|
| Problem & literature (15%) | `Literature_Notes.md` → report §1–2, hand-worked example |
| Gap & claims (10%) | §1 of this plan; RQ1–3 and H1–H3 in the notes |
| Original contribution (20%) | P1, the budgeted characterization, our rule with its bound |
| Model correctness (15%) | page-level reference, minimax solver, invariants, edge cases (§3) |
| Experimental design (15%) | paired seeds, justified baselines, calibrated parameters, separate tuning and evaluation instances (§4–5) |
| Analysis & conclusions (15%) | explain *why* adapting helps or doesn't; failure regimes; limits (residual pages only, not real downtime) |
| Individual defence (10%) | weekly cross-explanation; rehearsal in week 6 |

---

## 10. Risks and fallbacks

| Risk | Fallback |
|---|---|
| The GeoMig journal version or a later paper already does robust online splitting | Narrow to whichever part remains open (e.g. the budgeted characterization, or unique-page counting with the cap); tell the instructor early |
| P1 is false | That is itself a finding: present the counterexample and study why adapting helps under box uncertainty |
| The guarantee for our rule is hard to prove | Give the guarantee for a simpler rule, use minimax on small instances as evidence for the full rule, and state the bound as a conjecture with evidence |
| Minimax solver too slow | Keep n, T and the integer scales small; report the covered state space |
| Our rule doesn't beat static-robust | Report it as a negative result with an explanation (accepted by the guidelines) |
| Deadline shorter than 6 weeks | Drop X8 and the optional paper; merge weeks 3–4 |

---

## 11. Immediate next actions
1. Both: read §1 (P1) and decide whether to propose the budgeted-uncertainty direction.
2. Book the instructor meeting. Bring `Literature_Notes.md` §4–6 and §1 of this plan.
3. ~~Rayyan: get the GeoMig TCC'18 PDF through the library.~~ Done: read in full; no change relevant to the gap.
4. Both: hand-solve the brief's example (2 VMs, B = 8, 12 pages each) for a few steps.
5. Then set up the `Simulation/` skeleton and git repository.


### `ours` v2 and the calibrated stop-time experiment (X5S)

**Why v2.** At calibrated scale, v1 lost to the proportional rule:

| Burst budget Γ | 2% | 5% | 20% |
|---|---|---|---|
| v1 worst makespan (s) | 114 | 116 | 127 |
| proportional worst makespan (s) | 107 | 110 | 127 |

- **Cause:** a started VM re-dirties its sent working-set pages every step until it stops, while an unstarted VM costs nothing. v1's tau-first order equalizes progress, so it kept all three VMs open for about 115 s and re-sent 152k pages; proportional re-sent 101k.
- **v2 order:**
  1. closed last: unstarted non-hostages wait;
  2. commit to the previous lead VM;
  3. then tau, hostage, d_min, R − θ, index.
- **Hostage exception:** without it, "commit" fails the hand case (5 vs 4); "started-first" fails both hand cases.
- **Tiny design sets** (seeds 2, 7 and 11): 866/900 vs v1's 865, but with one 2-step gap.

**X4 with v2** (exact worst case):

| Set | v2 optimal | Gap of 1 | Gap of 2 | Mean gap | Best baseline |
|---|---|---|---|---|---|
| held out (seed 31415, chosen after v2 was frozen, run once) | **387/400** | 12 | 1 | 0.035 | VMbuddies-like 338 |
| design-informed (seed 2024) | 384 (v1: 387) | – | – | – | – |

- Retired held-out seeds: 99 and 777 (v1's held-out set, 391/400).

**X5S** (`run_experiments.py --only X5S`; configs/x5_calibrated.json `stop` section):
- **Setup:**
  - θ = 2457 pages (300 ms downtime, an assumption);
  - Γ = 0 / 2 / 5 / 10 / 20 % of the maximum total excess, plus box;
  - adversaries: front_load, blocker, last_blocker, end_burst, late_burst, and 30 random seeds.
- **Worst makespan over the adversaries (s)**, an empirical worst case, i.e. a lower bound on the true worst case:

  | Γ | 0 | 2% | 5% | 10% | 20% |
  |---|---|---|---|---|---|
  | **ours v2** | **101** | **103** | **107** | **113** | **124** |
  | proportional | 105 | 107 | 110 | 116 | 127 |
  | equal / VMbuddies-like | 112 | 119 | 130 | 148 | 151 |
  | COMMA-like | 112 | 119 | 130 | 149 | 151 |
  | static robust | 151 | 151 | 151 | 151 | 151 |

- **Strongest adversary:** the stop-aware Blocker gives the worst case for every policy whenever Γ > 0.
- **Lower bound at Γ = 0:** a single full copy takes 786432 / 8192 = 96 s; ours takes 101 s, re-sending 40960 pages (5 s worth).
- **Box:** every policy reaches 151 (unfinished), because the db VM's d_max of 3840 exceeds θ, so it can never be guaranteed to stop. The budget model is what makes a guarantee possible at all.
- **Baselines:** static_robust is not work-conserving and never finishes. VMbuddies-like and equal coincide in the figure.

**Open items:**
- An open-loop replay of ours at scale, to measure the value of observation.
- Sensitivity to θ and to the wws_order assumption.
- Proposition / bound.


### Reporting correction (X4)

- **Problem:** in 525/800 X4 instances the online optimum itself does not finish (T+1). A failing policy matches it trivially, so the all-instance counts flatter every policy and compress the differences.
- **Change:** X4 now also reports optimality on instances where the optimum finishes, and the figure uses only those instances.

| Set | Instances where the optimum finishes | RCF v2 optimal | Best baseline (VMbuddies-like) | proportional | static_robust |
|---|---|---|---|---|---|
| held out (31415) | 127 | **114** | 65 | 57 | 19 |
| design-informed (2024) | 148 | 132 | 94 | – | – |

- **Proof targets:** no simple instance class (n, Γ, wws_order, number of hostages) on which RCF is always optimal, so no "optimal when …" theorem is evident. See `Report_Evidence_Pack.md` §4a for realistic proof targets.
- **Status of the remaining experiments:**
  - X6–X9 are implemented and run, along with the X5S paired statistics and box plots.
  - `--quick` now writes to `Results/quick/`.
  - `make_submission.py` builds the ZIP once Research.pdf exists.
