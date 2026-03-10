"""
voice_engine.py — VAD + faster-whisper microphone listener.

Runs a background thread that:
  1. Continuously captures mic audio via sounddevice (16kHz, mono, int16)
  2. Applies energy-based VAD to detect speech start/end
  3. Buffers audio while speaking
  4. Sends complete audio chunk to faster-whisper for transcription
  5. Invokes the registered callback with the lowercased transcript string
"""

from __future__ import annotations

import logging
import threading
from typing import Callable

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel

logger = logging.getLogger(__name__)


class VoiceEngine:
    def __init__(self, config: dict, on_transcript: Callable[[str], None]) -> None:
        """
        Args:
            config: The 'voice' section of config.yaml.
            on_transcript: Callback called with the transcribed text string.
        """
        self._cfg = config
        self._on_transcript = on_transcript

        self._model: WhisperModel | None = None
        self._stream: sd.RawInputStream | None = None
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()

        # VAD state
        self._speaking = False
        self._audio_buffer: list[np.ndarray] = []
        self._silence_samples = 0
        self._speech_samples = 0

        self._sample_rate: int = config.get("sample_rate", 16000)
        self._block_duration: float = config.get("block_duration", 0.1)
        self._block_size: int = int(self._sample_rate * self._block_duration)

        self._speech_threshold: float = config.get("speech_threshold", 0.015)
        self._silence_duration: float = config.get("silence_duration", 0.6)
        self._min_speech_duration: float = config.get("min_speech_duration", 0.2)
        self._max_speech_duration: float = config.get("max_speech_duration", 5.0)

        self._silence_blocks: int = int(self._silence_duration / self._block_duration)
        self._min_speech_blocks: int = int(self._min_speech_duration / self._block_duration)
        self._max_speech_blocks: int = int(self._max_speech_duration / self._block_duration)

        self._beam_size: int = config.get("beam_size", 1)
        self._language: str = config.get("language", "en")
        self._wake_word: str = config.get("wake_word", "").strip().lower()
        self._model_name: str = config.get("model", "base.en")
        self._device: str = config.get("device", "cpu")
        self._compute_type: str = config.get("compute_type", "int8")

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        logger.info("Loading faster-whisper model '%s' (%s / %s)...",
                    self._model_name, self._device, self._compute_type)
        self._model = WhisperModel(
            self._model_name,
            device=self._device,
            compute_type=self._compute_type,
        )
        logger.info("Whisper model loaded.")

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="VoiceEngine")
        self._thread.start()
        logger.info("VoiceEngine started.")

    def stop(self) -> None:
        self._stop_event.set()
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
        if self._thread is not None:
            self._thread.join(timeout=3.0)
        logger.info("VoiceEngine stopped.")

    # ------------------------------------------------------------------
    # Background thread
    # ------------------------------------------------------------------

    def _run(self) -> None:
        try:
            with sd.RawInputStream(
                samplerate=self._sample_rate,
                blocksize=self._block_size,
                dtype="int16",
                channels=1,
                callback=self._audio_callback,
            ) as stream:
                self._stream = stream
                logger.info("Microphone open. Listening...")
                while not self._stop_event.is_set():
                    self._stop_event.wait(timeout=0.5)
        except Exception as exc:
            logger.error("VoiceEngine error: %s", exc)
            self._on_transcript("__mic_error__")

    def _audio_callback(
        self,
        indata: bytes,
        frames: int,
        time_info: object,
        status: sd.CallbackFlags,
    ) -> None:
        if self._stop_event.is_set():
            return
        if status:
            logger.debug("sounddevice status: %s", status)

        # Convert raw int16 bytes → float32 numpy array normalised to [-1, 1]
        audio = np.frombuffer(indata, dtype=np.int16).astype(np.float32) / 32768.0
        rms = float(np.sqrt(np.mean(audio ** 2)))

        if not self._speaking:
            if rms >= self._speech_threshold:
                self._speaking = True
                self._audio_buffer = [audio]
                self._speech_samples = 1
                self._silence_samples = 0
                logger.debug("Speech started (rms=%.4f)", rms)
        else:
            self._audio_buffer.append(audio)
            self._speech_samples += 1

            if rms < self._speech_threshold:
                self._silence_samples += 1
            else:
                self._silence_samples = 0

            silence_ended = self._silence_samples >= self._silence_blocks
            max_reached = self._speech_samples >= self._max_speech_blocks

            if silence_ended or max_reached:
                self._finalize_speech()

    def _finalize_speech(self) -> None:
        if self._speech_samples < self._min_speech_blocks:
            logger.debug("Speech too short (%d blocks), ignoring.", self._speech_samples)
            self._reset_vad()
            return

        audio_data = np.concatenate(self._audio_buffer)
        self._reset_vad()

        transcript = self._transcribe(audio_data)
        if transcript:
            logger.info("Transcript: %r", transcript)
            self._on_transcript(transcript)

    def _reset_vad(self) -> None:
        self._speaking = False
        self._audio_buffer = []
        self._speech_samples = 0
        self._silence_samples = 0

    # ------------------------------------------------------------------
    # Transcription
    # ------------------------------------------------------------------

    def _transcribe(self, audio: np.ndarray) -> str:
        if self._model is None:
            return ""
        try:
            segments, _info = self._model.transcribe(
                audio,
                beam_size=self._beam_size,
                language=self._language,
            )
            text = " ".join(seg.text for seg in segments).strip().lower()

            if self._wake_word:
                if text.startswith(self._wake_word):
                    text = text[len(self._wake_word):].strip()
                else:
                    logger.debug("No wake word in %r — ignoring.", text)
                    return ""

            return text
        except Exception as exc:
            logger.error("Transcription error: %s", exc)
            return ""
