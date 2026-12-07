# When Does Observing Help? Robust Bandwidth Allocation for Concurrent Live VM Migration

Online bandwidth allocation for concurrent live VM migration under budgeted dirty-rate uncertainty.

**CS5009 Advanced Operating Systems, Fall 2026: research project A06**
Muhammad Usaid Javaid (26i-7815) · Syed Muhammad Rayyan (26i-7827)

---

## Overview

When several virtual machines are live-migrated at the same time over one network link, each migration competes for bandwidth. Pre-copy migration converges only if a VM dirties memory more slowly than its bandwidth can send it, and the dirty rate depends on the workload, so it is uncertain.

This project asks **when it pays to watch the migration and re-allocate bandwidth step by step, instead of fixing the allocation in advance**, if the goal is the worst-case time until every VM reaches its stop-and-copy threshold (the *makespan*).

We model dirtying uncertainty in two ways:

- **Box uncertainty:** each VM may dirty anywhere in `[d_min, d_max]` in every step.
- **Budgeted uncertainty:** the total burst above `d_min`, summed over all VMs and steps, is at most `Γ`.

## Main results

| Result | Finding |
|---|---|
| **Proposition 1** (box uncertainty) | Observing never helps: the optimal online controller, the best fixed plan and the best plan against "every VM always dirties at `d_max`" have the same worst-case makespan. Checked on 200/200 random instances (X2). |
| **Proposition 2** (budgeted uncertainty) | Observing can strictly help: a two-VM instance has online makespan 4 while every fixed plan has 5. |
| **Value of observation** (X3S) | Under budgeted uncertainty, online beats the best fixed plan in 28 of 400 small instances, mostly at `Γ` = 1 and 2. |
| **RCF vs the exact optimum** (X4) | On held-out instances where the optimum finishes, our rule **RCF** reaches the optimum in **114/127 (90%)**, against 65/127 (51%) for the best baseline. |
| **Calibrated scale** (X5S) | RCF has the lowest worst-case makespan at every finite budget tested (e.g. 107 s vs 110 s for proportional at 5%), and finishes earlier than every baseline in all 30 paired random seeds. |
| **Overhead** (X8) | About 0.21 ms per decision for 3 VMs and 67 ms for 1,000 VMs. |

**Limitations.** The results come from a count-based model, not a real hypervisor, so they do not report measured downtime. At calibrated scale, worst cases come from heuristic adversaries and are therefore lower bounds. RCF is not always optimal: it misses the optimum in 13 of 400 held-out instances.

## RCF: the allocation rule

RCF (`policies/ours.py`) re-decides the allocation every step for the VMs still migrating:

1. **Budget left:** keep `G`, an upper bound on the adversary's remaining burst budget.
2. **Pack and finish:** if every VM's *finish need* fits the link together, give each VM exactly its need, so all of them stop this step.
3. **Hardest first:** otherwise order the VMs by *robust standalone time* `τ`.
4. **Keep VMs closed:** stay with the current lead VM and leave unstarted VMs closed, so fewer VMs are exposed to re-dirtying at once.
5. **Hostages early:** open a VM early if the adversary could keep it from ever stopping.
6. **Two-pass fill:** first give bandwidth only where it reduces remaining work, then hand out the rest.

## Repository layout

```
A06_26i-7815_26i-7827/        submission folder
  README.md                   full reproduction guide, experiment table and model assumptions
  Simulation/
    model/                    count model, page-level reference simulator, uncertainty sets, adversaries
    policies/                 equal, proportional, static_robust, vmbuddies_like, comma_like, ours (RCF)
    solvers/                  exact minimax solvers (fixed horizon and stop time)
    configs/                  calibrated scenario with parameter sources
    tests/                    43 correctness tests
    run_tests.py
    run_experiments.py
  Results/
    raw/<ID>/                 CSV and meta.json for each experiment X1–X9
    figures/                  plots generated from the CSVs
    test_logs/                test output
Literature_Notes.md           notes on the related papers
Project_Plan.md               plan and design history
Report_Evidence_Pack.md       evidence used in the report
Presentation_Script.md        defence script and likely questions
make_draft.py                 builds the report draft from the template
make_submission.py            packages the submission ZIP
```

## Quick start

Requires Python 3.10 or later. The model, solvers, policies and tests use only the standard library. `matplotlib` is needed only for figures.

```bash
git clone https://github.com/Rayyanz/Live-Relocation-of-VM.git
cd Live-Relocation-of-VM/A06_26i-7815_26i-7827/Simulation

python -m pip install matplotlib==3.10.0   # optional, for figures

python run_tests.py                        # all 43 tests (~15 s)
python run_experiments.py --quick          # pipeline check (~4 min), writes to Results/quick/
python run_experiments.py                  # all experiments (~31 min)
python run_experiments.py --only X4 X5S    # selected experiments
```

All randomness is seeded, so reruns give identical CSVs (except the X8 timings). See [`A06_26i-7815_26i-7827/README.md`](A06_26i-7815_26i-7827/README.md) for the full experiment table and model assumptions.

## Model in one paragraph

Each VM is tracked as counts of unsent pages `U` and dirty pages `D`, in 4 KiB pages and 1 s steps. A step has four phases:

1. The controller allocates bandwidth.
2. Pages are transferred, never-sent pages first.
3. The adversary dirties pages. Only pages of the writable working set that were already sent and are currently clean can become dirty.
4. A VM whose remaining pages `R = U + D` are at most its threshold `θ` is stopped and frozen.

The makespan is the time the last VM stops. A VM not stopped by the horizon `T` is charged `T + 1`.

## Related work

- W. Cerroni and F. Esposito, "Optimizing Live Migration of Multiple Virtual Machines," *IEEE TCC*, 2018 (GeoMig).
- H. Liu and B. He, "VMbuddies: Coordinating Live Migration of Multi-Tier Applications in Cloud Environments," *IEEE TPDS*, 2015.
- J. Zheng, T. S. E. Ng, K. Sripanidkulchai and Z. Liu, "COMMA: Coordinating the Migration of Multi-tier Applications," *VEE '14*, 2014.
- D. Bertsimas and M. Sim, "The Price of Robustness," *Operations Research*, 2004 (budgeted uncertainty).

## AI assistance

Claude Code (Anthropic) wrote most of the simulator, solvers, tests, experiment code and figures, and drove the design iterations of RCF, which the authors reviewed. Claude also helped prepare the report text, the handbook and the defence material from the authors' own answers. The project report gives the full disclosure.
