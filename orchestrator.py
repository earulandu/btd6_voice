"""
orchestrator.py — Central event router. Wires all modules together.

Receives transcripts from VoiceEngine → interprets → validates state →
dispatches to ActionExecutor. Also manages lifecycle (start/stop all modules).
"""

from __future__ import annotations

import logging
import threading
from typing import Any

import yaml

from action_executor import ActionExecutor
from command_interpreter import CommandInterpreter
from menu_navigator import MenuNavigator
from overlay import Overlay
from screen_reader import ScreenReader
from state_machine import State, StateMachine
from synonyms import TOWER_SYNONYMS
from tower_memory import TowerMemory
from voice_engine import VoiceEngine
from window_detector import WindowDetector

logger = logging.getLogger(__name__)

# Map canonical tower key → hotkey string (mirrors config.yaml hotkeys section)
# We read this dynamically from config at runtime.


class Orchestrator:
    def __init__(self, config_path: str = "config.yaml") -> None:
        with open(config_path, "r") as f:
            self._config: dict[str, Any] = yaml.safe_load(f)

        # Instantiate all modules
        self._window = WindowDetector(self._config["window"])
        self._executor = ActionExecutor(self._window)
        self._memory = TowerMemory()
        self._state = StateMachine(
            self._config["confirmation"],
            on_state_change=self._on_state_change,
        )
        self._interpreter = CommandInterpreter(self._config["interpreter"])
        self._overlay = Overlay(self._config["overlay"], self._window)
        self._screen_reader = ScreenReader(self._config["screen_reader"], self._window)
        self._menu = MenuNavigator(self._config["menu"], self._executor)
        self._menu.set_screen_reader(self._screen_reader)
        self._voice = VoiceEngine(self._config["voice"], on_transcript=self._on_transcript)

        self._hotkeys: dict[str, str] = self._config.get("hotkeys", {})
        self._nav_steps = self._config.get("navigation", {})

        # Remember what tower type is being placed (set on tower selection)
        self._placing_tower_type: str | None = None
        # Track currently selected tower for upgrade/sell/move-to commands
        self._selected_tower: tuple[str, int] | None = None  # (tower_type, type_index)
        # OCR-discovered menu items: list of (label, (screen_x, screen_y))
        self._menu_items: list[tuple[str, tuple[int, int]]] = []
        # State before entering MENU (so "exit menu" restores correctly)
        self._pre_menu_state: State = State.IDLE

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Start background components (voice engine). Call run_mainloop() after this."""
        logger.info("Starting BTD6 Voice Commander...")
        self._voice.start()
        self._overlay.show_message("Voice Commander active", "state")
        logger.info("Voice engine started. Listening for commands.")

    def run_mainloop(self) -> None:
        """
        Run the overlay Tkinter mainloop. Blocks until stop() is called.
        Must be called from the main thread.
        """
        self._overlay.run_mainloop()

    def stop(self) -> None:
        """Stop all components. Safe to call from a signal handler."""
        logger.info("Stopping BTD6 Voice Commander...")
        self._voice.stop()
        self._executor.release_all()
        self._overlay.stop()
        logger.info("Stopped.")

    # ------------------------------------------------------------------
    # Transcript callback (called from VoiceEngine background thread)
    # ------------------------------------------------------------------

    # Commands that still go through normal dispatch while in MENU mode
    _MENU_PASSTHROUGH: frozenset[str] = frozenset({
        "exit_menu", "rescan_menu", "pause", "page_left", "page_right", "cancel",
        "game_mode", "exit_game",
        # Difficulty + gamemode: route through MenuNavigator (OCR button find) rather
        # than raw scan_clickable_items, which is less reliable for these specific buttons
        "difficulty_easy", "difficulty_medium", "difficulty_hard", "difficulty_impoppable",
        "gamemode_standard", "gamemode_primary_only", "gamemode_military_only",
        "gamemode_magic_only", "gamemode_deflation", "gamemode_apopalypse",
        "gamemode_reverse", "gamemode_double_hp_moabs", "gamemode_half_cash",
        "gamemode_alternate_bloons", "gamemode_chimps",
        "select_map",
        # Allow yes/no to dismiss BTD6 in-menu confirmation popups (e.g. "exit to menu?")
        "confirm_yes", "confirm_no",
    })

    def _on_transcript(self, text: str) -> None:
        if text == "__mic_error__":
            self._overlay.show_message("Mic error — check connection", "error")
            return

        logger.info("Transcript: %r", text)

        # In MENU mode: only pass through control commands; everything else → OCR click
        if self._state.state == State.MENU:
            intent = self._interpreter.interpret(text)
            if intent and intent["command"] in self._MENU_PASSTHROUGH:
                self._dispatch(intent["command"], intent["category"], intent["params"], intent["confidence"])
            else:
                self._handle_menu_ocr_click(text)
            return

        intent = self._interpreter.interpret(text)

        if intent is None:
            self._overlay.show_message(f"? {text}", "error")
            return

        command = intent["command"]
        category = intent["category"]
        params = intent["params"]
        confidence = intent["confidence"]

        if not self._state.is_command_valid(command, category):
            logger.debug(
                "Command %r ignored — not valid in state %s", command, self._state.state.name
            )
            self._overlay.show_message(
                f"{command} (not valid in {self._state.state.name})", "error"
            )
            return

        self._dispatch(command, category, params, confidence)

    # ------------------------------------------------------------------
    # Dispatch table
    # ------------------------------------------------------------------

    def _dispatch(
        self,
        command: str,
        category: str,
        params: dict[str, Any],
        confidence: float,
    ) -> None:
        # --- Tower selection ---
        if category == "tower":
            self._handle_tower_select(command)

        # --- Navigation ---
        elif category == "navigation":
            self._handle_navigation(command, params)

        # --- Core actions ---
        elif command == "place":
            self._handle_place()
        elif command == "cancel":
            self._handle_cancel()
        elif command == "sell":
            self._handle_sell()
        elif command == "start_round":
            self._executor.key_press(self._hotkeys.get("start_round", "space"))
            self._overlay.show_message("Start round", "recognized")
        elif command in {"upgrade_top", "upgrade_mid", "upgrade_bot"}:
            self._handle_upgrade(command)
        elif command == "targeting":
            self._executor.key_press(self._hotkeys.get("targeting", "tab"))
            self._overlay.show_message("Targeting", "recognized")
        elif command == "reverse_targeting":
            from pynput import keyboard as kb
            self._executor.combo([kb.Key.ctrl, kb.KeyCode.from_char("\t")])
            self._overlay.show_message("Reverse targeting", "recognized")
        elif command == "ability_1":
            self._executor.key_press(self._hotkeys.get("ability_1", "1"))
            self._overlay.show_message("Ability 1", "recognized")
        elif command == "ability_2":
            self._executor.key_press(self._hotkeys.get("ability_2", "2"))
            self._overlay.show_message("Ability 2", "recognized")

        # --- Tower memory commands ---
        elif command == "select_tower":
            self._handle_select_tower(params)
        elif command == "move_to_tower":
            self._handle_move_to_tower(params)
        elif command == "list_towers":
            summary = self._memory.list_all()
            print(summary)
            self._overlay.show_message("Towers listed in terminal", "state")

        # --- System commands ---
        elif command == "pause":
            # Remember game-mode context so resume can restore it
            if self._state.state == State.GAME:
                self._pre_menu_state = State.GAME
            self._state.transition(State.PAUSED)
            self._overlay.show_message("Paused — say 'resume' to continue", "state")
        elif command == "resume":
            self._handle_resume()
        elif command == "new_game":
            self._handle_new_game()
        elif command == "game_mode":
            self._handle_game_mode()
        elif command == "exit_game":
            self._handle_exit_game()
        elif command == "menu_mode":
            self._handle_menu_mode()
        elif command == "exit_menu":
            self._handle_exit_menu()
        elif command == "rescan_menu":
            self._handle_rescan_menu()

        # --- Menu commands ---
        elif category == "menu":
            self._handle_menu(command, params)

        # --- Confirmation ---
        elif command == "confirm_yes":
            self._handle_confirm(True)
        elif command == "confirm_no":
            self._handle_confirm(False)

        else:
            logger.warning("Unhandled command: %r", command)

    # ------------------------------------------------------------------
    # Handlers
    # ------------------------------------------------------------------

    def _handle_tower_select(self, tower_key: str) -> None:
        hotkey = self._hotkeys.get(tower_key)
        if hotkey is None:
            self._overlay.show_message(f"No hotkey for {tower_key}", "error")
            return
        self._executor.key_press(hotkey)
        self._placing_tower_type = tower_key
        self._state.transition(State.PLACING)
        display = tower_key.replace("_", " ").title()
        self._overlay.show_message(f"Placing: {display}", "state")

    def _handle_navigation(self, command: str, params: dict[str, Any]) -> None:
        distance_key = params.get("distance", "normal")
        if "far" in command:
            step = self._nav_steps.get("step_far", 120)
        elif "slight" in command:
            step = self._nav_steps.get("step_slight", 10)
        else:
            step = self._nav_steps.get("step_normal", 30)

        dx = dy = 0
        direction = command.replace("far_", "").replace("slight_", "")
        if direction == "left":
            dx = -step
        elif direction == "right":
            dx = step
        elif direction == "up":
            dy = -step
        elif direction == "down":
            dy = step
        elif direction == "center":
            cx, cy = self._window.center()
            self._executor.mouse_move_to_screen(cx, cy)
            self._overlay.show_message("Center", "navigation")
            return

        self._executor.mouse_move(dx, dy)
        self._overlay.show_message(f"{command.replace('_', ' ')} {step}px", "navigation")

    def _handle_place(self) -> None:
        self._executor.mouse_click()
        x, y = self._executor._mouse.position
        rect = self._window.get_rect()
        win_x = x - rect.x
        win_y = y - rect.y
        tower_type = self._placing_tower_type or "unknown"
        record = self._memory.record(tower_type, win_x, win_y)
        self._placing_tower_type = None
        # Tower is auto-selected after placement in BTD6 — go to SELECTED
        self._selected_tower = (record.tower_type, record.type_index)
        self._state.transition(State.SELECTED)
        display = tower_type.replace("_", " ").title()
        self._overlay.show_message(f"Placed: {display} #{record.type_index}", "placed")

    def _handle_cancel(self) -> None:
        self._executor.key_press("escape")
        if self._state.state == State.MENU:
            # In menu mode, Escape navigates back in BTD6's menus — stay in MENU state
            self._overlay.show_message("Back", "navigation")
            self._schedule_rescan()
        else:
            self._placing_tower_type = None
            self._selected_tower = None
            self._return_to_game_or_idle()
            self._overlay.show_message("Cancelled", "state")

    def _handle_sell(self) -> None:
        self._executor.key_press(self._hotkeys.get("sell", "backspace"))
        if self._selected_tower is not None:
            tower_type, type_index = self._selected_tower
            self._memory.remove(tower_type, type_index)
            display = tower_type.replace("_", " ").title()
            self._overlay.show_message(f"Sold: {display} #{type_index}", "sold")
        else:
            self._overlay.show_message("Sold", "sold")
        self._selected_tower = None
        self._return_to_game_or_idle()

    def _handle_upgrade(self, command: str) -> None:
        key_map = {
            "upgrade_top": self._hotkeys.get("upgrade_top", ","),
            "upgrade_mid": self._hotkeys.get("upgrade_mid", "."),
            "upgrade_bot": self._hotkeys.get("upgrade_bot", "/"),
        }
        self._executor.key_press(key_map[command])
        path = command.replace("upgrade_", "").title()
        self._overlay.show_message(f"Upgrade {path}", "recognized")

    def _handle_select_tower(self, params: dict[str, Any]) -> None:
        tower_type = params.get("tower_type")
        type_index = params.get("tower_index", 1)
        if tower_type is None:
            self._overlay.show_message("Which tower? (say e.g. 'select ninja 2')", "error")
            return
        pos = self._memory.lookup(tower_type, type_index)
        if pos is None:
            display = tower_type.replace("_", " ").title()
            self._overlay.show_message(f"{display} #{type_index} not found", "error")
            return
        self._executor.mouse_click_at(pos[0], pos[1])
        self._selected_tower = (tower_type, type_index)
        self._state.transition(State.SELECTED)
        display = tower_type.replace("_", " ").title()
        self._overlay.show_message(f"Selected: {display} #{type_index}", "state")

    def _handle_move_to_tower(self, params: dict[str, Any]) -> None:
        tower_type = params.get("tower_type")
        type_index = params.get("tower_index", 1)
        if tower_type is None:
            self._overlay.show_message("Which tower? (say e.g. 'move to ninja 2')", "error")
            return
        pos = self._memory.move_to(tower_type, type_index)
        if pos is None:
            display = tower_type.replace("_", " ").title()
            self._overlay.show_message(f"{display} #{type_index} not found", "error")
            return
        self._executor.mouse_move_to(pos[0], pos[1])
        display = tower_type.replace("_", " ").title()
        self._overlay.show_message(f"Moved to: {display} #{type_index}", "navigation")

    def _handle_new_game(self) -> None:
        def on_timeout() -> None:
            self._overlay.show_message("New game timed out", "state")
            self._return_to_game_or_idle()
        self._state.enter_confirming(action="new_game", on_timeout=on_timeout)
        self._overlay.show_message("New game? Say 'confirm' or 'cancel'", "confirm")

    def _handle_confirm(self, accepted: bool) -> None:
        # In MENU mode there's no pending CONFIRMING action — let OCR click handle it.
        if self._state.state != State.CONFIRMING:
            self._handle_menu_ocr_click("yes" if accepted else "no")
            return
        action = self._state.pending_action
        self._state.resolve_confirming(accepted)
        if accepted and action == "new_game":
            self._memory.clear()
            self._return_to_game_or_idle()
            self._overlay.show_message("Tower memory cleared", "state")
        elif not accepted:
            self._return_to_game_or_idle()
            self._overlay.show_message("Cancelled", "state")

    def _handle_menu(self, command: str, params: dict[str, Any]) -> None:
        if command.startswith("difficulty_"):
            diff = command.replace("difficulty_", "")
            self._menu.select_difficulty(diff)
            self._overlay.show_message(f"Difficulty: {diff}", "recognized")
            self._schedule_rescan()
        elif command.startswith("gamemode_"):
            mode = command.replace("gamemode_", "")
            self._menu.select_gamemode(mode)
            self._overlay.show_message(f"Gamemode: {mode.replace('_', ' ')}", "recognized")
            self._schedule_rescan()
        elif command == "page_left":
            self._menu.page_left()
            self._overlay.show_message("Page left", "navigation")
            self._schedule_rescan()
        elif command == "page_right":
            self._menu.page_right()
            self._overlay.show_message("Page right", "navigation")
            self._schedule_rescan()
        elif command == "select_map":
            num = params.get("map_number")
            if num:
                self._menu.select_map_by_number(num)
                self._overlay.show_message(f"Map {num}", "recognized")
                self._schedule_rescan()

    def _return_to_game_or_idle(self) -> None:
        """
        After completing an action (cancel, sell, confirm), return to GAME or IDLE.
        PLACING and SELECTED are only reachable from GAME, so we always return to GAME
        from those states. From CONFIRMING, we use _pre_menu_state as a proxy.
        """
        cur = self._state.state
        if cur in (State.PLACING, State.SELECTED):
            self._state.transition(State.GAME)
        elif cur == State.CONFIRMING and self._pre_menu_state == State.GAME:
            self._state.transition(State.GAME)
        elif cur == State.IDLE:
            pass  # already idle
        else:
            self._state.transition(State.IDLE)

    def _handle_game_mode(self) -> None:
        """Enter GAME state and show persistent GAME MODE banner."""
        self._pre_menu_state = State.GAME  # marks "game is active" for downstream handlers
        self._state.transition(State.GAME)
        self._overlay.show_banner("[ GAME MODE — say 'exit game' to stop ]", "#00CC44")
        self._overlay.show_message("Game mode active", "state")
        logger.info("Entered GAME mode")

    def _handle_exit_game(self) -> None:
        """Exit game mode entirely — clear any sub-state and return to IDLE."""
        self._placing_tower_type = None
        self._selected_tower = None
        self._menu_items = []
        self._pre_menu_state = State.IDLE
        self._state.transition(State.IDLE)
        self._overlay.hide_banner()
        self._overlay.show_message("Exited game mode", "state")
        logger.info("Exited GAME mode")

    def _handle_resume(self) -> None:
        """Resume from PAUSED — restore to GAME or IDLE depending on context."""
        if self._pre_menu_state == State.GAME:
            self._state.transition(State.GAME)
            self._overlay.show_banner("[ GAME MODE — say 'exit game' to stop ]", "#00CC44")
        else:
            self._state.transition(State.IDLE)
        self._overlay.show_message("Resumed", "state")

    def _handle_menu_mode(self) -> None:
        """Enter MENU state and scan the window for clickable items via OCR."""
        self._pre_menu_state = self._state.state  # remember where we came from
        self._state.transition(State.MENU)
        self._overlay.show_banner("[ MENU NAV MODE — say 'exit menu' to stop ]", "#FFD700")
        self._overlay.show_message("Scanning screen…", "state")
        self._menu_items = self._screen_reader.scan_clickable_items()
        count = len(self._menu_items)
        if count:
            labels = ", ".join(label for label, _ in self._menu_items[:6])
            suffix = "…" if count > 6 else ""
            self._overlay.show_message(f"Found: {labels}{suffix}", "state")
            logger.info("Menu mode: %d items found: %s", count,
                        [label for label, _ in self._menu_items])
        else:
            self._overlay.show_message("Nothing found — try 'rescan'", "error")

    def _handle_exit_menu(self) -> None:
        self._menu_items = []
        if self._pre_menu_state == State.GAME:
            self._state.transition(State.GAME)
            self._overlay.show_banner("[ GAME MODE — say 'exit game' to stop ]", "#00CC44")
        else:
            self._state.transition(State.IDLE)
            self._overlay.hide_banner()
        self._overlay.show_message("Exited menu mode", "state")

    def _schedule_rescan(self, delay: float = 0.7) -> None:
        """Trigger a rescan after a short delay to let the UI settle."""
        threading.Timer(delay, self._handle_rescan_menu).start()

    def _handle_rescan_menu(self) -> None:
        self._overlay.show_message("Rescanning…", "state")
        self._menu_items = self._screen_reader.scan_clickable_items()
        count = len(self._menu_items)
        if count:
            labels = ", ".join(label for label, _ in self._menu_items[:6])
            suffix = "…" if count > 6 else ""
            self._overlay.show_message(f"Found {count}: {labels}{suffix}", "state")
            logger.info("Rescan: %d items — %s", count,
                        [label for label, _ in self._menu_items])
        else:
            self._overlay.show_message("Nothing found", "error")

    def _handle_menu_ocr_click(self, spoken: str) -> None:
        """
        Fuzzy-match spoken text against OCR-scanned menu items and click the best match.
        Called when no interpreter match is found while in MENU state.
        """
        import difflib
        candidates = [label for label, _ in self._menu_items]
        matches = difflib.get_close_matches(spoken, candidates, n=1, cutoff=0.45)
        if not matches:
            # Try word-by-word
            for word in spoken.split():
                matches = difflib.get_close_matches(word, candidates, n=1, cutoff=0.55)
                if matches:
                    break
        if not matches:
            self._overlay.show_message(f"? {spoken}", "error")
            return
        best_label = matches[0]
        pos = next((pos for label, pos in self._menu_items if label == best_label), None)
        if pos is None:
            self._overlay.show_message(f"? {spoken}", "error")
            return
        self._executor.mouse_click_at_screen(pos[0], pos[1])
        self._overlay.show_message(f"Clicked: {best_label}", "recognized")
        logger.info("Menu OCR click: %r → %r at %s", spoken, best_label, pos)
        self._schedule_rescan()

    # ------------------------------------------------------------------
    # State change callback
    # ------------------------------------------------------------------

    def _on_state_change(self, old: State, new: State) -> None:
        logger.debug("State change: %s → %s", old.name, new.name)
