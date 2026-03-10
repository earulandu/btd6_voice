"""
screen_reader.py — Lightweight on-demand OCR.

Captures screen regions using mss and processes them with pytesseract.
Two modes:
  - read_region*()    : return plain text string (for map names, etc.)
  - find_text_position(): locate a specific word/phrase on screen and
                          return its screen-absolute center coordinates.
                          Used by MenuNavigator for button detection.
"""

from __future__ import annotations

import difflib
import logging
from typing import TYPE_CHECKING

import mss
import pytesseract
from PIL import Image, ImageEnhance, ImageFilter

if TYPE_CHECKING:
    from window_detector import WindowDetector

logger = logging.getLogger(__name__)


class ScreenReader:
    def __init__(self, config: dict, window_detector: "WindowDetector") -> None:
        self._cfg = config
        self._window = window_detector
        self._upscale: int = config.get("upscale_factor", 2)
        self._conf_threshold: float = config.get("ocr_confidence_threshold", 0.7)
        self._search_cutoff: float = config.get("ocr_search_fuzzy_cutoff", 0.55)
        self._lang: str = config.get("lang", "eng")

    # ------------------------------------------------------------------
    # Text reading (returns plain string)
    # ------------------------------------------------------------------

    def read_region(self, win_x: int, win_y: int, width: int, height: int) -> str:
        """Capture a window-relative region and return OCR text (lowercased)."""
        sx, sy = self._window.to_screen(win_x, win_y)
        return self._capture_and_ocr(sx, sy, width, height)

    def read_region_screen(self, screen_x: int, screen_y: int, width: int, height: int) -> str:
        """Capture a screen-absolute region and return OCR text."""
        return self._capture_and_ocr(screen_x, screen_y, width, height)

    def read_full_window(self) -> str:
        """Capture the entire BTD6 window and return OCR text."""
        rect = self._window.get_rect()
        return self._capture_and_ocr(rect.x, rect.y, rect.w, rect.h)

    # ------------------------------------------------------------------
    # Text location (returns click coordinates)
    # ------------------------------------------------------------------

    def find_text_position(
        self,
        search_text: str,
        win_x: int = 0,
        win_y: int = 0,
        width: int | None = None,
        height: int | None = None,
    ) -> tuple[int, int] | None:
        """
        Locate a word or phrase visible on screen and return its screen-absolute
        center (x, y), or None if not found.

        Searches within the specified window-relative region (defaults to the
        full BTD6 window). Uses fuzzy matching so minor OCR errors are tolerated.

        Args:
            search_text: The text to find (case-insensitive, multi-word OK).
            win_x, win_y: Top-left of scan region, window-relative.
            width, height: Size of scan region. Defaults to full window.
        """
        rect = self._window.get_rect()
        sx = rect.x + win_x
        sy = rect.y + win_y
        sw = width if width is not None else rect.w - win_x
        sh = height if height is not None else rect.h - win_y

        try:
            img = self._capture(sx, sy, sw, sh)
            img_proc = self._preprocess_for_detection(img)
            data = pytesseract.image_to_data(
                img_proc,
                lang=self._lang,
                output_type=pytesseract.Output.DICT,
                config="--psm 11",  # sparse text: find as much text as possible
            )
        except Exception as exc:
            logger.error("find_text_position OCR error: %s", exc)
            return None

        result = self._find_in_data(data, search_text.lower(), sx, sy)
        if result is None:
            logger.warning("Could not find text %r on screen", search_text)
        else:
            logger.info("Found %r at screen (%d, %d)", search_text, result[0], result[1])
        return result

    def scan_clickable_items(self) -> list[tuple[str, tuple[int, int]]]:
        """
        Scan the full BTD6 window and return all readable text items with their
        screen-absolute click positions.

        Lines of text are returned as grouped phrases (the full line label + each
        individual word). This lets the orchestrator fuzzy-match spoken text like
        "primary only" against grouped items found on screen.

        Returns: list of (label, (screen_x, screen_y))  — deduplicated, sorted by position.
        """
        rect = self._window.get_rect()
        try:
            img = self._capture(rect.x, rect.y, rect.w, rect.h)
            img_proc = self._preprocess_for_detection(img)
            data = pytesseract.image_to_data(
                img_proc,
                lang=self._lang,
                output_type=pytesseract.Output.DICT,
                config="--psm 11",
            )
        except Exception as exc:
            logger.error("scan_clickable_items OCR error: %s", exc)
            return []

        MIN_CONF = 15
        n = len(data["text"])
        words: list[dict] = []
        for i in range(n):
            conf = int(data["conf"][i])
            text = data["text"][i].strip()
            if conf < MIN_CONF or not text:
                continue
            words.append({
                "text": text.lower(),
                "left": data["left"][i],
                "top": data["top"][i],
                "width": data["width"][i],
                "height": data["height"][i],
                "block": data["block_num"][i],
                "line": data["line_num"][i],
                "par": data["par_num"][i],
            })

        if not words:
            logger.debug("scan_clickable_items: no words detected")
            return []

        from itertools import groupby

        def line_key(w: dict) -> tuple:
            return (w["block"], w["par"], w["line"])

        results: list[tuple[str, tuple[int, int]]] = []
        seen: set[str] = set()

        def add(label: str, cx_img: int, cy_img: int) -> None:
            label = label.strip()
            if not label or label in seen:
                return
            seen.add(label)
            sx = rect.x + cx_img // self._upscale
            sy = rect.y + cy_img // self._upscale
            results.append((label, (sx, sy)))

        sorted_words = sorted(words, key=line_key)
        for _, line_iter in groupby(sorted_words, key=line_key):
            line = list(line_iter)

            # Full line grouped
            left = min(w["left"] for w in line)
            top = min(w["top"] for w in line)
            right = max(w["left"] + w["width"] for w in line)
            bottom = max(w["top"] + w["height"] for w in line)
            cx = (left + right) // 2
            cy = (top + bottom) // 2
            line_text = " ".join(w["text"] for w in line)
            add(line_text, cx, cy)

            # Individual words (only if multi-word line)
            if len(line) > 1:
                for w in line:
                    wcx = w["left"] + w["width"] // 2
                    wcy = w["top"] + w["height"] // 2
                    add(w["text"], wcx, wcy)

        logger.info("scan_clickable_items: found %d items", len(results))
        return results

    # ------------------------------------------------------------------
    # Core OCR helpers
    # ------------------------------------------------------------------

    def _capture_and_ocr(self, sx: int, sy: int, w: int, h: int) -> str:
        try:
            img = self._capture(sx, sy, w, h)
            img = self._preprocess_for_reading(img)
            text = pytesseract.image_to_string(img, lang=self._lang).strip().lower()
            logger.debug("OCR text (%d,%d %dx%d): %r", sx, sy, w, h, text)
            return text
        except Exception as exc:
            logger.error("OCR error: %s", exc)
            return ""

    def _capture(self, sx: int, sy: int, w: int, h: int) -> Image.Image:
        with mss.mss() as sct:
            shot = sct.grab({"left": sx, "top": sy, "width": w, "height": h})
            return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")

    # ------------------------------------------------------------------
    # Preprocessing — two variants
    # ------------------------------------------------------------------

    def _preprocess_for_reading(self, img: Image.Image) -> Image.Image:
        """Heavy preprocessing for plain text extraction (binarize)."""
        if self._upscale > 1:
            img = img.resize((img.width * self._upscale, img.height * self._upscale), Image.LANCZOS)
        img = img.convert("L")
        img = ImageEnhance.Contrast(img).enhance(2.0)
        img = img.filter(ImageFilter.SHARPEN)
        img = img.point(lambda p: 255 if p > 128 else 0, "1")
        return img

    def _preprocess_for_detection(self, img: Image.Image) -> Image.Image:
        """
        Lighter preprocessing for word-location detection.
        Binarization is skipped so spatial structure and per-word confidence
        from image_to_data() remain reliable on BTD6's colored UI.
        """
        if self._upscale > 1:
            img = img.resize((img.width * self._upscale, img.height * self._upscale), Image.LANCZOS)
        img = img.convert("L")
        img = ImageEnhance.Contrast(img).enhance(1.8)
        img = img.filter(ImageFilter.SHARPEN)
        return img

    # ------------------------------------------------------------------
    # Match search_text against pytesseract word data
    # ------------------------------------------------------------------

    def _find_in_data(
        self,
        data: dict,
        search_text: str,
        origin_x: int,
        origin_y: int,
    ) -> tuple[int, int] | None:
        """
        Search pytesseract image_to_data output for search_text.
        Builds sliding n-gram windows of adjacent words on the same line,
        fuzzy-matches against search_text, returns screen-absolute center
        of the best match.
        """
        # Minimum word confidence to consider (low because BTD6 uses custom fonts)
        MIN_CONF = 15

        n_words = len(data["text"])

        # Build list of valid word records
        words: list[dict] = []
        for i in range(n_words):
            conf = int(data["conf"][i])
            text = data["text"][i].strip()
            if conf < MIN_CONF or not text:
                continue
            words.append({
                "text": text.lower(),
                "left": data["left"][i],
                "top": data["top"][i],
                "width": data["width"][i],
                "height": data["height"][i],
                "block": data["block_num"][i],
                "line": data["line_num"][i],
                "par": data["par_num"][i],
            })

        if not words:
            logger.debug("No words detected in region")
            return None

        search_words = search_text.split()
        n = len(search_words)

        best_ratio = 0.0
        best_center: tuple[int, int] | None = None

        # Group words by (block, par, line) to build line sequences
        from itertools import groupby

        def line_key(w: dict) -> tuple:
            return (w["block"], w["par"], w["line"])

        sorted_words = sorted(words, key=line_key)

        for _, line_iter in groupby(sorted_words, key=line_key):
            line_words = list(line_iter)

            # Try all n-word windows on this line
            for start in range(len(line_words) - n + 1):
                window = line_words[start: start + n]
                candidate = " ".join(w["text"] for w in window)
                ratio = difflib.SequenceMatcher(None, search_text, candidate).ratio()

                if ratio > best_ratio and ratio >= self._search_cutoff:
                    best_ratio = ratio
                    # Bounding box of the whole window
                    left = min(w["left"] for w in window)
                    top = min(w["top"] for w in window)
                    right = max(w["left"] + w["width"] for w in window)
                    bottom = max(w["top"] + w["height"] for w in window)

                    # image_to_data coords are in processed-image space; undo upscale
                    cx_img = (left + right) // 2
                    cy_img = (top + bottom) // 2
                    cx = origin_x + cx_img // self._upscale
                    cy = origin_y + cy_img // self._upscale
                    best_center = (cx, cy)

        if best_center and best_ratio >= self._search_cutoff:
            logger.debug("Best match for %r: ratio=%.2f center=%s", search_text, best_ratio, best_center)
            return best_center

        return None
