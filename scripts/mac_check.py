"""Pruefliste fuer den Mac: laeuft jeder Modell-Schritt, und zwar auf der GPU?

Aufruf:  ./start.sh check            (alle Pruefungen)
         ./start.sh check --skip-llm (ohne das grosse Sprachmodell)

Geprueft wird der Reihe nach, jeweils mit Zeitmessung:
  1. System und Umgebung (auch: laeuft das in einer SSH-Sitzung?)
  2. torch: ist mps verfuegbar und rechnet es wirklich?
  3. MLX: rechnet es auf der GPU?
  4. Demucs auf dem Beispielsong (Geraet, Dauer)
  5. mlx-whisper mit Wort-Zeitstempeln (Sprachprobe aus dem macOS-Befehl "say")
  6. Qwen ueber mlx-lm: laden, Denkmodus aus, striktes JSON, Speicherbedarf

Die Schritte 5 und 6 brauchen Apple Silicon. Auf anderen Systemen werden sie
uebersprungen; dort lassen sich nur 1, 2 und 4 (auf der CPU) ausfuehren.
"""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from karaoke.config import apply_cache_environment, load_settings  # noqa: E402

RESULTS: list[tuple[str, str, float, str]] = []


def check(name: str):
    """Dekorator: fuehrt eine Pruefung aus, misst die Zeit und faengt Fehler ab."""
    def wrap(fn):
        def run(*args, **kwargs):
            print(f"\n=== {name} ===", flush=True)
            started = time.perf_counter()
            try:
                detail = fn(*args, **kwargs) or ""
                status = "OK"
            except SkipCheck as exc:
                detail, status = str(exc), "ÜBERSPRUNGEN"
            except Exception as exc:
                traceback.print_exc()
                detail, status = f"{type(exc).__name__}: {exc}", "FEHLER"
            seconds = time.perf_counter() - started
            print(f"--> {status} ({seconds:.1f} s) {detail}", flush=True)
            RESULTS.append((name, status, seconds, detail))
        return run
    return wrap


class SkipCheck(Exception):
    pass


def model_ref(settings, repo_id: str) -> str:
    local = settings.model_dir(repo_id)
    return str(local) if (local / "config.json").is_file() else repo_id


@check("1. System")
def check_system(settings):
    print("System:      ", platform.platform())
    print("Prozessor:   ", platform.machine(), "| Python", platform.python_version())
    print("SSH-Sitzung: ", "ja" if os.environ.get("SSH_CONNECTION") else "nein")
    if sys.platform == "darwin":
        memory = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout.strip()
        chip = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip()
        print("Chip:        ", chip, "|", f"{int(memory) / 2**30:.0f} GB RAM" if memory else "RAM unbekannt")
    free = shutil.disk_usage(ROOT).free / 1e9
    print(f"Frei im Projektordner: {free:.0f} GB")
    for key in ("HF_HOME", "TORCH_HOME", "TMPDIR", "HF_HUB_OFFLINE"):
        print(f"{key:14}", os.environ.get(key, "(nicht gesetzt)"))
    from karaoke.pipeline.ffmpeg import ffmpeg_exe

    exe = ffmpeg_exe()
    version = subprocess.run([exe, "-version"], capture_output=True, text=True).stdout.splitlines()[0]
    print("ffmpeg:      ", exe)
    print("             ", version)
    if not Path(exe).resolve().is_relative_to(ROOT):
        raise RuntimeError("ffmpeg liegt ausserhalb des Projektordners.")
    return f"{platform.system()} {platform.machine()}"


@check("2. torch / mps")
def check_torch(settings):
    import torch

    print("torch", torch.__version__, "| mps gebaut:", torch.backends.mps.is_built(),
          "| mps verfügbar:", torch.backends.mps.is_available())
    if not torch.backends.mps.is_available():
        raise SkipCheck("mps ist nicht verfügbar, Demucs rechnet auf der CPU.")
    a = torch.rand(2000, 2000, device="mps")
    started = time.perf_counter()
    b = (a @ a).sum().item()
    print(f"2000x2000-Matrixprodukt auf mps: {time.perf_counter() - started:.3f} s (Summe {b:.0f})")
    print(f"Von mps belegter Speicher: {torch.mps.current_allocated_memory() / 1e6:.0f} MB")
    return "mps rechnet"


@check("3. MLX / Metal")
def check_mlx(settings):
    try:
        import mlx.core as mx
    except ImportError as exc:
        raise SkipCheck("mlx ist nicht installiert (nur Apple Silicon).") from exc
    print("mlx", getattr(mx, "__version__", "?"), "| Standardgerät:", mx.default_device())
    print("Metal verfügbar:", mx.metal.is_available())
    a = mx.random.uniform(shape=(4000, 4000))
    started = time.perf_counter()
    b = (a @ a).sum()
    mx.eval(b)
    print(f"4000x4000-Matrixprodukt: {time.perf_counter() - started:.3f} s")
    if "gpu" not in str(mx.default_device()).lower():
        raise RuntimeError(f"MLX nutzt nicht die GPU, sondern {mx.default_device()}")
    return f"Gerät {mx.default_device()}"


@check("4. Demucs (Stimmtrennung)")
def check_demucs(settings, work: Path):
    from karaoke.demo import RATE, demo_duration, render_demo_audio
    from karaoke.pipeline.ffmpeg import write_wav
    from karaoke.pipeline.separate import DemucsSeparator, pick_device

    vocals, backing = render_demo_audio()
    write_wav(work / "mix.wav", vocals + backing, RATE)
    wanted = pick_device(settings.demucs_device)
    print(f"Modell {settings.demucs_model}, gewünschtes Gerät: {wanted}, Audio: {demo_duration():.0f} s")
    started = time.perf_counter()
    info = DemucsSeparator(settings.demucs_model, settings.demucs_device).separate(
        work / "mix.wav", work / "vocals.wav", work / "instrumental.wav", lambda fraction: None
    )
    seconds = time.perf_counter() - started
    print(f"Genutztes Gerät: {info.device} | {seconds:.1f} s | {demo_duration() / seconds:.1f}x Echtzeit")
    if info.note:
        print("Hinweis:", info.note)
    if info.device != wanted:
        raise RuntimeError(f"Gewünscht war {wanted}, gerechnet wurde auf {info.device}: {info.note}")
    return f"{info.device}, {seconds:.1f} s für {demo_duration():.0f} s Audio"


@check("5. mlx-whisper (Wort-Zeitstempel)")
def check_whisper(settings, work: Path):
    if not settings.is_apple_silicon:
        raise SkipCheck("nur auf Apple Silicon")
    from karaoke.pipeline.ffmpeg import to_mono_16k
    from karaoke.pipeline.transcribe import MlxWhisperTranscriber

    sentence = "Bruder Jakob, schläfst du noch? Hörst du nicht die Glocken?"
    # "say" gehoert zu macOS und erzeugt eine Sprachprobe ohne fremde Audiodatei.
    subprocess.run(["say", "-o", str(work / "say.aiff"), sentence], check=True)
    to_mono_16k(work / "say.aiff", work / "say16k.wav")
    transcriber = MlxWhisperTranscriber(model_ref(settings, settings.whisper_model))

    started = time.perf_counter()
    auto = transcriber.transcribe(work / "say16k.wav", None)
    print(f"Automatische Sprache: {auto.language} ({time.perf_counter() - started:.1f} s inkl. Laden)")
    started = time.perf_counter()
    forced = transcriber.transcribe(work / "say16k.wav", "de")
    seconds = time.perf_counter() - started
    for word in forced.words:
        print(f"  {word.start:6.2f} - {word.end:6.2f}  {word.text}")
    if len(forced.words) < 6:
        raise RuntimeError(f"Nur {len(forced.words)} Wörter mit Zeitstempel erkannt.")
    if any(b.start < a.start for a, b in zip(forced.words, forced.words[1:])):
        raise RuntimeError("Zeitstempel sind nicht aufsteigend.")
    return f"{len(forced.words)} Wörter, Sprache auto={auto.language}, {seconds:.1f} s"


@check("6. Qwen über mlx-lm")
def check_llm(settings):
    if not settings.is_apple_silicon:
        raise SkipCheck("nur auf Apple Silicon")
    import mlx.core as mx

    from karaoke.llm_merge import build_messages, parse_response
    from karaoke.lyrics import Word
    from karaoke.pipeline.llm import MlxQwenLLM

    heard = "Bruder Jakop schlefst du noch hörst du nicht die Klocken ding dang dong".split()
    words = [Word(text, 1.0 + i * 0.5, 1.4 + i * 0.5) for i, text in enumerate(heard)]
    messages = build_messages(words, 0, len(words), "de")
    if hasattr(mx, "reset_peak_memory"):
        mx.reset_peak_memory()

    print("Modell:", model_ref(settings, settings.llm_model))
    started = time.perf_counter()
    with MlxQwenLLM(model_ref(settings, settings.llm_model)) as llm:
        load_seconds = time.perf_counter() - started
        print(f"Geladen in {load_seconds:.1f} s")
        started = time.perf_counter()
        raw = llm.complete(messages, 400)
        generate_seconds = time.perf_counter() - started
    print("Antwort des Modells:")
    print(raw)
    peak = mx.get_peak_memory() / 1e9 if hasattr(mx, "get_peak_memory") else float("nan")
    after = mx.get_active_memory() / 1e9 if hasattr(mx, "get_active_memory") else float("nan")
    print(f"Erzeugt in {generate_seconds:.1f} s | Spitzenbedarf {peak:.1f} GB | nach dem Entladen {after:.2f} GB")

    if "<think>" in raw and raw.split("<think>", 1)[1].split("</think>", 1)[0].strip():
        raise RuntimeError("Der Denkmodus ist nicht abgeschaltet (nicht leerer <think>-Block).")
    corrections, breaks = parse_response(raw, 0, len(words))
    print("Korrekturen:", corrections, "| Zeilenumbrüche:", breaks)
    if after > 1.0:
        raise RuntimeError(f"Nach dem Entladen sind noch {after:.1f} GB MLX-Speicher belegt.")
    return (f"gültiges JSON, {len(corrections)} Korrekturen, laden {load_seconds:.1f} s, "
            f"erzeugen {generate_seconds:.1f} s, Spitze {peak:.1f} GB")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip-llm", action="store_true", help="Sprachmodell nicht prüfen")
    parser.add_argument("--skip-demucs", action="store_true", help="Demucs nicht prüfen")
    args = parser.parse_args()

    settings = load_settings()
    apply_cache_environment(settings)
    (settings.data_dir / "tmp").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=settings.data_dir / "tmp") as tmp:
        work = Path(tmp)
        check_system(settings)
        check_torch(settings)
        check_mlx(settings)
        if not args.skip_demucs:
            check_demucs(settings, work)
        check_whisper(settings, work)
        if not args.skip_llm and settings.llm_enabled:
            check_llm(settings)

    print("\n=== Zusammenfassung ===")
    for name, status, seconds, detail in RESULTS:
        print(f"{status:13} {seconds:7.1f} s  {name}: {detail}")
    return 1 if any(status == "FEHLER" for _, status, _, _ in RESULTS) else 0


if __name__ == "__main__":
    sys.exit(main())
