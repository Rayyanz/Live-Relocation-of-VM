# A06 defence: presentation script

**Robust Bandwidth Allocation for Concurrent Live VM Migration**  
Muhammad Usaid Javaid (26i-7815) · Syed Muhammad Rayyan (26i-7827)

Slides: A06_Defence_Presentation.pptx (the same text is in each slide’s speaker notes).

Total speaking time: about 15 minutes. Speakers alternate by block, so each of you presents work you can defend. Rehearse it in your own words; do not read it out.

| # | Slide | Speaker | Time |
|---|---|---|---|
| 1 | When Does Observing Help? | Rayyan | 30 seconds |
| 2 | Many VMs, one link, unknown dirty rates | Rayyan | 1 minute |
| 3 | Two VMs, 8 pages of link capacity | Rayyan | 1 minute |
| 4 | Every fixed plan fails; adapting succeeds | Rayyan | 1 minute 15 seconds |
| 5 | Related work gives no worst-case guarantee | Usaid | 1 minute |
| 6 | The first objective hid the value of adapting | Usaid | 1 minute |
| 7 | Research question | Usaid | 30 seconds |
| 8 | Observing helps only under a budget | Usaid | 1 minute 15 seconds |
| 9 | RCF re-decides every step | Rayyan | 1 minute 30 seconds |
| 10 | A small count model we could check exhaustively | Rayyan | 1 minute |
| 11 | RCF reaches the online optimum in 90% of held-out cases | Usaid | 1 minute |
| 12 | Lowest worst case at every finite budget | Usaid | 1 minute 15 seconds |
| 13 | It holds up as VMs grow and assumptions change | Rayyan | 1 minute |
| 14 | What our evidence does not show | Rayyan | 1 minute |
| 15 | Observing helps when the adversary has a budget | Usaid | 45 seconds |
| 16 | Questions? | Both | 15 seconds |

## Script

### Slide 1: When Does Observing Help?
*Speaker: Rayyan · about 30 seconds*

Good morning. We are Syed Muhammad Rayyan and Muhammad Usaid Javaid, and our project is A06, robust bandwidth allocation for concurrent live VM migration.

Our refined title is a question: when does observing help? When several virtual machines migrate at once over one network link, and we do not know exactly how fast each one will dirty its memory, should the controller keep watching and re-allocate bandwidth, or is a plan fixed in advance just as good? We will show that the answer depends on the kind of uncertainty, prove it in two propositions, and then present our allocation rule, RCF, and the experiments that test it.

### Slide 2: Many VMs, one link, unknown dirty rates
*Speaker: Rayyan · about 1 minute*

Live migration moves a running VM from one physical host to another. In pre-copy, the first round copies every memory page while the VM keeps running. The VM keeps writing to memory, so some pages that were already copied become dirty and have to be sent again. When what remains is small enough, the VM is paused for stop-and-copy, the last pages and the CPU state are sent, and the VM resumes on the destination.

Downtime is roughly the remaining data divided by the bandwidth, plus a fixed overhead. Pre-copy only converges if the VM dirties pages more slowly than its bandwidth can send them.

Now add two difficulties. First, several VMs often have to move together, for example when a host needs urgent maintenance, and they share one link, so bandwidth given to one VM slows the others. Second, the dirty rate depends on the workload and can change at any time.

The assigned brief asks how dynamically adjusting the shared bandwidth can reduce, and give guarantees on, the remaining dirty pages under that uncertainty.

### Slide 3: Two VMs, 8 pages of link capacity
*Speaker: Rayyan · about 1 minute*

This small example carries the whole idea of the project. Two VMs share a link that sends 2 pages per step, for 4 steps, so 8 pages in total.

A has 5 pages of memory and a threshold of 1, so it must receive 4 pages before it can stop, or 5 if a burst hits it. B has 3 pages and a threshold of 0, so it needs 3 pages, or 4 if it is hit.

The adversary has a budget of one burst. Without the burst the two VMs need 7 of the 8 pages, so there is one page of slack. With the burst they need all 8.

The burst can always land, because each VM’s working-set page is sent first and is clean right after the transfer, so it can be dirtied in the same step.

### Slide 4: Every fixed plan fails; adapting succeeds
*Speaker: Rayyan · about 1 minute 15 seconds*

First, any fixed plan. A fixed plan decides every allocation before it sees anything. If it gives A 4 pages or fewer, the adversary hits A, which then needs 5. If it gives A 5 or more, B gets at most 3, so the adversary hits B, which then needs 4. Either way a VM misses the horizon, so the best fixed plan has worst-case makespan 5.

Now an online controller, which observes after each step. It spends the spare page on whichever VM the burst actually hits. The table shows one winning strategy. If the burst comes early, what is left is an exact fit. If the adversary waits, the controller finishes B at step 2, because B’s threshold is 0 and even one late page would stop it from stopping. If the adversary saves the burst for the last step, A can absorb it, because A’s threshold is 1. So the online controller guarantees 4.

Other first moves also work, for example (1,1) or (0,2); the important thing is not to waste bandwidth in the first step. Our exact solver confirms the value 4. This instance is Proposition 2.

### Slide 5: Related work gives no worst-case guarantee
*Speaker: Usaid · about 1 minute*

We read the starting papers in the brief and searched beyond them. The closest are on this slide.

GeoMig, by Cerroni and Esposito, solves bandwidth allocation for concurrent migrations as a geometric program. It computes the allocation once, before the transfer starts, and treats dirty rates as known inputs.

VMbuddies, by Liu and He, re-allocates at the end of every window so related VMs finish together, but it uses point predictions of the dirty rate, and its optimality result holds only for known, constant rates.

COMMA, by Zheng and colleagues, sets each VM’s bandwidth from its estimated maximum dirty rate and coordinates multi-tier VMs. Ayoub and colleagues assign bandwidth once at admission with a single constant worst-case rate.

So the gap is: none of these models dirtying uncertainty as a budget of bursts shared across VMs and time, and none asks when observing progress actually beats a fixed plan. That is the question we study.

### Slide 6: The first objective hid the value of adapting
*Speaker: Usaid · about 1 minute*

Our first formulation followed the brief literally: minimise the worst-case number of remaining pages at a fixed deadline. Experiment X3 found that adaptation gave no improvement in any of 280 cases. The reason is simple: the adversary keeps its burst for the final step and dirties pages right after the last transfer. At the deadline there is no time left to react.

So we changed the objective to the worst-case time until all VMs reach their stopping thresholds, the makespan. A VM stops as soon as it is below its threshold and is then frozen, so the adversary can no longer wait for a known final step.

This change does not tilt things in favour of adaptation. Stopping at the threshold is never worse, because waiting cannot make that VM finish earlier, and real pre-copy migration stops this way.

Under the new objective, X3S shows observation strictly helps in 28 of 400 cases with a positive budget, mostly at budgets 1 and 2, and in 19 of them the online controller finishes while the best fixed plan fails. With no uncertainty, or with box uncertainty, it never helps, and that second fact we prove.

### Slide 7: Research question
*Speaker: Usaid · about 30 seconds*

This is our consolidated research question. We allocate bandwidth adaptively to minimise the worst-case makespan, over all dirtying sequences the uncertainty set allows.

We study two uncertainty sets. In the box set, each VM can dirty anything between its minimum and maximum rate in every step. In the budgeted set, the adversary may only exceed the minimum by a total budget Gamma, shared across all VMs and steps.

The scope is a count model with one shared link. A real hypervisor, multi-link networks, and compression or deduplication are outside it.

### Slide 8: Observing helps only under a budget
*Speaker: Usaid · about 1 minute 15 seconds*

We prove two propositions.

Proposition 1 is for box uncertainty. The worst-case makespan of the best online controller equals that of the best fixed plan, and both equal the best plan against the sequence where every VM always dirties at d_max.

The proof rests on a monotonicity lemma. Fix one VM and a plan. Unsent pages are always sent first and dirtying only touches pages already sent, so the unsent count is the same whatever the dirtying. The dirty count, capped by the sent working-set pages, can only grow when the rate grows. So more dirtying never lets a VM stop earlier. Under a fixed plan, a stopped VM’s share is not redistributed, so each VM can be treated separately. In the box set, the all-d_max sequence dominates every other, so it is a worst case. Against it, observing reveals nothing, so the online controller can do no better than some fixed plan; and it can always copy the best fixed plan, so it does no worse.

Proposition 2 is for budgeted uncertainty: there are instances where online is strictly better. Our witness is the worked scenario: 4 against 5.

We also checked Proposition 1 on 200 random instances in experiment X2, and it held in all of them.

### Slide 9: RCF re-decides every step
*Speaker: Rayyan · about 1 minute 30 seconds*

Our allocation rule is called RCF. It runs every step on the VMs still migrating.

One: it computes G, an upper bound on the burst budget the adversary has left: the original budget minus the excess dirtying observed. It is an upper bound because the working-set cap can absorb some attempted dirtying we never see, so the adversary may have spent more than we observed, never less.

Two: for each VM it computes the finish need, the smallest bandwidth that guarantees the VM stops this step even under the worst dirtying G allows. If all finish needs fit the link together, it gives each exactly its need and everything stops.

Three: otherwise it serves the hardest VM first, measured by tau, the robust standalone time: how many steps the VM would need alone if the adversary front-loaded its remaining budget against it.

Four: it keeps unstarted VMs closed and commits to the previous lead VM. A VM that has not started has nothing that can be re-dirtied. This rule came from version 1, which kept all three calibrated VMs open for about 115 seconds and re-sent about 152,000 pages against 101,000 for proportional.

Five: hostages, VMs whose worst one-step dirtying exceeds their threshold, are opened early. In the worked example, B is the hostage.

Six: a two-pass fill. The first pass only gives bandwidth where it actually reduces remaining work; the second hands out the rest. This came from instance 387 of X4. RCF v2 was then frozen and tested once on an untouched seed, 31415.

### Slide 10: A small count model we could check exhaustively
*Speaker: Rayyan · about 1 minute*

We chose a small count-based Python model rather than a real hypervisor. It isolates the allocation problem, gives us full control over the uncertainty, and lets us search every allocation and adversary choice on small instances, so we can compute exact optimal values.

Each VM is described by unsent pages U and dirty pages D. One step is: allocate bandwidth; transfer, unsent pages first; dirtying, where only already-sent, clean working-set pages can become dirty; and a stop check, where a VM whose remaining pages R are at most its threshold stops and is frozen.

To validate it, experiment X1 compared the count model with an independent page-level simulator, which tracks individual pages and does not reuse the count code: 29,923 steps, zero mismatches. The full suite of 43 tests passes, and Proposition 1 held on all 200 random instances.

What this does not show: it does not show real hypervisor downtime, since we tested none, and it does not show RCF is always optimal.

### Slide 11: RCF reaches the online optimum in 90% of held-out cases
*Speaker: Usaid · about 1 minute*

Experiment X4 compares each policy against the exact online optimum, computed by our minimax solver, on small instances. These were held-out instances from seed 31415, which never influenced the design of RCF.

We count only the 127 instances where the optimal controller itself finishes within the horizon. That is the fair comparison: in the other 273 even the optimum fails, and every policy trivially matches it, which would inflate everyone’s score.

On those 127, RCF reaches the optimum in 114, about 90 percent. The best baseline, VMbuddies-like, reaches it in 65, about 51 percent. Over all 400, RCF is optimal in 387.

The design-informed seed, 2024, shows the same ordering: 132 of 148 for RCF against 94 for VMbuddies-like.

RCF is not always optimal: it misses in 13 of 400 held-out instances, and in instance 387 of X4, which shaped the two-pass fill, it gets 5 against the optimum’s 4.

### Slide 12: Lowest worst case at every finite budget
*Speaker: Usaid · about 1 minute 15 seconds*

At calibrated scale we cannot search every adversary choice, so we use realistic parameters and several heuristic adversaries. Link speed, memory and maximum dirty rates come from COMMA, and working-set sizes from VMbuddies. Minimum rates at 25 percent of maximum, a threshold of 300 milliseconds of link time, the 150-second horizon, and the budget fractions are our own assumptions.

The table shows the worst makespan over five heuristic adversaries and 30 random seeds. RCF is lowest at every finite budget, 3 to 4 seconds below proportional, which is the strongest baseline.

Under box uncertainty every policy gets 151, meaning unfinished. That is expected: the database VM’s maximum dirty rate, 3,840 pages per second, is above its threshold of 2,457 pages, so the adversary can keep it from stopping forever.

In the paired random runs every policy faces the same dirtying sequence for each seed. RCF finishes 3.2 to 8.2 seconds earlier than proportional on average, and ahead in all 30 seeds.

An important caveat: these worst cases are lower bounds, because a stronger adversary could exist. The blocker adversary was the strongest whenever the budget was positive.

### Slide 13: It holds up as VMs grow and assumptions change
*Speaker: Rayyan · about 1 minute*

Three more experiments. X7 looks for failure regimes. As the number of VMs grows from 3 to 24, with bandwidth per VM kept constant, RCF stays at about 1.10 to 1.12 times the first-copy time. Equal and COMMA-like leave a VM unfinished from 12 VMs onwards, and VMbuddies-like rises from 1.40 to 1.81 times. Every policy fails at 40 megabits per second, where the total maximum dirty rate is about 3.8 times the link capacity, so no allocation can help.

X8 measures overhead. RCF takes about 0.21 milliseconds per decision for 3 VMs, 6.2 for 100, and 67 for 1,000. That is far slower than proportional, but still small. These timings are from one machine and are indicative only.

X9 varies the assumptions we chose ourselves: threshold, working-set order, minimum rate and budget. In all 16 settings RCF is best or tied best. It ties with proportional when the working set is sent last, and at a 150-millisecond threshold with a 10 percent budget every policy fails. This suggests the result does not hinge on one setting, but it does not prove it holds everywhere.

### Slide 14: What our evidence does not show
*Speaker: Rayyan · about 1 minute*

We want to be clear about what our evidence does not show.

Negative or inconclusive results. Under the original fixed-deadline objective, adaptation never helped, in 0 of 280 cases. RCF is not always optimal: it misses the exact optimum in 13 of 400 held-out instances. In X6, where one VM starts bursting late, RCF starts lower but loses up to 9 seconds while the baselines lose about 8, so we cannot claim it is more robust to wrong estimates. And under box uncertainty at calibrated scale, every policy fails.

Limitations. Our model is a count model and was never run against a real hypervisor, so we report no measured downtime. It has one shared link. At calibrated scale the worst cases are lower bounds from heuristic adversaries. And RCF has no proven performance bound; we state its performance as a conjecture supported by the experiments.

### Slide 15: Observing helps when the adversary has a budget
*Speaker: Usaid · about 45 seconds*

To answer the research question: in our model, adaptive bandwidth allocation can reduce the worst-case migration makespan under budgeted dirtying uncertainty, but observing gives no advantage under box uncertainty. These findings are exact on small instances. At calibrated scale RCF achieves the lowest worst-case makespan against the adversaries we tested.

Our contribution is the count model with its working-set cap, the stop-time formulation, the two propositions explaining when observing helps, the exact solvers, and the RCF rule.

For further work: lookahead could fix hard cases like instance 387, a mathematical bound for RCF remains open, and the model and rule should be validated on a real hypervisor with real dirty-page traces.

### Slide 16: Questions?
*Speaker: Both · about 15 seconds*

Thank you. We are happy to take questions. All code, tests and raw results are in the submission, and the test suite can be run live with python run_tests.py.

---

## Questions the supervisor may ask, with answers

Answer in your own words; these are the facts each answer needs. File references point to `Simulation/` and `Results/` in the submission.

### Problem and formulation

**Q1. Why did you change the objective from remaining pages at a deadline to makespan? Isn't that just choosing a problem where your method wins?**
Under the fixed-deadline objective the adversary keeps its burst for the final step and dirties pages right after the last transfer, so no controller can react; X3 found adaptation helped in 0 of 280 cases. The stop-time objective is the more realistic one: real pre-copy stops a VM as soon as the remainder is below the threshold. Stopping early is never worse, because waiting cannot make that VM finish sooner and freeing its bandwidth cannot hurt the others. And it does not favour adaptation in general: under box uncertainty we prove adaptation still gives nothing (Proposition 1).

**Q2. What is the difference between box and budgeted uncertainty?**
Box: in every step each VM may dirty anything in [d_min, d_max], independently. Budgeted: the total excess above d_min, summed over all VMs and steps, is at most Γ (Simulation/model/uncertainty.py). So the adversary must choose where and when to spend its bursts, and that choice is what observing reveals.

**Q3. Why is a VM that never stops charged T + 1?**
The makespan needs a finite value for comparison. T + 1 ranks “did not finish” as worse than any finishing time. At calibrated scale T = 150 s, so 151 means unfinished.

**Q4. Why does a fixed plan waste a stopped VM’s share?**
A fixed plan is chosen before the migration starts and does not observe anything, including when a VM stops. Redistributing that share would require observing the stop, which is exactly what an online controller does (solvers/stopping.py).

**Q5. What is the working-set cap and why do you need it?**
Only pages of the writable working set that have already been sent and are currently clean can become dirty. Without the cap, a count model can produce more dirty pages than exist, or dirty pages that were never sent. The cap keeps the counts physically meaningful; it is the part of the model we added to the counting idea from the pre-copy literature.

### Propositions

**Q6. Walk us through the proof of Proposition 1.**
Lemma: fix one VM and a fixed allocation; compare two dirtying sequences, the second at least the first in every step. Unsent pages are sent first, and dirtying only touches sent pages, so U is identical in both, and so is the cap. The update D′ = min(max(D − leftover, 0) + δ, cap) is monotone in D and δ, so the higher sequence has at least as many remaining pages in every step and stops no earlier. Under a fixed plan VMs do not interact, so the makespan is monotone too. In the box set the all-d_max sequence dominates every other, so it is a worst case for every fixed plan. Against it observing reveals nothing, so any online controller behaves like some fixed plan (≥ best fixed); and online can copy the best fixed plan (≤). Hence equal.

**Q7. Does Proposition 1 hold if dirty pages were sent before unsent pages?**
Not necessarily: the lemma uses “unsent first” to make U independent of dirtying. We checked that this assumption matters in the code: switching the transfer to dirty-first makes 4 of the 43 tests fail (the page-level agreement test and three hand cases).

**Q8. In Proposition 2, why can the burst always land?**
Each VM’s working-set page is sent first, and immediately after the transfer it is clean, so it can be dirtied in that same step. The proposition is shown for Γ = 1 with the working set sent first.

**Q9. Is (2, 0) the only correct first move in the worked example?**
No. (2, 0), (1, 1) and (0, 2) all guarantee makespan 4; what loses is a first move that wastes link capacity, which gives 5. Table 4 shows one winning strategy; the exact solver confirms the value 4 (tests/test_stopping.py).

**Q10. Why is B the hostage and not A?**
B’s threshold is 0 and a burst can dirty its one working-set page, so a burst in the final step would stop B from stopping. A’s threshold is 1, so A can absorb a one-page burst in the last step and still stop. That is why the controller finishes B early.

**Q11. Did you prove anything about RCF itself?**
No. RCF’s performance is stated as a conjecture supported by experiments. A lower bound / performance guarantee was considered and deliberately not pursued; it is listed as further work.

### RCF design

**Q12. Why is G only an upper bound on the remaining budget?**
The budget is charged on the dirtying the adversary chooses, but the working-set cap can absorb part of it, so the controller may observe less excess than was spent. The true remaining budget is therefore at most G. Using the upper bound keeps RCF conservative.

**Q13. How is the finish need computed?**
For each VM, the smallest bandwidth b such that the VM is guaranteed to reach its threshold this step under the worst one-step dirtying G allows. The residual after one step is non-increasing in b, so a binary search finds it (policies/ours.py).

**Q14. Why “keep VMs closed”? Isn’t starting everyone early better?**
An unstarted VM has no sent pages that can be re-dirtied; once started it is exposed until it stops. RCF v1 kept all three calibrated VMs open for about 115 s and re-sent about 152,000 pages, against about 101,000 for proportional. Keeping VMs closed and committing to the lead VM reduces the time several VMs are exposed at once. Hostages are the exception and are opened early.

**Q15. What happened with instance 387?**
Bandwidth was wasted on a VM whose only remaining page was re-dirtied every step. The two-pass fill (useful pages first, then leftovers) was added because of it. It still does not solve 387: RCF scores 5 against the optimum’s 4; solving it needs lookahead that forces the adversary to spend earlier. A “force” rule fixed 387 but was 9 to 13 instances worse per 300 elsewhere, so we rejected it.

**Q16. How do you know you did not overfit RCF to the test instances?**
RCF v2 was frozen before being run once on an untouched seed, 31415. Design used seeds 2 and 7 and the X4 design set (seed 2024). Any further change would require a new untouched seed.

### Experiments

**Q17. Why a Python count model and not a real hypervisor or a large simulator?**
It isolates the allocation problem, gives full control of the uncertainty, and makes exhaustive minimax search possible on small instances, so we can compare against the true optimum. The cost is that we report no measured downtime; that is stated as a limitation.

**Q18. How do you know the count model is correct?**
X1: an independent page-level simulator that tracks individual pages and does not reuse the count model’s update code agreed over 29,923 steps with 0 mismatches. Plus hand-solved cases (e.g., M = 4, b = 2, d = 1, θ = 1 finishes in 3 steps) and 43 passing tests.

**Q19. Why count only the 127 instances where the optimum finishes in X4?**
In the other 273 even the optimal controller misses the horizon, so every policy matches the optimum trivially; including them inflates all scores. Over all 400, RCF is optimal in 387 and the best baseline in 338.

**Q20. Your calibrated worst cases come from heuristic adversaries. What does that mean for the claims?**
The worst makespan observed is a lower bound on the true worst case: a different adversary might do worse. So RCF’s advantage at calibrated scale is shown against the adversaries tested (front_load, blocker, last_blocker, end_burst, late_burst and random), not proven. The blocker was strongest whenever Γ > 0.

**Q21. Why does every policy get 151 under box uncertainty at calibrated scale?**
The database VM’s maximum dirty rate is 3,840 pages/s, above its threshold of 2,457 pages, so an adversary dirtying at d_max every step keeps it from stopping. No allocation can fix that; it is a property of the scenario.

**Q22. Where do the calibrated parameters come from?**
Link 8,192 pages/s (256 Mbit/s), 1 GB memory per VM and d_max from COMMA; working-set sizes from VMbuddies. d_min = 25% of d_max, θ = 2,457 pages (300 ms), the 150 s horizon and the budget fractions are our assumptions, and X9 varies them.

**Q23. How fair are your VMbuddies-like and COMMA-like baselines?**
They are simplified reimplementations inside our count model, not the full systems. VMbuddies-like equalises projected remaining pages at the horizon rather than completion times; COMMA-like uses the maximum observed rate over a window instead of the Pacer estimator, without grouping or sequential fallback. All policies get the same observations, link, uncertainty sets and adversaries.

**Q24. Why is the random comparison “paired”, and how wide are the confidence intervals?**
For each seed every policy faces the same random dirtying sequence (the random adversary ignores the allocation), so differences come from the allocation alone and the noise is lower. The 95% intervals for RCF minus proportional are at most ±0.30 s (Results/raw/X5S/paired_differences.csv); RCF is ahead in all 30 seeds.

**Q25. RCF is about 60 times slower than proportional at 1,000 VMs. Is that a problem?**
67 ms per decision at 1,000 VMs is small compared with one-second steps, and 0.21 ms at 3 VMs. The timings are from one machine and indicative only.

**Q26. Does RCF handle wrong dirty-rate estimates better than the baselines?**
We cannot claim that. In X6 RCF starts lower but loses up to 9 s when one VM bursts late, versus about 8 s for the baselines. It stays better overall, but it is not shown to be less sensitive.

### Process

**Q27. What did each of you do?**
Usaid: literature search beyond the brief, GeoMig (both versions), reviewing the exact solvers, verifying references. Rayyan: VMbuddies and COMMA, reviewing the count model (model/state.py). Jointly: the brief, the gap and the reformulation, the worked scenario and proofs, RCF design decisions, baselines and calibration, running and interpreting experiments, the report and defence preparation.

**Q28. How did you use AI, and how do you know the work is correct?**
As disclosed in the report: Claude Code wrote most of the simulator, solvers, tests, experiment code and figures and drove the RCF design iterations, which we reviewed; Claude in Chrome extracted findings from papers; Claude assembled the report from our answers and wrote a study handbook. We checked correctness with the independent page-level simulator, the exact solvers against brute force, the hand-worked scenario and the 43 tests, which we re-ran ourselves.

**Q29. If you had two more weeks, what would you do?**
Add lookahead to RCF for cases like instance 387, try to prove a performance bound, and run the rule against real dirty-page traces or in a hypervisor such as QEMU/KVM.

**Q30. Can you show it running?**
`python run_tests.py` runs the 43 tests in seconds. `python run_experiments.py --quick` reproduces the experiments in reduced form in about 4 minutes; the full run takes about 31 minutes.
