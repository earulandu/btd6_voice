"""
state_machine.py — Seven-state FSM for BTD6 Voice Commander.

States:
  IDLE       — neutral startup state; only accepts game_mode / menu_mode / system
  GAME       — active gameplay; accepts tower commands, round start, abilities, memory
  PLACING    — tower selected, cursor moving; accepts navigation, place, cancel
  SELECTED   — tower clicked/selected from memory; accepts upgrade, sell, targeting, cancel
  CONFIRMING — waiting for "confirm"/"yes" or "cancel"/"no" (5-second timeout)
  PAUSED     — only "resume" accepted
  MENU       — OCR-driven menu navigation; any visible text → click
"""

from __future__ import annotations

import logging
import threading
from enum import Enum, auto
from typing import Callable

logger = logging.getLogger(__name__)


class State(Enum):
    IDLE = auto()
    GAME = auto()
    PLACING = auto()
    SELECTED = auto()
    CONFIRMING = auto()
    PAUSED = auto()
    MENU = auto()


# Commands valid in each state
_VALID_COMMANDS: dict[State, set[str]] = {
    State.IDLE: {
        # Neutral — only mode-switching and system commands
        "game_mode",
        "menu_mode",
        "pause",
        "new_game",
    },
    State.GAME: {
        # Tower selection handled dynamically via category=="tower" check
        "start_round",
        "ability_1", "ability_2",
        "select_tower", "move_to_tower",
        "list_towers",
        "pause",
        "new_game",
        "menu_mode",
        "exit_game",
    },
    State.PLACING: {
        "place",
        "cancel",
        "left", "right", "up", "down",
        "far_left", "far_right", "far_up", "far_down",
        "slight_left", "slight_right", "slight_up", "slight_down",
        "center",
        "pause",
    },
    State.SELECTED: {
        "upgrade_top", "upgrade_mid", "upgrade_bot",
        "sell",
        "targeting", "reverse_targeting",
        "ability_1", "ability_2",
        "cancel",
        "left", "right", "up", "down",
        "far_left", "far_right", "far_up", "far_down",
        "slight_left", "slight_right", "slight_up", "slight_down",
        "center",
        "pause",
    },
    State.CONFIRMING: {
        "confirm_yes",
        "confirm_no",
    },
    State.PAUSED: {
        "resume",
    },
    State.MENU: {
        "difficulty_easy", "difficulty_medium", "difficulty_hard", "difficulty_impoppable",
        "gamemode_standard", "gamemode_primary_only", "gamemode_military_only",
        "gamemode_magic_only", "gamemode_deflation", "gamemode_apopalypse",
        "gamemode_reverse", "gamemode_double_hp_moabs", "gamemode_half_cash",
        "gamemode_alternate_bloons", "gamemode_chimps",
        "page_left", "page_right", "select_map",
        "confirm_yes", "confirm_no",
        "cancel",
        "pause",
        "exit_menu",
        "rescan_menu",
    },
}


class StateMachine:
    def __init__(
        self,
        config: dict,
        on_state_change: Callable[[State, State], None] | None = None,
    ) -> None:
        self._state = State.IDLE
        self._lock = threading.Lock()
        self._on_state_change = on_state_change
        self._confirm_timer: threading.Timer | None = None
        self._confirm_callback: Callable[[], None] | None = None
        self._timeout: float = config.get("timeout_seconds", 5.0)
        # Pending action context for CONFIRMING state
        self.pending_action: str | None = None

    # ------------------------------------------------------------------
    # State access
    # ------------------------------------------------------------------

    @property
    def state(self) -> State:
        with self._lock:
            return self._state

    def transition(self, new_state: State) -> None:
        with self._lock:
            old = self._state
            if old == new_state:
                return
            self._state = new_state
        logger.info("State: %s → %s", old.name, new_state.name)
        if self._on_state_change:
            self._on_state_change(old, new_state)

    # ------------------------------------------------------------------
    # Command validation
    # ------------------------------------------------------------------

    def is_command_valid(self, command: str, category: str) -> bool:
        """Return True if command is accepted in the current state."""
        current = self.state
        if current == State.PAUSED:
            return command == "resume"
        if current == State.CONFIRMING:
            return command in {"confirm_yes", "confirm_no"}
        # Tower selection only valid in GAME state
        if category == "tower" and current == State.GAME:
            return True
        return command in _VALID_COMMANDS.get(current, set())

    # ------------------------------------------------------------------
    # Confirmation flow
    # ------------------------------------------------------------------

    def enter_confirming(self, action: str, on_timeout: Callable[[], None]) -> None:
        """Transition to CONFIRMING and start timeout."""
        self.pending_action = action
        self.transition(State.CONFIRMING)
        self._cancel_confirm_timer()
        self._confirm_callback = on_timeout
        self._confirm_timer = threading.Timer(self._timeout, self._confirmation_timed_out)
        self._confirm_timer.daemon = True
        self._confirm_timer.start()

    def resolve_confirming(self, accepted: bool) -> None:
        """Called when user says yes/no during CONFIRMING."""
        self._cancel_confirm_timer()
        if not accepted:
            self.pending_action = None
            self.transition(State.IDLE)

    def _confirmation_timed_out(self) -> None:
        logger.info("Confirmation timed out — auto-cancelling.")
        if self._confirm_callback:
            self._confirm_callback()
        self.pending_action = None
        self.transition(State.IDLE)

    def _cancel_confirm_timer(self) -> None:
        if self._confirm_timer is not None:
            self._confirm_timer.cancel()
            self._confirm_timer = None
