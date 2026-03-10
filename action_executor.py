"""
action_executor.py — pynput keyboard + mouse automation.

All coordinate inputs are window-relative; the executor calls
window_detector to translate to screen-absolute before clicking.
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

from pynput import keyboard as kb
from pynput import mouse as ms

if TYPE_CHECKING:
    from window_detector import WindowDetector

logger = logging.getLogger(__name__)

_KEY_PRESS_DURATION = 0.05  # seconds to hold key before releasing


class ActionExecutor:
    def __init__(self, window_detector: "WindowDetector") -> None:
        self._window = window_detector
        self._keyboard = kb.Controller()
        self._mouse = ms.Controller()
        self._held_keys: list = []

    # ------------------------------------------------------------------
    # Keyboard
    # ------------------------------------------------------------------

    def key_press(self, key: str | kb.Key | kb.KeyCode) -> None:
        """Tap a single key briefly."""
        k = self._resolve_key(key)
        try:
            self._keyboard.press(k)
            time.sleep(_KEY_PRESS_DURATION)
            self._keyboard.release(k)
            logger.debug("key_press(%s)", key)
        except Exception as exc:
            logger.error("key_press error: %s", exc)

    def combo(self, keys: list[str | kb.Key | kb.KeyCode]) -> None:
        """Press a multi-key combo, e.g. [ctrl, tab]."""
        resolved = [self._resolve_key(k) for k in keys]
        try:
            for k in resolved:
                self._keyboard.press(k)
            time.sleep(_KEY_PRESS_DURATION)
            for k in reversed(resolved):
                self._keyboard.release(k)
            logger.debug("combo(%s)", keys)
        except Exception as exc:
            logger.error("combo error: %s", exc)

    def release_all(self) -> None:
        """Safety: release any held keys and mouse buttons. Call on shutdown."""
        for k in self._held_keys:
            try:
                self._keyboard.release(k)
            except Exception:
                pass
        self._held_keys.clear()
        for btn in (ms.Button.left, ms.Button.right, ms.Button.middle):
            try:
                self._mouse.release(btn)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Mouse — relative movement
    # ------------------------------------------------------------------

    def mouse_move(self, dx: int, dy: int) -> None:
        """Move mouse by (dx, dy) pixels relative to current position."""
        try:
            x, y = self._mouse.position
            self._mouse.position = (x + dx, y + dy)
            logger.debug("mouse_move(%d, %d)", dx, dy)
        except Exception as exc:
            logger.error("mouse_move error: %s", exc)

    def mouse_click(self) -> None:
        """Left-click at current cursor position. Guarantees button release."""
        try:
            self._mouse.press(ms.Button.left)
            time.sleep(0.05)
        finally:
            try:
                self._mouse.release(ms.Button.left)
            except Exception:
                pass
        logger.debug("mouse_click()")

    # ------------------------------------------------------------------
    # Mouse — absolute positioning (window-relative coords → screen-absolute)
    # ------------------------------------------------------------------

    def mouse_move_to(self, win_x: int, win_y: int) -> None:
        """Move mouse to window-relative position, translated to screen-absolute."""
        screen_x, screen_y = self._window.to_screen(win_x, win_y)
        try:
            self._mouse.position = (screen_x, screen_y)
            logger.debug("mouse_move_to(%d, %d) → screen(%d, %d)", win_x, win_y, screen_x, screen_y)
        except Exception as exc:
            logger.error("mouse_move_to error: %s", exc)

    def mouse_move_to_screen(self, screen_x: int, screen_y: int) -> None:
        """Move mouse to screen-absolute position directly."""
        try:
            self._mouse.position = (screen_x, screen_y)
        except Exception as exc:
            logger.error("mouse_move_to_screen error: %s", exc)

    def mouse_click_at(self, win_x: int, win_y: int) -> None:
        """Move to window-relative position and left-click."""
        self.mouse_move_to(win_x, win_y)
        time.sleep(0.05)
        self.mouse_click()

    def mouse_click_at_screen(self, screen_x: int, screen_y: int) -> None:
        """Move to screen-absolute position and left-click."""
        self.mouse_move_to_screen(screen_x, screen_y)
        time.sleep(0.05)
        self.mouse_click()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _resolve_key(self, key: str | kb.Key | kb.KeyCode) -> kb.Key | kb.KeyCode:
        """Convert string key name to pynput Key or KeyCode."""
        if isinstance(key, (kb.Key, kb.KeyCode)):
            return key
        key_lower = key.lower()
        # Special keys
        special: dict[str, kb.Key] = {
            "space": kb.Key.space,
            "backspace": kb.Key.backspace,
            "escape": kb.Key.esc,
            "esc": kb.Key.esc,
            "tab": kb.Key.tab,
            "ctrl": kb.Key.ctrl,
            "cmd": kb.Key.cmd,
            "alt": kb.Key.alt,
            "shift": kb.Key.shift,
            "enter": kb.Key.enter,
            "return": kb.Key.enter,
            "up": kb.Key.up,
            "down": kb.Key.down,
            "left": kb.Key.left,
            "right": kb.Key.right,
            "f1": kb.Key.f1, "f2": kb.Key.f2, "f3": kb.Key.f3,
            "f4": kb.Key.f4, "f5": kb.Key.f5, "f6": kb.Key.f6,
        }
        if key_lower in special:
            return special[key_lower]
        # Single character
        return kb.KeyCode.from_char(key_lower)
