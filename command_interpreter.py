"""
command_interpreter.py — 5-stage fuzzy matching pipeline.

Converts a raw transcript string into a structured intent dict:
  { "category": str, "command": str, "params": dict, "confidence": float }
Returns None if no match is found.

Matching stages (first match wins):
  1. Exact match against phrase table
  2. Synonym dictionary lookup
  3. Substring match (known phrase contained within transcript)
  4. Fuzzy match (difflib.SequenceMatcher, threshold configurable)
  5. Word-level fallback (match individual words from transcript)
"""

from __future__ import annotations

import difflib
import logging
import re
from typing import Any

from synonyms import TOWER_SYNONYMS, ACTION_SYNONYMS, build_phrase_table

# Pre-sorted (longest first) for greedy tower-name matching in transcripts
_TOWER_PHRASES_SORTED: list[tuple[str, str]] = sorted(
    TOWER_SYNONYMS.items(), key=lambda kv: len(kv[0]), reverse=True
)

logger = logging.getLogger(__name__)

# Canonical category for each intent key prefix
_TOWER_KEYS = set(TOWER_SYNONYMS.values())
_ACTION_KEYS = set(ACTION_SYNONYMS.values())

# Modifier words for navigation distance
_FAR_WORDS = {"far", "way", "very", "really"}
_SLIGHT_WORDS = {"slight", "slightly", "little", "tiny", "nudge", "small", "bit"}
_DIRECTIONS = {"left", "right", "up", "down"}

# Ordinal/cardinal digit map for tower index extraction
_DIGIT_MAP: dict[str, int] = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
}


def _category_for(key: str) -> str:
    if key in _TOWER_KEYS:
        return "tower"
    if key.startswith("difficulty_"):
        return "menu"
    if key.startswith("gamemode_"):
        return "menu"
    if key in {"page_left", "page_right", "select_map"}:
        return "menu"
    if key in {"left", "right", "up", "down",
               "far_left", "far_right", "far_up", "far_down",
               "slight_left", "slight_right", "slight_up", "slight_down",
               "center"}:
        return "navigation"
    if key in {"confirm_yes", "confirm_no"}:
        return "confirmation"
    if key in {"pause", "resume", "new_game", "list_towers",
               "game_mode", "exit_game",
               "menu_mode", "exit_menu", "rescan_menu"}:
        return "system"
    return "action"


class CommandInterpreter:
    def __init__(self, config: dict[str, Any]) -> None:
        self._fuzzy_threshold: float = config.get("fuzzy_threshold", 0.65)
        self._log_unmatched: bool = config.get("log_unmatched", True)
        self._phrase_table: dict[str, str] = build_phrase_table()
        self._phrases: list[str] = list(self._phrase_table.keys())

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def interpret(self, transcript: str) -> dict[str, Any] | None:
        text = transcript.strip().lower()
        if not text:
            return None

        # Extract modifiers before matching
        params = self._extract_params(text)

        # Run 5-stage pipeline
        key, confidence = self._match(text)

        if key is None:
            if self._log_unmatched:
                logger.warning("No match for transcript: %r", text)
            return None

        category = _category_for(key)
        result: dict[str, Any] = {
            "category": category,
            "command": key,
            "params": params,
            "confidence": confidence,
        }
        logger.debug("Interpreted %r → %s (%.2f)", text, key, confidence)
        return result

    # ------------------------------------------------------------------
    # Matching pipeline
    # ------------------------------------------------------------------

    def _match(self, text: str) -> tuple[str | None, float]:
        # Stage 1: exact match
        if text in self._phrase_table:
            return self._phrase_table[text], 1.0

        # Stage 2: synonym / sub-phrase lookup
        for phrase, key in self._phrase_table.items():
            if text == phrase:
                return key, 1.0

        # Stage 3: substring match (known phrase inside transcript)
        best_sub: str | None = None
        best_sub_len = 0
        for phrase in self._phrases:
            if phrase in text and len(phrase) > best_sub_len:
                best_sub = phrase
                best_sub_len = len(phrase)
        if best_sub is not None:
            return self._phrase_table[best_sub], 0.9

        # Stage 4: fuzzy match
        matches = difflib.get_close_matches(
            text, self._phrases, n=1, cutoff=self._fuzzy_threshold
        )
        if matches:
            phrase = matches[0]
            ratio = difflib.SequenceMatcher(None, text, phrase).ratio()
            return self._phrase_table[phrase], ratio

        # Stage 5: word-level fallback
        words = text.split()
        for word in words:
            if word in self._phrase_table:
                return self._phrase_table[word], 0.7
        for word in words:
            word_matches = difflib.get_close_matches(
                word, self._phrases, n=1, cutoff=self._fuzzy_threshold
            )
            if word_matches:
                phrase = word_matches[0]
                ratio = difflib.SequenceMatcher(None, word, phrase).ratio()
                return self._phrase_table[phrase], ratio * 0.7

        return None, 0.0

    # ------------------------------------------------------------------
    # Parameter extraction
    # ------------------------------------------------------------------

    def _extract_params(self, text: str) -> dict[str, Any]:
        params: dict[str, Any] = {}

        # Distance modifier for navigation
        words = text.split()
        if any(w in _FAR_WORDS for w in words):
            params["distance"] = "far"
        elif any(w in _SLIGHT_WORDS for w in words):
            params["distance"] = "slight"
        else:
            params["distance"] = "normal"

        # Tower index: "sniper 2" or "sniper two"
        tower_index = self._extract_tower_index(text)
        if tower_index is not None:
            params["tower_index"] = tower_index

        # Map number: "select map 3"
        map_num = self._extract_map_number(text)
        if map_num is not None:
            params["map_number"] = map_num

        # Tower type for "select"/"move to" commands: "select ninja 2" → ninja_monkey
        tower_type = self._extract_tower_type(text)
        if tower_type is not None:
            params["tower_type"] = tower_type

        return params

    def _extract_tower_index(self, text: str) -> int | None:
        # Check for digit at end: "ninja 2", "farm three"
        match = re.search(r"\b(\d+)\s*$", text)
        if match:
            return int(match.group(1))
        words = text.split()
        for word in words:
            if word in _DIGIT_MAP:
                return _DIGIT_MAP[word]
        return None

    def _extract_map_number(self, text: str) -> int | None:
        match = re.search(r"\bmap\s+(\d+)\b", text)
        if match:
            return int(match.group(1))
        return None

    def _extract_tower_type(self, text: str) -> str | None:
        """
        Scan the transcript for the longest matching tower synonym.
        Returns the canonical tower key (e.g. "ninja_monkey") or None.
        Tries longest phrases first to avoid matching "sub" before "monkey sub".
        """
        for phrase, canonical in _TOWER_PHRASES_SORTED:
            if phrase in text:
                return canonical
        return None
