"""Attrappen fuer die drei Modell-Schritte.

Genutzt von den Tests und vom Entwicklungsmodus KARAOKE_FAKE_PIPELINE=1, mit
dem sich Upload, Job-Ablauf und Oberflaeche ohne Modelle ausprobieren lassen
(z. B. unter Windows). Die Ergebnisse sind absichtlich Unsinn.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from ..lyrics import Word
from .ffmpeg import read_wav, wav_duration, write_wav
from .interfaces import PipelineDeps, Progress, SeparationInfo, Transcript

FAKE_TEXT = (
    "Dies ist nur ein Test ohne echte Modelle "
    "der Text hier wurde nicht erkannt sondern erfunden "
    "auf dem Mac erscheint an dieser Stelle der echte Songtext"
).split()


class FakeSeparator:
    def __init__(self, delay: float = 0.0):
        self.delay = delay

    def separate(
        self, wav_path: Path, vocals_out: Path, instrumental_out: Path, progress: Progress
    ) -> SeparationInfo:
        audio, rate = read_wav(wav_path)
        for step in range(1, 11):
            time.sleep(self.delay / 10)
            progress(step / 10)
        # keine echte Trennung: "Gesang" ist das leisere Original
        write_wav(vocals_out, audio * 0.5, rate)
        write_wav(instrumental_out, audio * 0.5, rate)
        return SeparationInfo(device="fake")


class FakeTranscriber:
    def __init__(self, delay: float = 0.0):
        self.delay = delay

    def transcribe(self, wav_16k_mono: Path, language: str | None) -> Transcript:
        time.sleep(self.delay)
        duration = wav_duration(wav_16k_mono)
        words: list[Word] = []
        t = min(1.0, duration / 4)
        index = 0
        while t + 0.4 < duration:
            words.append(Word(text=FAKE_TEXT[index % len(FAKE_TEXT)], start=round(t, 3), end=round(t + 0.4, 3)))
            index += 1
            t += 0.5 if index % 4 else 1.4  # nach vier Woertern eine Pause
        return Transcript(language=language or "de", words=words)


class FakeLLM:
    """Antwortet mit gueltigem JSON: keine Korrekturen, Umbruch nach jedem vierten Wort."""

    def __init__(self, delay: float = 0.0):
        self.delay = delay

    def __enter__(self) -> "FakeLLM":
        return self

    def __exit__(self, *exc_info) -> None:
        return None

    def complete(self, messages: list[dict[str, str]], max_tokens: int) -> str:
        time.sleep(self.delay)
        match = re.search(r"Valid indices: (\d+) to (\d+)", messages[-1]["content"])
        assert match is not None
        lo, hi = int(match.group(1)), int(match.group(2))
        breaks = [i for i in range(lo, hi + 1) if (i + 1) % 4 == 0 or i == hi]
        return json.dumps({"corrections": [], "line_breaks": breaks})


def fake_deps(delay: float = 0.0) -> PipelineDeps:
    return PipelineDeps(
        separator=lambda: FakeSeparator(delay),
        transcriber=lambda: FakeTranscriber(delay),
        llm=lambda: FakeLLM(delay),
    )
