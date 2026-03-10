# BTD6 Voice Commander

## Project Overview

A Python voice control system for Bloons TD 6 on macOS. Listens to the microphone, detects speech using Voice Activity Detection (VAD), transcribes with faster-whisper (offline Whisper), interprets commands with local fuzzy matching, and executes keyboard/mouse actions via pynput. Includes Tower Memory (tracks placed towers by type/position), a floating overlay HUD, and menu navigation.

**Platform:** macOS (Windowed BTD6 on Steam, Click & Drop mode)
**Language:** Python 3.10+
**AI:** Local only — no API calls. faster-whisper for STT, difflib for fuzzy matching.
**Speech model:** faster-whisper with `base.en` model (~150MB, English-optimized, runs on CPU)

---

## Architecture

Pipeline: Mic → VAD (silence detection) → Audio Buffer → faster-whisper → Transcript → Fuzzy Matcher → State Machine → Action Executor → Keyboard/Mouse

Parallel systems: Tower Memory, Window Detector, Overlay HUD, Lightweight OCR (on-demand only)

### Key Design: VAD + Whisper

Unlike streaming STT engines (e.g., Vosk), Whisper processes complete audio chunks, not real-time streams. The voice engine must:
1. Continuously capture mic audio
2. Detect when the user starts speaking (energy/volume threshold)
3. Buffer audio while speaking continues
4. Detect when the user stops speaking (silence duration threshold)
5. Send the complete audio buffer to faster-whisper for transcription
6. Return the transcript to the command interpreter

This adds ~0.3-0.5s of latency after you stop speaking, but produces far more accurate transcripts than streaming models. Game-specific terms like "dart monkey" and "super monkey" are recognized correctly much more often.

---

## Modules (build in this order)

### Phase 1: Core Pipeline (voice_engine.py, command_interpreter.py, action_executor.py, orchestrator.py)
### Phase 2: Navigation + State (state_machine.py, window_detector.py)
### Phase 3: Tower Memory + Full Commands (tower_memory.py, synonyms.py)
### Phase 4: Overlay + System Commands (overlay.py, screen_reader.py)
### Phase 5: Menu Navigation (menu_navigator.py)

---

## File Structure

```
btd6-voice-commander/
├── CLAUDE.md              # This file
├── main.py                # Entry point, CLI args
├── orchestrator.py        # Wires all modules, lifecycle, event routing
├── config.yaml            # All configuration (towers, phrases, thresholds, UI positions)
├── voice_engine.py        # VAD + faster-whisper mic listener (background thread)
├── command_interpreter.py # 5-stage fuzzy matching: transcript → intent
├── synonyms.py            # BTD6-specific synonym dict (Whisper errors + player slang)
├── state_machine.py       # States: IDLE, PLACING, SELECTED, CONFIRMING, PAUSED, MENU
├── action_executor.py     # pynput keyboard/mouse automation
├── tower_memory.py        # In-memory tower position tracking with type indexing
├── window_detector.py     # BTD6 window auto-detection + coordinate translation
├── overlay.py             # Tkinter floating HUD (borderless, topmost, click-through)
├── screen_reader.py       # Lightweight OCR for menus + tower placement verification
├── menu_navigator.py      # Map/difficulty/gamemode selection
├── requirements.txt       # Dependencies
├── logs/                  # Voice + command logs
└── tests/                 # Unit + integration tests
```

---

## Dependencies (requirements.txt)

```
faster-whisper>=1.1.0
sounddevice>=0.4.6
numpy>=1.24.0
pynput>=1.7.6
pytesseract>=0.3.10
Pillow>=10.0.0
mss>=9.0.0
pyyaml>=6.0
pyobjc-framework-Quartz>=9.0
```

Also requires: `brew install tesseract`

Note: faster-whisper auto-downloads the model on first run from Hugging Face Hub. After that it's cached locally and works fully offline. Set `HF_HUB_OFFLINE=1` env var to force offline mode.

---

## Module Specs

### voice_engine.py
**This is the most important module to get right. Whisper is NOT a streaming recognizer — it needs complete audio chunks.**

Architecture:
- Background thread runs a sounddevice RawInputStream (16kHz, mono, int16)
- Voice Activity Detection (VAD) loop:
  1. Compute RMS energy of each audio block (~100ms chunks)
  2. If energy > speech_threshold → speaking started, begin buffering
  3. Continue buffering while energy stays above threshold
  4. If energy < speech_threshold for silence_duration (default 0.6s) → speech ended
  5. Send accumulated audio buffer to faster-whisper
- faster-whisper setup:
  ```python
  from faster_whisper import WhisperModel
  model = WhisperModel("base.en", device="cpu", compute_type="int8")
  # int8 quantization for fastest CPU inference on macOS
  ```
- Transcription:
  ```python
  segments, info = model.transcribe(audio_numpy, beam_size=1, language="en")
  text = " ".join(segment.text for segment in segments).strip().lower()
  ```
  - beam_size=1 for fastest inference (we have short commands, not long speech)
  - Language forced to "en" to skip detection overhead
- VAD parameters (all configurable in config.yaml):
  - speech_threshold: 0.015 (RMS energy, tune to your mic)
  - silence_duration: 0.6s (how long silence = end of command)
  - min_speech_duration: 0.2s (ignore very short noises)
  - max_speech_duration: 5.0s (safety cap, force transcribe)
  - sample_rate: 16000
- Optional wake word support: after transcription, check if transcript starts with wake word. If so, strip it and process the rest.
- Calls a callback function with the recognized text string
- Handle mic errors gracefully (overlay warning if mic disconnected)

### command_interpreter.py
**5-stage matching pipeline (first match wins):**
1. Exact match against all known phrases
2. Synonym dictionary lookup (synonyms.py)
3. Substring match (known phrase contained in transcript)
4. Fuzzy match (difflib.SequenceMatcher, threshold ≥ 0.65)
5. Word-level fallback (split transcript, match individual words)

**Modifier extraction (before matching):**
- Distance: "far" → 120px, (none) → 30px, "slight"/"little"/"tiny"/"nudge" → 10px
- Tower index: "sniper 2" → tower=sniper, index=2

**Returns:** `{ category, command, params, confidence }` or None

Note: Whisper is significantly more accurate than Vosk, so the synonym dictionary will be smaller. But it can still make mistakes on uncommon words like "spactory" or "buccaneer", so the fuzzy pipeline is still essential.

### synonyms.py
Dict mapping Whisper errors and player slang to canonical tower/command names:
- "boat"/"pirate"/"ship" → "monkey buccaneer"
- "chopper"/"copter" → "heli pilot"
- "wiz"/"mage" → "wizard monkey"
- "farm"/"money"/"banana" → "banana farm"
- "spactory" → "spike factory"
- "engi"/"sentry" → "engineer monkey"
- "alch"/"potion" → "alchemist"
- "super" → "super monkey"
- "boom"/"boomer"/"rang" → "boomerang monkey"
- (Plus all accepted abbreviations for game actions)

Note: Whisper handles "dart monkey", "tack shooter", "super monkey" etc. correctly most of the time. The synonym dict is primarily for player abbreviations and slang, not transcription errors. Expand it over time based on voice logs.

### state_machine.py
**Six states:**
- IDLE: Tower select, start round, abilities, select tower from memory, list towers, menu nav, system commands
- PLACING: Navigation (up/down/left/right + modifiers), place (left-click + record to memory), cancel (Escape), center
- SELECTED: Upgrade top/mid/bot, sell (Backspace + remove from memory), targeting (Tab), reverse targeting (Ctrl+Tab), cancel, navigation
- CONFIRMING: Waiting for "confirm"/"yes" or "cancel"/"no". 5-second timeout → auto-cancel
- PAUSED: Only "resume listening" accepted
- MENU: Menu navigation commands, difficulty, map, gamemode, confirm

### action_executor.py
- key_press(key): Tap key briefly (0.1s)
- mouse_move(dx, dy): Relative cursor movement
- mouse_click(): Left-click at current position
- mouse_move_to(x, y): Absolute positioning (uses window_detector for coordinate translation)
- combo(keys): Multi-key press (e.g., Ctrl+Tab)
- release_all(): Safety — release all held keys on shutdown

### tower_memory.py
- record(tower_type, x, y): Called on "place". Auto-assigns next type_index.
- lookup(tower_type, index): Returns (x, y) for "select" commands.
- remove(tower_type, index): Called on "sell". Renumbers remaining towers of that type.
- move_to(tower_type, index): Returns (x, y) without clicking (for "move to" commands).
- list_all(): Formatted string for terminal output.
- clear(): Wipes all records (on "new game"/"reset" after confirmation).
- Stores: tower_type, type_index, position_x, position_y, global_index
- In-memory only, not persisted.

### window_detector.py
- Auto-detect BTD6 window by title "BloonsTD6" using pyobjc Quartz APIs
- Manual override in config.yaml if auto-detect fails
- Provides: window position (x, y), size (w, h), active status
- Coordinate translation: window-relative ↔ screen-absolute
- Center calculation: window_left + width/2, window_top + height/2

### overlay.py
- Tkinter borderless topmost window (overrideredirect + topmost + alpha 0.85)
- Anchored to top-center of BTD6 window, ~20px below title bar
- Repositions every 500ms by querying window_detector
- Must NOT steal focus from BTD6 (critical for hotkeys)
- Message types with colors and durations:
  - Recognized command: white, 2s
  - Navigation: light blue, 1.5s
  - Tower placed: green, 2.5s
  - Tower sold: yellow, 2.5s
  - Error/no match: red/orange, 3s
  - State change: gray, 2s
  - Confirmation prompt: yellow, until resolved (5s max)

### screen_reader.py
- Captures small screen regions using mss (on-demand, not continuous)
- Preprocesses for OCR: upscale small regions, grayscale, contrast boost, sharpen, binarize
- Used for: map name reading in menus, tower placement verification (best-effort)
- OCR confidence threshold: 0.7

### menu_navigator.py
- Fixed button positions (from config) for difficulty and gamemode buttons
- OCR-assisted map name selection (capture map grid area, read names, fuzzy match)
- Positional fallback: "select map 2" clicks 2nd visible map
- Page navigation: "page left"/"page right"

---

## BTD6 Hotkeys (Default, Click & Drop mode)

**Primary:** Q=Dart, W=Boomerang, E=Bomb, R=Tack, T=Ice, Y=Glue
**Military:** Z=Sniper, X=Sub, C=Buccaneer, V=Ace, B=Heli, N=Mortar
**Magic:** A=Ninja, S=Alchemist, D=Super, F=Druid, G=Wizard
**Support:** H=Farm, J=Spike Factory, K=Village, L=Engineer
**Hero:** U
**Actions:** Space=Start/FF, Backspace=Sell, Escape=Deselect, Tab=Targeting, Ctrl+Tab=Reverse Targeting
**Upgrades:** ,=Top path, .=Middle path, /=Bottom path
**Abilities:** 1, 2

---

## Voice Command Categories

### Tower Selection
Say tower name → presses corresponding hotkey → state transitions to PLACING
All towers have multiple accepted phrases (see synonyms.py)

### Cursor Navigation (only valid in PLACING or SELECTED states)
- "left"/"right"/"up"/"down" → 30px mouse move
- "far left" etc → 120px
- "slight left"/"little left"/"nudge left" etc → 10px
- "center" → absolute move to BTD6 window center
- All step sizes configurable in config.yaml

### Game Actions
- "place"/"confirm"/"drop" → left-click + record tower to memory (in PLACING state)
- "cancel"/"back" → Escape
- "start round"/"go" → Space
- "sell" → Backspace + remove from Tower Memory
- "upgrade top/middle/bottom" → comma/period/slash
- "targeting"/"change target" → Tab
- "ability"/"ability one" → key 1, "ability two" → key 2

### Tower Memory Commands
- "select [tower] [#]" → clicks stored position (IDLE → SELECTED)
- "move to [tower] [#]" → moves cursor to position without clicking
- "list towers" → prints inventory to terminal

### Menu Navigation
- "select easy/medium/hard/impoppable" → clicks difficulty button
- "select standard/military only/magic only/chimps" etc → clicks gamemode
- "page left/right" → navigate map pages
- "select map [N]" → click Nth map on current page
- "select [map name]" → OCR reads names, fuzzy matches, clicks

### System Commands
- "pause"/"stop listening" → PAUSED state (only "resume" works)
- "resume"/"start listening" → back to IDLE
- "new game"/"reset" → CONFIRMING state → must say "confirm" within 5s → clears Tower Memory

---

## Coding Conventions
- Python 3.10+ with type hints throughout
- Each module is a class with start()/stop() lifecycle methods where applicable
- Use threading for background processes (voice engine, overlay repositioning)
- Config loaded once from YAML, passed as dicts to module constructors
- Logging via Python logging module with named loggers per module
- All coordinates stored relative to BTD6 window, translated to screen-absolute on execution
- Tests in tests/ directory using pytest
