# Limitations

What the model knowingly does not do, what is still to fix in the tool, and what is
out of scope. Each modelling limitation is a choice that stands unless an experiment
shows it matters; the IDs are in [open items](../temp/open.md). The settings the
thesis runs with are on [Thesis experiments](../experiments/thesis/index.md#settings).

## Market and grid

- **Reputation** has little time to mean anything within one day (MP-5b); its weights and
  formulas are [P1]'s, untuned (MP-5c).
- **Power flow**: steady state, active power only; one feeder, one year of synthetic profiles.
- **Pricing options**: bid-ask spread and Nash bargaining give the same price as the
  average at factor 0.5 (MP-3d).

## What an agent sees

- **The grid where it is**: nothing local; only the mean loading of all lines and the
  order book's balance (RP-1k).
- **Its peers**: only their reputations, not who has a surplus now (RP-1l).
- **Duplicated and ambiguous signals**: `coordination_score` is 1 − `supply_demand_imbalance`
  (RP-1m); a signal with nothing to measure enters as 0, also a real value (E-07);
  social welfare is turnover, not surplus (E-09).

## Learning

- **Factorised policy**: the partner cannot depend on the side chosen in the same
  step (RP-2b).
- **No value normalisation**; one optimiser and one gradient clip over actor and
  critic (RP-3c, RP-3d).
- **CTCE** is a centralised-controller reference, not an upper bound (L-02).
- **PPO only**; settings chosen on the validation weeks, not tuned exhaustively.

## Known issues in the tool

Not modelling choices: things to fix.

| Issue | Effect | Fix |
|---|---|---|
| The tariff money of untraded energy is added only in `net_bill`, not in the market step | The participants' bills and the DSO's account do not add up; `Participant.profit` and the `mean_profit` signal miss it | Settle it in phase 4 (MP-1g, proposed) |
| `run.json` always says `uncommitted_changes: true` | Provenance cannot tell a clean run from a changed one | Record tracked changes and untracked files separately |
| Evaluation carries state through a week, training resets daily | Learned policies are tested on a horizon they were not trained for | Decide with MP-1c |
| Docs for the days, the tariffs and the PPO settings are out of date | Pages disagree with what the runs use | Update RP-7c, MP-0b, RP-6b |
| Evaluation always unsquashes the action | None with the current settings; wrong for other action bounds | Note it, or follow the training setting |
| Ray occasionally fails to start under low memory | A run shows `failed` or `lost` and is restarted | Fewer runs in parallel (RP-6c) |

## Not in scope now

SAC with the mixed action (RP-9a); a shared central critic or parameter sharing
(RP-9b); market probes M5-M9 (MP-6d); replaying a run from its checkpoint (RP-7m); the
Results page's extra views (RP-7i, RP-7j, RP-7k).
