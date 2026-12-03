# Karaoke

Lokale Karaoke-Web-App für macOS auf Apple Silicon. Du lädst einen Song hoch, die App
entfernt den Gesang, erkennt den Text mit Zeitstempeln und zeigt ihn im Browser
wortgenau synchron zur Instrumentalspur an. Alles läuft auf dem eigenen Mac: kein
Docker, keine Cloud-Dienste.

![Player: der Text läuft wortgenau mit, gesungene Wörter sind eingefärbt](docs/screenshots/player.png)

![Startseite: Upload per Datei oder YouTube-Link, Verarbeitung in Schritten, Bibliothek](docs/screenshots/startseite.png)

> **Stand: auf einem MacBook Air M3 mit 24 GB RAM geprüft** (Dezember 2026, macOS 27).
> Einrichtung, alle Modell-Schritte, GPU-Nutzung und Hintergrundbetrieb sind dort gelaufen.
> Einzelheiten und offene Punkte stehen unter [Prüfstand](#prüfstand).

## Schnellstart auf dem Mac

Im Terminal:

```bash
curl -L https://github.com/darkprotocol/MacOS-Karaoke/archive/refs/heads/main.tar.gz | tar xz
cd MacOS-Karaoke-main
./start.sh
```

Mehr ist nicht nötig. Es muss vorher nichts installiert sein: kein Homebrew, kein Python,
kein ffmpeg, kein Ollama, auch keine Xcode-Werkzeuge. Der erste Start braucht Internet
und lädt rund 15 GB:

| Was | Wohin | Größe |
|---|---|---|
| uv (eine Datei, mit Prüfsumme geprüft) | `.tools/` | ca. 15 MB |
| Python 3.12 und alle Pakete, inklusive ffmpeg als Paket | `.tools/`, `.venv/` | 2,7 GB |
| Demucs `htdemucs_ft` | `models/` | 0,3 GB |
| Whisper `mlx-community/whisper-large-v3-turbo` | `models/` | 1,6 GB |
| Qwen `mlx-community/Qwen3.5-9B-8bit` | `models/` | 10,5 GB |

Danach öffnet sich <http://localhost:8080>. Spätere Starts brauchen kein Internet mehr.

Nichts außerhalb des Projektordners wird verändert. **Ordner löschen = alles weg.**

### Befehle

| Befehl | Wirkung |
|---|---|
| `./start.sh` | einrichten (falls nötig) und im Vordergrund starten, Browser öffnen |
| `./start.sh --daemon` | im Hintergrund starten; das Terminal kann danach geschlossen werden |
| `./start.sh stop` | Hintergrund-Instanz beenden |
| `./start.sh open` | im Hintergrund starten (falls nötig) und im Browser öffnen |
| `./start.sh desktop` | Programm „Karaoke“ auf dem Schreibtisch anlegen |
| `./start.sh status` | läuft die App? |
| `./start.sh logs` | Protokoll mitlesen (`data/logs/server.log`) |
| `./start.sh setup` | nur einrichten, nicht starten |
| `./start.sh check` | Prüfliste für den Mac ausführen (GPU, Modelle, Zeiten) |
| `./start.sh update-ytdlp` | yt-dlp aktualisieren, wenn YouTube-Links nicht mehr laden |
| `./start.sh test` | Tests ausführen |

### Start per Doppelklick

```bash
./start.sh desktop
```

legt das Programm **Karaoke** auf dem Schreibtisch an. Ein Doppelklick startet den Server
(falls er nicht läuft) und öffnet die App im Browser.

- Solange das Symbol im Dock steht, läuft Karaoke. Ein Klick darauf öffnet den Browser erneut.
- „Beenden“ (Rechtsklick im Dock oder ⌘Q) stoppt auch den Server.
- Wird der Server anderswo gestoppt (`./start.sh stop`), schließt sich das Programm selbst.

Das Programm ist ein kleines AppleScript, erzeugt mit dem macOS-eigenen `osacompile`. Es
bleibt absichtlich geöffnet: macOS beendet sonst alles, was ein Programm gestartet hat,
kurz nach dessen Ende. Es liegt als Einziges außerhalb des Projektordners und zeigt auf
dessen Pfad. Wer den Projektordner verschiebt, ruft `./start.sh desktop` erneut auf; beim
Aufräumen muss `Karaoke.app` vom Schreibtisch von Hand gelöscht werden.

Den allerersten Start mit den großen Downloads besser im Terminal ausführen (`./start.sh`),
dort sieht man den Fortschritt.

## Bedienung

**Hochladen.** Auf der Startseite eine Datei wählen (mp3, wav, flac, m4a) oder einen
YouTube-Link einfügen (siehe unten). Optional Titel,
Interpret und Sprache angeben. Die Sprache wird sonst automatisch erkannt. Die Verarbeitung
läuft im Hintergrund, immer nur ein Song gleichzeitig; weitere Uploads warten in der
Schlange. Jeder Schritt zeigt Status, Fortschritt und Dauer.

**Songtext automatisch suchen.** Ist auf der Startseite „Songtext online suchen (LRCLIB)“
angekreuzt, fragt die App die freie Datenbank [LRCLIB](https://lrclib.net) nach dem Text.
Gesucht wird mit Titel, Interpret und Songlänge; Zusätze wie „(Official Video)“ werden
vorher entfernt, und „Interpret - Titel“ im Titel wird erkannt.

- **Treffer:** Der Text ersetzt die eigene Texterkennung und wird auf die Aufnahme
  ausgerichtet. Whisper läuft weiterhin, aber nur noch für die Zeiten; Qwen entfällt.
- **Treffer mit Zeilenzeiten:** Sie dienen als Anker, damit jede Zeile zur richtigen
  Zeit erscheint, auch wo Whisper nichts erkannt hat.
- **Kein Treffer** oder ein Text, der nicht zur Aufnahme passt (unter 25 % der Wörter
  wiedergefunden): Es bleibt bei der eigenen Erkennung mit Whisper und Qwen.

Ob und was gefunden wurde, steht im Schritt „Text aufbereiten“. Die Suche lässt sich pro
Song abwählen, im Editor unter „Neu verarbeiten“ nachholen und mit `LYRICS_LOOKUP=0` ganz
abschalten. Übertragen werden nur Titel, Interpret und Songlänge. Songtexte sind
urheberrechtlich geschützt; sie bleiben in der eigenen Bibliothek unter `data/`.

**Eigenen Songtext einfügen (optional).** Wenn du den richtigen Text beim Hochladen
einfügst, übernimmt die App dessen Wortlaut und Zeilenumbrüche und richtet ihn nur noch
zeitlich an der Aufnahme aus. Qwen wird dann nicht gebraucht. Abschnittsmarken wie
`[Chorus]` oder `Strophe 2:` werden ignoriert.

**YouTube-Link.** Statt einer Datei kann man auf der Startseite einen Link zu einem
einzelnen YouTube-Video einfügen. Die App lädt dann nur dessen Tonspur (mit `yt-dlp`),
übernimmt Titel und Kanal als Titel und Interpret, sofern nichts eingetragen wurde, und
verarbeitet sie wie eine hochgeladene Datei. Playlists, Livestreams und Videos über
20 Minuten (`MAX_DOWNLOAD_MINUTES`) werden abgelehnt, ebenso Links zu anderen Seiten.

- Neben der Songtext-Suche ist das die einzige Funktion, die zur Laufzeit einen fremden
  Dienst anspricht. Beide sind abwählbar; alles andere läuft ohne Internet.
- Bitte nur Inhalte laden, die man laden darf (eigene Videos, freie Lizenzen, mit
  Erlaubnis). Die Nutzungsbedingungen von YouTube und das Urheberrecht gelten unabhängig
  von dieser App.
- YouTube ändert sich häufig. Wenn Links plötzlich nicht mehr laden, hilft meist
  `./start.sh update-ytdlp` und danach ein Neustart der App.

**Player.** Spielt das Instrumental, zeigt die aktuelle und die nächste Zeile und färbt
die Wörter beim Singen ein. Vor einem Einsatz nach längerer Pause läuft ein Einzähler.

| Bedienelement | Funktion |
|---|---|
| Lautstärke | Gesamtlautstärke der Wiedergabe (0 bis 100 %) |
| Original-Gesang | mischt den isolierten Gesang dazu (0 bis 100 %) |
| Text-Versatz | verschiebt den Text um bis zu ±2 s; positiv = Text später |
| Vollbild | Knopf, Taste `F` oder Doppelklick auf den Text |
| Tasten | Leertaste Start/Pause, `←`/`→` 5 s springen, `↑`/`↓` Lautstärke |

Original-Gesang und Text-Versatz werden pro Song gespeichert. Die Lautstärke gilt für
alle Songs und wird im Browser gemerkt.

**Editor.** Wort anklicken, um Text, Start und Ende zu ändern. „Start = jetzt“ und
„Ende = jetzt“ übernehmen die Abspielposition. Pro Zeile: um 0,1 s verschieben, an die
Abspielposition setzen, mit der nächsten verbinden, löschen. Zeilen lassen sich an jedem
Wort teilen, Wörter einfügen und löschen. Unter „Neu verarbeiten“ kannst du nachträglich
einen Text einfügen, die Sprache ändern oder alles neu rechnen lassen. Vorhandene
Zwischenergebnisse werden wiederverwendet: Nur den Text neu auszurichten dauert Sekunden.

## Im Hintergrund und im Heimnetz

**Im Hintergrund.** Ohne offenes Terminal läuft die App so:

```bash
./start.sh --daemon
./start.sh status
./start.sh logs
./start.sh stop
```

Während ein Song verarbeitet wird, hält die App den Mac mit dem macOS-eigenen
`caffeinate` wach. Zwischen den Songs darf er schlafen; dann ist die App aber nicht
erreichbar. Bei zugeklapptem Deckel ohne Netzteil schläft ein MacBook trotzdem.

**Im Heimnetz.** Normalerweise ist die App nur auf dem Mac selbst unter
<http://localhost:8080> erreichbar. Soll ein anderes Gerät im Heimnetz zugreifen, etwa
ein Tablet oder Fernseher für die Textanzeige: in `.env` den Wert `HOST=0.0.0.0` setzen
und neu starten. Die App ist dann unter `http://<IP-des-Mac>:8080` erreichbar. Sie hat
keinen Passwortschutz, also nur im eigenen Heimnetz verwenden. macOS fragt beim ersten
Start eventuell, ob eingehende Verbindungen erlaubt sind.

## Einstellungen

`.env.example` nach `.env` kopieren und anpassen. Die wichtigsten Werte:

| Variable | Standard | Bedeutung |
|---|---|---|
| `HOST` | `127.0.0.1` | `0.0.0.0` für Zugriff im Heimnetz |
| `PORT` | `8080` | Port der Web-App |
| `LLM_MODEL` | `mlx-community/Qwen3.5-9B-8bit` | Sprachmodell (MLX-Format von Hugging Face) |
| `LLM_ENABLED` | `1` | `0` = ohne Sprachmodell, Text bleibt unkorrigiert |
| `WHISPER_MODEL` | `mlx-community/whisper-large-v3-turbo` | Texterkennung |
| `DEMUCS_MODEL` | `htdemucs_ft` | Stimmtrennung |
| `DEMUCS_DEVICE` | `auto` | `auto` (mps, sonst cpu), `mps` oder `cpu` |
| `MAX_UPLOAD_MB` | `500` | größte erlaubte Datei |
| `MAX_DOWNLOAD_MINUTES` | `20` | längstes Video, das per YouTube-Link geladen wird |
| `LYRICS_LOOKUP` | `1` | `0` = Songtexte nie online suchen |

Nach einer Änderung an einem Modellnamen lädt `./start.sh` das neue Modell beim nächsten
Start.

**Zum Sprachmodell.** Geplant war `mlx-community/Qwen3.8-27B-4bit` (16,1 GB). Das Zielgerät
hat aber 24 GB statt 36 GB RAM, dafür ist es zu groß. Standard ist deshalb
`mlx-community/Qwen3.5-9B-8bit` (10,5 GB, Spitzenbedarf gemessen 10,0 GB), das größte
Qwen-Modell unterhalb der 27B-Klasse mit MLX-Fassung. Auf einem Mac mit 36 GB oder mehr
kann man das 27B-Modell in `.env` eintragen; es wurde hier **nicht** ausgeführt.

## So arbeitet die Pipeline

| Schritt | Werkzeug | Ergebnis |
|---|---|---|
| 0. Herunterladen (nur bei Link) | yt-dlp, JavaScript-Laufzeit aus dem Paket `deno` | Tonspur als `source.webm` oder `source.m4a` |
| 1. Umwandeln | ffmpeg (aus dem Paket `imageio-ffmpeg`) | WAV, 44,1 kHz, Stereo |
| 2. Gesang trennen | Demucs `htdemucs_ft` auf `mps`, sonst CPU | `vocals.m4a`, `instrumental.m4a` |
| 3. Text erkennen | mlx-whisper, `word_timestamps=True`, nur in den gesungenen Abschnitten | `transcript.json` |
| 4. Text aufbereiten | Alignment eines eingefügten oder online gefundenen Textes, sonst Qwen über mlx-lm im selben Prozess | Zeilen |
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

Als Sicherheitsnetz teilt die App danach jede Zeile, die über eine Gesangspause von
mindestens 1,0 s reicht oder mehr als 10 Wörter hat. Auch dabei ändern sich weder Text
noch Zeiten.

**Eigener oder gefundener Text.** Der Text wird mit einem Sequenz-Alignment (dynamische
Programmierung) auf die Whisper-Wörter abgebildet. Es sucht die Zuordnung mit den meisten
Treffern über den ganzen Song und bevorzugt zusammenhängende Wortfolgen.
`difflib.SequenceMatcher` reicht dafür nicht: Es verankert zuerst den längsten gleichen
Block und ordnet bei wiederholten Refrains gern den falschen zu (im Test lag ein Refrain
dadurch 64 s zu spät). Gleiche Wörter übernehmen den Zeitstempel direkt, verhörte Stellen
teilen sich die Zeit der Fehlerkennung, fehlende Wörter werden zwischen den Nachbarn
eingepasst. Wo Whisper wenig erkannt hat, ist das Ergebnis eine Schätzung; dafür gibt es
den Editor.

Liegen Zeilenzeiten aus LRCLIB vor, wird zuerst der Versatz zwischen diesen Zeiten und
der Aufnahme bestimmt. Danach gilt: Eine gut erkannte Zeile behält ihre Zeiten aus der
Aufnahme, eine schlecht oder gar nicht erkannte wird in ihr Zeitfenster gesetzt und folgt
dort dem hörbaren Gesang. Passen die Zeiten gar nicht zur Aufnahme, bleiben sie unbenutzt.

**Damit die Anzeige nicht hängt.** Bleibt der Text beim Singen stehen, liegt das fast immer
an den Zeitstempeln und nicht am Player. Dagegen arbeitet die Pipeline an mehreren Stellen:

- Aus der isolierten Gesangsspur wird ermittelt, wo überhaupt gesungen wird. Whisper
  bekommt nur diese Abschnitte. In langen stillen Passagen verliert es sonst den Faden
  und gibt später Dutzende Wörter auf einmal aus.
- Bleibt danach mehr als 15 % des Gesangs ohne Wort, läuft ein zweiter Durchlauf mit
  anderen Einstellungen. Es zählt das Ergebnis mit weniger Lücken.
- Wortschwälle von mehr als 7 Wörtern pro Sekunde werden entfernt; so schnell singt niemand.
- Whisper schlägt die Stille vor einem Einsatz gern dem ersten Wort zu. Start und Ende
  jedes Wortes werden deshalb an den hörbaren Gesang herangerückt.
- Beim Ausrichten eines eingefügten Textes wird kein Wort über eine Pause gestreckt, und
  versprengte Wörter einer Zeile rücken zu den übrigen.

Der Player selbst überbrückt Aussetzer des Browsers: Steht die Uhr der Tonausgabe kurz
still oder liefert der Browser keine Bilder, läuft die Anzeige über die Systemuhr weiter.
Solche Aussetzer werden mit Messwerten in `data/logs/server.log` vermerkt (Zeilen mit
„Meldung von player“).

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

`source` ist `whisper+llm`, `whisper` (ohne LLM), `user_lyrics` (eigener Text), `lrclib`
(online gefundener Text) oder `demo`.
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
  timing.py              Wortzeiten an der Gesangsspur ausrichten
  setup_models.py        Modell-Downloads
  demo.py                Beispielsong (Text und synthetische Tonspuren)
  pipeline/
    interfaces.py        Schnittstellen der Modell-Schritte
    runner.py            Ablauf der fünf Schritte
    ffmpeg.py            ffmpeg-Aufrufe
    download.py          YouTube-Link mit yt-dlp
    lyrics_lookup.py     Songtext-Suche bei LRCLIB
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

## Entwicklung

```bash
./start.sh test             # alle Tests; die Modell-Schritte sind dabei durch Attrappen ersetzt
./start.sh test -m slow     # nur der echte Demucs-Lauf (braucht die Modelle)
```

Beim ersten Start legt die App den Beispielsong „Bruder Jakob“ an (Volkslied, Tonspuren
synthetisch erzeugt). Damit lässt sich der Player ohne eigenen Song ansehen.

Um Upload, Fortschrittsanzeige und Editor ohne Rechenzeit durchzuspielen, gibt es
Attrappen für alle Modell-Schritte (der Text ist dann erfunden). Sie laufen neben der
echten App auf einem eigenen Port und mit eigenem Datenordner:

```bash
KARAOKE_FAKE_PIPELINE=1 PORT=8081 DATA_DIR=data-fake .venv/bin/python -m karaoke --open
```

Die MLX-Pakete sind in `pyproject.toml` auf Apple Silicon beschränkt. Tests und
Attrappen laufen deshalb auch auf anderen Systemen.

## Prüfstand

### Auf dem Mac ausgeführt (MacBook Air M3, 24 GB, macOS 27)

| Punkt | Ergebnis |
|---|---|
| `./start.sh` auf frischem Mac | uv 0.13.12 mit Prüfsumme, Python 3.12.16, 95 Pakete; `uv.lock` liegt im Repository |
| Nichts außerhalb des Projektordners | bestätigt: kein `~/.cache`, `~/.local`, `~/.config`; nur übliche macOS-Systemaktivität |
| ffmpeg | arm64-Binärdatei aus `imageio-ffmpeg`, MP3 lesen und AAC schreiben funktioniert |
| Modell-Downloads | nach `models/`, mit Fortschritt; danach startet die App im Offline-Modus |
| GPU | torch: `mps` verfügbar und rechnet; MLX: `Device(gpu, 0)` |
| Demucs `htdemucs_ft` | läuft auf `mps` |
| mlx-whisper | Wort-Zeitstempel und automatische Spracherkennung funktionieren |
| Qwen über mlx-lm | `Qwen3.5-9B-8bit` lädt in 4,8 s, Denkmodus aus, gültiges JSON, Spitze 10,0 GB, nach dem Entladen 0 GB |
| Hintergrundbetrieb | `--daemon` läuft unabhängig vom startenden Terminal weiter (Elternprozess 1) und nutzt weiter die GPU |
| `caffeinate` | läuft genau während der Verarbeitung, danach nicht mehr |
| Zugriff | mit `HOST=0.0.0.0` von einem anderen Gerät im Heimnetz erreichbar; mit `127.0.0.1` nicht |
| Tests | alle 184 Tests bestanden, der echte Demucs-Test auf `mps` |
| Songtext-Suche | in einer Bibliothek mit sieben Songs fünf Treffer, vier davon mit Zeilenzeiten; 75 bis 97 % der gefundenen Wörter wurden in der Aufnahme wiedergefunden; der Schritt dauert unter 1 s statt rund 30 s mit Qwen |
| Sequenz-Alignment | gegenüber `difflib` stieg bei einem Song mit wiederholtem Refrain der Anteil wiedergefundener Wörter von 44 auf 75 %, bei einem mit eingefügtem Text von 50 auf 61 % |
| Zeitstempel | an sieben Songs nachgemessen: kein Wort beginnt mehr in der Stille vor dem Einsatz; bei einem Song mit Aussetzern sank der Gesang ohne zugeordnetes Wort von 43 s auf 4 s, bei einem Song mit eingefügtem Text das längste Wort von 32 s auf 1,7 s |
| YouTube-Link | frei lizenziertes Video (10:35 min) über die App geladen und verarbeitet; yt-dlp und deno liegen im Projektordner, nichts außerhalb |
| Player und Editor | in Chromium mit echten Songs und dem Beispielsong: Wortfärbung, Einzähler, Pause, Doppelklick, Lautstärke, Gesang-Regler, Text-Versatz, Bearbeiten und Speichern |
| Programm auf dem Schreibtisch | über LaunchServices gestartet (wie Doppelklick): Server startet und läuft weiter, erneuter Start lässt ihn unangetastet, Programm schließt sich nach `./start.sh stop` |

### Gemessene Zeiten

Ein Pop-Song von 3:53 min (MP3), komplette Pipeline im Hintergrunddienst, Akkubetrieb:

| Schritt | Dauer | Anmerkung |
|---|---|---|
| Umwandeln | 0,2 s | |
| Gesang trennen | 22,7 s | Demucs auf `mps`, etwa 10-fache Echtzeit |
| Text erkennen | 21,5 s | inklusive Modell laden und Spracherkennung; 231 Wörter |
| Text aufbereiten | 27,7 s | Qwen, 2 Abschnitte, inklusive Modell laden |
| Speichern | 0,0 s | |
| **Gesamt** | **72 s** | |

Nur den Text neu aufbereiten (ohne Stimmtrennung und Whisper): 28 s.

Ein Video von 10:35 min per YouTube-Link: Herunterladen 2 s, Umwandeln 1 s, Gesang trennen
61 s, Text erkennen 61 s, Text aufbereiten 15 s, zusammen 140 s.

### Beobachtungen aus dem echten Lauf

- Qwen3.5-9B hat an diesem Song kein Wort geändert und beide Abschnitte gültig beantwortet.
  An einer kurzen deutschen Sprachprobe hat es dagegen ein Wort falsch „korrigiert“.
  Die Korrekturqualität des kleineren Modells ist also durchwachsen; mit eingefügtem
  Songtext umgeht man das.
- Ohne Nachbearbeitung bildete das Modell Zeilen mit bis zu 14 Wörtern über Pausen hinweg.
  Seit der Zeilenteilung an Pausen sind es höchstens 9 Wörter pro Zeile.
- uv meldet auf einem Mac ohne Xcode-Werkzeuge „Failed to patch the install name“ für
  Python. Das betrifft nur das Bauen nativer Erweiterungen; hier werden nur fertige Pakete
  installiert, alle Schritte laufen.
- Auf einem Mac ohne Xcode-Werkzeuge gibt es kein `git`. Der Schnellstart lädt das
  Projekt deshalb als Archiv statt mit `git clone`.

### Noch nicht geprüft

- Das Schreibtisch-Programm per echtem Doppelklick im Finder sowie „Beenden“ über Dock
  oder ⌘Q. Geprüft wurde der Start über den Befehl `open` im Terminal.
- `mlx-community/Qwen3.8-27B-4bit`: nie geladen, auf 24 GB zu groß.
- **Vollbild** und die Wiedergabe in Safari. Der Player wurde in Chromium geprüft; dort
  ließ sich Vollbild im automatisierten Test nicht auslösen.
- Erkennungsqualität über viele Songs und Sprachen. Gelaufen sind sieben Songs; bei
  einzelnen bleiben Stellen, an denen Whisper Text verschluckt (Wörter von mehreren
  Sekunden Dauer). Dort hilft nur der Editor oder ein eingefügter Songtext.
- Verhalten bei zugeklapptem Deckel und über Nacht. Nach einem Neustart des Mac startet
  die App nicht von selbst; `./start.sh --daemon` muss erneut aufgerufen werden.
- Stücke über rund 10 Minuten (Speicherbedarf von Demucs auf `mps`); bis 10:35 min lief es.
- YouTube-Links mit Altersbeschränkung, Anmeldepflicht oder regionaler Sperre.

## Bekannte Grenzen

- Bei Aufnahmen ohne Gesang erfindet Whisper mitunter Wörter. Im Test mit einem Film ohne
  Gesang kamen 43 „erkannte“ Wörter heraus.
- Die Stimmtrennung ist nie perfekt; Reste des Gesangs können im Instrumental bleiben.
- Whisper verhört sich bei Gesang häufiger als bei Sprache. Am genauesten wird es mit
  eingefügtem Songtext.
- Sehr lange Dateien belegen im Browser viel Arbeitsspeicher, weil beide Spuren für die
  samplegenaue Synchronität vollständig dekodiert werden (ca. 40 MB pro Minute).
- Die App hat keine Benutzerverwaltung und keinen Passwortschutz.

## Lizenz

Der Code dieses Projekts steht unter der [MIT-Lizenz](LICENSE).

Die Modelle und Bibliotheken, die `./start.sh` nachlädt, gehören nicht zum Repository und
haben eigene Lizenzen, unter anderem Demucs (MIT), Whisper (MIT), Qwen (Apache 2.0),
yt-dlp (Unlicense) und ffmpeg (GPL/LGPL, als Programm aus dem Paket `imageio-ffmpeg`).

## Alles entfernen

```bash
./start.sh stop
cd .. && rm -rf karaoke
rm -rf ~/Desktop/Karaoke.app   # nur falls mit ./start.sh desktop angelegt
```
