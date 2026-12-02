// Spielt Instrumental und Gesang samplegenau synchron ueber die Web Audio API.
// Beide Spuren werden komplett dekodiert; dadurch gibt es kein Auseinanderlaufen
// und eine exakte Zeitbasis fuer die Wortmarkierung.

export class AudioEngine {
  constructor() {
    this.ctx = null;
    this.buffers = {};
    this.gains = {};
    this.sources = [];
    this.playing = false;
    this.duration = 0;
    this.onended = null;
    this._offset = 0;      // Position im Song, wenn pausiert
    this._startedAt = 0;   // ctx.currentTime beim letzten Start
    this._generation = 0;  // unterscheidet "zu Ende gespielt" von "gestoppt"
    this._closed = false;   // nach destroy()
    this._volume = 1;       // Gesamtlautstaerke 0..1 (Reglerstellung)
    this.master = null;
  }

  /** tracks: { name: url }. onProgress(geladen, gesamt) wird je Spur gemeldet. */
  async load(tracks, onProgress) {
    const Context = window.AudioContext || window.webkitAudioContext;
    this.ctx = new Context();
    // Gesamtlautstaerke: alle Spuren laufen ueber diesen einen Regler.
    this.master = this.ctx.createGain();
    this.master.connect(this.ctx.destination);
    this.setVolume(this._volume);
    const names = Object.keys(tracks);
    let done = 0;
    await Promise.all(names.map(async (name) => {
      const response = await fetch(tracks[name]);
      if (!response.ok) throw new Error(`Audiodatei "${name}" konnte nicht geladen werden.`);
      const data = await response.arrayBuffer();
      this.buffers[name] = await this.ctx.decodeAudioData(data);
      const gain = this.ctx.createGain();
      gain.connect(this.master);
      this.gains[name] = gain;
      done += 1;
      if (onProgress) onProgress(done, names.length);
    }));
    this.duration = Math.max(...names.map((name) => this.buffers[name].duration));
  }

  setGain(name, value) {
    if (this.gains[name]) this.gains[name].gain.value = value;
  }

  /**
   * Gesamtlautstaerke von 0 bis 1. Der Wert wird quadriert, weil das Gehoer Lautstaerke
   * nicht linear wahrnimmt: So fuehlt sich die Mitte des Reglers wie "halb so laut" an.
   */
  setVolume(fraction) {
    this._volume = Math.max(0, Math.min(1, fraction));
    if (this.master) this.master.gain.value = this._volume * this._volume;
  }

  /** Aktuelle Position im Song in Sekunden. */
  get currentTime() {
    if (!this.playing) return this._offset;
    const elapsed = Math.max(0, this.ctx.currentTime - this._startedAt);
    return Math.min(this.duration, this._offset + elapsed);
  }

  /** Position dessen, was gerade HOERBAR ist (Ausgabeverzoegerung abgezogen). */
  get heardTime() {
    const latency = this.playing ? (this.ctx.outputLatency || 0) : 0;
    return Math.max(0, this.currentTime - latency);
  }

  /**
   * Startet sofort und ohne zu warten. Die Quellen werden direkt im Klick angelegt;
   * laeuft die Tonausgabe des Browsers noch nicht, beginnen sie, sobald sie laeuft.
   * Weil `playing` damit sofort gilt, kann ein zweiter Klick nie einen zweiten Start
   * ausloesen (frueher: Song lief doppelt, Pause stoppte nur eine Wiedergabe).
   */
  play() {
    if (this.playing || this._closed) return;
    if (this.ctx.state !== "running") this.ctx.resume().catch(() => {});
    if (this._offset >= this.duration - 0.05) this._offset = 0;
    this._startSources();
  }

  pause() {
    if (!this.playing) return;
    this._offset = this.currentTime;
    this._stopSources();
  }

  toggle() {
    if (this.playing) this.pause();
    else this.play();
  }

  /** Stoppt alles endgueltig, z. B. beim Verlassen der Seite. */
  destroy() {
    this._closed = true;
    if (this.playing) this._offset = this.currentTime;
    this._stopSources();
    if (this.ctx && this.ctx.state !== "closed") this.ctx.close().catch(() => {});
  }

  seek(seconds) {
    const target = Math.max(0, Math.min(this.duration, seconds));
    const wasPlaying = this.playing;
    if (wasPlaying) this._stopSources();
    this._offset = target;
    if (wasPlaying && target < this.duration - 0.05) this._startSources();
  }

  _startSources() {
    this._stopSources(); // nie zwei Wiedergaben gleichzeitig
    const generation = ++this._generation;
    this.sources = Object.keys(this.buffers).map((name) => {
      const source = this.ctx.createBufferSource();
      source.buffer = this.buffers[name];
      source.connect(this.gains[name]);
      return source;
    });
    const when = this.ctx.currentTime + 0.03;
    for (const source of this.sources) source.start(when, this._offset);
    this._startedAt = when;
    this.playing = true;
    // Die laengste Spur bestimmt das Ende.
    const longest = this.sources.reduce((a, b) => (a.buffer.duration >= b.buffer.duration ? a : b));
    longest.onended = () => {
      if (generation !== this._generation || !this.playing) return;
      this._stopSources(); // auch eine kuerzere zweite Spur sicher beenden
      this._offset = this.duration;
      if (this.onended) this.onended();
    };
  }

  _stopSources() {
    this._generation += 1;
    for (const source of this.sources) {
      try { source.stop(); } catch { /* war noch nicht gestartet */ }
      source.disconnect();
    }
    this.sources = [];
    this.playing = false;
  }
}
