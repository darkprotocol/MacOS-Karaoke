"""Bildet einen vom Nutzer eingefuegten Songtext auf die Whisper-Woerter ab.

Der eingefuegte Text ist massgeblich (Wortlaut und Zeilenumbrueche), die
Zeitstempel kommen von Whisper. Verglichen wird per difflib.SequenceMatcher
auf normalisierten Woertern:

- gleiche Woerter           -> Zeitstempel 1:1 uebernehmen
- ersetzte Bloecke          -> Zeitspanne des Whisper-Blocks auf die Textwoerter verteilen
- Woerter ohne Gegenstueck  -> in die Luecke zwischen den Nachbarn interpolieren
- ueberzaehlige Whisper-Woerter werden verworfen
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

from .lyrics import Line, Word

# Angenommene Dauer pro Wort, wenn es keinerlei Anhaltspunkt gibt (Anfang/Ende des Songs)
GUESS_SECONDS_PER_WORD = 0.35
MIN_WORD_SECONDS = 0.02

_BRACKETS = re.compile(r"\[[^\]]*\]")
_SECTION_LABEL = re.compile(
    r"(verse|vers|strophe|chorus|refrain|bridge|intro|outro|pre-?chorus|hook|interlude|solo)"
    r"\s*\d*\s*[:.]?",
    re.IGNORECASE,
)


class AlignmentError(ValueError):
    pass


@dataclass(frozen=True)
class AlignmentResult:
    lines: list[Line]
    matched: int  # Textwoerter mit exaktem Whisper-Treffer
    total: int  # alle Textwoerter

    @property
    def ratio(self) -> float:
        return self.matched / self.total if self.total else 0.0


def normalize(token: str) -> str:
    """Vergleichsform: Kleinbuchstaben, ohne Satzzeichen (Umlaute bleiben erhalten)."""
    folded = unicodedata.normalize("NFKC", token).casefold()
    return "".join(ch for ch in folded if ch.isalnum())


def parse_lyrics_text(text: str) -> list[list[str]]:
    """Zerlegt eingefuegten Text in Zeilen und Woerter.

    Abschnittsmarken wie "[Chorus]" oder "Strophe 2:" werden entfernt. Einzelne
    Satzzeichen ("-", "&") werden an das vorige Wort gehaengt, damit jedes Wort
    einen vergleichbaren Kern hat.
    """
    lines: list[list[str]] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        cleaned = _BRACKETS.sub(" ", raw).strip()
        if not cleaned or _SECTION_LABEL.fullmatch(cleaned):
            continue
        tokens: list[str] = []
        pending_prefix = ""
        for token in cleaned.split():
            if normalize(token):
                tokens.append(pending_prefix + token)
                pending_prefix = ""
            elif tokens:
                tokens[-1] = f"{tokens[-1]} {token}"
            else:
                pending_prefix += token + " "
        if tokens:
            lines.append(tokens)
    return lines


def _spread(tokens: list[str], start: float, end: float) -> list[tuple[float, float]]:
    """Verteilt die Spanne [start, end] anteilig nach Wortlaenge auf die Woerter."""
    end = max(end, start)
    weights = [max(len(normalize(t)), 1) for t in tokens]
    total = float(sum(weights))
    spans: list[tuple[float, float]] = []
    cursor = start
    for weight in weights:
        length = (end - start) * weight / total
        spans.append((cursor, cursor + length))
        cursor += length
    return spans


def align_lyrics(
    lyric_lines: list[list[str]],
    whisper_words: list[Word],
    duration: float | None = None,
) -> AlignmentResult:
    """Weist jedem Wort des eingefuegten Textes Start und Ende zu."""
    tokens = [token for line in lyric_lines for token in line]
    if not tokens:
        raise AlignmentError("Der eingefügte Songtext enthält keine Wörter.")
    if not whisper_words:
        raise AlignmentError("Whisper hat keine Wörter erkannt, der Text kann nicht ausgerichtet werden.")

    a = [normalize(t) for t in tokens]
    b = [normalize(w.text) for w in whisper_words]
    matcher = SequenceMatcher(a=a, b=b, autojunk=False)

    spans: list[tuple[float, float] | None] = [None] * len(tokens)
    matched = 0
    prev_end = 0.0  # Ende des letzten bereits zeitlich festgelegten Wortes

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                w = whisper_words[j1 + offset]
                spans[i1 + offset] = (w.start, w.end)
            matched += i2 - i1
            prev_end = whisper_words[j2 - 1].end
        elif tag == "replace":
            n, m = i2 - i1, j2 - j1
            block_start = whisper_words[j1].start
            block_end = whisper_words[j2 - 1].end
            if n == m:
                # gleich viele Woerter: vermutlich nur verhoert, Zeiten 1:1 behalten
                for offset in range(n):
                    w = whisper_words[j1 + offset]
                    spans[i1 + offset] = (w.start, w.end)
            else:
                if n > 2 * m:
                    # Whisper hat hier deutlich zu wenig erkannt: die ganze Luecke
                    # bis zu den Nachbarn nutzen statt nur die Spanne der Fehlerkennung.
                    block_start = min(block_start, prev_end)
                    if j2 < len(whisper_words):
                        block_end = max(block_end, whisper_words[j2].start)
                for offset, span in enumerate(_spread(tokens[i1:i2], block_start, block_end)):
                    spans[i1 + offset] = span
            prev_end = max(prev_end, block_end)
        elif tag == "delete":
            n = i2 - i1
            guess = n * GUESS_SECONDS_PER_WORD
            if j1 < len(whisper_words):
                gap_end = whisper_words[j1].start
                # am Songanfang: direkt vor das erste erkannte Wort legen
                gap_start = prev_end if i1 > 0 else max(0.0, gap_end - guess)
            else:
                gap_start = prev_end
                gap_end = prev_end + guess
                if duration is not None:
                    gap_end = max(gap_start, min(gap_end, duration))
            # eine sehr lange Luecke (Instrumentalteil) nicht komplett mit Text fuellen
            if gap_end - gap_start > 2 * guess:
                gap_end = gap_start + guess
            for offset, span in enumerate(_spread(tokens[i1:i2], gap_start, gap_end)):
                spans[i1 + offset] = span
            prev_end = max(prev_end, gap_end)
        # "insert": Whisper-Woerter ohne Gegenstueck im Text -> verwerfen

    # Monotonie und Mindestdauer erzwingen
    words: list[Word] = []
    last_start = 0.0
    for token, span in zip(tokens, spans):
        assert span is not None
        start = max(span[0], last_start, 0.0)
        end = max(span[1], start + MIN_WORD_SECONDS)
        words.append(Word(text=token, start=round(start, 3), end=round(end, 3)))
        last_start = start

    lines: list[Line] = []
    cursor = 0
    for line in lyric_lines:
        if line:
            lines.append(words[cursor:cursor + len(line)])
            cursor += len(line)
    return AlignmentResult(lines=lines, matched=matched, total=len(tokens))
