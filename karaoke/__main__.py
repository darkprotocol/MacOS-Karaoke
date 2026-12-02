"""Startet den Web-Server:  python -m karaoke [--open]"""

from __future__ import annotations

import argparse
import logging
import os
import tempfile
import threading
import webbrowser

from .config import apply_cache_environment, load_settings


def main() -> None:
    parser = argparse.ArgumentParser(description="Lokale Karaoke-Web-App")
    parser.add_argument("--open", action="store_true", help="Browser nach dem Start öffnen")
    args = parser.parse_args()

    settings = load_settings()
    apply_cache_environment(settings)

    # Auch temporaere Upload-Dateien bleiben im Projektordner.
    tmp_dir = settings.data_dir / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tempfile.tempdir = str(tmp_dir)

    from .setup_models import all_ready

    if all_ready(settings):
        # Alle Modelle liegen lokal: nicht mehr bei Hugging Face nachfragen.
        os.environ.setdefault("HF_HUB_OFFLINE", "1")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    import uvicorn

    from .api import create_app

    app = create_app(settings)
    shown_host = "localhost" if settings.host in ("127.0.0.1", "0.0.0.0", "::") else settings.host
    url = f"http://{shown_host}:{settings.port}"
    print(f"\nKaraoke läuft auf {url}  (Beenden mit Strg+C)\n", flush=True)
    if args.open:
        threading.Timer(1.5, webbrowser.open, args=[url]).start()
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="info")


if __name__ == "__main__":
    main()
