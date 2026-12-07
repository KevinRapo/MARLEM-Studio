"""The Studio's chart classes (``studio/components/charts.py``), built from the
Components page's made-up data, without a browser."""

from __future__ import annotations


from studio.components.charts import (
    DayChart,
)
from studio.pages.components import DAY, SUN


def test_the_day_chart_sums_by_type_in_the_energy_colours():
    fig = DayChart(day=DAY, elements=DAY.owned()).figure()

    assert [t.name for t in fig.data] == ["Demand (2)", "Generation (1)"]
    assert fig.data[1].y == tuple(SUN)
    assert {t.line.shape for t in fig.data} == {"hv"}
