// Tipos do roteiro (subconjunto de roteiro/roteiro.schema.json que o motor usa).

export type Segment = { pt: string } | { ja: string; slow?: boolean } | { pause: number };

export interface Concepts {
  new?: string[];
  uses?: string[];
}

interface StepBase {
  id: string;
  load?: number;
  purpose?: string[];
  concepts?: Concepts;
}

export interface ExplainStep extends StepBase {
  type: "explain";
  say: Segment[];
  info: "key" | "support" | "interest";
}

export interface CueStep extends StepBase {
  type: "cue";
  say: Segment[];
}

export interface ModelStep extends StepBase {
  type: "model";
  say: Segment[];
  expect: string[];
  note?: Segment[];
}

export interface KnownError {
  heard: string[];
  diagnosis: string;
  respond: "hint" | "reask" | "scaffold" | "explain" | "indirect";
  say?: Segment[];
}

export interface ScaffoldStep {
  prompt: Segment[];
  expect: string[];
}

export interface InlineStep {
  type: "explain" | "cue";
  say: Segment[];
}

export interface ElicitStep extends StepBase {
  type: "elicit";
  mode: "build" | "derive" | "transform" | "recall" | "method";
  prompt: Segment[];
  focus?: string[];
  register?: "formal" | "informal";
  emphasis?: string;
  context?: string;
  literal?: string;
  answer_lang?: "ja" | "pt";
  expect?: string[];
  expect_meaning?: string;
  accept_with_note?: { form: string; note: string }[];
  scaffold?: ScaffoldStep[];
  known_errors?: KnownError[];
  hints?: Segment[];
  feedback: { echo: true; affirm: Segment[] };
  after?: InlineStep[];
}

export type Step = ExplainStep | CueStep | ModelStep | ElicitStep;

export interface Lesson {
  lesson: string;
  version: number;
  title: string;
  requires?: string[];
  introduces: string[];
  reviews?: string[];
  steps: Step[];
}

// Resposta da chamada 1 (transcrição literal).
export interface Transcript {
  full_text: string;
  japanese: { kana: string; romaji: string }[];
  unclear: boolean;
}

// Resposta da chamada 2 (avaliação).
export interface Evaluation {
  verdict: "correct" | "correct_with_note" | "wrong" | "no_attempt" | "off_script";
  attempt: string;
  errors: {
    kind: "pronunciation" | "rule" | "vocabulary" | "particle" | "order";
    said: string;
    expected: string;
    rule: string | null;
    blocking: boolean;
    note_pt: string;
  }[];
  feedback_pt: string;
}
