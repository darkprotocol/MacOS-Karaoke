"""Schritt 3: isolierte Gesangsspur mit mlx-whisper transkribieren (nur Apple Silicon)."""

from __future__ import annotations

import gc
import logging
from pathlib import Path

import numpy as np

from ..lyrics import words_from_whisper
from ..timing import remove_word_bursts, uncovered_singing_seconds, voiced_clips, voiced_frames
from .ffmpeg import WHISPER_SAMPLE_RATE, read_wav
from .interfaces import Transcript

log = logging.getLogger(__name__)

DETECT_WINDOW_SECONDS = 30
# Bleibt nach dem ersten Durchlauf mehr als dieser Anteil des Gesangs ohne Wort,
# folgt ein zweiter Durchlauf mit anderen Einstellungen.
RETRY_UNCOVERED_SHARE = 0.15


def loudest_window(audio: np.ndarray, rate: int, seconds: int = DETECT_WINDOW_SECONDS) -> np.ndarray:
    """Liefert den Ausschnitt mit der meisten Energie (dort wird am meisten gesungen).

    Whisper erkennt die Sprache nur aus den ersten 30 Sekunden. Bei einem Song mit
    langem Intro ist die Gesangsspur dort still, deshalb waehlen wir den Ausschnitt selbst.
    """
    window = seconds * rate
    if audio.shape[0] <= window:
        return audio
    usable = audio[: (audio.shape[0] // rate) * rate]
    per_second = np.square(usable.astype(np.float64)).reshape(-1, rate).sum(axis=1)
    sums = np.convolve(per_second, np.ones(seconds), mode="valid")
    start = int(np.argmax(sums)) * rate
    return audio[start:start + window]


def free_mlx_memory() -> None:
    """Gibt den MLX-Speicher (Metal) wieder frei."""
    gc.collect()
    try:
        import mlx.core as mx
    except ImportError:
        return
    clear = getattr(mx, "clear_cache", None) or getattr(getattr(mx, "metal", None), "clear_cache", None)
    if clear is not None:
        clear()


class MlxWhisperTranscriber:
    def __init__(self, model_path: str):
        # lokaler Ordner unter ./models (oder ein Hugging-Face-Name)
        self.model_path = model_path

    def transcribe(self, wav_16k_mono: Path, language: str | None) -> Transcript:
        try:
            import mlx_whisper
        except ImportError as exc:
            raise RuntimeError(
                "mlx-whisper ist nicht installiert. Es läuft nur auf einem Mac mit Apple Silicon."
            ) from exc

        audio, rate = read_wav(wav_16k_mono)
        if rate != WHISPER_SAMPLE_RATE:
            raise RuntimeError(f"Whisper erwartet {WHISPER_SAMPLE_RATE} Hz, die Datei hat {rate} Hz.")
        samples = audio.mean(axis=0).astype(np.float32)

        # Whisper bekommt nur die Abschnitte, in denen wirklich gesungen wird. In langen
        # stillen Passagen verliert es sonst den Faden und gibt spaeter Dutzende Woerter
        # auf einmal aus.
        voiced = voiced_frames(samples, rate)
        clips = voiced_clips(voiced)
        if not clips:
            return Transcript(language=language, words=[], note="kein Gesang in der Spur")
        sung_seconds = sum(end - start for start, end in clips)

        common = dict(
            path_or_hf_repo=self.model_path,
            verbose=None,
            # Bei Gesang fuehrt der Rueckgriff auf den vorigen Text leicht zu Wiederholungsschleifen.
            condition_on_previous_text=False,
        )
        note = ""
        try:
            if language is None:
                probe = mlx_whisper.transcribe(
                    loudest_window(samples, rate), word_timestamps=False, **common
                )
                language = probe.get("language")
                log.info("Sprache automatisch erkannt: %s", language)
            full = dict(
                word_timestamps=True, language=language,
                clip_timestamps=[t for clip in clips for t in clip], **common,
            )
            result = mlx_whisper.transcribe(samples, **full)
            words = words_from_whisper(result)
            uncovered = uncovered_singing_seconds(words, voiced)
            if uncovered > RETRY_UNCOVERED_SHARE * sung_seconds:
                # Zweiter Versuch: Abschnitte ueberspringen, die Whisper fuer still haelt.
                # Das hilft bei manchen Songs deutlich und schadet bei anderen, deshalb
                # zaehlt am Ende, welcher Durchlauf weniger Gesang ohne Wort laesst.
                second = mlx_whisper.transcribe(samples, hallucination_silence_threshold=2.0, **full)
                second_words = words_from_whisper(second)
                second_uncovered = uncovered_singing_seconds(second_words, voiced)
                log.info("Gesang ohne Wort: 1. Durchlauf %.1f s, 2. Durchlauf %.1f s", uncovered, second_uncovered)
                if second_uncovered < uncovered:
                    result, words = second, second_words
                    note = f"zweiter Durchlauf gewählt ({second_uncovered:.0f} statt {uncovered:.0f} s Gesang ohne Wort)"
                else:
                    note = "zweiter Durchlauf brachte keine Verbesserung"
        finally:
            self._unload()
        words, removed = remove_word_bursts(words)
        if removed:
            note = (note + "; " if note else "") + f"{removed} Wörter aus einem Wortschwall entfernt"
        return Transcript(language=result.get("language") or language, words=words, note=note)

    @staticmethod
    def _unload() -> None:
        """mlx-whisper haelt das Modell in einem Klassen-Cache; den leeren wir ausdruecklich."""
        try:
            from mlx_whisper.transcribe import ModelHolder

            ModelHolder.model = None
            ModelHolder.model_path = None
        except Exception:  # pragma: no cover - haengt von der mlx-whisper-Version ab
            log.warning("Whisper-Modell konnte nicht ausdruecklich entladen werden.", exc_info=True)
        free_mlx_memory()
