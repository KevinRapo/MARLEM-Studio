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

The section offers the day's own VTI, its money, fees, gain over the rule, participants
better off, hours over a limit and peaks, peer energy, self-sufficiency and
peak-to-average. Each is defined in [Metrics](../../../../methodology/evaluation/metrics.md);
a notebook reads any of them per day with `results.day_indicators`.
