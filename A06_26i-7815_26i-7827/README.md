# A06: Robust Bandwidth Allocation for Concurrent Live VM Migration
CS5009 Advanced Operating Systems, Fall 2026
Muhammad Usaid Javaid (26i-7815), Syed Muhammad Rayyan (26i-7827)

## Requirements
- Python 3.10 or later (developed with 3.13.5 on Windows 11)
- Model, solvers, policies and tests: **standard library only**
- Figures: `matplotlib` (developed with 3.10.0). If it is missing, figures are skipped and the CSVs are still written.

```
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/macOS: source .venv/bin/activate)
python -m pip install matplotlib==3.10.0
```

## Reproduce
Run from the `Simulation/` folder:

```
python run_tests.py                 # all correctness checks (~15 s); log in Results/test_logs/
python run_experiments.py --quick   # pipeline check (~4 min); writes to Results/quick/, never over the full results
python run_experiments.py           # all experiments (~31 min on a laptop); console output kept in Results/experiments_log.txt
python run_experiments.py --only X4 X5S
```

Each experiment writes `Results/raw/<ID>/*.csv` and `meta.json` (config, seeds, Python version, platform). Figures in `Results/figures/` are generated from the same rows as the CSVs. All randomness is seeded; reruns give identical CSVs (timings in X8 excepted).

## Layout
```
Simulation/
  model/state.py             count-based model: unsent/dirty pages, WWS cap, step, invariants
  model/pagelevel.py         independent page-by-page reference simulator (validation)
  model/uncertainty.py       box and budgeted uncertainty sets; adversaries
  model/simulate.py          closed loop: run (fixed horizon) and run_stop (stop-time); the policy
                             sees only present state and past observations
  model/stop_adversaries.py  stop-aware heuristic adversaries (front_load, blocker, last_blocker)
  policies/                  equal, proportional, static_robust, vmbuddies_like, comma_like, ours (RCF v2)
  solvers/minimax.py         exact online / open-loop / static / clairvoyant values (fixed horizon)
  solvers/stopping.py        exact values in the stop-time setting, incl. a given policy's worst case
  configs/                   calibrated scenario with parameter sources and ASSUMPTION labels
  tests/                     hand-solved cases, invariants, edge cases, model agreement, P1,
                             solver cross-checks, policy legality, adversary checks
  run_tests.py, run_experiments.py
Results/
  raw/<ID>/  figures/  test_logs/  experiments_log.txt
```

## Experiments
| ID | Question | Raw data | Figure |
|---|---|---|---|
| X1 | Does the count model agree with the page-level reference? | `raw/X1` | – |
| X2 | Box uncertainty: does online minimax equal open-loop (Proposition P1)? | `raw/X2` | – |
| X3 | Fixed horizon, budgeted uncertainty: does adapting lower the worst-case residual? | `raw/X3` | `x3_value_of_adaptation.png` |
| X3S | Stop-time formulation: when does observing progress lower the worst-case makespan? | `raw/X3S` | `x3s_value_of_observation.png` |
| X4 | Exact worst case of each policy vs the online optimum (tiny instances); design-informed set (seed 2024) and held-out set (seed 31415, untouched until ours v2 was frozen) | `raw/X4` | `x4_policies_vs_optimum.png` |
| X5 | Fixed-horizon comparison on the calibrated scenario (`ours` is stop-time only and is skipped) | `raw/X5` | – |
| X5S | Calibrated stop-time comparison vs heuristic adversaries across burst budgets; paired differences on 30 random seeds | `raw/X5S` | `x5s_calibrated_worst_makespan.png`, `x5s_random_boxplots.png` |
| X6 | Estimate-driven baselines when a quiet VM starts bursting (wrong estimates) | `raw/X6` | `x6_wrong_estimates.png` |
| X7 | Failure regimes: more VMs; link load from light to overloaded (40 Mbit/s – 1 Gbit/s) | `raw/X7` | `x7_failure_regimes.png` |
| X8 | Time per decision vs number of VMs; exact solver time for contrast | `raw/X8` | `x8_overhead.png` |
| X9 | Sensitivity to the assumed downtime threshold, WWS send order and d_min | `raw/X9` | – |

At scale (X5S–X9) the "worst case" is the worst over a fixed set of heuristic adversaries, which is a lower bound on a policy's true worst case. Exact worst cases are only computed on tiny instances (X3S, X4).

## Model assumptions (details in the docstrings of `model/state.py` and `model/simulate.py`)
- Units are 4 KiB pages and 1 s steps (modelled time, not wall-clock).
- Within each step: allocate, then transfer (never-sent pages first, then dirty pages), then dirtying.
- Dirtying counts distinct sent-and-clean pages of the writable working set (WWS), so the dirty set never exceeds the WWS. A VM re-dirties only pages that were already sent.
- Stop-time setting: a VM is stopped and copied at the start of the first step in which its residual is <= theta; it then needs no bandwidth. A VM not stopped by the horizon is charged horizon + 1.
- Budgeted uncertainty: the total burst above d_min over all VMs and steps is at most Gamma; Gamma = None is the box set.
- We report residual pages and stop times in model units only. We do not claim real downtime or hypervisor performance.
