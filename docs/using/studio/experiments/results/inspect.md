# Inspect

**What exactly happened?** One run, a day at a time. Opened from a cell of
[Days](days.md) (that arm's median seed on that day) or by picking the run. Drawn by
[`inspect.py`](../../../../../studio/pages/results/inspect.py), with
[`steps.py`](../../../../../studio/pages/results/widgets/steps.py),
[`trades.py`](../../../../../studio/pages/results/widgets/trades.py) and
[`replay.py`](../../../../../studio/pages/results/widgets/replay.py).

```text
Inspect
├── 1  Step by step              run · compare with · day · policy · participant
│      the market, the grid, then one participant and its orders
├── 2  Each participant per day  run · amount · name filter
├── 3  Peer trades               distribution · period · a box per · policy
├── 4  Who trades with whom      run · policy · period
└── 5  Network replay            run · day · step
```

## Panels

**1 Step by step.** One run's day (or each step's mean over the days), for a picked
policy. *Compare with* draws a second run over it, dotted, on the same day and policy.

The market:

| Chart | Columns | What it is |
|---|---|---|
| Energy traded | `p2p_kwh` (split into `preference_kwh`, stage 1, and the auction's rest), `bought_from_dso_kwh` + `sold_to_dso_kwh`, `peer_price` on the right | Each step's trading as stacked bars, so the peer part is seen at a glance; the same chart as the Market page's "The day so far" |
| Prices | `peer_price`, `feed_in_tariff`, `utility_price` | The peers' price, in the tariffs' band |
| The participant's kWh | `demand_kwh`, `generation_kwh`, `order_kwh`, `bought_kwh`, `sold_kwh` | What it had, what it asked, what it got |
| Battery and reward | `soc`, `reward` | State of charge after the step, 0 to 1; the step's reward |
| Orders and partners | `side`, `order_kwh`, `order_price`, `partner`, `partner_mutual`, `preference_kwh`, `bought_kwh`, `sold_kwh`, `reward` | Buy, sell or none; its price; the partner named: a participant, DSO or none; 1 if that partner named it back on the other side |

The grid:

| Chart | Columns |
|---|---|
| Line loading | `max_line_loading_percent`, `mean_line_loading_percent`, `max_trafo_loading_percent` |
| Voltage | `min_voltage_pu`, `max_voltage_pu`, with the run's limits (`v_min_pu`, `v_max_pu` of its scenario) dashed; the same chart as the Market page's "Network over the day" |
| Upstream exchange | `grid_import_kwh`, `grid_export_kwh` |
| Losses | `grid_losses_kwh`, `trade_losses_kwh` |
| Limits broken | `voltage_violations`, `loading_violations` |

**2 Each participant per day.** A heatmap of the participants by evaluation day of one
run's trained policy, the largest on top:

| Metric | Per | What it is |
|---|---|---|
| `return` | participant, day | Its reward summed over the day, in the reward's units |
| `bill` | participant, day | Its money: `profit` minus the utility price of `deferred_demand_kwh`. Positive is earned |
| `profit` | participant, day | Revenue minus cost of its trades and its fees ([P1] eq. 14) |
| `bought_kwh`, `sold_kwh` | participant, day | Energy it traded, peers and DSO together |
| `preference_kwh` | participant, day | Its energy traded in stage 1 |
| `deferred_demand_kwh` | participant, day | Demand left uncovered, drawn untraded from the upstream grid at the utility price |
| `deferred_supply_kwh` | participant, day | Surplus left unsold, exported untraded at the feed-in tariff (runs before 4 Nov 2026: for nothing) |

**3 Peer trades.** A box per run (or per what runs differ in) over its peer trades:
their size in kWh, or where their price fell between the feed-in tariff (0) and the
utility price (1). The place in the band, not the raw price: with tariffs that change by
the day the raw price would only show the spot price.

**4 Who trades with whom.** One run and policy over all evaluation days, or one period:
a row per buyer, a column per seller, the cell their peer energy. It shows whether the
market is a few pairs or many.

**5 Network replay.** The network a step at a time: lines coloured by loading, buses
by voltage, the participants ringed. A participant that traded is marked, orange when it
sold and blue when it bought, larger for more energy, filled when mostly with peers and
hollow when with the DSO. Clicking one draws its peer trades as lines to its partners.
