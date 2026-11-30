"""The Results page: ``page.py`` (the run table, the live view and the tab bar) and
one file per tab: ``compare.py``, ``learning.py``, ``days.py`` and ``inspect.py``;
``common.py`` holds what the tabs share, ``widgets/`` the building blocks they place."""

from studio.pages.results.page import page

__all__ = ["page"]
