# Days

**Where does an arm win or lose?** The one place for values per evaluation day. Drawn
by [`days.py`](../../../../../studio/pages/results/days.py) from
[`Comparison.per_day`](../../../../../core/evaluation/comparison.py).

```text
Days
├── 1  Each day             indicator · show: values or the difference from an arm
└── 2  Per evaluation period
```

## Panels

**1 Each day.** A row per arm, a column per evaluation day, an empty column between two
evaluation periods and each period named above its days (as the runs name it, e.g.
winter; else by its dates); a cell is the mean over the arm's seeds. Indicators whose sign says
better or worse (money, gains, the VTI of a day) are coloured around 0, the others on a
plain scale; *Difference from* an arm subtracts its row. **A click on a cell opens
[Inspect](inspect.md) on that day**, on the arm's median seed by team money.

**2 Per evaluation period.** The VTI after fees over each period's days, each period's
money summed before the ratio is taken, the mean over the arm's seeds.

## The indicators of a day

Any of them can be read per day in a notebook (`results.day_indicators`); the section
offers the day's own VTI, its money, fees, gain over the rule, participants better off,
hours over a limit and peaks, peer energy, self-sufficiency and peak-to-average.

The market's:

| Indicator | What it is |
|---|---|
| `p2p_kwh` | Energy traded between participants, stages 1 and 2 |
| `preference_kwh` | Of it, stage 1: pairs who named each other |
| `trading_ratio` | Energy bought and sold over what participants needed to get or get rid of (demand beyond own generation, and the opposite); above 1 is energy traded back and forth |
| `unmet_kwh`, `spilled_kwh` | Demand left uncovered, and surplus left unsold: both settled untraded at retail |
| `bought_from_dso_kwh`, `sold_to_dso_kwh` | Energy traded with the DSO, stage 3 |
| `local_coverage` | Share of the participants' needed energy not taken from the DSO or left unmet, capped at what each needed at each step |
| `mean_peer_price` | Volume-weighted price of the peer trades |
| `peer_price_position` | The same between `p_FiT` (0) and `p_utility` (1) |
| `fees`, `peer_charge` | Paid over the day |
| `battery_throughput_kwh` | Energy into and out of the batteries |
| `end_reputation` | Mean reputation after the day's last step |
| `no_order_share`, `buy_share`, `sell_share` | What the participants did, as a share of their steps |
| The ten KPIs | See below |

The grid's:

| Indicator | What it is |
|---|---|
| `highest_line_loading` | Worst step of the day, % |
| `hours_over_limit` | Hours with a voltage or loading limit broken |
| `highest_trafo_loading` | Worst transformer step, % |
| `lowest_voltage`, `highest_voltage` | Worst bus and step, pu |
| `grid_import_kwh`, `grid_export_kwh` | Energy from and to the upstream grid |
| `peak_import_kw`, `peak_export_kw` | The highest of them, kW |
| `grid_losses_kwh` | Line and transformer losses of the power flow |
| `trade_losses_kwh` | Losses charged to the trades ([P1] eq. 18): the market's estimate |
| `not_converged` | Steps whose power flow did not converge |
| `energy_balance_index` | Zhou et al. (2018) eq. 22-23, for the participants as one community (their netted demand and charging less generation and discharging, without the network's other loads): 1 − their exchange with the upstream grid, import and export, over all they consumed and produced. 1: nothing exchanged |
| `peak_to_average` | Their eq. 24 (EPARI): the community's highest exchange in either direction over its mean, lower is flatter. Their power flatness index divides it by the worst of the runs compared, so it is left to the comparison |
| `self_sufficiency_index` | Their eq. 26-28: 1 − the community's net import over all it consumed |
| `energy_balance_index_period`, `peak_to_average_period`, `self_sufficiency_index_period` | The same three over the whole test period, shown on each of its days ([Metrics](../../../../methodology/evaluation/metrics.md#a-headline)) |

**The paper's KPIs.** The ten of [P1] eq. 19-27 ([definitions](../../../../methodology/environment/observation.md)),
over the day, from `signals.kpis`, the same function the observation and the reward use.
Three need a note next to their name, because the label says more than the quantity.

| KPI | What is computed |
|---|---|
| `social_welfare` | Turnover `Σ p·q`, not surplus ([E-09](../../../../original/issues/register.md#E-09)) |
| `liquidity` | Energy traded, the DSO's trades included (MP-6a) |
| `bid_ask_spread` | Mean ask minus mean bid |
| `price_volatility` | Standard deviation of the clearing price ([E-10](../../../../original/issues/register.md#E-10)) |
| `supply_demand_imbalance` | Share of unmatched energy |
| `grid_congestion` | Mean line loading, from the loading the fees used |
| `coordination_score` | 1 minus the imbalance |
| `coordination_convergence` | Stability of the last three steps' traded energy |
| `der_self_consumption` | The peer share of the energy traded, not self-consumption ([E-12](../../../../original/issues/register.md#E-12)) |
| `flexibility_utilization` | Peer energy over the energy offered; `q_available` is undefined (MP-6a) |
