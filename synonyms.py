"""
synonyms.py — BTD6-specific synonym dictionary.

Maps Whisper transcription errors and player slang to canonical names.
Also provides build_phrase_table() which generates all recognizable phrases
for every intent, used by the command interpreter.
"""

from __future__ import annotations
from typing import Any


# ---------------------------------------------------------------------------
# Tower synonym map: alternate names → canonical tower key (matches config.yaml)
# ---------------------------------------------------------------------------
TOWER_SYNONYMS: dict[str, str] = {
    # dart monkey
    "dart": "dart_monkey",
    "darts": "dart_monkey",
    "dart monkey": "dart_monkey",

    # boomerang monkey
    "boomerang": "boomerang_monkey",
    "boom": "boomerang_monkey",
    "boomer": "boomerang_monkey",
    "rang": "boomerang_monkey",
    "boomerang monkey": "boomerang_monkey",

    # bomb shooter
    "bomb": "bomb_shooter",
    "bomber": "bomb_shooter",
    "bomb shooter": "bomb_shooter",
    "bomb tower": "bomb_shooter",

    # tack shooter
    "tack": "tack_shooter",
    "tacks": "tack_shooter",
    "tack shooter": "tack_shooter",

    # ice monkey
    "ice": "ice_monkey",
    "ice monkey": "ice_monkey",
    "freeze": "ice_monkey",
    "freezer": "ice_monkey",

    # glue gunner
    "glue": "glue_gunner",
    "glue gunner": "glue_gunner",
    "goo": "glue_gunner",

    # sniper monkey
    "sniper": "sniper_monkey",
    "snipe": "sniper_monkey",
    "sniper monkey": "sniper_monkey",

    # monkey sub
    "sub": "monkey_sub",
    "submarine": "monkey_sub",
    "monkey sub": "monkey_sub",

    # monkey buccaneer
    "buccaneer": "monkey_buccaneer",
    "boat": "monkey_buccaneer",
    "pirate": "monkey_buccaneer",
    "ship": "monkey_buccaneer",
    "monkey buccaneer": "monkey_buccaneer",

    # monkey ace
    "ace": "monkey_ace",
    "plane": "monkey_ace",
    "airplane": "monkey_ace",
    "monkey ace": "monkey_ace",

    # heli pilot
    "heli": "heli_pilot",
    "helicopter": "heli_pilot",
    "chopper": "heli_pilot",
    "copter": "heli_pilot",
    "heli pilot": "heli_pilot",

    # mortar monkey
    "mortar": "mortar_monkey",
    "cannon": "mortar_monkey",
    "mortar monkey": "mortar_monkey",

    # ninja monkey
    "ninja": "ninja_monkey",
    "ninja monkey": "ninja_monkey",

    # alchemist
    "alchemist": "alchemist",
    "alch": "alchemist",
    "potion": "alchemist",
    "alchemy": "alchemist",

    # super monkey
    "super": "super_monkey",
    "super monkey": "super_monkey",

    # druid
    "druid": "druid",

    # wizard monkey
    "wizard": "wizard_monkey",
    "wiz": "wizard_monkey",
    "mage": "wizard_monkey",
    "wizard monkey": "wizard_monkey",

    # banana farm
    "farm": "banana_farm",
    "banana": "banana_farm",
    "money": "banana_farm",
    "banana farm": "banana_farm",

    # spike factory
    "spike": "spike_factory",
    "spikes": "spike_factory",
    "spactory": "spike_factory",
    "spike factory": "spike_factory",
    "factory": "spike_factory",

    # monkey village
    "village": "monkey_village",
    "monkey village": "monkey_village",

    # engineer monkey
    "engineer": "engineer_monkey",
    "engi": "engineer_monkey",
    "sentry": "engineer_monkey",
    "engineer monkey": "engineer_monkey",

    # hero
    "hero": "hero",
}

# ---------------------------------------------------------------------------
# Action synonym map: alternate phrases → canonical action key
# ---------------------------------------------------------------------------
ACTION_SYNONYMS: dict[str, str] = {
    # placement
    "place": "place",
    "drop": "place",
    "put": "place",
    "put it": "place",
    "drop it": "place",
    "put down": "place",

    # cancel / back
    "cancel": "cancel",
    "back": "cancel",
    "go back": "cancel",
    "go back button": "cancel",
    "back button": "cancel",
    "back arrow": "cancel",
    "escape": "cancel",
    "nevermind": "cancel",
    "never mind": "cancel",
    "stop": "cancel",

    # start round
    "start round": "start_round",
    "start": "start_round",
    "go": "start_round",
    "begin": "start_round",
    "send": "start_round",
    "send round": "start_round",
    "fast forward": "start_round",
    "ff": "start_round",

    # sell
    "sell": "sell",
    "remove": "sell",

    # upgrades
    "upgrade top": "upgrade_top",
    "top": "upgrade_top",
    "top path": "upgrade_top",
    "first path": "upgrade_top",
    "path one": "upgrade_top",
    "upgrade one": "upgrade_top",
    "upgrade 1": "upgrade_top",
    "one": "upgrade_top",
    "upgrade middle": "upgrade_mid",
    "upgrade mid": "upgrade_mid",
    "middle": "upgrade_mid",
    "mid": "upgrade_mid",
    "middle path": "upgrade_mid",
    "second path": "upgrade_mid",
    "path two": "upgrade_mid",
    "upgrade two": "upgrade_mid",
    "upgrade 2": "upgrade_mid",
    "two": "upgrade_mid",
    "upgrade bottom": "upgrade_bot",
    "upgrade bot": "upgrade_bot",
    "bottom": "upgrade_bot",
    "bot": "upgrade_bot",
    "bottom path": "upgrade_bot",
    "third path": "upgrade_bot",
    "path three": "upgrade_bot",
    "upgrade three": "upgrade_bot",
    "upgrade 3": "upgrade_bot",
    "three": "upgrade_bot",

    # targeting
    "targeting": "targeting",
    "change target": "targeting",
    "change targeting": "targeting",
    "target": "targeting",
    "cycle target": "targeting",
    "reverse targeting": "reverse_targeting",
    "reverse target": "reverse_targeting",
    "previous target": "reverse_targeting",

    # abilities
    "ability": "ability_1",
    "ability one": "ability_1",
    "ability 1": "ability_1",
    "ability number one": "ability_1",
    "use ability": "ability_1",
    "activate": "ability_1",
    "ability two": "ability_2",
    "ability 2": "ability_2",
    "ability number two": "ability_2",

    # navigation
    "left": "left",
    "move left": "left",
    "right": "right",
    "move right": "right",
    "up": "up",
    "move up": "up",
    "down": "down",
    "move down": "down",
    "far left": "far_left",
    "way left": "far_left",
    "far right": "far_right",
    "way right": "far_right",
    "far up": "far_up",
    "way up": "far_up",
    "far down": "far_down",
    "way down": "far_down",
    "slight left": "slight_left",
    "little left": "slight_left",
    "tiny left": "slight_left",
    "nudge left": "slight_left",
    "slight right": "slight_right",
    "little right": "slight_right",
    "tiny right": "slight_right",
    "nudge right": "slight_right",
    "slight up": "slight_up",
    "little up": "slight_up",
    "tiny up": "slight_up",
    "nudge up": "slight_up",
    "slight down": "slight_down",
    "little down": "slight_down",
    "tiny down": "slight_down",
    "nudge down": "slight_down",
    "center": "center",
    "middle of screen": "center",
    "go to center": "center",

    # system
    "pause": "pause",
    "pause listening": "pause",
    "stop listening": "pause",
    "resume": "resume",
    "resume listening": "resume",
    "start listening": "resume",
    "new game": "new_game",
    "reset": "new_game",
    "reset game": "new_game",
    "list towers": "list_towers",
    "show towers": "list_towers",
    "what towers": "list_towers",

    # tower memory
    "select": "select_tower",
    "go to": "move_to_tower",
    "move to": "move_to_tower",

    # menu
    "easy": "difficulty_easy",
    "medium": "difficulty_medium",
    "hard": "difficulty_hard",
    "impoppable": "difficulty_impoppable",
    "standard": "gamemode_standard",
    "primary only": "gamemode_primary_only",
    "military only": "gamemode_military_only",
    "magic only": "gamemode_magic_only",
    "deflation": "gamemode_deflation",
    "apopalypse": "gamemode_apopalypse",
    "reverse": "gamemode_reverse",
    "double hp moabs": "gamemode_double_hp_moabs",
    "half cash": "gamemode_half_cash",
    "alternate bloons": "gamemode_alternate_bloons",
    "chimps": "gamemode_chimps",
    "page left": "page_left",
    "previous page": "page_left",
    "page right": "page_right",
    "next page": "page_right",
    "select map": "select_map",

    # game mode
    "game mode": "game_mode",
    "start game": "game_mode",
    "in game": "game_mode",
    "play": "game_mode",
    "play game": "game_mode",
    "exit game": "exit_game",
    "stop game": "exit_game",
    "leave game": "exit_game",
    "end game": "exit_game",

    # menu navigation mode
    "navigate menu": "menu_mode",
    "menu mode": "menu_mode",
    "open menu": "menu_mode",
    "menu": "menu_mode",
    "exit menu": "exit_menu",
    "leave menu": "exit_menu",
    "close menu": "exit_menu",
    "back to game": "exit_menu",
    "rescan": "rescan_menu",
    "scan": "rescan_menu",
    "scan again": "rescan_menu",
    "refresh": "rescan_menu",

    # confirmation dialogue
    "confirm": "confirm_yes",
    "yes": "confirm_yes",
    "yep": "confirm_yes",
    "yeah": "confirm_yes",
    "do it": "confirm_yes",
    "correct": "confirm_yes",
    "no": "confirm_no",
    "nope": "confirm_no",
    "nah": "confirm_no",
    "abort": "confirm_no",
}


def build_phrase_table(config: dict[str, Any] | None = None) -> dict[str, str]:
    """
    Combine TOWER_SYNONYMS and ACTION_SYNONYMS into a single phrase → intent table.
    The returned dict maps every recognizable phrase (lowercased) to its canonical key.
    Optionally extended by config if tower names differ from defaults.
    """
    table: dict[str, str] = {}
    # ACTION_SYNONYMS first so that command verbs ("select", "move to", etc.)
    # appear before tower names in the phrase list. This ensures that in a
    # substring-length tie, action verbs win over tower names — e.g.
    # "select sniper three" maps to select_tower (not sniper_monkey).
    table.update(ACTION_SYNONYMS)
    table.update(TOWER_SYNONYMS)
    return table
