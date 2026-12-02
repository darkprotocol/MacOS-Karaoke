#!/usr/bin/env bash
# Karaoke: richtet alles im Projektordner ein und startet die App.
#
#   ./start.sh            einrichten (falls noetig) und im Vordergrund starten
#   ./start.sh --daemon   im Hintergrund starten (das Terminal kann danach geschlossen werden)
#   ./start.sh stop       Hintergrund-Instanz beenden
#   ./start.sh open       im Hintergrund starten (falls noetig) und im Browser oeffnen
#   ./start.sh desktop    Programm "Karaoke" auf dem Schreibtisch anlegen (macOS)
#   ./start.sh status     laeuft die App?
#   ./start.sh logs       Protokoll der Hintergrund-Instanz mitlesen
#   ./start.sh setup      nur einrichten (uv, Python, Pakete, Modelle), nicht starten
#   ./start.sh check      Pruefliste fuer den Mac ausfuehren (GPU, Modelle, Zeiten)
#   ./start.sh update-ytdlp   yt-dlp aktualisieren (wenn YouTube-Links nicht mehr laden)
#   ./start.sh test       Tests ausfuehren
#
# Nichts ausserhalb dieses Ordners wird veraendert:
#   .tools/   uv, Python und Download-Caches
#   .venv/    Python-Pakete
#   models/   Modelle
#   data/     Songs, Datenbank, Protokolle
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

TOOLS="$ROOT/.tools"
VENV="$ROOT/.venv"
UV="$TOOLS/uv"
PY="$VENV/bin/python"
UV_VERSION="${UV_VERSION:-0.13.12}"
PID_FILE="$ROOT/data/server.pid"
LOG_FILE="$ROOT/data/logs/server.log"

# --- alles im Projektordner halten -------------------------------------------
export UV_CACHE_DIR="$TOOLS/uv-cache"
export UV_PYTHON_INSTALL_DIR="$TOOLS/python"
export UV_PYTHON_BIN_DIR="$TOOLS/bin"
export UV_PYTHON_INSTALL_BIN=0
export UV_PROJECT_ENVIRONMENT="$VENV"
export UV_MANAGED_PYTHON=1
# Kein UV_NO_CONFIG: damit wuerde uv auch .python-version und [tool.uv] uebergehen.
export UV_PYTHON="$(cat "$ROOT/.python-version")"
export HF_HOME="$ROOT/models/hf-cache"
export TORCH_HOME="$ROOT/models/torch"
export XDG_CACHE_HOME="$TOOLS/cache"
export DENO_DIR="$TOOLS/cache/deno"
export DENO_NO_UPDATE_CHECK=1
export HF_HUB_DISABLE_TELEMETRY=1
export PYTORCH_ENABLE_MPS_FALLBACK=1
export PYTHONUNBUFFERED=1
mkdir -p "$ROOT/data/tmp" "$ROOT/data/logs"
export TMPDIR="$ROOT/data/tmp"

say_step() { printf '\n==> %s\n' "$1"; }
fail() { printf 'Fehler: %s\n' "$1" >&2; exit 1; }

sha256_of() {
  if command -v shasum >/dev/null 2>&1; then shasum -a 256 "$@" | awk '{print $1}'
  else sha256sum "$@" | awk '{print $1}'
  fi
}

# Liest einen Wert aus .env (nur fuer die Anzeige der Adresse; die App liest .env selbst).
env_value() {
  local key="$1" default="$2" value=""
  if [ -f "$ROOT/.env" ]; then
    value="$(grep -E "^[[:space:]]*(export[[:space:]]+)?$key[[:space:]]*=" "$ROOT/.env" | tail -n 1 \
      | sed -E "s/^[^=]*=[[:space:]]*//; s/[[:space:]]+#.*$//; s/^[\"']//; s/[\"'][[:space:]]*$//; s/[[:space:]]*$//" || true)"
  fi
  printf '%s' "${value:-$default}"
}

ensure_uv() {
  [ -x "$UV" ] && return 0
  local target
  case "$(uname -s)-$(uname -m)" in
    Darwin-arm64)   target="aarch64-apple-darwin" ;;
    Darwin-x86_64)  fail "Intel-Macs werden nicht unterstuetzt (MLX braucht Apple Silicon)." ;;
    Linux-x86_64)   target="x86_64-unknown-linux-gnu" ;;
    Linux-aarch64)  target="aarch64-unknown-linux-gnu" ;;
    *) fail "Nicht unterstuetztes System: $(uname -s) $(uname -m)" ;;
  esac
  local url="https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-$target.tar.gz"
  say_step "Lade uv $UV_VERSION nach .tools/"
  mkdir -p "$TOOLS"
  curl -fL --progress-bar "$url" -o "$TOOLS/uv.tar.gz" || fail "uv konnte nicht geladen werden ($url)."
  local expected actual
  expected="$(curl -fsSL "$url.sha256" | awk '{print $1}')" || fail "Pruefsumme von uv nicht abrufbar."
  actual="$(sha256_of "$TOOLS/uv.tar.gz")"
  if [ "$expected" != "$actual" ]; then
    rm -f "$TOOLS/uv.tar.gz"
    fail "Pruefsumme von uv stimmt nicht (erwartet $expected, erhalten $actual)."
  fi
  tar -xzf "$TOOLS/uv.tar.gz" -C "$TOOLS" --strip-components=1
  rm -f "$TOOLS/uv.tar.gz"
  [ -x "$UV" ] || fail "uv wurde nicht korrekt entpackt."
}

sync_env() {
  # uv sync nur ausfuehren, wenn sich die Abhaengigkeiten geaendert haben.
  # So startet die App spaeter auch ohne Internet.
  local stamp="$VENV/.karaoke-sync" want
  want="$(cat pyproject.toml .python-version | sha256_of)"
  if [ -x "$PY" ] && [ -f "$stamp" ] && [ "$(cat "$stamp")" = "$want" ]; then
    return 0
  fi
  say_step "Installiere Python und Pakete nach .venv/ (beim ersten Mal einige Minuten)"
  "$UV" sync
  printf '%s' "$want" > "$stamp"
}

setup() {
  if [ "$(uname -s)-$(uname -m)" != "Darwin-arm64" ]; then
    echo "Hinweis: Dies ist kein Mac mit Apple Silicon. Whisper und Qwen (MLX) laufen hier nicht."
  fi
  ensure_uv
  sync_env
  say_step "Pruefe Modelle in models/"
  "$PY" -m karaoke.setup_models
}

is_running() {
  [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null
}

show_address() {
  local port host
  port="$(env_value PORT 8080)"
  host="$(env_value HOST 127.0.0.1)"
  echo "Adresse auf diesem Mac:  http://localhost:$port"
  if [ -n "${SSH_CONNECTION:-}" ]; then
    echo "Vom anderen Rechner aus: ssh -L $port:localhost:$port <benutzer>@<mac>  und dann http://localhost:$port"
  fi
  if [ "$host" = "0.0.0.0" ]; then
    echo "Im Heimnetz erreichbar unter http://<IP-des-Mac>:$port (HOST=0.0.0.0, ohne Passwortschutz)."
  fi
}

start_daemon() {
  say_step "Starte im Hintergrund"
  # nohup + eigene Ein-/Ausgabe: der Prozess ueberlebt das Schliessen des Terminals.
  nohup "$PY" -m karaoke >> "$LOG_FILE" 2>&1 < /dev/null &
  echo $! > "$PID_FILE"
  local port
  port="$(env_value PORT 8080)"
  for _ in $(seq 1 60); do
    if curl -fs "http://127.0.0.1:$port/api/status" >/dev/null 2>&1; then
      echo "Die App laeuft (PID $(cat "$PID_FILE")). Protokoll: data/logs/server.log"
      show_address
      return 0
    fi
    is_running || break
    sleep 1
  done
  echo "Die App ist nicht gestartet. Letzte Zeilen aus dem Protokoll:" >&2
  tail -n 30 "$LOG_FILE" >&2 || true
  return 1
}

# Legt "Karaoke.app" auf dem Schreibtisch an.
#
# Die App ist ein kleines AppleScript-Programm, das geoeffnet bleibt, solange der
# Server laeuft: Doppelklick startet Karaoke und oeffnet den Browser, ein weiterer
# Klick oeffnet den Browser erneut, "Beenden" stoppt den Server.
#
# Warum kein Startskript, das sich gleich wieder beendet? macOS rechnet alle Prozesse
# dem Programm zu, das sie gestartet hat, und beendet sie zusammen mit ihm.
#
# Die App liegt als Einziges ausserhalb des Projektordners und zeigt auf diesen
# Ordner. Beim Aufraeumen muss sie von Hand geloescht werden.
make_desktop_app() {
  [ "$(uname -s)" = "Darwin" ] || fail "Das Programmsymbol gibt es nur unter macOS."
  command -v osacompile >/dev/null 2>&1 || fail "osacompile wurde nicht gefunden."
  local app="$HOME/Desktop/Karaoke.app" source="$ROOT/data/tmp/karaoke-launcher.applescript" escaped
  # Fuer AppleScript maskieren: erst Backslash, dann Anfuehrungszeichen
  escaped="${ROOT//\\/\\\\}"
  escaped="${escaped//\"/\\\"}"
  cat > "$source" <<APPLESCRIPT
property projectDir : "$escaped"

on shellCommand(action)
	return quoted form of (projectDir & "/start.sh") & " " & action & " >> " & quoted form of (projectDir & "/data/logs/launcher.log") & " 2>&1"
end shellCommand

on openKaraoke()
	try
		do shell script shellCommand("open")
	on error
		display alert "Karaoke konnte nicht starten" message "Einzelheiten stehen in " & projectDir & "/data/logs/launcher.log"
	end try
end openKaraoke

on run
	openKaraoke()
end run

on reopen
	openKaraoke()
end reopen

on idle
	-- Wurde der Server anderswo beendet, schliesst sich auch dieses Programm.
	try
		do shell script quoted form of (projectDir & "/start.sh") & " running"
	on error
		quit
	end try
	return 20
end idle

on quit
	try
		do shell script shellCommand("stop")
	end try
	continue quit
end quit
APPLESCRIPT
  rm -rf "$app"
  osacompile -s -o "$app" "$source"
  rm -f "$source"
  echo "Angelegt: $app"
  echo "Doppelklick startet Karaoke und oeffnet http://localhost:$(env_value PORT 8080)."
  echo "Solange das Symbol im Dock steht, laeuft Karaoke. Beenden stoppt es."
}

command="${1:-start}"
case "$command" in
  start)
    is_running && fail "Die App laeuft bereits im Hintergrund (PID $(cat "$PID_FILE")). Beenden mit ./start.sh stop"
    setup
    show_address
    if [ -n "${SSH_CONNECTION:-}" ]; then
      echo "SSH-Sitzung erkannt: Der Browser wird nicht geoeffnet. Fuer Dauerbetrieb: ./start.sh --daemon"
      exec "$PY" -m karaoke
    fi
    exec "$PY" -m karaoke --open
    ;;

  --daemon|daemon)
    is_running && fail "Die App laeuft bereits (PID $(cat "$PID_FILE"))."
    setup
    start_daemon
    ;;

  open)
    # Starten, falls noetig, und im Browser oeffnen (nutzt auch das Schreibtisch-Symbol).
    if ! is_running; then
      setup
      start_daemon
    fi
    if [ -z "${KARAOKE_NO_BROWSER:-}" ]; then
      open "http://localhost:$(env_value PORT 8080)"
    fi
    ;;

  running)
    # Intern fuer das Schreibtisch-Symbol: Rueckgabewert 0, wenn der Server laeuft.
    is_running
    ;;

  desktop)
    make_desktop_app
    ;;

  stop)
    if is_running; then
      pid="$(cat "$PID_FILE")"
      kill "$pid"
      for _ in $(seq 1 20); do kill -0 "$pid" 2>/dev/null || break; sleep 0.5; done
      kill -0 "$pid" 2>/dev/null && kill -9 "$pid"
      echo "Beendet (PID $pid)."
    else
      echo "Die App laeuft nicht im Hintergrund."
    fi
    rm -f "$PID_FILE"
    ;;

  status)
    if is_running; then
      echo "Die App laeuft im Hintergrund (PID $(cat "$PID_FILE"))."
      show_address
    else
      echo "Die App laeuft nicht im Hintergrund."
    fi
    ;;

  logs)
    exec tail -n 100 -f "$LOG_FILE"
    ;;

  setup)
    setup
    echo "Einrichtung abgeschlossen. Start mit ./start.sh"
    ;;

  check)
    setup
    shift
    exec "$PY" scripts/mac_check.py "$@"
    ;;

  update-ytdlp)
    # YouTube aendert sich oft; dann hilft meist eine neuere yt-dlp-Version.
    ensure_uv
    say_step "Aktualisiere yt-dlp"
    "$UV" lock --upgrade-package yt-dlp --upgrade-package yt-dlp-ejs
    "$UV" sync
    cat pyproject.toml .python-version | sha256_of > "$VENV/.karaoke-sync"
    "$PY" -c 'import yt_dlp.version as v; print("yt-dlp", v.__version__)'
    echo "Fertig. Bei laufender App: ./start.sh stop und neu starten."
    ;;

  test)
    ensure_uv
    sync_env
    shift
    exec "$PY" -m pytest "$@"
    ;;

  -h|--help|help)
    sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'
    ;;

  *)
    fail "Unbekannter Befehl: $command (Hilfe: ./start.sh --help)"
    ;;
esac
