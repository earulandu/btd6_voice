"""
menu_navigator.py — Map/difficulty/gamemode selection.

All button clicks are OCR-driven: captures the BTD6 window, locates the
button text on screen, and clicks its center. No hardcoded pixel positions
are needed for difficulty or gamemode buttons.

Page navigation arrows (no readable text) still use config fallback coords.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from action_executor import ActionExecutor
    from screen_reader import ScreenReader

logger = logging.getLogger(__name__)

# Maps canonical command keys → the text that appears on the BTD6 button
_DIFFICULTY_LABELS: dict[str, str] = {
    "easy": "Easy",
    "medium": "Medium",
    "hard": "Hard",
    "impoppable": "Impoppable",
}

_GAMEMODE_LABELS: dict[str, str] = {
    "standard": "Standard",
    "primary_only": "Primary Only",
    "deflation": "Deflation",
    "military_only": "Military Only",
    "apopalypse": "Apopalypse",
    "reverse": "Reverse",
    "magic_only": "Magic Only",
    "double_hp_moabs": "Double HP MOABs",
    "half_cash": "Half Cash",
    "alternate_bloons": "Alternate Bloons",
    "impoppable": "Impoppable",
    "chimps": "CHIMPS",
}


class MenuNavigator:
    def __init__(
        self,
        config: dict[str, Any],
        action_executor: "ActionExecutor",
    ) -> None:
        self._cfg = config
        self._executor = action_executor
        self._screen_reader: "ScreenReader | None" = None

    def set_screen_reader(self, reader: "ScreenReader") -> None:
        self._screen_reader = reader

    # ------------------------------------------------------------------
    # Difficulty
    # ------------------------------------------------------------------

    def select_difficulty(self, difficulty: str) -> bool:
        """Find the difficulty button by its on-screen text and click it."""
        label = _DIFFICULTY_LABELS.get(difficulty)
        if label is None:
            logger.warning("Unknown difficulty: %r", difficulty)
            return False
        return self._click_text(label, context=f"difficulty '{difficulty}'")

    # ------------------------------------------------------------------
    # Gamemode
    # ------------------------------------------------------------------

    def select_gamemode(self, gamemode: str) -> bool:
        """Find the gamemode button by its on-screen text and click it."""
        label = _GAMEMODE_LABELS.get(gamemode)
        if label is None:
            logger.warning("Unknown gamemode: %r", gamemode)
            return False
        return self._click_text(label, context=f"gamemode '{gamemode}'")

    # ------------------------------------------------------------------
    # Map selection
    # ------------------------------------------------------------------

    def select_map_by_number(self, number: int) -> bool:
        """Click the Nth map on the current page (1-based), using grid config as a hint."""
        grid = self._cfg.get("map_grid", {})
        gx = grid.get("x", 0)
        gy = grid.get("y", 0)
        gw = grid.get("w", 900)
        gh = grid.get("h", 600)
        cols = grid.get("cols", 3)
        rows = grid.get("rows", 3)

        cell_w = gw // cols
        cell_h = gh // rows
        idx = number - 1
        col = idx % cols
        row = idx // cols

        if row >= rows:
            logger.warning("Map number %d exceeds grid capacity (%d)", number, cols * rows)
            return False

        # These are window-relative, so use mouse_click_at (window-relative)
        click_win_x = gx + col * cell_w + cell_w // 2
        click_win_y = gy + row * cell_h + cell_h // 2
        self._executor.mouse_click_at(click_win_x, click_win_y)
        logger.info("Clicked map #%d at window-relative (%d, %d)", number, click_win_x, click_win_y)
        return True

    def select_map_by_name(self, name: str) -> bool:
        """
        Locate the map name via OCR and click it.
        Uses the map_grid region from config as a scan hint if available.
        """
        if self._screen_reader is None:
            logger.warning("No ScreenReader available for map name detection.")
            return False

        grid = self._cfg.get("map_grid", {})
        win_x = grid.get("x", 0)
        win_y = grid.get("y", 0)
        width = grid.get("w") or None
        height = grid.get("h") or None

        pos = self._screen_reader.find_text_position(
            name, win_x=win_x, win_y=win_y, width=width, height=height
        )
        if pos is None:
            logger.warning("Map %r not found on screen.", name)
            return False

        self._executor.mouse_click_at_screen(pos[0], pos[1])
        logger.info("Clicked map %r at screen %s", name, pos)
        return True

    # ------------------------------------------------------------------
    # Page navigation (arrow buttons — no OCR)
    # ------------------------------------------------------------------

    def page_left(self) -> None:
        pos = self._cfg.get("page_left", {})
        self._executor.mouse_click_at_screen(pos.get("x", 80), pos.get("y", 450))
        logger.info("Page left")

    def page_right(self) -> None:
        pos = self._cfg.get("page_right", {})
        self._executor.mouse_click_at_screen(pos.get("x", 1200), pos.get("y", 450))
        logger.info("Page right")

    # ------------------------------------------------------------------
    # Internal helper
    # ------------------------------------------------------------------

    def _click_text(self, label: str, context: str = "") -> bool:
        """Find label text on screen and click its center. Returns True on success."""
        if self._screen_reader is None:
            logger.error("No ScreenReader set — cannot locate %r", label)
            return False

        pos = self._screen_reader.find_text_position(label)
        if pos is None:
            logger.warning("Button text %r not found on screen (%s)", label, context)
            return False

        self._executor.mouse_click_at_screen(pos[0], pos[1])
        logger.info("Clicked %r at screen %s (%s)", label, pos, context)
        return True
