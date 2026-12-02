"""Laedt beim ersten Start alle Modelle nach ./models (mit Fortschrittsanzeige).

Aufruf:  python -m karaoke.setup_models

Jedes fertig geladene Modell bekommt eine Markierungsdatei. Sind alle da,
startet die App im Offline-Modus und spricht nicht mehr mit Hugging Face.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from .config import Settings, apply_cache_environment, load_settings


def _marker(settings: Settings, kind: str, name: str) -> Path:
    safe = name.replace("/", "__")
    return settings.models_dir / f".{kind}-{safe}.complete"


def required_models(settings: Settings) -> list[tuple[str, str]]:
    """Liste aus (Art, Name). MLX-Modelle nur auf Apple Silicon."""
    models = [("demucs", settings.demucs_model)]
    if settings.is_apple_silicon:
        models.append(("whisper", settings.whisper_model))
        if settings.llm_enabled:
            models.append(("llm", settings.llm_model))
    return models


def all_ready(settings: Settings) -> bool:
    return all(_marker(settings, kind, name).is_file() for kind, name in required_models(settings))


def _gb(size: float) -> str:
    return f"{size / 1e9:.1f} GB"


def _download_hf(settings: Settings, repo_id: str) -> None:
    from huggingface_hub import HfApi, snapshot_download

    target = settings.model_dir(repo_id)
    try:
        info = HfApi().model_info(repo_id, files_metadata=True)
        total = sum((sibling.size or 0) for sibling in info.siblings or [])
        present = sum(f.stat().st_size for f in target.rglob("*") if f.is_file()) if target.exists() else 0
        free = shutil.disk_usage(settings.models_dir).free
        print(f"  Größe: {_gb(total)}, frei auf dem Datenträger: {_gb(free)}")
        if total - present > free - 2e9:
            raise SystemExit(
                f"  Zu wenig freier Speicherplatz für {repo_id}. "
                "Platz schaffen oder in .env ein kleineres Modell eintragen."
            )
    except SystemExit:
        raise
    except Exception as exc:  # Groessenabfrage ist nur ein Komfort
        print(f"  (Größe konnte nicht ermittelt werden: {exc})")
    snapshot_download(repo_id=repo_id, local_dir=str(target))


def _download_demucs(name: str) -> None:
    from demucs.pretrained import get_model

    get_model(name)  # laedt die Gewichte in den Hugging-Face-Cache unter ./models


def main() -> int:
    settings = load_settings()
    apply_cache_environment(settings)
    # Fuer den Download muss der Offline-Modus aus sein.
    os.environ.pop("HF_HUB_OFFLINE", None)

    todo = [(kind, name) for kind, name in required_models(settings)
            if not _marker(settings, kind, name).is_file()]
    if not settings.is_apple_silicon:
        print("Hinweis: Kein Mac mit Apple Silicon. Whisper und das LLM (MLX) werden übersprungen.")
    if not todo:
        print("Alle Modelle sind vorhanden.")
        return 0

    labels = {"demucs": "Stimmtrennung (Demucs)", "whisper": "Texterkennung (Whisper)", "llm": "Sprachmodell (Qwen)"}
    for number, (kind, name) in enumerate(todo, start=1):
        print(f"\n[{number}/{len(todo)}] {labels[kind]}: {name}")
        try:
            if kind == "demucs":
                _download_demucs(name)
            else:
                _download_hf(settings, name)
        except KeyboardInterrupt:
            print("\nAbgebrochen. Beim nächsten Start wird der Download fortgesetzt.")
            return 130
        except SystemExit as exc:
            print(exc)
            return 1
        except Exception as exc:
            print(f"\nDownload von {name} fehlgeschlagen: {exc}")
            if kind == "llm":
                print("Ohne Sprachmodell läuft die App trotzdem (LLM_ENABLED=0 in .env), "
                      "der Text bleibt dann unkorrigiert.")
            return 1
        _marker(settings, kind, name).write_text("ok\n", encoding="utf-8")
    print("\nAlle Modelle sind geladen.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
