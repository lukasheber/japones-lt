// Comparação local da transcrição com o roteiro.
// Decisões (CLAUDE.md, "Avaliação imperfeita"): som nunca é julgado; estrutura
// (です, か, さん, partículas, ordem) é exata; palavras são comparadas com tolerância.
import type { ElicitStep, KnownError, Transcript } from "./types";

const VOWEL: Record<string, string> = {};
for (const [row, v] of [
  ["あかさたなはまやらわがざだばぱぁゃ", "あ"],
  ["いきしちにひみりぎじぢびぴぃ", "い"],
  ["うくすつぬふむゆるぐずづぶぷぅゅ", "う"],
  ["えけせてねへめれげぜでべぺぇ", "え"],
  ["おこそとのほもよろごぞどぼぽぉょを", "お"],
] as const) {
  for (const k of row) VOWEL[k] = v;
}

// Consoante de cada kana ("" para vogais). Pequenos ゃゅょ marcam palatalização.
const CONSONANT: Record<string, string> = {};
for (const [row, c] of [
  ["かきくけこ", "k"], ["がぎぐげご", "g"], ["さしすせそ", "s"], ["ざじずぜぞ", "z"], ["たちつてと", "t"],
  ["だぢづでど", "d"], ["なにぬねの", "n"], ["はひふへほ", "h"], ["ばびぶべぼ", "b"], ["ぱぴぷぺぽ", "p"],
  ["まみむめも", "m"], ["やゆよ", "y"], ["らりるれろ", "r"], ["わを", "w"], ["ん", "N"], ["ゃゅょ", "y"],
] as const) {
  for (const k of row) CONSONANT[k] = c;
}

/** Esqueleto de consoantes: さむい → "sm". Trocar ou perder vogal é som, e som não se julga. */
export function skeleton(kana: string): string {
  return [...soundBlind(kana)].map((c) => CONSONANT[c] ?? "").join("");
}

export function toHiragana(s: string): string {
  return [...s].map((c) => (c >= "ァ" && c <= "ヶ" ? String.fromCharCode(c.charCodeAt(0) - 0x60) : c)).join("");
}

/** Hiragana, sem espaços nem pontuação, を = お, は = わ, ー = vogal anterior.
 *  は = わ: a partícula (かれは) e こんにちは/こんばんは saem escritas com わ na transcrição.
 *  Vale também para は dentro de palavra (はし = わし): os dois lados passam pela mesma troca,
 *  e confundir uma palavra com は com outra com わ custa menos que acusar a partícula certa. */
export function normalize(s: string): string {
  const h = toHiragana(s)
    .replace(/[\s、。，,.．・？?！!「」…~〜\-[\]]/g, "")
    .replace(/を/g, "お")
    .replace(/は/g, "わ");
  let out = "";
  for (const c of h) out += c === "ー" ? VOWEL[out.at(-1) ?? ""] ?? "" : c;
  return out;
}

/** Apaga o que a transcrição não distingue: っ e vogal longa (いい → い, さあ → さ, せい → せ, こう → こ). */
export function soundBlind(s: string): string {
  let out = "";
  for (const c of normalize(s).replace(/っ/g, "")) {
    const prev = VOWEL[out.at(-1) ?? ""];
    const long = prev && "あいうえお".includes(c) && (c === prev || (c === "い" && prev === "え") || (c === "う" && prev === "お"));
    if (!long) out += c;
  }
  return out.replace(/(.)\1+/g, "$1");
}

/** Expande "( )" opcional e "[a|b]" alternativas, mantendo os espaços como fronteira de palavra. */
export function expandForms(pattern: string): string[] {
  const parts = pattern.match(/\(\[[^\]]*\]\)|\([^)]*\)|\[[^\]]*\]|[^[(]+/g) ?? [];
  let forms = [""];
  for (const t of parts) {
    let choices: string[];
    if (t.startsWith("([")) choices = ["", ...t.slice(2, -2).split("|")];
    else if (t.startsWith("(")) choices = ["", t.slice(1, -1)];
    else if (t.startsWith("[")) choices = t.slice(1, -1).split("|");
    else choices = [t];
    forms = forms.flatMap((f) => choices.map((c) => f + c));
  }
  return [...new Set(forms.map((f) => f.replace(/\s+/g, " ").trim()))];
}

/** Forma do eco: opcionais incluídos, primeira alternativa, sem espaços (igual ao script de áudio). */
export function canonical(pattern: string): string {
  return pattern
    .replace(/\(([^)]*)\)/g, "$1")
    .replace(/\[([^|\]]*)(\|[^\]]*)?\]/g, "$1")
    .replace(/ /g, "");
}

// Peças de estrutura: comparadas exatas. Sufixos que se separam do fim de uma palavra
// escrita sem espaço (わるいですか → わるい です か). Partículas no meio da frase
// precisam de espaço no expect (ともだち と いった).
export const STRUCTURE = new Set([
  "ですか", "です", "ますか", "ます", "ません", "ました", "でした", "さん",
  "か", "よ", "ね", "と", "お", "は", "わ", "が", "に", "で", "も", "の", "だ",
]);
const PEEL = ["ですか", "でした", "ですよ", "です", "ますか", "ません", "ました", "ます", "さん", "か", "よ", "ね"];

export function tokens(form: string): string[] {
  const out: string[] = [];
  for (const word of form.split(" ").filter(Boolean)) {
    let w = normalize(word);
    const tail: string[] = [];
    let peeled = true;
    while (peeled && w.length > 0) {
      peeled = false;
      for (const p of PEEL) {
        const np = normalize(p);
        if (w.endsWith(np) && w.length >= np.length) {
          // "です" sozinho é estrutura; "ですか" vira です + か
          if (np === "ですか") tail.unshift("です", "か");
          else if (np === "ですよ") tail.unshift("です", "よ");
          else if (np === "ますか") tail.unshift("ます", "か");
          else tail.unshift(np);
          w = w.slice(0, -np.length);
          peeled = true;
          break;
        }
      }
    }
    if (w) out.push(w);
    out.push(...tail);
  }
  return out;
}

export function levenshtein(a: string, b: string): number {
  const A = [...a], B = [...b];
  let prev = Array.from({ length: B.length + 1 }, (_, i) => i);
  for (let i = 1; i <= A.length; i++) {
    const cur = [i];
    for (let j = 1; j <= B.length; j++) {
      cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (A[i - 1] === B[j - 1] ? 0 : 1));
    }
    prev = cur;
  }
  return prev[B.length];
}

function tolerance(word: string): number {
  const n = [...word].length;
  return n <= 1 ? 0 : n <= 4 ? 1 : 2;
}

/** A transcrição tem as peças de estrutura exatas, na ordem, e palavras parecidas no lugar? */
export function structuralMatch(said: string, form: string): boolean {
  const T = [...soundBlind(said)];
  const toks = tokens(form).map((t) => [...soundBlind(t)]);
  const memo = new Map<string, boolean>();
  const go = (ti: number, pos: number): boolean => {
    const k = `${ti}:${pos}`;
    if (memo.has(k)) return memo.get(k)!;
    let r = false;
    if (ti === toks.length) r = pos === T.length;
    else {
      const tok = toks[ti];
      const word = tok.join("");
      if (STRUCTURE.has(word) || STRUCTURE.has(soundBlind(word))) {
        r = T.slice(pos, pos + tok.length).join("") === word && go(ti + 1, pos + tok.length);
      } else {
        // Palavra: perto o bastante na grafia, ou com as mesmas consoantes (diferença só de vogal:
        // さむい ouvido como さみ). Consoante diferente (わるい × くろい) continua sendo outra palavra.
        const tol = tolerance(word);
        const skel = skeleton(word);
        for (let L = Math.max(1, tok.length - tol - 1); L <= tok.length + tol + 1 && !r; L++) {
          if (pos + L > T.length) break;
          const sub = T.slice(pos, pos + L).join("");
          const d = levenshtein(sub, word);
          const close = d <= tol || (skel !== "" && skeleton(sub) === skel && d <= tol + 1);
          r = close && go(ti + 1, pos + L);
        }
      }
    }
    memo.set(k, r);
    return r;
  };
  return go(0, 0);
}

export type LocalVerdict =
  | { verdict: "correct"; how: "exact" | "sound" | "structure"; said: string }
  | { verdict: "correct_with_note"; note: string; said: string }
  | { verdict: "known_error"; error: KnownError; said: string }
  | { verdict: "unknown" };

const forms = (patterns: string[] = []) => patterns.flatMap(expandForms);

/** Trechos candidatos: do fim para o começo (só a última tentativa conta; autocorreção não pesa). */
export function candidates(t: Transcript): string[] {
  const segs = t.japanese.map((j) => j.kana).filter((k) => normalize(k));
  const out: string[] = [];
  for (let k = 1; k <= segs.length; k++) out.push(segs.slice(-k).join(""));
  return out;
}

function classify(said: string, step: Pick<ElicitStep, "expect" | "accept_with_note" | "known_errors">): LocalVerdict {
  const s = normalize(said);
  const exp = forms(step.expect);
  const notes = step.accept_with_note ?? [];
  const errs = step.known_errors ?? [];
  if (exp.some((f) => normalize(f) === s)) return { verdict: "correct", how: "exact", said };
  for (const n of notes) if (forms([n.form]).some((f) => normalize(f) === s)) return { verdict: "correct_with_note", note: n.note, said };
  for (const e of errs) if (forms(e.heard).some((f) => normalize(f) === s)) return { verdict: "known_error", error: e, said };
  const sb = soundBlind(s);
  if (exp.some((f) => soundBlind(f) === sb)) return { verdict: "correct", how: "sound", said };
  for (const e of errs) if (forms(e.heard).some((f) => soundBlind(f) === sb)) return { verdict: "known_error", error: e, said };
  if (exp.some((f) => structuralMatch(s, f))) return { verdict: "correct", how: "structure", said };
  for (const n of notes) if (forms([n.form]).some((f) => structuralMatch(s, f))) return { verdict: "correct_with_note", note: n.note, said };
  for (const e of errs) if (forms(e.heard).some((f) => structuralMatch(s, f))) return { verdict: "known_error", error: e, said };
  return { verdict: "unknown" };
}

/** Primeira tentativa: expect → accept_with_note → known_errors, nessa ordem, em cada nível de tolerância. */
export function matchAttempt(t: Transcript, step: Pick<ElicitStep, "expect" | "accept_with_note" | "known_errors">): LocalVerdict {
  // Todos os trechos finais (autocorreção: só a última tentativa conta); vence o melhor veredito.
  // Sem isso, わるい / です / か casaria o erro previsto "か" no trecho mais curto.
  const rank = { correct: 0, correct_with_note: 1, known_error: 2, unknown: 3 } as const;
  let best: LocalVerdict = { verdict: "unknown" };
  for (const c of candidates(t)) {
    const v = classify(c, step);
    if (rank[v.verdict] < rank[best.verdict]) best = v;
  }
  return best;
}

/** Nova tentativa e andaime: só compara com expect. */
export function matchRetry(t: Transcript, expect: string[]): boolean {
  return candidates(t).some((c) => classify(c, { expect }).verdict === "correct");
}

/** Comandos ditos em voz alta, achados no texto da chamada 1. */
export function detectCommand(t: Transcript): "repeat" | "dont_know" | "hint" | null {
  const s = t.full_text.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
  if (/\b(repet\w*|de novo|outra vez|nao (entendi|ouvi))\b/.test(s)) return "repeat";
  if (/\b(nao sei|nao lembro|esqueci)\b/.test(s)) return "dont_know";
  if (/\bdica\b/.test(s)) return "hint";
  return null;
}
