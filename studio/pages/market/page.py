"""Market: the market played, in two tabs.

Step (``step.py``): play the scenario's market one clearing stage at a time and
watch the network. Baseline (``baseline.py``): the scenario played with the bidding
rule over a window of days, before learning, with an optional sweep of a scaling
factor. Each tab's content is in its own file in this folder; this file only puts
them side by side.
"""

from __future__ import annotations

from nicegui import ui

from studio.components.memory import remember
from studio.layout import shell
from studio.pages.market import baseline
from studio.pages.market import step


def page(tab: str = "") -> None:
    """The two tabs; ``/market?tab=baseline`` opens that tab, else the one open
    last."""
    with shell(
        "market",
        "Market",
        "Play the market one clearing stage at a time, or play the scenario's "
        "baseline over days. Both play the scenario of the Scenario page.",
    ):
        # Tab bar: Step | Baseline
        with ui.tabs().props("align=left no-caps").classes("w-full") as tabs:
            ui.tab("step", label="Step", icon="skip_next")
            ui.tab("baseline", label="Baseline", icon="timeline")

        remember(tabs, "market_tab", ("step", "baseline"))

        if tab in ("step", "baseline"):  # a link says which
            tabs.value = tab

        # keep_alive=False: a hidden tab is drawn again when opened, so its Plotly
        # charts get the right width
        shown = tabs.value or "step"

        with ui.tab_panels(tabs, value=shown, keep_alive=False).classes(
            "w-full bg-transparent"
        ):
            # Step tab
            with ui.tab_panel("step").classes("p-0 gap-4"):
                step.tab()

            # Baseline tab
            with ui.tab_panel("baseline").classes("p-0 gap-4"):
                baseline.tab()
