# Karaoke

Lokale Karaoke-Web-App für macOS auf Apple Silicon. Du lädst einen Song hoch, die App
entfernt den Gesang, erkennt den Text mit Zeitstempeln und zeigt ihn im Browser
wortgenau synchron zur Instrumentalspur an. Alles läuft auf dem eigenen Mac: kein
Docker, keine Cloud-Dienste.

> **Stand: Phase 1 (auf Windows entwickelt).** Die Modell-Schritte mit MLX (Whisper, Qwen)
> und die GPU-Nutzung konnten noch nicht ausgeführt werden. Was geprüft ist und was auf dem
> Mac noch offen ist, steht unter [Prüfstand](#prüfstand).

## Schnellstart auf dem Mac

```bash
./start.sh
```

Mehr ist nicht nötig. Es muss vorher nichts installiert sein: kein Homebrew, kein Python,
kein ffmpeg, kein Ollama. Der erste Start braucht Internet und lädt rund 20 GB:

| Was | Wohin | Größe |
|---|---|---|
| uv (eine Datei, mit Prüfsumme geprüft) | `.tools/` | ca. 15 MB |
| Python 3.12 und alle Pakete, inklusive ffmpeg als Paket | `.tools/`, `.venv/` | ca. 2 GB (geschätzt) |
| Demucs `htdemucs_ft` | `models/` | 0,3 GB |
| Whisper `mlx-community/whisper-large-v3-turbo` | `models/` | 1,6 GB |
| Qwen `mlx-community/Qwen3.8-27B-4bit` | `models/` | 16,1 GB |

Danach öffnet sich <http://localhost:8080>. Spätere Starts brauchen kein Internet mehr.

Nichts außerhalb des Projektordners wird verändert. **Ordner löschen = alles weg.**

### Befehle

| Befehl | Wirkung |
|---|---|
| `./start.sh` | einrichten (falls nötig) und im Vordergrund starten, Browser öffnen |
| `./start.sh --daemon` | im Hintergrund starten; läuft weiter, wenn die SSH-Sitzung endet |
| `./start.sh stop` | Hintergrund-Instanz beenden |
| `./start.sh status` | läuft die App? |
| `./start.sh logs` | Protokoll mitlesen (`data/logs/server.log`) |
| `./start.sh setup` | nur einrichten, nicht starten |
| `./start.sh check` | Prüfliste für den Mac ausführen (GPU, Modelle, Zeiten) |
| `./start.sh test` | Tests ausführen |

## Bedienung

**Hochladen.** Auf der Startseite eine Datei wählen (mp3, wav, flac, m4a). Optional Titel,
Interpret und Sprache angeben. Die Sprache wird sonst automatisch erkannt. Die Verarbeitung
läuft im Hintergrund, immer nur ein Song gleichzeitig; weitere Uploads warten in der
Schlange. Jeder Schritt zeigt Status, Fortschritt und Dauer.

**Eigenen Songtext einfügen (optional).** Wenn du den richtigen Text beim Hochladen
einfügst, übernimmt die App dessen Wortlaut und Zeilenumbrüche und richtet ihn nur noch
zeitlich an der Aufnahme aus. Qwen wird dann nicht gebraucht. Abschnittsmarken wie
`[Chorus]` oder `Strophe 2:` werden ignoriert.

**Player.** Spielt das Instrumental, zeigt die aktuelle und die nächste Zeile und färbt
die Wörter beim Singen ein. Vor einem Einsatz nach längerer Pause läuft ein Einzähler.

| Bedienelement | Funktion |
|---|---|
| Original-Gesang | mischt den isolierten Gesang dazu (0 bis 100 %) |
| Text-Versatz | verschiebt den Text um bis zu ±2 s; positiv = Text später |
| Vollbild | Knopf, Taste `F` oder Doppelklick auf den Text |
| Tasten | Leertaste Start/Pause, `←`/`→` 5 s springen |

Beide Regler werden pro Song gespeichert.

**Editor.** Wort anklicken, um Text, Start und Ende zu ändern. „Start = jetzt“ und
„Ende = jetzt“ übernehmen die Abspielposition. Pro Zeile: um 0,1 s verschieben, an die
Abspielposition setzen, mit der nächsten verbinden, löschen. Zeilen lassen sich an jedem
Wort teilen, Wörter einfügen und löschen. Unter „Neu verarbeiten“ kannst du nachträglich
einen Text einfügen, die Sprache ändern oder alles neu rechnen lassen. Vorhandene
Zwischenergebnisse werden wiederverwendet: Nur den Text neu auszurichten dauert Sekunden.

## Zugriff

**Standard:** nur auf dem Mac selbst unter <http://localhost:8080>.

**Vom Windows-PC per SSH-Tunnel** (empfohlen, verschlüsselt, keine Änderung an der App):

```powershell
ssh -L 8080:localhost:8080 benutzer@ip-des-mac
```

Solange diese Verbindung offen ist, erreichst du die App am Windows-PC unter
<http://localhost:8080>.

**Im Heimnetz ohne Tunnel:** in `.env` den Wert `HOST=0.0.0.0` setzen und neu starten.
Die App ist dann unter `http://<IP-des-Mac>:8080` für alle Geräte im Netz erreichbar.
Sie hat keinen Passwortschutz, also nur im eigenen Heimnetz verwenden. macOS fragt beim
ersten Start eventuell, ob eingehende Verbindungen erlaubt sind.

## Betrieb über SSH

```bash
./start.sh --daemon     # startet mit nohup, überlebt das Ende der SSH-Sitzung
./start.sh status
./start.sh logs
./start.sh stop
```

Während ein Song verarbeitet wird, hält die App den Mac mit dem macOS-eigenen
`caffeinate` wach. Zwischen den Songs darf er schlafen; dann ist die App aber nicht
erreichbar. Bei zugeklapptem Deckel ohne Netzteil schläft ein MacBook trotzdem.

## Einstellungen

`.env.example` nach `.env` kopieren und anpassen. Die wichtigsten Werte:

| Variable | Standard | Bedeutung |
|---|---|---|
| `HOST` | `127.0.0.1` | `0.0.0.0` für Zugriff im Heimnetz |
| `PORT` | `8080` | Port der Web-App |
| `LLM_MODEL` | `mlx-community/Qwen3.8-27B-4bit` | Sprachmodell (MLX-Format von Hugging Face) |
| `LLM_ENABLED` | `1` | `0` = ohne Sprachmodell, Text bleibt unkorrigiert |
| `WHISPER_MODEL` | `mlx-community/whisper-large-v3-turbo` | Texterkennung |
| `DEMUCS_MODEL` | `htdemucs_ft` | Stimmtrennung |
| `DEMUCS_DEVICE` | `auto` | `auto` (mps, sonst cpu), `mps` oder `cpu` |
| `MAX_UPLOAD_MB` | `500` | größte erlaubte Datei |

Nach einer Änderung an einem Modellnamen lädt `./start.sh` das neue Modell beim nächsten
Start.

## So arbeitet die Pipeline

| Schritt | Werkzeug | Ergebnis |
|---|---|---|
| 1. Umwandeln | ffmpeg (aus dem Paket `imageio-ffmpeg`) | WAV, 44,1 kHz, Stereo |
| 2. Gesang trennen | Demucs `htdemucs_ft` auf `mps`, sonst CPU | `vocals.m4a`, `instrumental.m4a` |
| 3. Text erkennen | mlx-whisper, `word_timestamps=True` | `transcript.json` |
| 4. Text aufbereiten | Qwen über mlx-lm im selben Prozess, oder Alignment des eigenen Textes | Zeilen |
| 5. Speichern | | `lyrics.json` |

**Speicher.** Die drei Modelle laufen nacheinander, nie gleichzeitig. Jeder Schritt lädt
sein Modell erst, wenn er dran ist, und gibt danach den MPS- bzw. MLX-Speicher frei.

**Stimmtrennung.** `htdemucs_ft` besteht aus vier Modellen, von denen genau eines den
Gesang liefert. Die App rechnet nur dieses eine und bildet das Instrumental als
Original minus Gesang. Das ist etwa viermal schneller als alle vier Modelle, und Gesang
plus Instrumental ergeben zusammen wieder exakt das Original.

**Qwen fasst keine Zeitstempel an.** Das Modell bekommt nur die Wörter mit Index (lange
Songs in Abschnitten von bis zu 160 Wörtern) und muss striktes JSON liefern:

```json
{"corrections": [{"i": 12, "text": "Herz"}], "line_breaks": [5, 11, 17]}
```

Der Denkmodus ist abgeschaltet (`enable_thinking=False`). Die Antwort wird streng
geprüft: Indizes im gültigen Bereich, genau ein Text pro Index, höchstens die Hälfte der
Wörter geändert. Ist sie ungültig, gibt es einen zweiten Versuch; danach bleibt der
Abschnitt unkorrigiert und wird nach Pausen und Satzzeichen umbrochen. Die Zeitstempel
kommen in jedem Fall unverändert von Whisper.

**Eigener Text.** Der eingefügte Text wird mit `difflib.SequenceMatcher` auf die
Whisper-Wörter abgebildet. Gleiche Wörter übernehmen den Zeitstempel direkt, verhörte
Stellen teilen sich die Zeitspanne der Fehlerkennung, fehlende Wörter werden zwischen
den Nachbarn eingepasst. Wo Whisper wenig erkannt hat, ist das Ergebnis nur eine
Schätzung; dafür gibt es den Editor.

**Sprache.** Whisper erkennt die Sprache nur aus 30 Sekunden. Weil viele Songs ein langes
Intro haben, wählt die App dafür den Ausschnitt der Gesangsspur mit der meisten Energie.

### Datenformat

`data/songs/<id>/lyrics.json`:

```json
{
  "version": 1,
  "language": "de",
  "source": "whisper+llm",
  "lines": [
    {
      "start": 4.8,
      "end": 7.16,
      "words": [
        {"text": "Bruder", "start": 4.8, "end": 5.96},
        {"text": "Jakob,", "start": 6.0, "end": 7.16}
      ]
    }
  ]
}
```

`source` ist `whisper+llm`, `whisper` (ohne LLM), `user_lyrics` (eigener Text) oder `demo`.
Zeiten sind Sekunden ab Songbeginn. Ein fertiges Beispiel liegt in
`fixtures/demo_song/lyrics.json`.

### Aufbau

```
start.sh                 Einrichtung und Start
karaoke/
  api.py                 FastAPI: REST-API, Mediendateien, Frontend
  jobs.py                Warteschlange, ein Worker-Thread, caffeinate
  db.py                  SQLite (Songs, Jobs)
  alignment.py           eigener Text -> Whisper-Zeitstempel
  llm_merge.py           Prompt, JSON-Prüfung, Zusammenführen
  lyrics.py              Datenmodell, Zeilenbildung ohne LLM
  setup_models.py        Modell-Downloads
  demo.py                Beispielsong (Text und synthetische Tonspuren)
  pipeline/
    interfaces.py        Schnittstellen der Modell-Schritte
    runner.py            Ablauf der fünf Schritte
    ffmpeg.py            ffmpeg-Aufrufe
    separate.py          Demucs
    transcribe.py        mlx-whisper
    llm.py               Qwen über mlx-lm
    fake.py              Attrappen für Tests und Entwicklung
  static/                Frontend (HTML, CSS, JavaScript ohne Framework)
scripts/mac_check.py     Prüfliste für den Mac
tests/                   Tests
fixtures/demo_song/      Beispielsong als JSON
```

Daten liegen in `data/karaoke.sqlite3` und `data/songs/<id>/`.

## Entwicklung unter Windows

Die MLX-Pakete sind in `pyproject.toml` auf Apple Silicon beschränkt, alles andere läuft
auch unter Windows. In Phase 1 wurde ohne uv gearbeitet, mit dem vorhandenen Python 3.12:

```powershell
py -3.12 -m venv .venv
```

```powershell
.venv\Scripts\python -m pip install -U pip
```

```powershell
.venv\Scripts\python -m pip install -e . --group dev
```

```powershell
.venv\Scripts\python -m pytest
```

```powershell
.venv\Scripts\python -m karaoke --open
```

Beim ersten Start legt die App den Beispielsong „Bruder Jakob“ an (Volkslied, Tonspuren
synthetisch erzeugt). Damit lässt sich der Player ohne Modelle ansehen. Neue Uploads
scheitern unter Windows im Schritt „Text erkennen“, weil es MLX dort nicht gibt.

Um Upload, Fortschrittsanzeige und Editor trotzdem durchzuspielen, gibt es Attrappen für
die Modell-Schritte (der Text ist dann erfunden):

```powershell
$env:KARAOKE_FAKE_PIPELINE = "1"; .venv\Scripts\python -m karaoke --open
```

Der echte Demucs-Test lädt beim ersten Mal die Gewichte (0,3 GB):

```powershell
.venv\Scripts\python -m karaoke.setup_models
```

```powershell
.venv\Scripts\python -m pytest -m slow
```

## Prüfstand

### Auf Windows ausgeführt und geprüft

- 91 automatische Tests: Alignment, Qwen-Merge mit gemocktem LLM (gültige und ungültige
  Antworten, Zeitstempel unverändert), API, Job-Ablauf (ein Song gleichzeitig, Reihenfolge,
  Neustart nach Abbruch, Fehlerfälle), Datenbank, Einstellungen, Beispielsong.
- ffmpeg aus `imageio-ffmpeg`: Umwandeln nach WAV, Kodieren nach M4A (Windows-Binärdatei).
- Demucs 4.1.0 mit `htdemucs_ft`, **auf der CPU**: echter Lauf, Gewichte im Projektordner,
  Offline-Start, Speicher-Freigabe ohne Fehler. 50 s Audio in etwa 10 s.
- Frontend im Browser: Startseite, Upload mit Fortschritt und Schrittanzeige (mit
  Attrappen), Player (Wortfärbung, Zeilenwechsel, Einzähler, Gesang-Regler, Text-Versatz,
  Speichern der Regler), Editor (Wort ändern, Zeiten setzen, Zeilen verschieben, verbinden,
  teilen, speichern), Neuverarbeitung mit eigenem Text.
- `start.sh`: Syntaxprüfung sowie `--help` und `status`. Zeilenenden LF, ausführbar.

### Nur gegen nachgebaute Pakete geprüft

Die Hüllen um mlx-whisper und mlx-lm sind mit nachgebauten Modulen getestet (richtige
Parameter, Denkmodus aus, Entladen). Die Aufrufe wurden aus dem Quelltext von
mlx-whisper und mlx-lm 0.32.2 abgelesen, aber nie gegen die echten Bibliotheken ausgeführt.

### Auf dem Mac zu prüfen (Phase 2)

`./start.sh check` deckt die Punkte 4 bis 9 ab und misst die Zeiten.

1. `./start.sh` auf einem frischen Mac: uv-Download mit Prüfsumme, `uv sync` (wurde unter
   Windows nie ausgeführt), Python 3.12, alle Pakete. `uv.lock` entsteht dabei und sollte
   danach ins Repository.
2. Wird wirklich nichts außerhalb des Projektordners angelegt (uv, Python, Caches)?
3. Liefert `imageio-ffmpeg` auf macOS eine arm64-Binärdatei mit AAC-Encoder?
4. Modell-Downloads nach `models/` mit Fortschrittsanzeige, danach Offline-Start.
5. **Lädt `mlx-community/Qwen3.8-27B-4bit` mit mlx-lm?** Das Modell wurde mit mlx-vlm
   konvertiert (multimodal, `model_type: qwen3_5`). mlx-lm 0.32.2 hat einen passenden
   Lader, der die Bild-Gewichte verwirft. Das ist nur aus dem Quelltext abgelesen. Falls es
   nicht lädt: ein kleineres Qwen-Modell mit MLX-Version suchen, prüfen und hier nennen.
6. Schaltet `enable_thinking=False` den Denkmodus ab, und liefert Qwen das verlangte JSON?
   Speicherbedarf (erwartet ca. 18 GB) und Geschwindigkeit.
7. Demucs auf `mps`: läuft es, wie schnell, greift die CPU-Ausweichlösung bei Fehlern?
8. mlx-whisper: Wort-Zeitstempel, automatische Spracherkennung, Qualität bei Gesang.
9. Wird der Speicher nach jedem Schritt wirklich frei (MPS und MLX)?
10. **Nutzt die App die GPU auch in einer SSH-Sitzung** und im Hintergrund (`--daemon`)?
11. Komplette Pipeline mit einer echten Audiodatei, Dauer pro Schritt.
12. `./start.sh --daemon`: läuft nach Ende der SSH-Sitzung weiter; `caffeinate` aktiv
    während der Verarbeitung.
13. Player in Safari und Chrome auf dem Mac: Ton, Synchronität, **Vollbild** (ließ sich im
    Vorschaufenster unter Windows nicht auslösen).
14. Zugriff per SSH-Tunnel vom Windows-PC und mit `HOST=0.0.0.0` im Heimnetz.

## Bekannte Grenzen

- Die Stimmtrennung ist nie perfekt; Reste des Gesangs können im Instrumental bleiben.
- Whisper verhört sich bei Gesang häufiger als bei Sprache. Am genauesten wird es mit
  eingefügtem Songtext.
- Sehr lange Dateien belegen im Browser viel Arbeitsspeicher, weil beide Spuren für die
  samplegenaue Synchronität vollständig dekodiert werden (ca. 40 MB pro Minute).
- Die App hat keine Benutzerverwaltung und keinen Passwortschutz.

## Alles entfernen

```bash
./start.sh stop
cd .. && rm -rf karaoke
```
