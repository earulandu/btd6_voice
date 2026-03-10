"""
tower_memory.py — In-memory tower position tracker.

Tracks all placed towers by type and assigns per-type indices.
Coordinates are stored window-relative.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Iterator

logger = logging.getLogger(__name__)


@dataclass
class TowerRecord:
    tower_type: str
    type_index: int       # 1-based index among towers of this type
    global_index: int     # 1-based index among all towers
    position_x: int
    position_y: int


class TowerMemory:
    def __init__(self) -> None:
        self._towers: list[TowerRecord] = []
        self._global_counter = 0

    # ------------------------------------------------------------------
    # Write operations
    # ------------------------------------------------------------------

    def record(self, tower_type: str, x: int, y: int) -> TowerRecord:
        """Record a newly placed tower. Returns the created record."""
        self._global_counter += 1
        same_type = [t for t in self._towers if t.tower_type == tower_type]
        type_index = len(same_type) + 1
        record = TowerRecord(
            tower_type=tower_type,
            type_index=type_index,
            global_index=self._global_counter,
            position_x=x,
            position_y=y,
        )
        self._towers.append(record)
        logger.info("Recorded %s #%d at (%d, %d)", tower_type, type_index, x, y)
        return record

    def remove(self, tower_type: str, type_index: int) -> bool:
        """
        Remove a tower by type and type_index.
        Renumbers remaining towers of that type.
        Returns True if found and removed.
        """
        target = self._find(tower_type, type_index)
        if target is None:
            logger.warning("remove: %s #%d not found", tower_type, type_index)
            return False
        self._towers.remove(target)
        # Renumber remaining towers of the same type
        same_type = [t for t in self._towers if t.tower_type == tower_type]
        for i, t in enumerate(same_type, start=1):
            t.type_index = i
        logger.info("Removed %s #%d", tower_type, type_index)
        return True

    def clear(self) -> None:
        """Wipe all records (call after confirmed 'new game'/'reset')."""
        self._towers.clear()
        self._global_counter = 0
        logger.info("Tower memory cleared.")

    # ------------------------------------------------------------------
    # Read operations
    # ------------------------------------------------------------------

    def lookup(self, tower_type: str, type_index: int = 1) -> tuple[int, int] | None:
        """Return (x, y) for the given tower type + index, or None."""
        record = self._find(tower_type, type_index)
        if record is None:
            logger.warning("lookup: %s #%d not found", tower_type, type_index)
            return None
        return record.position_x, record.position_y

    def move_to(self, tower_type: str, type_index: int = 1) -> tuple[int, int] | None:
        """Alias for lookup — returns position without side effects."""
        return self.lookup(tower_type, type_index)

    def count(self, tower_type: str | None = None) -> int:
        """Count towers of a given type (or all towers if type is None)."""
        if tower_type is None:
            return len(self._towers)
        return sum(1 for t in self._towers if t.tower_type == tower_type)

    def all_towers(self) -> list[TowerRecord]:
        return list(self._towers)

    def list_all(self) -> str:
        """Return a human-readable summary of all placed towers."""
        if not self._towers:
            return "No towers placed."
        lines: list[str] = [f"{'Type':<20} {'#':>3}  {'Position':>12}"]
        lines.append("-" * 40)
        for t in self._towers:
            lines.append(
                f"{t.tower_type:<20} #{t.type_index:<2}  ({t.position_x:>4}, {t.position_y:>4})"
            )
        return "\n".join(lines)

    def iter_by_type(self, tower_type: str) -> Iterator[TowerRecord]:
        for t in self._towers:
            if t.tower_type == tower_type:
                yield t

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _find(self, tower_type: str, type_index: int) -> TowerRecord | None:
        for t in self._towers:
            if t.tower_type == tower_type and t.type_index == type_index:
                return t
        return None
