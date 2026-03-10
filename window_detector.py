"""
window_detector.py — BTD6 window auto-detection on macOS.

Uses pyobjc Quartz APIs to find the "BloonsTD6" window.
Falls back to manual coordinates from config if auto-detect fails.

Provides:
  - window rect (x, y, w, h) in screen coordinates
  - is_active() check
  - to_screen(win_x, win_y) for coordinate translation
  - center() of the window
"""

from __future__ import annotations

import logging
from typing import NamedTuple

logger = logging.getLogger(__name__)


class WindowRect(NamedTuple):
    x: int
    y: int
    w: int
    h: int


class WindowDetector:
    def __init__(self, config: dict) -> None:
        self._title: str = config.get("title", "BloonsTD6")
        self._auto_detect: bool = config.get("auto_detect", True)
        self._manual = WindowRect(
            x=config.get("manual_x", 0),
            y=config.get("manual_y", 0),
            w=config.get("manual_w", 1280),
            h=config.get("manual_h", 720),
        )
        self._cached_rect: WindowRect | None = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_rect(self) -> WindowRect:
        """Return window rect, refreshing from OS if auto-detect is enabled."""
        if self._auto_detect:
            rect = self._detect()
            if rect is not None:
                self._cached_rect = rect
                return rect
            if self._cached_rect is not None:
                return self._cached_rect
            logger.warning(
                "Could not detect BTD6 window; using manual fallback %s", self._manual
            )
        return self._manual

    def to_screen(self, win_x: int, win_y: int) -> tuple[int, int]:
        """Convert window-relative coordinates to screen-absolute."""
        rect = self.get_rect()
        return rect.x + win_x, rect.y + win_y

    def center(self) -> tuple[int, int]:
        """Return the screen-absolute center of the BTD6 window."""
        rect = self.get_rect()
        return rect.x + rect.w // 2, rect.y + rect.h // 2

    def focus_btd6(self) -> bool:
        """Activate the BTD6 process so it receives keyboard input. Returns True on success."""
        try:
            import Quartz
            from AppKit import NSRunningApplication, NSApplicationActivateIgnoringOtherApps

            window_list = Quartz.CGWindowListCopyWindowInfo(
                Quartz.kCGWindowListOptionOnScreenOnly
                | Quartz.kCGWindowListExcludeDesktopElements,
                Quartz.kCGNullWindowID,
            )
            for win in window_list:
                name = win.get("kCGWindowName", "") or ""
                owner = win.get("kCGWindowOwnerName", "") or ""
                if self._title in name or self._title in owner or "Bloons" in owner:
                    pid = win.get("kCGWindowOwnerPID")
                    if pid:
                        app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
                        if app:
                            app.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)
                            logger.debug("Refocused BTD6 (pid %d)", pid)
                            return True
            return False
        except Exception as exc:
            logger.debug("focus_btd6 error: %s", exc)
            return False

    def is_active(self) -> bool:
        """Return True if the BTD6 window is the frontmost window."""
        try:
            import Quartz
            active_app = Quartz.NSWorkspace.sharedWorkspace().frontmostApplication()
            name = active_app.localizedName() if active_app else ""
            return "Bloons" in str(name) or "BloonsTD6" in str(name)
        except Exception:
            return True  # assume active if we can't check

    # ------------------------------------------------------------------
    # Private — macOS Quartz detection
    # ------------------------------------------------------------------

    def _detect(self) -> WindowRect | None:
        try:
            import Quartz

            # List all on-screen windows
            window_list = Quartz.CGWindowListCopyWindowInfo(
                Quartz.kCGWindowListOptionOnScreenOnly
                | Quartz.kCGWindowListExcludeDesktopElements,
                Quartz.kCGNullWindowID,
            )

            for win in window_list:
                name = win.get("kCGWindowName", "") or ""
                owner = win.get("kCGWindowOwnerName", "") or ""
                if self._title in name or self._title in owner or "Bloons" in owner:
                    bounds = win.get("kCGWindowBounds", {})
                    x = int(bounds.get("X", 0))
                    y = int(bounds.get("Y", 0))
                    w = int(bounds.get("Width", 0))
                    h = int(bounds.get("Height", 0))
                    if w > 0 and h > 0:
                        logger.debug("Detected window: (%d, %d, %d, %d)", x, y, w, h)
                        return WindowRect(x, y, w, h)

            logger.debug("BTD6 window not found in window list.")
            return None
        except ImportError:
            logger.warning("pyobjc-framework-Quartz not available; using manual coords.")
            return None
        except Exception as exc:
            logger.error("Window detection error: %s", exc)
            return None
