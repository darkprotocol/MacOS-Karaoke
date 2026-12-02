"""Echter Demucs-Lauf (kein Mock). Braucht die Gewichte unter ./models und rechnet
einige Sekunden bis Minuten. Start:  pytest -m slow

Auf Windows/Linux laeuft das auf der CPU, auf dem Mac prueft derselbe Test mps.
Das Testsignal ist synthetisch; geprueft wird der technische Ablauf, nicht die
Trennqualitaet.
"""

from __future__ import annotations

import numpy as np
import pytest

from karaoke.config import apply_cache_environment, load_settings
from karaoke.demo import RATE, render_demo_audio
from karaoke.pipeline.ffmpeg import read_wav, write_wav

pytestmark = pytest.mark.slow


def test_demucs_separates_and_frees_the_model(tmp_path):
    settings = load_settings()
    apply_cache_environment(settings)
    from karaoke.pipeline.separate import DemucsSeparator, pick_device

    vocals, backing = render_demo_audio()
    start, stop = 4 * RATE, 16 * RATE  # 12 Sekunden mit Melodie und Begleitung
    mix = (vocals + backing)[:, start:stop]
    write_wav(tmp_path / "mix.wav", mix, RATE)
    mix_on_disk, _ = read_wav(tmp_path / "mix.wav")

    fractions: list[float] = []
    info = DemucsSeparator(settings.demucs_model, settings.demucs_device).separate(
        tmp_path / "mix.wav", tmp_path / "vocals.wav", tmp_path / "instrumental.wav", fractions.append
    )

    assert info.device == pick_device(settings.demucs_device), info.note
    assert fractions and fractions == sorted(fractions) and fractions[-1] == pytest.approx(1.0)
    separated_vocals, rate = read_wav(tmp_path / "vocals.wav")
    instrumental, _ = read_wav(tmp_path / "instrumental.wav")
    assert rate == RATE
    assert separated_vocals.shape == instrumental.shape == mix_on_disk.shape
    assert np.isfinite(separated_vocals).all() and np.isfinite(instrumental).all()
    # Gesang + Instrumental ergeben wieder das Original (bis auf 16-Bit-Rundung)
    assert float(np.abs(separated_vocals + instrumental - mix_on_disk).max()) < 1e-3
    assert float(np.abs(instrumental).max()) > 0.01
