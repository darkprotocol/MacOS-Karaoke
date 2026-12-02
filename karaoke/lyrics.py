"""Datenmodell fuer Songtexte: Zeilen > Woerter > Start/Ende (Sekunden).

Dieses Modul ist reines Python ohne Modell-Abhaengigkeiten.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterable

LYRICS_VERSION = 1

# Grenzen fuer die Zeilenbildung ohne LLM
MAX_LINE_WORDS = 8
MAX_LINE_CHARS = 42
HARD_MAX_LINE_WORDS = 14
PAUSE_BREAK_SECONDS = 0.7
SENTENCE_END = (".", "!", "?", "…")
CLAUSE_END = (",", ";", ":")


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float

    def with_text(self, text: str) -> "Word":
        """Neuer Text, Zeitstempel bleiben exakt erhalten."""
        return Word(text=text, start=self.start, end=self.end)

    def to_dict(self) -> dict[str, Any]:
        return {"text": self.text, "start": round(self.start, 3), "end": round(self.end, 3)}


Line = list[Word]


def words_from_whisper(result: dict[str, Any]) -> list[Word]:
    """Macht aus einem Whisper-Ergebnis (segments > words) eine flache Wortliste.

    Leere Eintraege fallen weg, Zeiten werden monoton gemacht.
    """
    words: list[Word] = []
    last_start = 0.0
    for segment in result.get("segments") or []:
        for item in segment.get("words") or []:
            text = str(item.get("word", item.get("text", ""))).strip()
            if not text:
                continue
            try:
                start = float(item["start"])
                end = float(item["end"])
            except (KeyError, TypeError, ValueError):
                continue
            if not (math.isfinite(start) and math.isfinite(end)):
                continue
            start = max(start, last_start, 0.0)
            end = max(end, start)
            words.append(Word(text=text, start=start, end=end))
            last_start = start
    return words


def heuristic_line_breaks(
    words: list[Word],
    max_words: int = MAX_LINE_WORDS,
    max_chars: int = MAX_LINE_CHARS,
    pause: float = PAUSE_BREAK_SECONDS,
) -> list[int]:
    """Zeilenumbrueche ohne LLM: nach Pausen, Satzzeichen und Laengengrenzen.

    Rueckgabe: Indizes der Woerter, NACH denen eine Zeile endet (letztes Wort immer dabei).
    """
    breaks: list[int] = []
    count = 0
    chars = 0
    for i, word in enumerate(words):
        count += 1
        chars += len(word.text) + (1 if count > 1 else 0)
        if i == len(words) - 1:
            breaks.append(i)
            break
        nxt = words[i + 1]
        gap = nxt.start - word.end
        next_chars = chars + 1 + len(nxt.text)
        stripped = word.text.rstrip("\"'”’)")
        if (
            gap >= pause
            or (stripped.endswith(SENTENCE_END) and count >= 2)
            or (stripped.endswith(CLAUSE_END) and count >= 4)
            or count >= max_words
            or next_chars > max_chars
        ):
            breaks.append(i)
            count = 0
            chars = 0
    return breaks


def build_lines(words: list[Word], breaks: Iterable[int]) -> list[Line]:
    """Teilt die Wortliste an den angegebenen Indizes (Zeile endet nach dem Index)."""
    lines: list[Line] = []
    current: Line = []
    break_set = set(breaks)
    for i, word in enumerate(words):
        current.append(word)
        if i in break_set:
            lines.append(current)
            current = []
    if current:
        lines.append(current)
    return lines


def split_long_lines(lines: list[Line], hard_max: int = HARD_MAX_LINE_WORDS) -> list[Line]:
    """Zerlegt ueberlange Zeilen mit der Heuristik, damit sie auf den Bildschirm passen."""
    result: list[Line] = []
    for line in lines:
        if len(line) <= hard_max:
            result.append(line)
        else:
            result.extend(build_lines(line, heuristic_line_breaks(line)))
    return result


def lines_to_document(
    lines: list[Line],
    language: str | None,
    source: str,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Baut das JSON-Dokument, das gespeichert und an den Player geliefert wird."""
    doc: dict[str, Any] = {
        "version": LYRICS_VERSION,
        "language": language,
        "source": source,
        "lines": [
            {
                "start": round(line[0].start, 3),
                "end": round(line[-1].end, 3),
                "words": [w.to_dict() for w in line],
            }
            for line in lines
            if line
        ],
    }
    if extra:
        doc.update(extra)
    return doc


def document_to_lines(doc: dict[str, Any]) -> list[Line]:
    return [
        [Word(text=w["text"], start=float(w["start"]), end=float(w["end"])) for w in line["words"]]
        for line in doc.get("lines", [])
    ]


class LyricsValidationError(ValueError):
    pass


def validate_document(doc: Any, keep: dict[str, Any] | None = None) -> dict[str, Any]:
    """Prueft und normalisiert ein Dokument aus dem Editor.

    - jede Zeile braucht mindestens ein Wort
    - Text nicht leer, Zeiten endlich, start <= end
    - Zeilen-Start/Ende werden aus den Woertern neu berechnet
    - Zeilen werden nach Startzeit sortiert
    """
    if not isinstance(doc, dict) or not isinstance(doc.get("lines"), list):
        raise LyricsValidationError("Erwartet wird ein Objekt mit dem Feld 'lines'.")
    lines: list[Line] = []
    for li, raw_line in enumerate(doc["lines"]):
        if not isinstance(raw_line, dict) or not isinstance(raw_line.get("words"), list):
            raise LyricsValidationError(f"Zeile {li + 1}: Feld 'words' fehlt.")
        line: Line = []
        for wi, raw_word in enumerate(raw_line["words"]):
            where = f"Zeile {li + 1}, Wort {wi + 1}"
            if not isinstance(raw_word, dict):
                raise LyricsValidationError(f"{where}: kein Objekt.")
            text = raw_word.get("text")
            if not isinstance(text, str) or not text.strip():
                raise LyricsValidationError(f"{where}: Text ist leer.")
            if len(text) > 80 or "\n" in text:
                raise LyricsValidationError(f"{where}: Text ist zu lang.")
            start, end = raw_word.get("start"), raw_word.get("end")
            for value in (start, end):
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise LyricsValidationError(f"{where}: Zeit ist keine Zahl.")
                if not math.isfinite(value) or value < 0:
                    raise LyricsValidationError(f"{where}: Zeit ist ungültig.")
            if end < start:
                raise LyricsValidationError(f"{where}: Ende liegt vor dem Start.")
            line.append(Word(text=text.strip(), start=float(start), end=float(end)))
        if not line:
            continue  # leere Zeilen aus dem Editor stillschweigend entfernen
        line.sort(key=lambda w: w.start)
        lines.append(line)
    lines.sort(key=lambda ln: ln[0].start)

    language = doc.get("language")
    if language is not None and not isinstance(language, str):
        raise LyricsValidationError("Feld 'language' muss Text sein.")
    extra = dict(keep or {})
    extra["edited"] = True
    source = doc.get("source") if isinstance(doc.get("source"), str) else "manual"
    return lines_to_document(lines, language, source, extra)
