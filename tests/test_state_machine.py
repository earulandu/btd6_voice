"""Tests for state_machine.py"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from state_machine import State, StateMachine


@pytest.fixture
def sm():
    return StateMachine({"timeout_seconds": 5.0})


class TestInitialState:
    def test_starts_idle(self, sm):
        assert sm.state == State.IDLE


class TestTransitions:
    def test_idle_to_placing(self, sm):
        sm.transition(State.PLACING)
        assert sm.state == State.PLACING

    def test_placing_to_idle(self, sm):
        sm.transition(State.PLACING)
        sm.transition(State.IDLE)
        assert sm.state == State.IDLE

    def test_same_state_noop(self, sm):
        changes = []
        sm2 = StateMachine(
            {"timeout_seconds": 5.0},
            on_state_change=lambda old, new: changes.append((old, new)),
        )
        sm2.transition(State.IDLE)
        assert changes == []


class TestCommandValidation:
    def test_place_valid_in_placing(self, sm):
        sm.transition(State.PLACING)
        assert sm.is_command_valid("place", "action") is True

    def test_place_invalid_in_idle(self, sm):
        assert sm.is_command_valid("place", "action") is False

    def test_tower_valid_in_game(self, sm):
        # Tower commands require GAME state, not IDLE
        assert sm.is_command_valid("dart_monkey", "tower") is False
        sm.transition(State.GAME)
        assert sm.is_command_valid("dart_monkey", "tower") is True

    def test_resume_only_valid_in_paused(self, sm):
        assert sm.is_command_valid("resume", "system") is False
        sm.transition(State.PAUSED)
        assert sm.is_command_valid("resume", "system") is True

    def test_confirming_only_accepts_yes_no(self, sm):
        sm.transition(State.CONFIRMING)
        assert sm.is_command_valid("confirm_yes", "confirmation") is True
        assert sm.is_command_valid("confirm_no", "confirmation") is True
        assert sm.is_command_valid("place", "action") is False

    def test_upgrade_valid_in_selected(self, sm):
        sm.transition(State.SELECTED)
        assert sm.is_command_valid("upgrade_top", "action") is True

    def test_upgrade_invalid_in_idle(self, sm):
        assert sm.is_command_valid("upgrade_top", "action") is False


class TestStateChangeCallback:
    def test_callback_fired(self, sm):
        changes = []
        sm2 = StateMachine(
            {"timeout_seconds": 5.0},
            on_state_change=lambda old, new: changes.append((old, new)),
        )
        sm2.transition(State.PLACING)
        assert changes == [(State.IDLE, State.PLACING)]


class TestConfirming:
    def test_enter_confirming_sets_pending(self, sm):
        sm.enter_confirming("new_game", on_timeout=lambda: None)
        assert sm.state == State.CONFIRMING
        assert sm.pending_action == "new_game"

    def test_resolve_no_goes_to_idle(self, sm):
        sm.enter_confirming("new_game", on_timeout=lambda: None)
        sm.resolve_confirming(False)
        assert sm.state == State.IDLE
        assert sm.pending_action is None
