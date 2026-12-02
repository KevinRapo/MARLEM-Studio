"""Cards, stat tiles and placeholders; a box's states while it loads; the top bar's
spinner that says the Studio is working (``working``)."""

import asyncio
import inspect
from collections.abc import Callable
from typing import Any, Optional

from nicegui import run, ui


# --------------------------------------------------------------------------------------
# Cards and tiles
# --------------------------------------------------------------------------------------
def section(
    title: str, caption: str = "", icon: str | None = None, classes: str = ""
) -> ui.column:
    """A bordered card with a title row; content goes inside the `with` block."""
    # The card itself
    with ui.column().classes(f"mls-card gap-3 w-full min-w-0 {classes}") as card:
        # Title row: icon | title with the caption under it
        with ui.row().classes("items-center gap-2 no-wrap w-full"):
            if icon:
                ui.icon(icon, size="20px").classes("text-primary")
            with ui.column().classes("gap-0"):
                ui.label(title).classes("mls-card-title")
                if caption:
                    ui.label(caption).classes("mls-card-caption")

    return card


def stat(
    label: str, value: str, caption: str = "", icon: str = "", tone: str = "primary"
) -> None:
    """A metric tile: small label, large value, optional caption and icon.

    Args:
        label: Title, e.g. ``"Participants"``.
        value: The number or text shown large; long values get a smaller font.
        caption: Line under the value.
        icon: Material icon name shown top-right.
        tone: Colour of the icon (``"primary"``, ``"warning"``, …).
    """
    # The tile: label and icon on top, the value, the caption
    with ui.column().classes("mls-card gap-1"):
        # Top line: label (left) | icon (right)
        with ui.row().classes("items-center justify-between w-full no-wrap"):
            ui.label(label).classes("mls-stat-label")
            if icon:
                ui.icon(icon, size="20px").classes(f"text-{tone}")
        ui.label(value).classes(
            "mls-stat-value" if len(value) <= 12 else "mls-stat-value-sm"
        )
        if caption:
            ui.label(caption).classes("mls-card-caption")


def stat_grid() -> ui.element:
    """Responsive grid for stat tiles."""
    return ui.element("div").classes("mls-stat-grid")


def key_values(items: dict) -> None:
    """Two-column list of labels and values."""
    with ui.element("div").classes("mls-kv"):
        for key, value in items.items():
            ui.label(str(key)).classes("mls-card-caption")
            ui.label(str(value)).classes("text-body2")


# --------------------------------------------------------------------------------------
# Placeholders and a box's states: loading, failed, filled
# --------------------------------------------------------------------------------------
def placeholder(text: str, icon: str = "construction") -> None:
    """A muted box with an icon and text, for content that does not exist yet."""
    with ui.column().classes("mls-placeholder w-full items-center gap-1"):
        ui.icon(icon, size="22px")
        ui.label(text)


def busy(box: ui.element, text: str) -> None:
    """Replace a box's content with a spinner while a slow call runs."""
    box.clear()

    # Spinner | text
    with box, ui.row().classes("items-center gap-2"):
        ui.spinner(size="md")
        ui.label(text).classes("mls-card-caption")


def failed(box: ui.element, error: Exception) -> None:
    """Show an error in place of a box's content."""
    box.clear()

    with box:
        ui.label(f"Failed: {error}").classes("text-negative text-body2")


# --------------------------------------------------------------------------------------
# Working: the top bar's spinner, on while the Studio works on what was asked
# --------------------------------------------------------------------------------------
FLUSH_S = 0.05  # how long a handler lets go first, so the spinner reaches the browser


class Working:
    """The top bar's spinner of one open page (``layout.shell`` places it). It counts
    what is under way, so it stays on until the last of several ends; it shows only
    after 0.2 s (``.mls-working`` in ``studio.css``), so quick work does not flash."""

    def __init__(self) -> None:
        self.under_way = 0
        self.spinner = ui.spinner(size="22px", color="white").classes("mls-working")
        self.spinner.tooltip("Working …")
        ui.context.client.mls_working = self  # what ``working`` finds

    def start(self) -> None:
        self.under_way += 1
        self.spinner.classes(add="mls-working-on")

    def stop(self) -> None:
        self.under_way = max(0, self.under_way - 1)

        if not self.under_way:
            self.spinner.classes(remove="mls-working-on")


def _working() -> Optional[Working]:
    """The open page's spinner; None on a page without the top bar (tests)."""
    try:
        return getattr(ui.context.client, "mls_working", None)
    except RuntimeError:  # no page in this context
        return None


async def working(action: Callable[[], Any]) -> Any:
    """Run ``action`` (a function, or one that returns an awaitable) with the top
    bar's spinner on. Work done right here holds the server until it ends, so the
    spinner is sent to the browser first (``FLUSH_S``), where it turns on its own.
    For a slow handler: ``control.on_value_change(lambda: working(redraw))``."""
    found = _working()

    if found is not None:
        found.start()
        await asyncio.sleep(FLUSH_S)

    try:
        result = action()

        return await result if inspect.isawaitable(result) else result
    finally:
        if found is not None:
            found.stop()


async def fill(
    box: ui.element,
    read: Callable[[], Any],
    draw: Callable[[Any], None],
    waiting: str = "Loading …",
    *,
    current: Callable[[], bool] | None = None,
) -> Optional[Any]:
    """The usual way to show data: a spinner in ``box`` while ``read()`` runs in a
    worker thread, then ``draw(result)`` into the box, or the error in its place.
    When given, ``current`` must still be true before either is displayed (a
    newer selection may have started another request while this one waited).

    The top bar's spinner is on meanwhile (``working``).

    Returns:
        What ``read`` returned, for a page that uses it again; ``None`` after an
        error or an obsolete request.
    """
    found = _working()

    if found is not None:
        found.start()

    try:
        busy(box, waiting)

        try:
            result = await run.io_bound(read)
        except Exception as e:  # noqa: BLE001  show the error on the page
            if current is None or current():
                failed(box, e)
            return None

        if current is not None and not current():
            return None

        box.clear()

        with box:
            draw(result)

        return result
    finally:
        if found is not None:
            found.stop()


def not_implemented(action: str) -> None:
    """Default handler for buttons whose service call is not wired yet."""
    ui.notify(
        f"{action}: not implemented yet (UI scaffold).",
        type="info",
        position="bottom-right",
    )
