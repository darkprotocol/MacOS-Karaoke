"""Alignment: eingefuegter Songtext wird auf Whisper-Woerter abgebildet."""

from __future__ import annotations

import pytest

from karaoke.alignment import (
    AlignmentError,
    align_lyrics,
    normalize,
    parse_lyrics_text,
)
from karaoke.lyrics import Word

from .conftest import evenly, words


def flat(result):
    return [word for line in result.lines for word in line]


def test_normalize_ignores_case_and_punctuation():
    assert normalize("Hello,") == normalize("hello")
    assert normalize("Don't") == normalize("dont")
    assert normalize("Glocken?") == "glocken"
    assert normalize("Mädchen") == "mädchen"
    assert normalize("–") == ""


def test_parse_keeps_lines_and_drops_section_labels():
    text = "[Verse 1]\nHello darkness, my old friend\n\nChorus:\nI've come to talk\r\nwith you again [x2]\n"
    assert parse_lyrics_text(text) == [
        ["Hello", "darkness,", "my", "old", "friend"],
        ["I've", "come", "to", "talk"],
        ["with", "you", "again"],
    ]


def test_parse_attaches_lone_punctuation_to_previous_word():
    assert parse_lyrics_text("Rock & Roll - yeah") == [["Rock &", "Roll -", "yeah"]]


def test_exact_match_takes_whisper_timestamps_and_user_spelling():
    whisper = evenly("hello darkness my old friend")
    result = align_lyrics([["Hello", "darkness,"], ["my", "old", "friend."]], whisper)

    assert [[w.text for w in line] for line in result.lines] == [
        ["Hello", "darkness,"], ["my", "old", "friend."],
    ]
    assert [(w.start, w.end) for w in flat(result)] == [(w.start, w.end) for w in whisper]
    assert result.matched == result.total == 5
    assert result.ratio == 1.0


def test_misheard_word_keeps_its_time_slot():
    whisper = evenly("hello dark nest my old friend")  # "darkness" als zwei Woerter verhoert
    result = align_lyrics([["Hello", "darkness", "my", "old", "friend"]], whisper)
    aligned = flat(result)

    darkness = aligned[1]
    assert darkness.text == "darkness"
    # das Wort ueberspannt die beiden falsch erkannten Whisper-Woerter
    assert darkness.start == whisper[1].start
    assert darkness.end == whisper[2].end
    # alle anderen Woerter behalten ihre exakten Zeiten
    assert (aligned[0].start, aligned[0].end) == (whisper[0].start, whisper[0].end)
    assert (aligned[2].start, aligned[2].end) == (whisper[3].start, whisper[3].end)
    assert result.matched == 4


def test_same_count_replacement_maps_one_to_one():
    whisper = evenly("the quick brown fox")
    result = align_lyrics([["the", "quiet", "crown", "fox"]], whisper)
    assert [(w.start, w.end) for w in flat(result)] == [(w.start, w.end) for w in whisper]


def test_words_missing_in_whisper_are_interpolated_into_the_gap():
    whisper = words(("one", 1.0, 1.4), ("four", 4.0, 4.4))
    result = align_lyrics([["one", "two", "three", "four"]], whisper)
    one, two, three, four = flat(result)

    assert (one.start, one.end) == (1.0, 1.4)
    assert (four.start, four.end) == (4.0, 4.4)
    # die fehlenden Woerter liegen zwischen den Nachbarn und in der richtigen Reihenfolge
    assert 1.4 <= two.start < two.end <= three.start + 1e-9
    assert three.end <= 4.0 + 1e-9


def test_extra_whisper_words_are_dropped():
    whisper = evenly("oh yeah hello uh world")
    result = align_lyrics([["hello", "world"]], whisper)
    hello, world = flat(result)
    assert (hello.start, hello.end) == (whisper[2].start, whisper[2].end)
    assert (world.start, world.end) == (whisper[4].start, whisper[4].end)


def test_leading_and_trailing_unmatched_words_get_plausible_times():
    whisper = words(("middle", 10.0, 10.5))
    result = align_lyrics([["intro", "middle", "outro"]], whisper, duration=10.6)
    intro, middle, outro = flat(result)
    assert 0.0 <= intro.start < intro.end <= 10.0 + 1e-9
    assert (middle.start, middle.end) == (10.0, 10.5)
    assert outro.start >= 10.5
    assert outro.end <= 10.6 + 0.05  # an der Songdauer gekappt (plus Mindestdauer)


def test_times_are_monotonic_even_for_poor_matches():
    whisper = evenly("la la la something else entirely la la")
    lyric_lines = [["completely", "different"], ["words", "that", "never"], ["match", "la", "la"]]
    result = align_lyrics(lyric_lines, whisper)
    aligned = flat(result)
    assert len(aligned) == 8
    assert [len(line) for line in result.lines] == [2, 3, 3]
    for previous, current in zip(aligned, aligned[1:]):
        assert current.start >= previous.start
    for word in aligned:
        assert word.end > word.start


def test_repeated_chorus_aligns_in_order():
    whisper = evenly("la la la hey la la la hey")
    result = align_lyrics([["la", "la", "la", "hey"], ["la", "la", "la", "hey"]], whisper)
    assert [(w.start, w.end) for w in flat(result)] == [(w.start, w.end) for w in whisper]


def test_long_instrumental_gap_is_not_filled_with_text():
    whisper = words(("before", 1.0, 1.4), ("after", 61.0, 61.4))
    result = align_lyrics([["before", "missing", "after"]], whisper)
    missing = flat(result)[1]
    assert missing.end - missing.start < 2.0
    assert missing.start >= 1.4


def test_errors_for_empty_input():
    with pytest.raises(AlignmentError):
        align_lyrics([], [Word("a", 0, 1)])
    with pytest.raises(AlignmentError):
        align_lyrics([["hello"]], [])
