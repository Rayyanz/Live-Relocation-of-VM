"""Reproduce the experiments:

    python run_experiments.py            # full run
    python run_experiments.py --quick    # small, fast version for checking the pipeline
    python run_experiments.py --only X2 X3

Raw results go to ../Results/raw/<ID>/ (CSV plus meta.json with config, seeds and
environment); figures go to ../Results/figures/. With --quick, everything goes to
../Results/quick/ instead, so the full results are never overwritten.
"""
import argparse
import csv
import json
import math
import os
import platform
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from model.pagelevel import PageLevelSystem  # noqa: E402
from model.simulate import run  # noqa: E402
from model.state import Instance, VMSpec, initial_states, step  # noqa: E402
from model.uncertainty import EndBurst, GreedyMax, LateBurst, RandomAdversary  # noqa: E402
from policies import POLICIES  # noqa: E402
from solvers.minimax import (clairvoyant, online_minimax, open_loop_minimax,  # noqa: E402
                             static_split_minimax)

RESULTS = os.path.join(HERE, "..", "Results")


def out_dir(exp_id):
    d = os.path.join(RESULTS, "raw", exp_id)
    os.makedirs(d, exist_ok=True)
    return d


def write_csv(path, rows):
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        fields = list(dict.fromkeys(k for r in rows for k in r))  # union, first-seen order
        w = csv.DictWriter(f, fieldnames=fields, restval="")
        w.writeheader()
        w.writerows(rows)


def write_meta(exp_id, config, started):
    meta = {
        "experiment": exp_id,
        "config": config,
        "python": sys.version,
        "platform": platform.platform(),
        "started": started,
        "finished": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    with open(os.path.join(out_dir(exp_id), "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)


def tiny_instance(rng, budget=None, max_mem=5, max_b=3, max_t=3):
    vms = []
    for i in range(2):
        m = rng.randint(1, max_mem)
        lo = rng.randint(0, 1)
        vms.append(VMSpec(f"v{i}", m, rng.randint(0, m), lo, lo + rng.randint(0, 2)))
    return Instance(vms, bandwidth=rng.randint(1, max_b), horizon=rng.randint(1, max_t),
                    budget=budget, wws_order=rng.choice(["first", "last"]))


def inst_str(inst):
    vms = ";".join(f"M{v.memory}W{v.wws}d[{v.d_min},{v.d_max}]" for v in inst.vms)
    return f"B{inst.bandwidth} T{inst.horizon} G{inst.budget} {inst.wws_order} {vms}"


# --------------------------------------------------------------------------- X1
def x1_model_agreement(quick):
    """Count-based model vs page-level reference on random instances and random actions."""
    cfg = {"trials": 300 if quick else 5000, "seed": 1}
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    rng = random.Random(cfg["seed"])
    steps = mismatches = 0
    for _ in range(cfg["trials"]):
        vms = []
        for i in range(rng.randint(1, 3)):
            m = rng.randint(0, 30)
            vms.append(VMSpec(f"v{i}", m, rng.randint(0, m), 0, 6))
        inst = Instance(vms, rng.randint(0, 12), rng.randint(0, 12),
                        wws_order=rng.choice(["first", "last"]))
        states, ref = initial_states(inst), PageLevelSystem(inst)
        for _t in range(inst.horizon):
            left, alloc = inst.bandwidth, []
            for _v in vms:
                b = rng.randint(0, left)
                alloc.append(b)
                left -= b
            deltas = [rng.randint(0, 6) for _ in vms]
            states, _, _ = step(inst, states, alloc, deltas)
            ref.step(alloc, deltas)
            steps += 1
            mismatches += tuple((s.unsent, s.dirty) for s in states) != ref.counts()
    rows = [{"trials": cfg["trials"], "steps_compared": steps, "mismatches": mismatches}]
    write_csv(os.path.join(out_dir("X1"), "agreement.csv"), rows)
    write_meta("X1", cfg, started)
    print(f"X1: {steps} steps compared, {mismatches} mismatches")


# --------------------------------------------------------------------------- X2
def x2_box_p1(quick):
    """Under box uncertainty: does online minimax equal the open-loop / clairvoyant(d_max) value?"""
    cfg = {"instances": 30 if quick else 200, "seed": 2}
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    rng = random.Random(cfg["seed"])
    rows = []
    for k in range(cfg["instances"]):
        inst = tiny_instance(rng, budget=None)
        dmax = [tuple(v.d_max for v in inst.vms)] * inst.horizon
        on = online_minimax(inst)
        ol, _ = open_loop_minimax(inst)
        st, split = static_split_minimax(inst)
        rows.append({"id": k, "instance": inst_str(inst), "online": on, "open_loop": ol,
                     "clairvoyant_dmax": clairvoyant(inst, dmax), "static_split": st,
                     "p1_holds": on == ol == clairvoyant(inst, dmax)})
    write_csv(os.path.join(out_dir("X2"), "box_minimax.csv"), rows)
    write_meta("X2", cfg, started)
    held = sum(r["p1_holds"] for r in rows)
    gap = sum(r["static_split"] > r["online"] for r in rows)
    print(f"X2: P1 held on {held}/{len(rows)} box instances; "
          f"best constant split worse than online on {gap}")


# --------------------------------------------------------------------------- X3
def x3_budget_value(quick):
    """Budgeted uncertainty: value of adapting = open_loop - online, as Gamma grows."""
    cfg = {"instances": 8 if quick else 40, "seed": 3, "gammas": [0, 1, 2, 3, 4, 6, 8]}
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    rng = random.Random(cfg["seed"])
    rows = []
    for k in range(cfg["instances"]):
        base = tiny_instance(rng)
        for g in cfg["gammas"]:
            inst = Instance(base.vms, base.bandwidth, base.horizon, budget=g, wws_order=base.wws_order)
            on = online_minimax(inst)
            ol, _ = open_loop_minimax(inst)
            st, _ = static_split_minimax(inst)
            rows.append({"id": k, "gamma": g, "instance": inst_str(inst), "online": on,
                         "open_loop": ol, "static_split": st, "value_of_adaptation": ol - on})
    write_csv(os.path.join(out_dir("X3"), "budget_minimax.csv"), rows)
    write_meta("X3", cfg, started)
    pos = sum(r["value_of_adaptation"] > 0 for r in rows)
    print(f"X3: adapting strictly helped in {pos}/{len(rows)} (instance, Gamma) cases")
    plot_x3(rows)


def plot_x3(rows):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("  (matplotlib not installed: skipping X3 figure)")
        return
    gammas = sorted({r["gamma"] for r in rows})
    mean = [sum(r["value_of_adaptation"] for r in rows if r["gamma"] == g) /
            max(1, sum(1 for r in rows if r["gamma"] == g)) for g in gammas]
    frac = [sum(1 for r in rows if r["gamma"] == g and r["value_of_adaptation"] > 0) /
            max(1, sum(1 for r in rows if r["gamma"] == g)) for g in gammas]
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.4))
    ax[0].plot(gammas, mean, marker="o")
    ax[0].set_xlabel("burst budget Γ (pages)")
    ax[0].set_ylabel("mean (open-loop − online)\nworst-case residual (pages)")
    ax[1].plot(gammas, frac, marker="o")
    ax[1].set_xlabel("burst budget Γ (pages)")
    ax[1].set_ylabel("fraction of instances where\nadapting strictly helps")
    ax[1].set_ylim(0, 1)
    fig.tight_layout()
    path = os.path.join(RESULTS, "figures", "x3_value_of_adaptation.png")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print(f"  figure: {os.path.relpath(path, HERE)}")


# --------------------------------------------------------------------------- X3S
def x3s_stop_time(quick):
    """Stop-time reformulation: VM i stops once its residual <= theta_i. Value of
    observation = open_loop - online, for the makespan and the sum of completion times."""
    from solvers.stopping import online_stop, open_loop_stop
    cfg = {"instances": 10 if quick else 100, "seed": 42, "horizon": 4,
           "gammas": [0, 1, 2, 3, 4, None], "kinds": ["makespan", "sum"]}
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    rng = random.Random(cfg["seed"])
    rows = []
    for k in range(cfg["instances"]):
        vms = []
        for i in range(2):
            m = rng.randint(3, 5)
            lo = rng.randint(0, 1)
            vms.append(VMSpec(f"v{i}", m, rng.randint(1, m), lo, lo + rng.randint(1, 2)))
        bw = rng.randint(2, 3)
        thetas = [rng.randint(0, 1) for _ in vms]
        order = rng.choice(["first", "last"])
        for kind in cfg["kinds"]:
            for g in cfg["gammas"]:
                inst = Instance(vms, bw, cfg["horizon"], budget=g, wws_order=order)
                on = online_stop(inst, thetas, kind)
                ol, _ = open_loop_stop(inst, thetas, kind)
                unfinished = cfg["horizon"] + 1
                rows.append({"id": k, "objective": kind, "gamma": "box" if g is None else g,
                             "thetas": thetas, "instance": inst_str(inst), "online": on,
                             "open_loop": ol, "value_of_observation": ol - on,
                             "online_missed_cap": kind == "makespan" and on == unfinished,
                             "open_loop_missed_cap": kind == "makespan" and ol == unfinished})
    write_csv(os.path.join(out_dir("X3S"), "stop_time_minimax.csv"), rows)
    write_meta("X3S", cfg, started)
    print("X3S: fraction of instances where observation strictly helps")
    for kind in cfg["kinds"]:
        parts = []
        for g in cfg["gammas"]:
            gl = "box" if g is None else g
            sel = [r for r in rows if r["objective"] == kind and r["gamma"] == gl]
            parts.append(f"G={gl}: {sum(r['value_of_observation'] > 0 for r in sel)}/{len(sel)}")
        print(f"  {kind:8} " + "  ".join(parts))
    helped = [r for r in rows if r["value_of_observation"] > 0]
    feas = sum(r["open_loop_missed_cap"] and not r["online_missed_cap"] for r in helped)
    print(f"  of {len(helped)} helped cases, {feas} are 'open-loop misses the cap, online meets it'")
    plot_x3s(rows, cfg)


def plot_x3s(rows, cfg):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("  (matplotlib not installed: skipping X3S figure)")
        return
    labels = ["box" if g is None else str(g) for g in cfg["gammas"]]
    fig, ax = plt.subplots(figsize=(5.5, 3.4))
    for kind, mk in zip(cfg["kinds"], ["o", "s"]):
        fr = []
        for g in cfg["gammas"]:
            gl = "box" if g is None else g
            sel = [r for r in rows if r["objective"] == kind and r["gamma"] == gl]
            fr.append(sum(r["value_of_observation"] > 0 for r in sel) / max(1, len(sel)))
        ax.plot(labels, fr, marker=mk, label=kind)
    ax.set_xlabel("burst budget Γ (pages)")
    ax.set_ylabel("fraction where online < open-loop")
    ax.set_ylim(0, 1)
    ax.legend()
    fig.tight_layout()
    path = os.path.join(RESULTS, "figures", "x3s_value_of_observation.png")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print(f"  figure: {os.path.relpath(path, HERE)}")


# --------------------------------------------------------------------------- X4
def x4_policies_vs_optimum(quick):
    """Stop-time setting, makespan: the exact worst case of each policy
    (solvers.stopping.policy_worst_stop) vs the online minimax optimum and the best
    fixed plan, on random tiny instances. The gap is the price of a simple rule; a
    policy below open_loop shows that it turns observation into a guarantee (open_loop
    is computed for 2-VM instances only, because it is exponential in plans).

    Two instance sets, reported separately:
      design_informed (seed 2024): its instance 387 led to the useful-pages pass in
                                   policies/ours.py, so it is not held out;
      held_out (seed 31415):       chosen after ours v2 was frozen and never used to
                                   design, tune or check it. Retired seeds: 99 (an
                                   accept/reject check of the useful-pages pass) and
                                   777 (v1's held-out set, seen before v2 was designed)."""
    from solvers.stopping import TooLarge, online_stop, open_loop_stop, policy_worst_stop
    cfg = {"instances_per_set": 20 if quick else 400,
           "sets": {"design_informed": 2024, "held_out": 31415}, "horizon": 5,
           "gammas": [1, 2, 3], "policies": sorted(POLICIES)}
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    rows = []
    for set_name, seed in cfg["sets"].items():
        rng = random.Random(seed)
        for k in range(cfg["instances_per_set"]):
            vms = []
            for i in range(rng.choice([2, 2, 3])):
                m = rng.randint(2, 5)
                lo = rng.randint(0, 1)
                vms.append(VMSpec(f"v{i}", m, rng.randint(1, m), lo, lo + rng.randint(1, 2)))
            inst = Instance(vms, rng.randint(2, 3), cfg["horizon"], budget=rng.choice(cfg["gammas"]),
                            wws_order=rng.choice(["first", "last"]))
            thetas = [rng.randint(0, 1) for _ in vms]
            opt = online_stop(inst, thetas)
            # open_loop_stop enumerates fixed plans: ~150 s per 3-VM instance, so 2-VM only
            ol = open_loop_stop(inst, thetas)[0] if inst.n == 2 else ""
            row = {"set": set_name, "seed": seed, "id": k, "instance": inst_str(inst),
                   "thetas": thetas, "online_opt": opt, "open_loop": ol}
            for name in cfg["policies"]:
                try:
                    row[name] = policy_worst_stop(inst, thetas, POLICIES[name])[0]
                except TooLarge:
                    row[name] = ""
            rows.append(row)
    write_csv(os.path.join(out_dir("X4"), "policies_vs_optimum.csv"), rows)
    write_meta("X4", cfg, started)
    for set_name, seed in cfg["sets"].items():
        sub = [r for r in rows if r["set"] == set_name]
        print(f"X4 [{set_name}, seed {seed}]: exact worst-case makespan vs online optimum "
              f"({len(sub)} instances)")
        fin = [r for r in sub if r["online_opt"] <= cfg["horizon"]]
        print(f"  the online optimum finishes within the horizon in {len(fin)}/{len(sub)}; in the others"
              f" it is horizon+1, which a policy that also fails matches trivially")
        print(f"  {'policy':16} {'optimal':>9} {'optimal where opt finishes':>27} {'mean gap':>9} "
              f"{'max gap':>8} {'beats open-loop (2-VM)':>23}")
        for name in ["open_loop"] + cfg["policies"]:
            sel = [r for r in sub if r[name] != ""]
            selfin = [r for r in fin if r[name] != ""]
            gaps = [r[name] - r["online_opt"] for r in sel]
            beats = sum(r["open_loop"] != "" and r[name] < r["open_loop"] for r in sel)
            optfin = sum(r[name] == r["online_opt"] for r in selfin)
            print(f"  {name:16} {sum(g == 0 for g in gaps):5d}/{len(sel):<3d} {optfin:21d}/{len(selfin):<5d}"
                  f"{sum(gaps)/len(sel):9.3f} {max(gaps):8d} {beats:23d}")
    plot_x4(rows, cfg)


def plot_x4(rows, cfg):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("  (matplotlib not installed: skipping X4 figure)")
        return
    names = ["open_loop"] + cfg["policies"]
    sets = list(cfg["sets"])
    width = 0.8 / len(sets)
    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    for j, set_name in enumerate(sets):
        sub = [r for r in rows if r["set"] == set_name and r["online_opt"] <= cfg["horizon"]]
        frac = [sum(r[n] == r["online_opt"] for r in sub if r[n] != "") /
                max(1, sum(r[n] != "" for r in sub)) for n in names]
        xs = [k + (j - (len(sets) - 1) / 2) * width for k in range(len(names))]
        ax.bar(xs, frac, width, label=f"{set_name} (seed {cfg['sets'][set_name]})")
    ax.set_xticks(range(len(names)))
    ax.set_xticklabels(names, rotation=30, ha="right")
    ax.set_ylabel("at the online optimum (fraction of\ninstances where the optimum finishes)", fontsize=8)
    ax.set_ylim(0, 1)
    ax.legend(loc="lower right", fontsize=8)
    fig.tight_layout()
    path = os.path.join(RESULTS, "figures", "x4_policies_vs_optimum.png")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print(f"  figure: {os.path.relpath(path, HERE)}")


# --------------------------------------------------------------------------- X5
def load_calibrated():
    with open(os.path.join(HERE, "configs", "x5_calibrated.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    vms = [VMSpec(v["name"], v["memory"], v["wws"], v["d_min"], v["d_max"]) for v in cfg["vms"]]
    total_excess = sum(v.d_max - v.d_min for v in vms) * cfg["horizon"]
    budget = int(cfg["budget_fraction"] * total_excess)
    return cfg, vms, budget


def x5_comparison(quick):
    """Policies on the calibrated scenario, under the same (paired) dirtying sequences."""
    cfg, vms, budget = load_calibrated()
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    seeds = list(range(cfg["quick_seeds"] if quick else cfg["seeds"]))
    rows, skipped = [], set()
    for unc in ("box", "budget"):
        inst = Instance(vms, cfg["bandwidth_pages"], cfg["horizon"],
                        budget=None if unc == "box" else budget, wws_order=cfg["wws_order"])
        advs = [("greedy_max", None, lambda: GreedyMax()),
                ("end_burst", None, lambda: EndBurst()),
                ("late_burst", None, lambda: LateBurst(**cfg["late_burst"]))]
        advs += [("random", s, (lambda s=s: RandomAdversary(s))) for s in seeds]
        for pname, factory in POLICIES.items():
            for aname, seed, make_adv in advs:
                try:
                    tr = run(inst, factory(), make_adv())
                except (NotImplementedError, ValueError):
                    skipped.add(pname)  # ours is a stop-time policy: X5 is fixed-horizon
                    break
                rows.append({"uncertainty": unc, "policy": pname, "adversary": aname,
                             "seed": "" if seed is None else seed,
                             **{f"residual_{v.name}": s.residual for v, s in zip(vms, tr.final)},
                             "max_residual": tr.value("max"), "sum_residual": tr.value("sum"),
                             "wasted_pages": tr.wasted_bandwidth()})
    write_csv(os.path.join(out_dir("X5"), "policy_comparison.csv"), rows)
    write_meta("X5", {**cfg, "budget_pages": budget, "seeds_used": seeds}, started)
    if skipped:
        print(f"X5: skipped (stop-time only or not implemented): {', '.join(sorted(skipped))}")
    summarize_x5(rows)


def summarize_x5(rows):
    print("X5: max residual (pages) at stop-and-copy")
    print(f"  {'uncert.':7} {'policy':16} {'greedy_max':>10} {'end_burst':>9} {'late_burst':>10} "
          f"{'random mean +/-95%CI':>22}")
    keys = sorted({(r["uncertainty"], r["policy"]) for r in rows})
    for unc, pol in keys:
        sel = [r for r in rows if r["uncertainty"] == unc and r["policy"] == pol]
        g = next(r["max_residual"] for r in sel if r["adversary"] == "greedy_max")
        eb = next(r["max_residual"] for r in sel if r["adversary"] == "end_burst")
        lb = next(r["max_residual"] for r in sel if r["adversary"] == "late_burst")
        rnd = [r["max_residual"] for r in sel if r["adversary"] == "random"]
        m = sum(rnd) / len(rnd)
        sd = math.sqrt(sum((x - m) ** 2 for x in rnd) / (len(rnd) - 1)) if len(rnd) > 1 else 0.0
        ci = 1.96 * sd / math.sqrt(len(rnd)) if rnd else 0.0
        print(f"  {unc:7} {pol:16} {g:10d} {eb:9d} {lb:10d} {m:12.1f} +/- {ci:6.1f}")


# --------------------------------------------------------------------------- X5S
def x5s_calibrated_stop(quick):
    """Stop-time setting at calibrated scale: every policy against heuristic adversaries,
    including stop-aware ones (model.stop_adversaries), for several burst budgets.
    The worst makespan over the adversaries is an empirical worst case: a lower bound
    on each policy's true worst case, which is not computable at this scale."""
    from model.simulate import run_stop
    from model.stop_adversaries import Blocker, FrontLoad, LastBlocker
    cfg, vms, _ = load_calibrated()
    sc = cfg["stop"]
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    seeds = list(range(sc["quick_seeds"] if quick else sc["seeds"]))
    thetas = [sc["theta_pages"]] * len(vms)
    total_excess = sum(v.d_max - v.d_min for v in vms) * cfg["horizon"]
    first_copy = sum(v.memory for v in vms)
    rows = []
    for frac in sc["budget_fractions"]:
        budget = None if frac is None else int(frac * total_excess)
        inst = Instance(vms, cfg["bandwidth_pages"], cfg["horizon"], budget=budget,
                        wws_order=cfg["wws_order"])
        advs = [("front_load", None, FrontLoad), ("blocker", None, Blocker),
                ("last_blocker", None, LastBlocker), ("end_burst", None, EndBurst),
                ("late_burst", None, lambda: LateBurst(**cfg["late_burst"]))]
        advs += [("random", s, (lambda s=s: RandomAdversary(s))) for s in seeds]
        for pname, factory in POLICIES.items():
            for aname, seed, make_adv in advs:
                tr = run_stop(inst, thetas, factory(), make_adv())
                sent = sum(sum(a) for a in tr.allocations)
                rows.append({"budget_fraction": "box" if frac is None else frac,
                             "budget_pages": "" if budget is None else budget,
                             "policy": pname, "adversary": aname,
                             "seed": "" if seed is None else seed,
                             **{f"stop_{v.name}": c for v, c in zip(vms, tr.completion)},
                             "makespan": tr.makespan, "sum_completion": tr.sum_completion,
                             "unfinished": sum(c > cfg["horizon"] for c in tr.completion),
                             "resent_pages": sent - (first_copy - sum(s.unsent for s in tr.states[-1])),
                             "wasted_pages": tr.wasted})
    write_csv(os.path.join(out_dir("X5S"), "calibrated_stop_time.csv"), rows)
    write_meta("X5S", {**cfg, "seeds_used": seeds, "thetas": thetas}, started)
    summarize_x5s(rows, sc, cfg["horizon"])
    paired_x5s(rows, sc)
    plot_x5s(rows, sc)
    boxplot_x5s(rows, sc)


def mean_ci(xs):
    m = sum(xs) / len(xs)
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) if len(xs) > 1 else 0.0
    return m, 1.96 * sd / math.sqrt(len(xs))


def paired_x5s(rows, sc):
    """Paired difference ours - baseline on the same random dirtying sequences (seeds).
    Negative = ours finishes earlier. The reference baseline is proportional, the
    strongest baseline here (static_robust is not work-conserving, so it is a weak reference)."""
    print("X5S paired difference in makespan, ours - baseline, random adversary (mean +/- 95% CI, s)")
    pols = sorted({r["policy"] for r in rows} - {"ours"})
    print(f"  {'Gamma':>6}" + "".join(f"{p[:14]:>20}" for p in pols))
    out = []
    for frac in sc["budget_fractions"]:
        fl = "box" if frac is None else frac
        ours = {r["seed"]: r["makespan"] for r in rows
                if r["budget_fraction"] == fl and r["policy"] == "ours" and r["adversary"] == "random"}
        cells = []
        for p in pols:
            other = {r["seed"]: r["makespan"] for r in rows
                     if r["budget_fraction"] == fl and r["policy"] == p and r["adversary"] == "random"}
            d = [ours[k] - other[k] for k in ours]
            m, ci = mean_ci(d)
            cells.append(f"{m:8.1f} +/- {ci:4.1f}")
            out.append({"budget_fraction": fl, "baseline": p, "n_pairs": len(d), "mean_diff": round(m, 3),
                        "ci95": round(ci, 3), "ours_better_in": sum(x < 0 for x in d),
                        "ties": sum(x == 0 for x in d)})
        print(f"  {str(fl):>6}" + "".join(f"{c:>20}" for c in cells))
    write_csv(os.path.join(out_dir("X5S"), "paired_differences.csv"), out)


def boxplot_x5s(rows, sc):
    plt = _plt()
    if not plt:
        return
    fracs = [f for f in sc["budget_fractions"] if f not in (None, 0.0)]
    pols = sorted({r["policy"] for r in rows} - {"static_robust"})
    fig, axes = plt.subplots(1, len(fracs), figsize=(2.6 * len(fracs), 3.4), sharey=True)
    for ax, f in zip(axes, fracs):
        data = [[r["makespan"] for r in rows if r["budget_fraction"] == f and r["policy"] == p
                 and r["adversary"] == "random"] for p in pols]
        ax.boxplot(data)
        ax.set_xticks(range(1, len(pols) + 1))
        ax.set_xticklabels([p.replace("_like", "") for p in pols], rotation=45, ha="right", fontsize=7)
        ax.set_title(f"Γ = {int(100 * f)}%", fontsize=9)
    axes[0].set_ylabel("makespan (s), random adversary")
    _save(fig, plt, "x5s_random_boxplots.png")


def summarize_x5s(rows, sc, horizon):
    print(f"X5S: makespan (s; {horizon + 1} = some VM unfinished at the horizon)")
    print(f"  {'Gamma':>6} {'policy':15} {'worst':>5} {'by':13} {'random mean +/-95%CI':>19} "
          f"{'worst resent':>12}")
    for frac in sc["budget_fractions"]:
        fl = "box" if frac is None else frac
        for pol in sorted({r["policy"] for r in rows}):
            sel = [r for r in rows if r["budget_fraction"] == fl and r["policy"] == pol]
            worst = max(sel, key=lambda r: (r["makespan"], r["sum_completion"]))
            rnd = [r["makespan"] for r in sel if r["adversary"] == "random"]
            m = sum(rnd) / len(rnd)
            sd = math.sqrt(sum((x - m) ** 2 for x in rnd) / (len(rnd) - 1)) if len(rnd) > 1 else 0.0
            ci = 1.96 * sd / math.sqrt(len(rnd))
            print(f"  {str(fl):>6} {pol:15} {worst['makespan']:5d} {worst['adversary']:13} "
                  f"{m:10.1f} +/- {ci:5.1f} {max(r['resent_pages'] for r in sel):12d}")


def plot_x5s(rows, sc):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("  (matplotlib not installed: skipping X5S figure)")
        return
    fracs = [f for f in sc["budget_fractions"] if f is not None]
    fig, ax = plt.subplots(figsize=(6, 3.6))
    for pol in sorted({r["policy"] for r in rows}):
        worst = [max(r["makespan"] for r in rows if r["budget_fraction"] == f and r["policy"] == pol)
                 for f in fracs]
        ax.plot([100 * f for f in fracs], worst, marker="o", label=pol,
                linewidth=2.5 if pol == "ours" else 1.2)
    ax.set_xlabel("burst budget Γ (% of the maximum total excess)")
    ax.set_ylabel("worst makespan over adversaries (s)")
    ax.legend(fontsize=7)
    fig.tight_layout()
    path = os.path.join(RESULTS, "figures", "x5s_calibrated_worst_makespan.png")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print(f"  figure: {os.path.relpath(path, HERE)}")


# --------------------------------------------------------------------------- shared (stop-time, scale)
STOP_HEURISTICS = ("front_load", "blocker", "last_blocker", "end_burst", "late_burst")


def stop_adversaries(inst, late_vm=None, late_start=None):
    """The heuristic adversary set used at scale: name -> factory."""
    from model.stop_adversaries import Blocker, FrontLoad, LastBlocker
    late_vm = max(range(inst.n), key=lambda i: inst.vms[i].d_max) if late_vm is None else late_vm
    late_start = int(0.4 * inst.horizon) if late_start is None else late_start
    return {"front_load": FrontLoad, "blocker": Blocker, "last_blocker": LastBlocker,
            "end_burst": EndBurst, "late_burst": lambda: LateBurst(late_vm, late_start)}


def worst_over(inst, thetas, factory, advs):
    """Empirical worst case of a policy over a set of heuristic adversaries:
    (makespan, adversary name, unfinished count, resent pages)."""
    from model.simulate import run_stop
    best = None
    for name, make in advs.items():
        tr = run_stop(inst, thetas, factory(), make())
        sent = sum(sum(a) for a in tr.allocations)
        first = sum(v.memory for v in inst.vms) - sum(s.unsent for s in tr.states[-1])
        cand = (tr.makespan, tr.sum_completion, name,
                sum(c > inst.horizon for c in tr.completion), sent - first)
        if best is None or cand[:2] > best[:2]:
            best = cand
    return {"makespan": best[0], "worst_adversary": best[2], "unfinished": best[3],
            "resent_pages": best[4]}


def replicate_tiers(vms, n):
    """n VMs cycling through the calibrated tiers (web, app, db, web, ...)."""
    return [VMSpec(f"{vms[i % len(vms)].name}{i // len(vms)}", vms[i % len(vms)].memory,
                   vms[i % len(vms)].wws, vms[i % len(vms)].d_min, vms[i % len(vms)].d_max)
            for i in range(n)]


def _plt():
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt
    except ImportError:
        return None


def _save(fig, plt, name):
    fig.tight_layout()
    path = os.path.join(RESULTS, "figures", name)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print(f"  figure: {os.path.relpath(path, HERE)}")


# --------------------------------------------------------------------------- X6
def x6_wrong_estimates(quick):
    """Estimate-driven baselines form their dirty-rate estimate from a recent window.
    A VM that is quiet (d_min) and then bursts from `start` on makes that estimate wrong.
    Sweep the burst start and the bursting VM; report each policy's makespan and its
    degradation relative to the no-burst run (Gamma = 0)."""
    from model.simulate import run_stop
    cfg, vms, _ = load_calibrated()
    sc = cfg["stop"]
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    xc = {"budget_fraction": 0.1, "starts": [0, 30, 60, 90] if quick else [0, 15, 30, 45, 60, 75, 90],
          "burst_vms": [0, 2]}
    thetas = [sc["theta_pages"]] * len(vms)
    total_excess = sum(v.d_max - v.d_min for v in vms) * cfg["horizon"]
    mk = lambda b: Instance(vms, cfg["bandwidth_pages"], cfg["horizon"], budget=b, wws_order=cfg["wws_order"])
    nominal = {p: run_stop(mk(0), thetas, f(), NominalAdversary()).makespan for p, f in POLICIES.items()}
    inst = mk(int(xc["budget_fraction"] * total_excess))
    rows = []
    for vi in xc["burst_vms"]:
        for st in xc["starts"]:
            for p, f in POLICIES.items():
                tr = run_stop(inst, thetas, f(), LateBurst(vi, st))
                rows.append({"burst_vm": vms[vi].name, "burst_start": st, "policy": p,
                             "makespan": tr.makespan, "nominal_makespan": nominal[p],
                             "degradation": tr.makespan - nominal[p],
                             **{f"stop_{v.name}": c for v, c in zip(vms, tr.completion)}})
    write_csv(os.path.join(out_dir("X6"), "wrong_estimates.csv"), rows)
    write_meta("X6", {**xc, "thetas": thetas, "config": "configs/x5_calibrated.json"}, started)
    print("X6: makespan (s) when one VM is quiet and then bursts (Gamma 10%); nominal = no bursts")
    pols = sorted(POLICIES)
    for vi in xc["burst_vms"]:
        print(f"  burst on {vms[vi].name}: " + " ".join(f"{p[:12]:>12}" for p in pols))
        print(f"  {'nominal':>16}" + "".join(f"{nominal[p]:13d}" for p in pols))
        for st in xc["starts"]:
            sel = {r["policy"]: r["makespan"] for r in rows if r["burst_vm"] == vms[vi].name and r["burst_start"] == st}
            print(f"  {'start ' + str(st):>16}" + "".join(f"{sel[p]:13d}" for p in pols))
    plt = _plt()
    if plt:
        fig, axes = plt.subplots(1, len(xc["burst_vms"]), figsize=(9, 3.4), sharey=True)
        for ax, vi in zip(axes, xc["burst_vms"]):
            for p in pols:
                ys = [next(r["makespan"] for r in rows if r["policy"] == p and r["burst_vm"] == vms[vi].name
                           and r["burst_start"] == st) for st in xc["starts"]]
                ax.plot(xc["starts"], ys, marker="o", label=p, linewidth=2.5 if p == "ours" else 1.2)
            ax.set_title(f"burst on {vms[vi].name}")
            ax.set_xlabel("burst start (s)")
        axes[0].set_ylabel("makespan (s)")
        axes[-1].legend(fontsize=7)
        _save(fig, plt, "x6_wrong_estimates.png")


class NominalAdversary:
    """Adversary that always picks d_min (used for nominal, no-burst runs)."""
    name = "nominal"

    def reset(self, inst):
        self.inst = inst

    def choose(self, obs, alloc, used):
        return tuple(vm.d_min for vm in self.inst.vms)


# --------------------------------------------------------------------------- X7
def x7_failure_regimes(quick):
    """Where does everything fail? (a) more VMs at a constant bandwidth per VM;
    (b) link load rho = sum d_max / B from light to overloaded (n = 3), which also
    covers the 40 Mbit/s and 1 Gbit/s sensitivity points. Worst makespan over the
    heuristic adversaries; the horizon grows with the first-copy time so that the
    cap does not decide the result by itself."""
    cfg, vms, _ = load_calibrated()
    sc = cfg["stop"]
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    xc = {"ns": [3, 6, 12] if quick else [3, 6, 12, 24],
          "bandwidths": [1280, 5120, 8192, 16384, 32768],
          "_bandwidths_note": "pages/s: 1280 ~ 40 Mbit/s, 8192 ~ 256 Mbit/s (calibrated), 32768 ~ 1 Gbit/s",
          "budget_fraction": 0.05, "horizon_factor": 2.0, "min_horizon": 150}
    pols = [p for p in sorted(POLICIES) if not (quick and p == "vmbuddies_like")]
    rows = []

    def one(part, n, bw):
        vv = replicate_tiers(vms, n)
        first_copy = sum(v.memory for v in vv) / bw
        horizon = max(xc["min_horizon"], int(xc["horizon_factor"] * first_copy))
        budget = int(xc["budget_fraction"] * sum(v.d_max - v.d_min for v in vv) * horizon)
        inst = Instance(vv, bw, horizon, budget=budget, wws_order=cfg["wws_order"])
        thetas = [sc["theta_pages"]] * n
        for p in pols:
            w = worst_over(inst, thetas, POLICIES[p], stop_adversaries(inst))
            rows.append({"part": part, "n": n, "bandwidth_pages": bw, "horizon": horizon,
                         "rho_dmax": round(sum(v.d_max for v in vv) / bw, 3),
                         "rho_dmin": round(sum(v.d_min for v in vv) / bw, 3),
                         "first_copy_s": round(first_copy, 1), "budget_pages": budget, "policy": p, **w})

    for n in xc["ns"]:
        one("vms", n, int(cfg["bandwidth_pages"] * n / 3))
    for bw in xc["bandwidths"]:
        one("load", 3, bw)
    write_csv(os.path.join(out_dir("X7"), "failure_regimes.csv"), rows)
    write_meta("X7", {**xc, "policies": pols, "thetas": sc["theta_pages"]}, started)
    print("X7: worst makespan over heuristic adversaries, as a multiple of the first-copy time "
          "(unfinished VMs in brackets)")
    for part, key in (("vms", "n"), ("load", "bandwidth_pages")):
        sub = [r for r in rows if r["part"] == part]
        print(f"  part {part}: {'':14}" + " ".join(f"{p[:12]:>13}" for p in pols))
        for v in sorted({r[key] for r in sub}):
            rr = {r["policy"]: r for r in sub if r[key] == v}
            r0 = next(iter(rr.values()))
            label = f"{key}={v} rho={r0['rho_dmax']}"
            print(f"  {label:>26}" + "".join(
                f"{rr[p]['makespan'] / r0['first_copy_s']:9.2f}{'(' + str(rr[p]['unfinished']) + ')':>4}"
                if rr[p]["unfinished"] else f"{rr[p]['makespan'] / r0['first_copy_s']:13.2f}" for p in pols))
    plt = _plt()
    if plt:
        fig, axes = plt.subplots(1, 2, figsize=(9, 3.4))
        for ax, (part, key, xl) in zip(axes, (("vms", "n", "number of VMs (B per VM constant)"),
                                             ("load", "rho_dmax", "link load  Σ d_max / B"))):
            sub = [r for r in rows if r["part"] == part]
            for p in pols:
                pts = sorted((r[key], r["makespan"] / r["first_copy_s"]) for r in sub if r["policy"] == p)
                ax.plot([a for a, _ in pts], [b for _, b in pts], marker="o", label=p,
                        linewidth=2.5 if p == "ours" else 1.2)
            ax.set_xlabel(xl)
            if part == "load":
                ax.set_xscale("log")
        axes[0].set_ylabel("worst makespan / first-copy time")
        axes[1].legend(fontsize=7)
        _save(fig, plt, "x7_failure_regimes.png")


# --------------------------------------------------------------------------- X8
def x8_overhead(quick):
    """Decision cost: mean time per allocate() call of each policy over a full run
    (calibrated tiers replicated to n VMs, Blocker adversary), and the exact solver's
    time on tiny instances for contrast."""
    from model.simulate import run_stop
    from model.stop_adversaries import Blocker
    from solvers.stopping import TooLarge, online_stop
    cfg, vms, _ = load_calibrated()
    sc = cfg["stop"]
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    xc = {"ns": [3, 10, 30, 100] if quick else [3, 10, 30, 100, 300, 1000],
          "slow_policy_max_n": 30, "budget_fraction": 0.05}
    rows = []
    for n in xc["ns"]:
        vv = replicate_tiers(vms, n)
        inst = Instance(vv, int(cfg["bandwidth_pages"] * n / 3), cfg["horizon"],
                        budget=int(xc["budget_fraction"] * sum(v.d_max - v.d_min for v in vv) * cfg["horizon"]),
                        wws_order=cfg["wws_order"])
        for p, f in POLICIES.items():
            if p in ("vmbuddies_like", "static_robust") and n > xc["slow_policy_max_n"]:
                continue
            pol = f()
            times = []
            inner = pol.allocate

            def timed(obs, inner=inner, times=times):
                t0 = time.perf_counter()
                out = inner(obs)
                times.append(time.perf_counter() - t0)
                return out
            pol.allocate = timed
            run_stop(inst, [sc["theta_pages"]] * n, pol, Blocker(), check=False)
            rows.append({"kind": "policy", "name": p, "n": n, "decisions": len(times),
                         "mean_ms": round(1000 * sum(times) / len(times), 4),
                         "max_ms": round(1000 * max(times), 4)})
    rng = random.Random(8)
    for T in (3, 4, 5, 6):
        for n in (2, 3):
            vv = []
            for i in range(n):
                m = rng.randint(3, 5)
                vv.append(VMSpec(f"v{i}", m, m, 0, 2))
            inst = Instance(vv, 3, T, budget=2, wws_order="first")
            t0 = time.perf_counter()
            try:
                online_stop(inst, [1] * n)
                ms = round(1000 * (time.perf_counter() - t0), 2)
            except TooLarge:
                ms = ""
            rows.append({"kind": "exact_solver", "name": "online_stop", "n": n, "decisions": 1,
                         "mean_ms": ms, "max_ms": ms, "T": T})
    write_csv(os.path.join(out_dir("X8"), "overhead.csv"), rows)
    write_meta("X8", xc, started)
    print("X8: mean time per decision (ms), calibrated tiers replicated to n VMs")
    pols = sorted(POLICIES)
    print(f"  {'n':>6}" + "".join(f"{p[:12]:>14}" for p in pols))
    for n in xc["ns"]:
        rr = {r["name"]: r["mean_ms"] for r in rows if r["kind"] == "policy" and r["n"] == n}
        print(f"  {n:6d}" + "".join(f"{rr[p]:14.3f}" if p in rr else f"{'-':>14}" for p in pols))
    print("  exact online_stop (whole game, tiny instances):")
    for r in rows:
        if r["kind"] == "exact_solver":
            print(f"    n={r['n']} T={r['T']}: {r['mean_ms']} ms")
    plt = _plt()
    if plt:
        fig, ax = plt.subplots(figsize=(5.5, 3.4))
        for p in pols:
            pts = [(r["n"], r["mean_ms"]) for r in rows if r["kind"] == "policy" and r["name"] == p]
            ax.plot([a for a, _ in pts], [b for _, b in pts], marker="o", label=p,
                    linewidth=2.5 if p == "ours" else 1.2)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlabel("number of VMs")
        ax.set_ylabel("mean time per decision (ms)")
        ax.legend(fontsize=7)
        _save(fig, plt, "x8_overhead.png")


# --------------------------------------------------------------------------- X9
def x9_sensitivity(quick):
    """Sensitivity of the calibrated stop-time comparison to the assumed parameters:
    the downtime threshold theta, the order in which WWS pages are sent (wws_order),
    and d_min as a fraction of d_max (an ASSUMPTION in the config)."""
    cfg, vms, _ = load_calibrated()
    sc = cfg["stop"]
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    xc = {"thetas": [1229, 2457, 4915], "_thetas_note": "150 / 300 / 600 ms at 8192 pages/s",
          "wws_orders": ["first", "last"], "dmin_fractions": [0.1, 0.25, 0.5],
          "budget_fractions": [0.05, 0.1]}
    pols = [p for p in sorted(POLICIES) if not (quick and p == "vmbuddies_like")]
    rows = []

    def one(param, value, theta, order, dmin_frac, gfrac):
        vv = [VMSpec(v.name, v.memory, v.wws, int(round(dmin_frac * v.d_max)), v.d_max) for v in vms]
        budget = int(gfrac * sum(v.d_max - v.d_min for v in vv) * cfg["horizon"])
        inst = Instance(vv, cfg["bandwidth_pages"], cfg["horizon"], budget=budget, wws_order=order)
        for p in pols:
            w = worst_over(inst, [theta] * len(vv), POLICIES[p], stop_adversaries(inst))
            rows.append({"parameter": param, "value": value, "budget_fraction": gfrac,
                         "theta": theta, "wws_order": order, "dmin_fraction": dmin_frac,
                         "policy": p, **w})

    for g in xc["budget_fractions"]:
        for th in xc["thetas"]:
            one("theta", th, th, cfg["wws_order"], 0.25, g)
        for o in xc["wws_orders"]:
            one("wws_order", o, sc["theta_pages"], o, 0.25, g)
        for fr in xc["dmin_fractions"]:
            one("dmin_fraction", fr, sc["theta_pages"], cfg["wws_order"], fr, g)
    write_csv(os.path.join(out_dir("X9"), "sensitivity.csv"), rows)
    write_meta("X9", {**xc, "policies": pols}, started)
    print("X9: worst makespan (s) over heuristic adversaries; * = best policy in the row")
    print(f"  {'Gamma':>5} {'parameter':>14} {'value':>6}" + "".join(f"{p[:12]:>13}" for p in pols))
    for g in xc["budget_fractions"]:
        for param in ("theta", "wws_order", "dmin_fraction"):
            for v in dict.fromkeys(r["value"] for r in rows if r["parameter"] == param):
                rr = {r["policy"]: r["makespan"] for r in rows
                      if r["parameter"] == param and r["value"] == v and r["budget_fraction"] == g}
                best = min(rr.values())
                print(f"  {g:5} {param:>14} {str(v):>6}" + "".join(
                    f"{rr[p]:12d}{'*' if rr[p] == best else ' '}" for p in pols))


EXPERIMENTS = {"X1": x1_model_agreement, "X2": x2_box_p1, "X3": x3_budget_value,
               "X3S": x3s_stop_time, "X4": x4_policies_vs_optimum, "X5": x5_comparison,
               "X5S": x5s_calibrated_stop, "X6": x6_wrong_estimates,
               "X7": x7_failure_regimes, "X8": x8_overhead, "X9": x9_sensitivity}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="small, fast version")
    ap.add_argument("--only", nargs="*", choices=sorted(EXPERIMENTS), help="run only these")
    args = ap.parse_args()
    global RESULTS
    if args.quick:  # never overwrite the full results with the small pipeline check
        RESULTS = os.path.join(HERE, "..", "Results", "quick")
    os.makedirs(os.path.join(RESULTS, "figures"), exist_ok=True)
    for exp_id in args.only or list(EXPERIMENTS):
        t0 = time.time()
        EXPERIMENTS[exp_id](args.quick)
        print(f"  [{exp_id} took {time.time() - t0:.1f} s]\n")


if __name__ == "__main__":
    main()
