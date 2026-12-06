// Motor da lição: percorre os passos e decide o que tocar, ouvir e avaliar.
// Não conhece a plataforma: só fala com Player, Mic, AI e Log (ports.ts).
// Fluxo: spec do roteiro, "Como o app usa cada campo", com as decisões de
// CLAUDE.md ("Avaliação imperfeita"): passo model sem IA, com nativo e aluno lado a lado.
import phrases from "./phrases.json";
import { canonical, detectCommand, matchAttempt, matchRetry, type LocalVerdict } from "./match";
import type { AI, Clip, Heard, Log, Mic, Player, Status } from "./ports";
import type { ElicitStep, Evaluation, KnownError, Lesson, ModelStep, Segment, Step, Transcript } from "./types";

export interface EngineDeps {
  player: Player;
  mic: Mic;
  ai: AI;
  log: Log;
  onStatus?: (s: Status) => void;
  /** Espera (ms). Nos testes, instantâneo. */
  wait?: (ms: number) => Promise<void>;
}

const pt = (text: string): Segment => ({ pt: text });
const segText = (s: Segment) => ("pt" in s ? s.pt : "ja" in s ? s.ja : "");
const GAP_MS = 250; // respiro entre falas seguidas (os arquivos vêm sem silêncio nas pontas)
const kanaOf = (t: Transcript) => t.japanese.map((j) => j.kana).join(" ");

export class Engine {
  private taught = new Set<string>();
  private lastAffirm = new Map<string, number>();
  private comparedOnce = false;
  private stopped = false;
  private gate: Promise<void> | null = null;
  private release: (() => void) | null = null;

  constructor(private lesson: Lesson, private d: EngineDeps) {
    for (const c of lesson.requires ?? []) this.taught.add(c);
  }

  stop() {
    this.stopped = true;
    this.resume();
  }

  /** Pausa: o que está tocando para (a tela cuida disso); o motor não começa nada novo até resume(). */
  pause() {
    if (!this.gate) this.gate = new Promise((r) => (this.release = r));
  }

  resume() {
    this.release?.();
    this.gate = this.release = null;
  }

  get paused() {
    return this.gate !== null;
  }

  private async hold() {
    while (this.gate) await this.gate;
  }

  async run(fromStep = 0): Promise<void> {
    const { lesson } = this;
    for (const s of lesson.steps.slice(0, fromStep)) this.learn(s);
    this.d.log.event({ type: "session", lesson: lesson.lesson, version: lesson.version, from_step: lesson.steps[fromStep]?.id });
    for (const step of lesson.steps.slice(fromStep)) {
      await this.hold();
      if (this.stopped) return;
      this.d.log.event({ type: "step", step: step.id });
      await this.runStep(step);
      this.learn(step);
    }
    if (this.stopped) return;
    await this.say([pt(phrases.lesson_end)], "fim");
    this.d.onStatus?.({ state: "done" });
  }

  private learn(step: Step) {
    for (const c of step.concepts?.new ?? []) this.taught.add(c);
  }

  private async runStep(step: Step) {
    switch (step.type) {
      case "explain":
      case "cue":
        return this.say(step.say, step.id);
      case "model":
        return this.model(step);
      case "elicit":
        return this.elicit(step);
    }
  }

  // ---------- tocar e ouvir

  private wait(ms: number) {
    return this.d.wait ? this.d.wait(ms) : new Promise<void>((r) => setTimeout(r, ms));
  }

  private async say(segs: Segment[] | undefined, step: string) {
    for (const [i, s] of (segs ?? []).entries()) {
      await this.hold();
      if (this.stopped) return;
      if ("pause" in s) {
        await this.wait(s.pause * 1000);
        continue;
      }
      if (i > 0) await this.wait(GAP_MS);
      await this.hold();
      if (this.stopped) return;
      this.d.onStatus?.({ state: "playing", step, text: segText(s), voice: "pt" in s ? "pt" : "ja" });
      await this.d.player.play(s);
    }
  }

  private async speak(text: string, step: string) {
    if (!text) return;
    await this.hold();
    if (this.stopped) return;
    this.d.onStatus?.({ state: "playing", step, text, voice: "pt" });
    await this.d.player.speak(text);
  }

  private async listen(step: string, kind: "answer" | "repeat"): Promise<Heard> {
    for (;;) {
      await this.hold();
      if (this.stopped) return { kind: "command", command: "skip" };
      this.d.onStatus?.({ state: "listening", step, kind });
      const heard = await this.d.mic.listen(kind);
      // pausou no meio da escuta: o áudio é descartado e, ao voltar, ouve de novo
      if (heard.kind === "command" && heard.command === "pause") continue;
      return heard;
    }
  }

  private async transcribe(step: string, clip: Clip): Promise<Transcript> {
    this.d.onStatus?.({ state: "thinking", step });
    return this.d.ai.transcribe(clip);
  }

  private echo(pattern: string): Segment {
    return { ja: canonical(pattern) };
  }

  // ---------- model: repetir, sem avaliação

  private async model(st: ModelStep) {
    await this.say(st.say, st.id);
    let heard = await this.listen(st.id, "repeat");
    while (heard.kind === "command" && heard.command !== "skip") {
      await this.say(st.say.filter((s) => "ja" in s), st.id);
      heard = await this.listen(st.id, "repeat");
    }
    if (heard.kind === "audio") {
      const file = await this.d.log.saveClip(`${st.id}-repeat`, heard.clip);
      this.d.log.event({ type: "repeat", step: st.id, audio: file });
      if (!this.comparedOnce) {
        await this.say([pt(phrases.compare)], st.id);
        this.comparedOnce = true;
      }
      await this.say([this.echo(st.expect[0])], st.id);
      await this.hold();
      this.d.onStatus?.({ state: "playing", step: st.id, text: "(você)", voice: "you" });
      await this.d.player.playClip(heard.clip);
    }
    await this.say(st.note, st.id);
  }

  // ---------- elicit: construir a frase

  private async ask(st: ElicitStep) {
    if (st.context) await this.say([pt(st.context)], st.id);
    await this.say(st.prompt, st.id);
  }

  private async elicit(st: ElicitStep) {
    await this.ask(st);
    let notCaught = false;
    let offScript = false;
    for (;;) {
      if (this.stopped) return;
      const heard = await this.listen(st.id, "answer");
      if (heard.kind === "command") {
        if (heard.command === "repeat") {
          await this.ask(st);
          continue;
        }
        if (heard.command === "skip") return this.giveAnswer(st);
        this.d.log.event({ type: "command", step: st.id, command: heard.command });
        return this.wrongPath(st, null, "hint");
      }
      const file = await this.d.log.saveClip(`${st.id}-attempt`, heard.clip);
      const t = await this.transcribe(st.id, heard.clip);
      const local: LocalVerdict = st.answer_lang === "pt" ? { verdict: "unknown" } : matchAttempt(t, st);
      const base = { type: "attempt", step: st.id, audio: file, transcript: t };

      if (local.verdict !== "unknown") {
        this.d.log.event({ ...base, verdict: local.verdict, source: "local", ...("how" in local ? { how: local.how } : {}) });
        this.d.onStatus?.({ state: "result", step: st.id, verdict: local.verdict, heard: kanaOf(t), source: "local" });
        if (local.verdict === "correct") return this.feedback(st);
        if (local.verdict === "correct_with_note") {
          await this.say([pt(local.note)], st.id);
          return this.feedback(st);
        }
        return this.knownError(st, local.error);
      }

      const cmd = detectCommand(t);
      if (cmd === "repeat") {
        this.d.log.event({ ...base, verdict: "command", command: cmd, source: "local" });
        await this.ask(st);
        continue;
      }
      if (cmd) {
        this.d.log.event({ ...base, verdict: "command", command: cmd, source: "local" });
        return this.wrongPath(st, null, "hint");
      }
      if ((t.unclear || t.japanese.length === 0) && st.answer_lang !== "pt" && !notCaught) {
        notCaught = true;
        this.d.log.event({ ...base, verdict: "not_caught", source: "local" });
        await this.say([pt(phrases.not_caught)], st.id);
        continue;
      }

      const ev = await this.evaluate(st, t);
      this.d.log.event({ ...base, verdict: ev.verdict, source: "ai", evaluation: ev });
      this.d.onStatus?.({ state: "result", step: st.id, verdict: ev.verdict, heard: kanaOf(t), source: "ai" });
      switch (ev.verdict) {
        case "correct":
          return this.feedback(st);
        case "correct_with_note":
          await this.speak(ev.feedback_pt, st.id);
          return this.feedback(st);
        case "no_attempt":
          return this.wrongPath(st, null, "hint");
        case "off_script":
          if (!offScript) {
            offScript = true;
            await this.ask(st);
            continue;
          }
          return this.wrongPath(st, ev, "hint");
        default:
          return this.wrongPath(st, ev, "hint");
      }
    }
  }

  private evaluate(st: ElicitStep, t: Transcript): Promise<Evaluation> {
    this.d.onStatus?.({ state: "thinking", step: st.id });
    return this.d.ai.evaluate({
      step_id: st.id,
      prompt: st.prompt.map(segText).join(" "),
      context: st.context,
      register: st.register,
      emphasis: st.emphasis,
      focus: st.focus ?? [],
      taught: [...this.taught, ...(st.concepts?.uses ?? [])],
      expect: st.expect ?? [],
      expect_meaning: st.expect_meaning,
      answer_lang: st.answer_lang ?? "ja",
      known_errors: (st.known_errors ?? []).map((e) => ({ heard: e.heard, diagnosis: e.diagnosis })),
      transcript: t,
    });
  }

  private async knownError(st: ElicitStep, e: KnownError) {
    switch (e.respond) {
      case "indirect":
        return this.feedback(st); // aceita; o eco corrige
      case "scaffold":
        await this.say(e.say, st.id);
        await this.scaffold(st);
        return this.retry(st, 0);
      case "reask":
        await this.say(e.say ?? [pt(phrases.reask)], st.id);
        return this.retry(st, 0);
      default: // hint, explain: a dica do próprio erro; a próxima, se precisar, é hints[0]
        if (e.say) {
          await this.say(e.say, st.id);
          return this.retry(st, 0);
        }
        await this.say(st.hints?.slice(0, 1), st.id);
        return this.retry(st, 1);
    }
  }

  /** Erro não previsto: feedback da IA, andaime (se houver) ou a primeira dica, e nova tentativa. */
  private async wrongPath(st: ElicitStep, ev: Evaluation | null, _why: "hint") {
    if (ev) await this.speak(ev.feedback_pt, st.id);
    if (st.scaffold?.length) {
      await this.scaffold(st);
      return this.retry(st, 0);
    }
    if (st.hints?.length) {
      await this.say(st.hints.slice(0, 1), st.id);
      return this.retry(st, 1);
    }
    await this.say([pt(phrases.try_again)], st.id);
    return this.retry(st, 0);
  }

  private async scaffold(st: ElicitStep) {
    for (const [i, sc] of (st.scaffold ?? []).entries()) {
      await this.say(sc.prompt, st.id);
      const heard = await this.listen(st.id, "answer");
      if (heard.kind === "audio") {
        const t = await this.transcribe(st.id, heard.clip);
        const ok = matchRetry(t, sc.expect);
        this.d.log.event({ type: "scaffold", step: st.id, part: i, transcript: t, ok });
        if (ok) continue;
      }
      await this.say([this.echo(sc.expect[0])], st.id);
    }
  }

  /**
   * Nova tentativa: só transcrição e comparação com expect, sem avaliação.
   * Se errar e houver uma dica mais forte (hints[nextHint]), uma segunda tentativa com ela;
   * depois disso, a forma certa.
   */
  private async retry(st: ElicitStep, nextHint: number, n = 1): Promise<void> {
    const heard = await this.listen(st.id, "answer");
    if (heard.kind === "audio") {
      const file = await this.d.log.saveClip(`${st.id}-retry`, heard.clip);
      const t = await this.transcribe(st.id, heard.clip);
      const ok = st.answer_lang === "pt" ? false : matchRetry(t, st.expect ?? []);
      this.d.log.event({ type: "retry", step: st.id, n, audio: file, transcript: t, ok });
      this.d.onStatus?.({ state: "result", step: st.id, verdict: ok ? "correct" : "wrong", heard: kanaOf(t), source: "local" });
      if (ok) return this.feedback(st);
    } else if (heard.command === "skip") {
      return this.giveAnswer(st);
    }
    const stronger = st.hints?.[nextHint];
    if (n === 1 && stronger) {
      await this.say([stronger], st.id);
      return this.retry(st, nextHint + 1, 2);
    }
    return this.giveAnswer(st);
  }

  /** Errou de novo: toca a forma certa e grava a repetição (sem IA). */
  private async giveAnswer(st: ElicitStep) {
    if (!st.expect?.length) {
      if (st.expect_meaning) await this.speak(st.expect_meaning, st.id);
      return this.after(st);
    }
    await this.say([pt(phrases.the_answer_is), this.echo(st.expect[0]), pt(phrases.listen_repeat)], st.id);
    const heard = await this.listen(st.id, "repeat");
    if (heard.kind === "audio") {
      const file = await this.d.log.saveClip(`${st.id}-repeat`, heard.clip);
      this.d.log.event({ type: "repeat", step: st.id, audio: file });
    }
    return this.after(st);
  }

  /** Certo: uma frase de affirm (diferente da última) e o eco. */
  private async feedback(st: ElicitStep) {
    const affirm = st.feedback.affirm;
    const last = this.lastAffirm.get(st.id) ?? -1;
    const i = affirm.length > 1 ? (last + 1) % affirm.length : 0;
    this.lastAffirm.set(st.id, i);
    await this.say([affirm[i]], st.id);
    if (st.expect?.length && st.answer_lang !== "pt") await this.say([this.echo(st.expect[0])], st.id);
    return this.after(st);
  }

  private async after(st: ElicitStep) {
    for (const a of st.after ?? []) await this.say(a.say, st.id);
  }
}
