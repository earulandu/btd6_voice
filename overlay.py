"""
overlay.py — Tkinter floating HUD.

Borderless, topmost, semi-transparent window anchored to the top-right
of the BTD6 window. Does NOT steal focus.

IMPORTANT (macOS): NSWindow must be created on the main thread.
  - show_message() is thread-safe — call from any thread.
  - run_mainloop() creates tk.Tk() and blocks; call it from the main thread.
  - start() is a no-op kept for API compatibility.
"""

from __future__ import annotations

import logging
import queue
import tkinter as tk
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from window_detector import WindowDetector

logger = logging.getLogger(__name__)

_MSG_QUIT = "__QUIT__"

_BANNER_HEIGHT = 28  # px — height of the persistent banner row


class Overlay:
    def __init__(self, config: dict, window_detector: "WindowDetector") -> None:
        self._cfg = config
        self._window = window_detector
        self._queue: queue.Queue = queue.Queue()
        self._root: tk.Tk | None = None
        self._banner_active: bool = False  # track whether banner is showing

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        """No-op. Tkinter must run on the main thread — call run_mainloop() instead."""
        pass

    def run_mainloop(self) -> None:
        """
        Create the Tk window and run the event loop. Blocks until stop() is called.
        MUST be called from the main thread (macOS NSWindow requirement).
        """
        self._run_tk()

    def stop(self) -> None:
        """Signal the mainloop to exit. Thread-safe."""
        self._queue.put((_MSG_QUIT, None, None))

    # ------------------------------------------------------------------
    # Public API (thread-safe)
    # ------------------------------------------------------------------

    def show_message(self, text: str, msg_type: str = "recognized") -> None:
        """
        Queue a message to display on the overlay.
        msg_type: recognized | navigation | placed | sold | error | state | confirm
        """
        self._queue.put(("show", text, msg_type))

    def show_banner(self, text: str, color: str = "#FFD700") -> None:
        """Show a persistent banner that stays until hide_banner() is called. Thread-safe."""
        self._queue.put(("banner_show", text, color))

    def hide_banner(self) -> None:
        """Clear the persistent banner. Thread-safe."""
        self._queue.put(("banner_hide", None, None))

    # ------------------------------------------------------------------
    # Tkinter mainloop (main thread only)
    # ------------------------------------------------------------------

    def _run_tk(self) -> None:
        try:
            root = tk.Tk()
            self._root = root

            root.overrideredirect(True)
            root.attributes("-topmost", True)
            root.attributes("-alpha", self._cfg.get("alpha", 0.85))
            root.configure(bg="black")

            # Force macOS to create the backing NSWindow before we modify it
            root.update()
            self._setup_macos_window(root)

            width = self._cfg.get("width", 400)
            height = self._cfg.get("height", 40)
            root.geometry(f"{width}x{height}")

            font = (
                self._cfg.get("font_family", "Helvetica"),
                self._cfg.get("font_size", 16),
                self._cfg.get("font_weight", "bold"),
            )
            banner_font = (
                self._cfg.get("font_family", "Helvetica"),
                self._cfg.get("font_size", 16) - 3,
                "bold",
            )
            self._label = tk.Label(
                root,
                text="",
                bg="black",
                fg="white",
                font=font,
                wraplength=width - 10,
                justify="center",
            )
            self._label.pack(fill="x")

            # Persistent banner row — hidden until show_banner() is called
            self._banner_label = tk.Label(
                root,
                text="",
                bg="#222200",
                fg="#FFD700",
                font=banner_font,
                wraplength=width - 10,
                justify="center",
                height=1,
            )
            # Not packed initially; shown on demand

            self._hide_timer_id: str | None = None
            self._was_hidden: bool = True  # track visibility for focus restoration

            reposition_ms = self._cfg.get("reposition_interval_ms", 500)
            root.after(0, self._reposition)
            root.after(reposition_ms, self._poll_reposition, reposition_ms)
            root.after(50, self._poll_queue)
            # Restore BTD6 focus after the Tk window is first created
            root.after(200, self._restore_btd6_focus)

            root.mainloop()
        except Exception as exc:
            logger.error("Overlay error: %s", exc)
        finally:
            self._root = None

    # ------------------------------------------------------------------
    # Polling callbacks (run on main thread via after())
    # ------------------------------------------------------------------

    def _poll_queue(self) -> None:
        if self._root is None:
            return
        try:
            while True:
                item = self._queue.get_nowait()
                action, text, msg_type = item
                if action == _MSG_QUIT:
                    self._root.quit()
                    return
                elif action == "show":
                    self._display(text, msg_type)
                elif action == "banner_show":
                    self._show_banner(text, msg_type)  # msg_type carries color string
                elif action == "banner_hide":
                    self._hide_banner_label()
        except queue.Empty:
            pass
        self._root.after(50, self._poll_queue)

    def _display(self, text: str, msg_type: str) -> None:
        if self._root is None:
            return
        colors = self._cfg.get("colors", {})
        durations = self._cfg.get("durations", {})
        color = colors.get(msg_type, "#FFFFFF")
        duration = durations.get(msg_type, 2000)

        self._label.configure(text=text, fg=color)
        first_show = self._was_hidden
        self._was_hidden = False
        self._root.deiconify()
        if first_show:
            # Restore BTD6 focus so the overlay never steals keyboard input
            self._root.after(100, self._restore_btd6_focus)

        if self._hide_timer_id is not None:
            self._root.after_cancel(self._hide_timer_id)
        self._hide_timer_id = self._root.after(duration, self._hide)

    def _hide(self) -> None:
        if self._root:
            self._label.configure(text="")
            # Only withdraw if persistent banner is also inactive
            if not self._banner_active:
                self._root.withdraw()
                self._was_hidden = True
        self._hide_timer_id = None

    def _setup_macos_window(self, root: tk.Tk) -> None:
        """
        Set the NSWindow to float above normal app windows without stealing focus.
        NSStatusWindowLevel (25) keeps us above BTD6's normal window level (0)
        while still being below system UI (menus, etc.).
        """
        try:
            from AppKit import NSApp
            # NSStatusWindowLevel = 25: floats above regular windows
            # NSWindowCollectionBehaviorCanJoinAllSpaces = 1 << 0: visible on all spaces
            # NSWindowCollectionBehaviorStationary = 1 << 4: doesn't move with Exposé
            # NSWindowCollectionBehaviorIgnoresCycle = 1 << 6: hidden from Cmd-Tab
            _COLLECTION_BEHAVIOR = (1 << 0) | (1 << 4) | (1 << 6)
            for win in NSApp.windows():
                win.setLevel_(25)
                win.setCollectionBehavior_(_COLLECTION_BEHAVIOR)
        except Exception as exc:
            logger.debug("NSWindow setup skipped: %s", exc)

    def _restore_btd6_focus(self) -> None:
        """Give focus back to BTD6 so the overlay never intercepts keyboard input."""
        try:
            self._window.focus_btd6()
        except Exception as exc:
            logger.debug("focus restore error: %s", exc)

    def _show_banner(self, text: str, color: str) -> None:
        if self._root is None:
            return
        first_show = self._was_hidden
        self._banner_active = True
        self._was_hidden = False
        self._banner_label.configure(text=text, fg=color)
        self._banner_label.pack(fill="x")
        width = self._cfg.get("width", 400)
        height = self._cfg.get("height", 40)
        self._root.geometry(f"{width}x{height + _BANNER_HEIGHT}")
        self._root.deiconify()
        if first_show:
            self._root.after(100, self._restore_btd6_focus)

    def _hide_banner_label(self) -> None:
        if self._root is None:
            return
        self._banner_active = False
        self._banner_label.configure(text="")
        self._banner_label.pack_forget()
        width = self._cfg.get("width", 400)
        height = self._cfg.get("height", 40)
        self._root.geometry(f"{width}x{height}")
        # Hide window entirely if main label is also empty
        if not self._label.cget("text"):
            self._root.withdraw()

    def _reposition(self) -> None:
        if self._root is None:
            return
        try:
            rect = self._window.get_rect()
            width = self._cfg.get("width", 400)
            offset_y = self._cfg.get("offset_y", 20)
            offset_x = self._cfg.get("offset_x", 10)
            x = rect.x + rect.w - width - offset_x
            y = rect.y + offset_y
            self._root.geometry(f"+{x}+{y}")
        except Exception as exc:
            logger.debug("Overlay reposition error: %s", exc)

    def _poll_reposition(self, interval_ms: int) -> None:
        self._reposition()
        if self._root:
            self._root.after(interval_ms, self._poll_reposition, interval_ms)
