# Probe runs (October 2026)

> The runs that checked the RL layer on the [probes](../methodology/validation/probes.md)
> before it met the market, and the choices they led to: the action head (RP-3h) and
> the training settings (RP-6b). Each section is as it was found on its date; a later
> section can change what an earlier one says. The current state is on the probes
> page, [Results](../methodology/validation/probes.md#results).

## The full run (25 October 2026)

TalTech job 1048530, `"fast"` preset, seed
0, all 33 combinations on one node in 317 s; the failures again at 2×. The 4×
round was cancelled. The numbers are the largest error over its tolerance (above 1
fails; "miss" is a wrong category); 8b's is the share of pairs that coordinate.

| # | CTCE | CTDE | DTDE |
|---|---|---|---|
| 1-4 | PASS | PASS | PASS |
| 5 | FAIL 1.18 (2×: 1.44) | PASS | PASS |
| 6 | PASS | FAIL 1.73 → **PASS at 2×** | FAIL 1.48 → **PASS at 2×** |
| 7 | FAIL 3.33 (2×: 3.33) | PASS | PASS |
| 8a | PASS | PASS | PASS |
| 8b | 0.50 coordinated | 0.00 | 0.00 |
| 9 | FAIL 2.51 (2×: 1.37) | FAIL 2.59 (2×: 2.42) | FAIL 2.94 (2×: 2.63) |
| 10 | PASS | PASS | PASS |

What they say:

- **The learner works**: probes 1-4 and 10 pass everywhere, 6 passes with twice
  the budget, 8a passes everywhere (the partner plumbing is right).
- **CTCE is slow on probes 5 and 7**, as expected from its summed reward and its
  one joint ratio (L-02); on probe 7 one agent's gate sits at the bound.
- **8b behaves as the theory predicts**: DTDE and CTDE choose the DSO, CTCE
  coordinates one of its two pairs.
- **Probe 9 is the open problem.** In DTDE and CTDE the level's spread collapses
  ($\log \sigma$ down to about −5.5) while its mean is still near 0.1 instead of
  0.5; after that each update's KL grows to 1.5-1.8 and the gradient norm to
  300-380 against a clip of 0.5, so the learner can no longer steer the mean.
  CTCE's spread shrinks more slowly and its level is still moving (0.35 at 30,000
  steps). This is the market's price and quantity under an undecided side; the
  options are RP-3a to RP-3g in [Open items](../temp/open.md#learning-and-results-rp-).

## The continuous parts (26 October 2026)

Six ways of handling the continuous action parts, 3 seeds each, `"fast"` preset
(`runs/@taltech/probe_methods_scores.csv`): RLlib's head (baseline); bounded mean
and log σ with the clip at 10 (AB); one log σ per part for every state as in MAPPO
(S, SB with the clip at 10); S with the mean through tanh (SM, SMB). Passes out of
3 seeds, CTDE / DTDE:

| Probe | Baseline | AB | S | SM |
|---|---|---|---|---|
| 7 | 3 / 2 | 3 / 3 | 3 / 2 | 3 / 3 |
| 9 | 0 / 0 | 0 / 0 | 2 / 3 | **3 / 3** |
| All judged probes (of 30) | 24 / 23 | 25 / 25 | 26 / 27 | **28 / 28** |

The state-independent log σ fixes probe 9 (it cannot shrink faster than about the
learning rate per step, so the mean still has spread when the side settles); the
bounded mean keeps it inside the action's bounds. SM is the default (RP-3h,
[decisions](../temp/decisions.md)). Bounding the log σ instead (A) did not help:
it held at its floor and the mean still stopped short.

## Training settings and readiness (26 October 2026)

With SM, the market's network (2 × 256) and 4 times each probe's budget in
environment steps, eight training settings (learning rate, batch, minibatch,
epochs), probes 4-7 and 9, 3 seeds (`runs/@taltech/probes_screen_*/`):

| Settings | CTDE + DTDE (of 30) | CTCE (of 15) | Median KL per update |
|---|---|---|---|
| 1e-5, 4000, 4000, 5 (the original's) | 3 | 0 | 0.0014 |
| 1e-3, 500, 64, 10 | 16 | 5 | 0.016 |
| **3e-4, 500, 64, 10** | **29** | **8** | **0.005** |
| 1e-3, 1000, 1000, 10 | 9 | 0 | 0.002 |
| any batch of 2000 or 4000 | 0 | 0 | ≤ 0.0002 |

The chosen settings (RP-6b) also pass probes 1-3, 8a and 10 in every paradigm and
seed. CTCE stays short on probes 4-6 even at 8 times the budget (4: 2 of 3; 5 and
6: 0 of 3), as its joint ratio and summed reward let it (L-02). By the criteria of
RP-2a, the RL layer is ready for the market.

## Why CTCE misses probes 4-6 (26 October 2026)

CTCE with the chosen settings, probes 4-6, 3 seeds (TalTech jobs 1051309 and
1051310; `runs/@taltech/probes_screen_one`, `_ent3`, `_ent0` and the `_x4` runs of
`probes_screen_D`). Passes out of 3, and the largest error over its tolerance:

| Probe | 3 agents (as above) | 1 agent | Entropy 0.01 / 3 | Entropy 0 | 3 agents, 16 × budget |
|---|---|---|---|---|---|
| 4 | 0 (2.0-2.6) | **3** | 0 (2.1-2.4) | 0 (2.0-2.5) | 2 |
| 5 | 2 | **3** | 3 | 2 | 0 (1.05-1.55) |
| 6 | 0 (2.6-2.7) | **3** | 0 (2.6) | 0 (2.5-2.6) | 2 |

- **The CTCE plumbing is right.** With one agent, CTCE is one agent's PPO and passes
  every probe, as DTDE does.
- **The entropy bonus is not the cause here.** Without it, or divided by 3, probes
  4 and 6 miss by as much as with 0.01. (On the market it was the cause: L-02,
  `ctce_entropy`.)
- **The shared reward slows each agent's σ.** At 4 times the budget one agent's
  log σ is −1.74; three agents' are −0.9 to −1.0, with or without entropy. While σ
  is that wide, the best mean is beyond the target, because the probe clips the
  sampled action to [−1, 1]: for a target of 0.6 it is 0.90 at log σ = −0.8, 0.76
  at −1.0 and 0.60 below −2. The misses are that overshoot (means of ±0.97 for
  targets of ±0.6); the agent whose target is 0, where clipping is symmetric,
  passes.
- **With a longer budget σ shrinks, and then collapses.** At 16 times the budget
  the overshoot is gone (log σ −2 to −2.5), but an agent's log σ reaches −4 to −5.6,
  the KL per update grows to 0.1-0.4 and its mean drifts by about 0.2 (probe 5:
  0.65-0.71 for 0.5). The team's return stays near its best (probe 5: 2.98 of 3),
  so the summed reward hardly sees one agent's error.

So CTCE learns the probes slowly and, with a long budget, unsteadily per agent:
the cost of one advantage for the team's summed reward and one joint ratio
(L-02), not a fault of the implementation.
