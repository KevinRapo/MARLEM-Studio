# Thesis experiments

> The runs the thesis reports, one page each: its question and expected result,
> its scenario, the arms, every setting with where its value comes from and
> whether it is decided, what is measured, and the results. A run starts once its
> open settings are decided; its results are added to its page.

| Experiment | Question | Status |
|---|---|---|
| [Reward and observation](reward-obs.md) | Do agents trained with our reward and observation do better for the participants than with the original's? | Set up, not yet outlined |

Each experiment is a file in [config/experiments/](../../../config/experiments/). The
starting point is [`thesis.json`](../../../config/experiments/thesis.json), PPO in CTDE on
the scenario [`thesis_rural1.json`](../../../config/scenarios/thesis_rural1.json)
(`1-LV-rural1--2-sw`, all 13 participants, the power flow, `dso.losses` `bcdla`), to be
edited. The reward and observation experiment is archived as
[`thesis_reward_obs.json`](../../../config/archive/experiments/thesis_reward_obs.json).
How to run one: [Starting and following runs](../../using/running/runs.md).

## Settings

What `thesis.json` and its scenario run with (checked 1 Dec 2026; where the
development runs differed, the row says so). Each row has a
status: **Fixed** (decided; the reason is in the
[decision log](../../temp/decisions.md)), or **Default** (what runs now, to be
confirmed before the final runs; keeping it is a valid decision, but it must be made
and recorded). The questions behind the IDs are in [open items](../../temp/open.md).

### Scenario and network

| Setting | Now | Status | ID |
|---|---|---|---|
| Network | SimBench `1-LV-rural1--2-sw`, 13 participants (8 with PV, 5 with a battery), no background | Fixed | |
| Step | 1 h, 24 steps a day | Default | MP-0a |
| PV scale | 1.0 in the scenario; the development runs used ×1.5, the thesis text proposes ×1.25 (not yet run) | Default | MP-0a, MP-4i |
| Batteries | 100.5 kWh, 50.2 kW, 10-90 % state of charge, 95 % efficiencies, start at 50 % | Fixed | MP-0a |
| Tariffs | `de_2024`: utility = spot + 0.3163 EUR/kWh, feed-in = max(spot − 0.004, 0), hourly ([prices](../../using/data/prices.md)) | Fixed | MP-0b |
| Voltage and loading limits (reported) | 0.95-1.05 pu, 100 % | Fixed | |

### Market

| Setting | Now | Status | ID |
|---|---|---|---|
| Peer price | Average of bid and ask ([P1] eq. 9) | Fixed | M-13, M-14 |
| Order prices | Whole cents; no bounds of the market's own: the agents and the rule price inside the tariff band | Fixed | MP-2b, MP-2e |
| Minimum order | 0.001 kWh | Fixed | MP-2g |
| Untraded energy | Settled with the DSO at the tariff and charged a DSO trade's fees | Fixed | MP-1e, MP-1f |
| Reputation | Weights 0.3 / 0.2 / 0.5, start 0.5 every day, hourly decay 0.8 | Default | MP-5b, MP-5c |

### Fees and losses

| Setting | Now | Status | ID |
|---|---|---|---|
| Fee form | Not saturating: congestion $f \cdot \max(C_t - 0.8, 0) \cdot qp$ with $C_t$ the loading ratio, uncapped; voltage $\max \lvert V - V_\text{slack}\rvert \cdot qp$, uncapped; no thermal part | Fixed | MP-4f |
| Fee factors | Congestion 2.0 (40 % of the value at rated loading), threshold 0.8 | Default | MP-4f |
| Zone bonus | Off (`zone_factor` 0): a contract-path discount, no physical benefit | Fixed | MP-4o, MP-4n |
| Imbalance fee | Off: the tariff spread already prices a missed match | Fixed | MP-4m |
| Peer charge | 0 | Default | MP-4h |
| Losses | Measured, shared by BCDLA, charged at the utility price; no-load loss to the DSO | Fixed | MP-4j, MP-4k |

### Environment

| Setting | Now | Status | ID |
|---|---|---|---|
| Episode | One day; batteries and reputation start fresh | Default | MP-1c |
| Stored energy at midnight | Worth nothing | Default | MP-1c |
| No order | Quantity share below 0.05 | Default | RP-1a |
| Action | Full mixed action: side, partner, quantity, price | Default | RP-5a |
| Observation | `paper` (42 signals + reputations) in the base; `agent` and `agent_market` for the observation experiment; `pruned` (22) as an option | Default | RP-1i |
| Reward | `bill`, divided by $p_\text{utility} \cdot E$; `salazar` as an option | Default | RP-1d |
| $C$ of the `salazar` reward | A reference energy scale resolved from the training days (99th percentile of the larger fillable side of the book): 404 kWh at PV ×1 | Fixed | RP-1g |
| KPIs (observation and the `salazar` reward) | The day so far; raw values; definitions as in the code | Default | E-08, E-09, E-10, E-11, E-12, E-13, MP-6a |
| Discount γ | 0.99 | Default | RP-1j |

### Learning

| Setting | Now | Status | ID |
|---|---|---|---|
| Algorithm | RLlib PPO; `thesis.json` runs CTDE, the development runs all three paradigms | Fixed | |
| Networks | 2 × 256 tanh, actor and critic separate, same in every paradigm | Fixed | L-04 |
| PPO | The defaults of [Configuration](../../reference/config.md#training): lr 3e-4, batch 500, minibatch 64, 10 epochs, clip 0.2, entropy 0.01, grad clip 0.5, λ 0.95; the development runs used batch 4000, minibatch 500 | Default | RP-6b |
| CTCE | Entropy coefficient divided by N; one joint ratio | Default | RP-3a, RP-3g, RP-8a |
| CTDE critic | Reads its own and all others' observations | Default | L-01, RP-3f |
| Budget | 240k environment steps, 4 evaluation points of 5 episodes; the development runs went to 480k | Default | |

### Evaluation

| Setting | Now | Status | ID |
|---|---|---|---|
| Training days | All of 2016 except the test weeks | Default | RP-7c |
| Test weeks | 11-17 Jan, 11-17 Apr, 11-17 Jul, 10-16 Oct 2016; now validation data, as settings were chosen on them | Default | RP-7c, L-17 |
| Within a test week | Every day starts fresh, as in training (`heldout_carry` false) | Default | MP-1c, L-17 |
| Seeds | One (0) in `thesis.json`; 2-3 in the development runs; five planned | Default | L-17 |
| References | `net_position` (played), `non_p2p` and `ceiling` (calculated) | Fixed | |
