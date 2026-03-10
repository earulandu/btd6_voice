"""Tests for tower_memory.py"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from tower_memory import TowerMemory


@pytest.fixture
def mem():
    return TowerMemory()


class TestRecord:
    def test_record_assigns_type_index(self, mem):
        r = mem.record("dart_monkey", 100, 200)
        assert r.type_index == 1
        assert r.global_index == 1

    def test_second_same_type_increments_index(self, mem):
        mem.record("dart_monkey", 100, 200)
        r2 = mem.record("dart_monkey", 300, 400)
        assert r2.type_index == 2
        assert r2.global_index == 2

    def test_different_types_independent_indices(self, mem):
        mem.record("dart_monkey", 100, 200)
        r2 = mem.record("ninja_monkey", 300, 400)
        assert r2.type_index == 1

    def test_position_stored(self, mem):
        mem.record("dart_monkey", 150, 250)
        pos = mem.lookup("dart_monkey", 1)
        assert pos == (150, 250)


class TestRemove:
    def test_remove_existing(self, mem):
        mem.record("dart_monkey", 100, 200)
        result = mem.remove("dart_monkey", 1)
        assert result is True
        assert mem.count("dart_monkey") == 0

    def test_remove_renumbers(self, mem):
        mem.record("dart_monkey", 100, 200)
        mem.record("dart_monkey", 300, 400)
        mem.record("dart_monkey", 500, 600)
        mem.remove("dart_monkey", 1)
        # Remaining should be renumbered 1, 2
        assert mem.lookup("dart_monkey", 1) == (300, 400)
        assert mem.lookup("dart_monkey", 2) == (500, 600)

    def test_remove_nonexistent_returns_false(self, mem):
        result = mem.remove("dart_monkey", 99)
        assert result is False


class TestClear:
    def test_clear_wipes_all(self, mem):
        mem.record("dart_monkey", 100, 200)
        mem.record("ninja_monkey", 300, 400)
        mem.clear()
        assert mem.count() == 0

    def test_global_counter_resets(self, mem):
        mem.record("dart_monkey", 100, 200)
        mem.clear()
        r = mem.record("dart_monkey", 300, 400)
        assert r.global_index == 1


class TestLookup:
    def test_lookup_missing_returns_none(self, mem):
        assert mem.lookup("dart_monkey", 1) is None

    def test_lookup_defaults_to_index_1(self, mem):
        mem.record("dart_monkey", 100, 200)
        assert mem.lookup("dart_monkey") == (100, 200)


class TestListAll:
    def test_empty_message(self, mem):
        assert "No towers" in mem.list_all()

    def test_lists_tower(self, mem):
        mem.record("dart_monkey", 100, 200)
        text = mem.list_all()
        assert "dart_monkey" in text
        assert "100" in text
