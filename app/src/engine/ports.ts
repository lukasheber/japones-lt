// As quatro interfaces entre o motor e a plataforma (navegador hoje, outra coisa amanhã).
import type { Evaluation, Segment, Transcript } from "./types";

/** Áudio gravado do aluno. `data` é um Blob no navegador; o motor não olha dentro. */
export interface Clip {
  data: Blob;
  mime: string;
  durationMs: number;
}

/** "pause": o aluno pausou durante a escuta; o motor espera e volta a ouvir. */
export type Command = "repeat" | "dont_know" | "hint" | "skip" | "pause";

export type Heard = { kind: "audio"; clip: Clip } | { kind: "command"; command: Command };

export interface Player {
  /** Toca um segmento pré-gerado (pt ou ja). */
  play(seg: Segment): Promise<void>;
  /** Toca a gravação do aluno. */
  playClip(clip: Clip): Promise<void>;
  /** Fala um texto improvisado (feedback da chamada 2) com a voz do sistema. */
  speak(text: string): Promise<void>;
}

export interface Mic {
  /** Abre o microfone, espera o aluno falar (VAD ou "terminei") ou apertar um comando. */
  listen(kind: "answer" | "repeat"): Promise<Heard>;
}

export interface EvaluateRequest {
  step_id: string;
  prompt: string;
  context?: string;
  register?: string;
  emphasis?: string;
  focus: string[];
  taught: string[];
  expect: string[];
  expect_meaning?: string;
  answer_lang: "ja" | "pt";
  known_errors: { heard: string[]; diagnosis: string }[];
  transcript: Transcript;
}

export interface AI {
  transcribe(clip: Clip): Promise<Transcript>;
  evaluate(req: EvaluateRequest): Promise<Evaluation>;
}

export interface Log {
  /** Um evento por linha no session.jsonl. */
  event(e: Record<string, unknown>): void;
  /** Guarda o áudio e devolve o nome do arquivo para o evento citar. */
  saveClip(name: string, clip: Clip): Promise<string>;
}

/** O que a tela mostra enquanto o motor anda. */
export type Status =
  | { state: "playing"; step: string; text: string; voice: "pt" | "ja" | "you" }
  | { state: "listening"; step: string; kind: "answer" | "repeat" }
  | { state: "thinking"; step: string }
  | { state: "result"; step: string; verdict: string; heard?: string; source?: string }
  | { state: "done" };
