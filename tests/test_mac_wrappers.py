"""Die Mac-Schritte (mlx-whisper, mlx-lm) mit nachgebauten Paketen.

Das prueft NICHT die echten Modelle, sondern nur, dass unsere duennen Huellen
die Bibliotheken so aufrufen wie beabsichtigt (Wort-Zeitstempel an, Denkmodus
aus, Modell danach entladen). Die echte Pruefung macht ./start.sh check auf dem Mac.
"""

from __future__ import annotations

import importlib
import pkgutil
import sys
import types

import numpy as np
import pytest

import karaoke
from karaoke.pipeline.ffmpeg import write_wav


def sung(seconds: float, *spans: tuple[float, float]) -> np.ndarray:
    """Mono-Testspur mit 16 kHz: Ton in den angegebenen Abschnitten, sonst Stille."""
    t = np.arange(int(seconds * 16000)) / 16000
    mask = np.zeros_like(t, dtype=bool)
    for start, end in spans:
        mask |= (t >= start) & (t < end)
    return (0.3 * np.sin(2 * np.pi * 220 * t) * mask).astype(np.float32)[None, :]


def test_every_module_imports_without_the_mac_packages():
    names = [m.name for m in pkgutil.walk_packages(karaoke.__path__, "karaoke.")]
    assert "karaoke.pipeline.llm" in names and "karaoke.pipeline.transcribe" in names
    for name in names:
        if name != "karaoke.__main__":
            importlib.import_module(name)


@pytest.fixture
def fake_mlx_whisper(monkeypatch):
    calls: list[dict] = []
    package = types.ModuleType("mlx_whisper")
    submodule = types.ModuleType("mlx_whisper.transcribe")

    class ModelHolder:
        model = "geladenes Modell"
        model_path = "pfad"

    def transcribe(audio, **kwargs):
        calls.append({"samples": len(audio), "dtype": str(audio.dtype), **kwargs})
        if not kwargs.get("word_timestamps"):
            return {"language": "de", "segments": []}
        return {"language": kwargs.get("language"), "segments": [{"words": [
            {"word": " Bruder", "start": 0.5, "end": 0.9}, {"word": " Jakob", "start": 1.0, "end": 1.6},
        ]}]}

    submodule.ModelHolder = ModelHolder
    package.transcribe = transcribe  # wie im echten Paket verdeckt die Funktion das Untermodul
    monkeypatch.setitem(sys.modules, "mlx_whisper", package)
    monkeypatch.setitem(sys.modules, "mlx_whisper.transcribe", submodule)
    return calls, ModelHolder


def test_whisper_wrapper_detects_language_then_asks_for_word_timestamps(tmp_path, fake_mlx_whisper):
    from karaoke.pipeline.transcribe import MlxWhisperTranscriber

    calls, holder = fake_mlx_whisper
    write_wav(tmp_path / "v.wav", sung(40, (0.4, 2.0)), 16000)

    result = MlxWhisperTranscriber("models/whisper").transcribe(tmp_path / "v.wav", None)

    assert [c["word_timestamps"] for c in calls] == [False, True]
    # Whisper bekommt nur den gesungenen Abschnitt (mit etwas Vor- und Nachlauf), nicht die 38 s Stille
    assert calls[1]["clip_timestamps"] == pytest.approx([0.1, 2.3], abs=0.05)
    assert "clip_timestamps" not in calls[0]
    assert calls[0]["samples"] == 16000 * 30  # Sprache aus einem 30-s-Ausschnitt
    assert calls[1]["samples"] == 16000 * 40 and calls[1]["language"] == "de"
    assert all(c["path_or_hf_repo"] == "models/whisper" and c["dtype"] == "float32" for c in calls)
    assert all(c["condition_on_previous_text"] is False for c in calls)
    assert result.language == "de"
    assert [(w.text, w.start, w.end) for w in result.words] == [("Bruder", 0.5, 0.9), ("Jakob", 1.0, 1.6)]
    assert holder.model is None and holder.model_path is None  # entladen


def test_whisper_wrapper_with_fixed_language_runs_once(tmp_path, fake_mlx_whisper):
    from karaoke.pipeline.transcribe import MlxWhisperTranscriber

    calls, _holder = fake_mlx_whisper
    write_wav(tmp_path / "v.wav", sung(5, (0.4, 2.0)), 16000)
    result = MlxWhisperTranscriber("m").transcribe(tmp_path / "v.wav", "en")
    assert len(calls) == 1 and calls[0]["language"] == "en" and calls[0]["word_timestamps"] is True
    assert result.language == "en"


def test_whisper_wrapper_rejects_wrong_sample_rate(tmp_path, fake_mlx_whisper):
    from karaoke.pipeline.transcribe import MlxWhisperTranscriber

    write_wav(tmp_path / "v.wav", np.zeros((1, 44100), dtype=np.float32), 44100)
    with pytest.raises(RuntimeError, match="16000"):
        MlxWhisperTranscriber("m").transcribe(tmp_path / "v.wav", "en")


def test_llm_wrapper_disables_thinking_and_unloads(monkeypatch):
    from karaoke.pipeline.llm import MlxQwenLLM

    seen: dict = {}

    class Tokenizer:
        def apply_chat_template(self, messages, **kwargs):
            seen["template"] = kwargs
            seen["messages"] = messages
            return [1, 2, 3]

    package = types.ModuleType("mlx_lm")
    sample_utils = types.ModuleType("mlx_lm.sample_utils")

    def load(path):
        seen["loaded"] = path
        return "MODELL", Tokenizer()

    def generate(model, tokenizer, **kwargs):
        seen["generate"] = {"model": model, **kwargs}
        return '{"corrections": [], "line_breaks": [0]}'

    package.load, package.generate = load, generate
    sample_utils.make_sampler = lambda **kwargs: ("sampler", kwargs)
    monkeypatch.setitem(sys.modules, "mlx_lm", package)
    monkeypatch.setitem(sys.modules, "mlx_lm.sample_utils", sample_utils)

    llm = MlxQwenLLM("models/qwen")
    with pytest.raises(RuntimeError, match="nicht geladen"):
        llm.complete([], 10)
    with llm as loaded:
        reply = loaded.complete([{"role": "user", "content": "hi"}], 123)
        assert loaded._model == "MODELL"

    assert reply.startswith("{")
    assert seen["loaded"] == "models/qwen"
    assert seen["template"] == {"add_generation_prompt": True, "enable_thinking": False}
    assert seen["generate"]["prompt"] == [1, 2, 3] and seen["generate"]["max_tokens"] == 123
    assert seen["generate"]["sampler"] == ("sampler", {"temp": 0.0})
    assert llm._model is None and llm._tokenizer is None  # entladen


def test_whisper_wrapper_skips_the_model_for_a_silent_track(tmp_path, fake_mlx_whisper):
    from karaoke.pipeline.transcribe import MlxWhisperTranscriber

    calls, _holder = fake_mlx_whisper
    write_wav(tmp_path / "v.wav", np.zeros((1, 16000 * 5), dtype=np.float32), 16000)
    result = MlxWhisperTranscriber("m").transcribe(tmp_path / "v.wav", "en")
    assert result.words == [] and calls == [] and "kein Gesang" in result.note


def test_whisper_wrapper_retries_when_much_singing_has_no_words(tmp_path, monkeypatch):
    """Deckt der erste Durchlauf wenig Gesang ab, laeuft ein zweiter; der bessere gewinnt."""
    from karaoke.pipeline.transcribe import MlxWhisperTranscriber

    calls: list[dict] = []
    package = types.ModuleType("mlx_whisper")
    submodule = types.ModuleType("mlx_whisper.transcribe")
    submodule.ModelHolder = type("ModelHolder", (), {"model": 1, "model_path": "p"})
    answers = {"first": [(1.0, 1.5)], "second": [(1.0, 1.5), (3.0, 3.5), (5.0, 5.5), (7.0, 7.5)]}

    def transcribe(audio, **kwargs):
        calls.append(kwargs)
        key = "second" if kwargs.get("hallucination_silence_threshold") else "first"
        return {"language": "en", "segments": [{"words": [
            {"word": f" w{i}", "start": a, "end": b} for i, (a, b) in enumerate(answers[key])]}]}

    package.transcribe = transcribe
    monkeypatch.setitem(sys.modules, "mlx_whisper", package)
    monkeypatch.setitem(sys.modules, "mlx_whisper.transcribe", submodule)
    write_wav(tmp_path / "v.wav", sung(10, (0.8, 8.0)), 16000)

    result = MlxWhisperTranscriber("m").transcribe(tmp_path / "v.wav", "en")
    assert len(calls) == 2 and calls[1]["hallucination_silence_threshold"] == 2.0
    assert len(result.words) == 4 and "zweiter Durchlauf gewählt" in result.note

    # bringt der zweite Durchlauf nichts, bleibt es beim ersten
    calls.clear()
    answers["second"] = []
    result = MlxWhisperTranscriber("m").transcribe(tmp_path / "v.wav", "en")
    assert len(calls) == 2 and len(result.words) == 1 and "keine Verbesserung" in result.note

    # deckt schon der erste Durchlauf den Gesang ab, gibt es keinen zweiten
    calls.clear()
    answers["first"] = [(0.8 + i, 1.7 + i) for i in range(7)]
    result = MlxWhisperTranscriber("m").transcribe(tmp_path / "v.wav", "en")
    assert len(calls) == 1 and len(result.words) == 7 and result.note == ""


def test_whisper_wrapper_drops_impossible_word_bursts(tmp_path, monkeypatch):
    from karaoke.pipeline.transcribe import MlxWhisperTranscriber

    package = types.ModuleType("mlx_whisper")
    submodule = types.ModuleType("mlx_whisper.transcribe")
    submodule.ModelHolder = type("ModelHolder", (), {"model": 1, "model_path": "p"})
    normal = [(1.0 + i, 1.8 + i) for i in range(6)]
    burst = [(7.5 + i * 0.05, 7.54 + i * 0.05) for i in range(30)]  # 30 Woerter in 1,5 s

    def transcribe(audio, **kwargs):
        return {"language": "en", "segments": [{"words": [
            {"word": f" w{i}", "start": a, "end": b} for i, (a, b) in enumerate(normal + burst)]}]}

    package.transcribe = transcribe
    monkeypatch.setitem(sys.modules, "mlx_whisper", package)
    monkeypatch.setitem(sys.modules, "mlx_whisper.transcribe", submodule)
    write_wav(tmp_path / "v.wav", sung(10, (0.8, 9.5)), 16000)
    result = MlxWhisperTranscriber("m").transcribe(tmp_path / "v.wav", "en")
    assert [w.text for w in result.words] == [f"w{i}" for i in range(6)]
    assert "30 Wörter aus einem Wortschwall entfernt" in result.note
