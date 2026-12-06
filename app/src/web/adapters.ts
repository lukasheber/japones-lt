// Implementações das interfaces do motor para o navegador (Safari do iPhone, Chrome/Edge).
import type { AI, Clip, Command, EvaluateRequest, Heard, Log, Mic, Player } from "../engine/ports";
import type { Evaluation, Segment, Transcript } from "../engine/types";

// ---------- Player: arquivos pré-gerados num único <audio> (desbloqueado no primeiro toque)

const AUDIO_VERSION = "20261206b";

export const OPUS = typeof Audio !== "undefined" && new Audio().canPlayType('audio/webm; codecs="opus"') !== "";

export class WebPlayer implements Player {
  private el = new Audio();
  private manifest: Record<string, string> = {};
  private cancel: (() => void) | null = null;
  private held = false;
  rate = 1;
  user = "";
  /** Avisa quando o som de fato começa e para (a boca do sensei acompanha). */
  onSound?: (on: boolean) => void;

  constructor() {
    this.el.addEventListener("playing", () => this.onSound?.(true));
    for (const ev of ["pause", "ended", "error", "emptied"]) this.el.addEventListener(ev, () => this.onSound?.(false));
  }

  /** Pausa o que está tocando; resume() continua do mesmo ponto. */
  pause() {
    this.held = true;
    if (!this.el.paused) this.el.pause();
    if (speechSynthesis.speaking) speechSynthesis.pause();
  }

  resume() {
    this.held = false;
    if (this.cancel && this.el.paused && !this.el.ended && this.el.src) this.el.play().catch(() => {});
    speechSynthesis.resume();
  }

  async load() {
    try {
      this.manifest = await (await fetch("audio/manifest.json")).json();
    } catch {
      this.manifest = {};
    }
  }

  /** Chamado num toque do usuário: o iOS só deixa tocar áudio depois de um gesto. */
  unlock() {
    this.el.src = "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEARKwAAIhYAQACABAAZGF0YQAAAAA=";
    this.el.play().catch(() => {});
    speechSynthesis.speak(new SpeechSynthesisUtterance(""));
  }

  stop() {
    this.held = false;
    this.el.pause();
    speechSynthesis.cancel();
    this.cancel?.();
  }

  /** Resolve true se tocou até o fim, false se o arquivo falhou (o chamador cai na voz do sistema). */
  private playUrl(url: string): Promise<boolean> {
    return new Promise((resolve) => {
      const done = (ok: boolean) => {
        this.el.onended = this.el.onerror = null;
        this.cancel = null;
        resolve(ok);
      };
      this.cancel = () => done(true);
      this.el.onended = () => done(true);
      this.el.onerror = () => done(false);
      this.el.src = url;
      this.el.playbackRate = this.rate;
      if (this.held) return; // pausado entre uma fala e outra: toca quando voltar
      this.el.play().catch((e: Error) => {
        if (!this.held) done(e.name === "AbortError"); // pausado antes de começar: espera o resume()
      });
    });
  }

  async play(seg: Segment): Promise<void> {
    if ("pause" in seg) return;
    const key = "pt" in seg ? `pt|0|${seg.pt}` : `ja|${seg.slow ? 1 : 0}|${seg.ja}`;
    const entry = this.manifest[key];
    // manifest antigo traz a extensão; o novo traz só o nome: Opus (.webm) se o navegador tocar, senão .m4a
    const file = !entry ? undefined : entry.includes(".") ? entry : `${entry}.${OPUS ? "webm" : "m4a"}`;
    // ?v= muda quando as peças são refeitas: o navegador não reaproveita a cópia antiga (peças mudas de 06/12/2026)
    if (file && (await this.playUrl(`audio/${file}?v=${AUDIO_VERSION}`))) return;
    console.warn(file ? "áudio falhou:" : "áudio não gerado:", key);
    return "pt" in seg ? this.live(seg.pt, "pt") : this.live(seg.ja, "ja");
  }

  /** Fala gerada na hora pelo servidor (mesmas vozes); a voz do sistema só se o servidor falhar. */
  private async live(text: string, lang: "pt" | "ja"): Promise<void> {
    try {
      const r = await fetch("/api/tts", {
        method: "POST", headers: { "Content-Type": "application/json", "X-User": this.user }, body: JSON.stringify({ text, lang }),
      });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const url = URL.createObjectURL(await r.blob());
      const ok = await this.playUrl(url);
      URL.revokeObjectURL(url);
      if (ok) return;
    } catch (e) {
      console.error("TTS do servidor falhou:", e);
    }
    return this.systemVoice(text);
  }

  /** Feedback improvisado da chamada 2: português (japonês só em romaji), na voz do tutor. */
  speak(text: string): Promise<void> {
    return this.live(text, "pt");
  }

  async playClip(clip: Clip): Promise<void> {
    const url = URL.createObjectURL(clip.data);
    await this.playUrl(url);
    URL.revokeObjectURL(url);
  }

  /** Último recurso: voz do sistema, separando trechos em japonês dos em português. No iPhone pode ficar muda. */
  private async systemVoice(text: string): Promise<void> {
    const parts = text.match(/[぀-ヿ一-鿿々ー]+|[^぀-ヿ一-鿿々ー]+/g) ?? [];
    const voices = speechSynthesis.getVoices();
    for (const p of parts) {
      if (!p.trim()) continue;
      const ja = /[぀-ヿ一-鿿]/.test(p);
      const u = new SpeechSynthesisUtterance(p);
      u.lang = ja ? "ja-JP" : "pt-BR";
      u.voice = voices.find((v) => v.lang.replace("_", "-").startsWith(u.lang)) ?? null;
      await new Promise<void>((resolve) => {
        u.onend = u.onerror = () => resolve();
        this.cancel = () => resolve();
        speechSynthesis.speak(u);
      });
    }
  }
}

// ---------- Microfone: stream novo a cada turno + VAD por energia + botões

export interface MicSettings {
  silenceAnswerMs: number; // silêncio que encerra uma resposta (o aluno pensa em voz alta)
  silenceRepeatMs: number; // silêncio que encerra uma repetição
  maxMs: number;
}

export class WebMic implements Mic {
  private finish: ((h: Heard | "stop") => void) | null = null;
  onLevel?: (level: number, speaking: boolean) => void;

  constructor(public settings: MicSettings) {}

  /** Botões da tela. "done" encerra a gravação agora; os outros descartam o áudio. */
  press(what: "done" | Command) {
    this.finish?.(what === "done" ? "stop" : { kind: "command", command: what });
  }

  get listening() {
    return this.finish !== null;
  }

  async listen(kind: "answer" | "repeat"): Promise<Heard> {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    const mime = ["audio/mp4", "audio/webm;codecs=opus", "audio/webm"].find((t) => MediaRecorder.isTypeSupported(t)) ?? "";
    const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
    const chunks: Blob[] = [];
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    const ctx = new AudioContext();
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 1024;
    ctx.createMediaStreamSource(stream).connect(analyser);
    const buf = new Float32Array(analyser.fftSize);

    const silenceMs = kind === "answer" ? this.settings.silenceAnswerMs : this.settings.silenceRepeatMs;
    const started = performance.now();
    let noise = 0.01, spoke = false, lastVoice = started, timer = 0;

    const result = await new Promise<Heard | "stop" | "silence">((resolve) => {
      this.finish = resolve;
      rec.start(250);
      const tick = () => {
        analyser.getFloatTimeDomainData(buf);
        let sum = 0;
        for (const v of buf) sum += v * v;
        const rms = Math.sqrt(sum / buf.length);
        const now = performance.now();
        if (now - started < 400) noise = Math.max(noise, rms); // ruído de fundo no começo
        const speaking = rms > Math.max(0.02, noise * 2.5);
        if (speaking) {
          spoke = true;
          lastVoice = now;
        }
        this.onLevel?.(Math.min(1, rms * 8), speaking);
        if (spoke && now - lastVoice > silenceMs) return resolve("stop");
        if (now - started > this.settings.maxMs) return resolve("stop");
        if (!spoke && now - started > 20000) return resolve("silence");
        timer = window.setTimeout(tick, 50);
      };
      tick();
    });
    this.finish = null;
    clearTimeout(timer);
    const stopped = new Promise<void>((r) => (rec.onstop = () => r()));
    if (rec.state !== "inactive") rec.stop();
    await stopped;
    stream.getTracks().forEach((t) => t.stop());
    await ctx.close().catch(() => {});
    this.onLevel?.(0, false);

    if (typeof result === "object") return result; // comando
    const type = (rec.mimeType || chunks[0]?.type || "audio/webm").split(";")[0];
    const clip: Clip = { data: new Blob(chunks, { type }), mime: type, durationMs: performance.now() - started };
    return { kind: "audio", clip };
  }
}

// ---------- Servidor: IA (chamadas 1 e 2) e registro

export async function post<T>(url: string, body: BodyInit, type = "application/json", user = ""): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": type };
  if (user) headers["X-User"] = user;
  const r = await fetch(url, { method: "POST", headers, body });
  const d = await r.json();
  if (!r.ok) throw new Error(d.error ?? `HTTP ${r.status}`);
  return d as T;
}

export class ServerAI implements AI {
  constructor(private user = "") {}
  transcribe(clip: Clip): Promise<Transcript> {
    if (!clip.data.size) return Promise.resolve({ full_text: "", japanese: [], unclear: true });
    return post<Transcript>("/api/transcribe", clip.data, clip.mime, this.user);
  }
  evaluate(req: EvaluateRequest): Promise<Evaluation> {
    return post<Evaluation>("/api/evaluate", JSON.stringify(req), "application/json", this.user);
  }
}

export class ServerLog implements Log {
  private queue: Promise<unknown> = Promise.resolve();
  constructor(private session: string) {}

  static async start(lesson: string, version: number, user = "") {
    const { session } = await post<{ session: string }>("/api/session", JSON.stringify({ lesson, version, user }), "application/json");
    return new ServerLog(session);
  }

  event(e: Record<string, unknown>) {
    const body = JSON.stringify(e);
    this.queue = this.queue.then(() => post(`/api/log?session=${this.session}`, body, "application/json")).catch(console.error);
  }

  async saveClip(name: string, clip: Clip): Promise<string> {
    try {
      const { file } = await post<{ file: string }>(
        `/api/clip?session=${this.session}&name=${encodeURIComponent(name)}`, clip.data, clip.mime);
      return file;
    } catch (e) {
      console.error(e);
      return "";
    }
  }
}
