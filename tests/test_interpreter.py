"""Tests for command_interpreter.py"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from command_interpreter import CommandInterpreter


@pytest.fixture
def interpreter():
    return CommandInterpreter({"fuzzy_threshold": 0.65, "log_unmatched": False})


class TestExactMatch:
    def test_place(self, interpreter):
        result = interpreter.interpret("place")
        assert result is not None
        assert result["command"] == "place"
        assert result["confidence"] == 1.0

    def test_dart_monkey(self, interpreter):
        result = interpreter.interpret("dart monkey")
        assert result is not None
        assert result["command"] == "dart_monkey"
        assert result["category"] == "tower"

    def test_start_round(self, interpreter):
        result = interpreter.interpret("start round")
        assert result is not None
        assert result["command"] == "start_round"

    def test_upgrade_top(self, interpreter):
        result = interpreter.interpret("upgrade top")
        assert result is not None
        assert result["command"] == "upgrade_top"

    def test_sell(self, interpreter):
        result = interpreter.interpret("sell")
        assert result is not None
        assert result["command"] == "sell"


class TestSynonyms:
    def test_boat_maps_to_buccaneer(self, interpreter):
        result = interpreter.interpret("boat")
        assert result is not None
        assert result["command"] == "monkey_buccaneer"

    def test_farm_maps_to_banana_farm(self, interpreter):
        result = interpreter.interpret("farm")
        assert result is not None
        assert result["command"] == "banana_farm"

    def test_wiz_maps_to_wizard(self, interpreter):
        result = interpreter.interpret("wiz")
        assert result is not None
        assert result["command"] == "wizard_monkey"

    def test_spactory_maps_to_spike_factory(self, interpreter):
        result = interpreter.interpret("spactory")
        assert result is not None
        assert result["command"] == "spike_factory"

    def test_go_maps_to_start_round(self, interpreter):
        result = interpreter.interpret("go")
        assert result is not None
        assert result["command"] == "start_round"


class TestFuzzyMatch:
    def test_fuzzy_cancel(self, interpreter):
        result = interpreter.interpret("cancle")  # typo
        assert result is not None
        assert result["command"] == "cancel"

    def test_fuzzy_tower(self, interpreter):
        result = interpreter.interpret("ninjja")  # double-j typo of "ninja"
        assert result is not None
        assert result["command"] == "ninja_monkey"


class TestSubstringMatch:
    def test_phrase_within_longer_transcript(self, interpreter):
        result = interpreter.interpret("okay now start round please")
        assert result is not None
        assert result["command"] == "start_round"


class TestParamExtraction:
    def test_navigation_distance_far(self, interpreter):
        result = interpreter.interpret("far left")
        assert result is not None
        assert result["params"]["distance"] == "far"

    def test_navigation_distance_slight(self, interpreter):
        result = interpreter.interpret("nudge right")
        assert result is not None
        assert result["params"]["distance"] == "slight"

    def test_tower_index_digit(self, interpreter):
        result = interpreter.interpret("ninja 3")
        assert result is not None
        assert result["params"].get("tower_index") == 3

    def test_tower_index_word(self, interpreter):
        result = interpreter.interpret("sniper two")
        assert result is not None
        assert result["params"].get("tower_index") == 2

    def test_map_number(self, interpreter):
        result = interpreter.interpret("select map 4")
        assert result is not None
        assert result["params"].get("map_number") == 4


class TestConfirmation:
    def test_confirm_maps_to_confirm_yes(self, interpreter):
        """'confirm' must NOT map to 'place' — it's used in the CONFIRMING state."""
        result = interpreter.interpret("confirm")
        assert result is not None
        assert result["command"] == "confirm_yes"

    def test_yes_maps_to_confirm_yes(self, interpreter):
        result = interpreter.interpret("yes")
        assert result is not None
        assert result["command"] == "confirm_yes"

    def test_no_maps_to_confirm_no(self, interpreter):
        result = interpreter.interpret("no")
        assert result is not None
        assert result["command"] == "confirm_no"

    def test_place_still_works(self, interpreter):
        """Placement synonyms must still map to 'place' after removing 'confirm' from them."""
        for phrase in ("place", "drop", "put", "drop it"):
            result = interpreter.interpret(phrase)
            assert result is not None, f"'{phrase}' returned None"
            assert result["command"] == "place", f"'{phrase}' → {result['command']!r}"


class TestSelectTowerExtraction:
    def test_select_ninja_2(self, interpreter):
        result = interpreter.interpret("select ninja 2")
        assert result is not None
        assert result["command"] == "select_tower"
        assert result["params"].get("tower_type") == "ninja_monkey"
        assert result["params"].get("tower_index") == 2

    def test_move_to_farm(self, interpreter):
        result = interpreter.interpret("move to farm")
        assert result is not None
        assert result["command"] == "move_to_tower"
        assert result["params"].get("tower_type") == "banana_farm"

    def test_select_sniper_three(self, interpreter):
        result = interpreter.interpret("select sniper three")
        assert result is not None
        assert result["command"] == "select_tower"
        assert result["params"].get("tower_type") == "sniper_monkey"
        assert result["params"].get("tower_index") == 3


class TestUpgradeSynonyms:
    def test_upgrade_one(self, interpreter):
        result = interpreter.interpret("upgrade one")
        assert result is not None
        assert result["command"] == "upgrade_top"

    def test_upgrade_two(self, interpreter):
        result = interpreter.interpret("upgrade two")
        assert result is not None
        assert result["command"] == "upgrade_mid"

    def test_upgrade_three(self, interpreter):
        result = interpreter.interpret("upgrade three")
        assert result is not None
        assert result["command"] == "upgrade_bot"


class TestNoMatch:
    def test_gibberish_returns_none(self, interpreter):
        result = interpreter.interpret("xyzzy blorple fwump")
        assert result is None

    def test_empty_returns_none(self, interpreter):
        result = interpreter.interpret("")
        assert result is None
