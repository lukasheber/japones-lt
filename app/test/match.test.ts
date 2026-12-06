import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import { canonical, detectCommand, expandForms, matchAttempt, matchRetry, normalize, soundBlind, tokens } from "../src/engine/match";
import type { ElicitStep, Lesson, Transcript } from "../src/engine/types";

const lesson: Lesson = parse(readFileSync(new URL("../../roteiro/licao-01.yaml", import.meta.url), "utf-8"));
const step = (id: string) => lesson.steps.find((s) => s.id === id) as ElicitStep;
const tr = (...kana: string[]): Transcript => ({ full_text: kana.join(" "), japanese: kana.map((k) => ({ kana: k, romaji: "" })), unclear: false });
const verdict = (id: string, ...kana: string[]) => matchAttempt(tr(...kana), step(id)).verdict;

describe("normalização", () => {
  it("katakana, espaços, を e ー", () => {
    expect(normalize("アナ です")).toBe("あなです");
    expect(normalize("みずをください")).toBe("みずおください");
    expect(normalize("ビール")).toBe("びいる");
  });
  it("cego para som: vogal longa e っ", () => {
    expect(soundBlind("いいです")).toBe(soundBlind("いです"));
    expect(soundBlind("きって")).toBe(soundBlind("きて"));
    expect(soundBlind("たなかさあんです")).toBe(soundBlind("たなかさんです"));
  });
  it("expande opcionais e alternativas", () => {
    expect(expandForms("みず(を)ください").sort()).toEqual(["みずください", "みずをください"]);
    expect(expandForms("[いい|わるい]です").sort()).toEqual(["いいです", "わるいです"]);
    expect(canonical("みず(を) [ください|おねがいします]")).toBe("みずをください");
  });
  it("は e わ são a mesma coisa (partícula e こんにちは)", () => {
    expect(normalize("かれは")).toBe(normalize("かれわ"));
    expect(normalize("こんにちは")).toBe(normalize("こんにちわ"));
    const s = { expect: ["かれ は ビール (を) のみます"] } as ElicitStep;
    expect(matchAttempt(tr("かれわびいるのみます"), s).verdict).toBe("correct");
    expect(matchAttempt(tr("かれわ びーる お のみます"), s).verdict).toBe("correct");
    // a partícula continua sendo estrutura: trocar は por が não passa
    expect(matchAttempt(tr("かれがびいるのみます"), s).verdict).toBe("unknown");
  });
  it("separa estrutura do fim da palavra", () => {
    expect(tokens("わるいですか")).toEqual(["わるい", "です", "か"]);
    expect(tokens("マリオさんです")).toEqual(["まりお", "さん", "です"]);
    expect(tokens("ともだち と いった")).toEqual(["ともだち", "と", "いった"]);
  });
});

// Casos tirados das transcrições reais do teste de 22/11/2026 (teste-transcricao/resultados).
describe("lição 01 com transcrições reais", () => {
  it("s06 'sou a Ana'", () => {
    expect(verdict("s06", "あなです")).toBe("correct");
    expect(verdict("s06", "アナデス")).toBe("correct");
    expect(verdict("s06", "あなたです")).toBe("correct"); // 3.1 Flash-Lite ouviu "anata": palavra parecida, estrutura certa
    expect(verdict("s06", "です", "あな")).toBe("known_error"); // ordem do português
    expect(verdict("s06", "あなさんです")).toBe("unknown"); // さん em si mesmo: vai para a chamada 2
  });
  it("só a última tentativa conta", () => {
    expect(verdict("s06", "ですあな", "あなです")).toBe("correct");
    expect(verdict("s06", "あな", "です")).toBe("correct");
  });
  it("s09 さん pelo contexto", () => {
    expect(verdict("s09", "マリオさんです")).toBe("correct");
    expect(verdict("s09", "まりうさんです")).toBe("correct"); // sotaque: Máriu
    expect(verdict("s09", "マリオです")).toBe("known_error");
    expect(verdict("s09", "まりうです")).toBe("known_error"); // sem さん, mesmo com o nome mal ouvido
  });
  it("s14 vogal longa nunca é erro", () => {
    expect(verdict("s14", "いいです")).toBe("correct");
    expect(verdict("s14", "いです")).toBe("correct");
    expect(verdict("s14", "わるいです")).toBe("unknown"); // palavra errada: chamada 2
  });
  it("s22 か é estrutura: exato", () => {
    expect(verdict("s22", "わるいですか")).toBe("correct");
    expect(verdict("s22", "わるい", "です", "か")).toBe("correct");
    expect(verdict("s22", "わるいです")).toBe("known_error");
    expect(verdict("s22", "わろいですか")).toBe("correct"); // vogal trocada numa palavra: tolerado, o eco corrige
    expect(verdict("s22", "くろいです")).toBe("unknown"); // palavra longe demais e sem か
  });
  it("s27 (sessão de 22/11): さむい ouvido como さみ não é erro", () => {
    expect(verdict("s27", "さみですか")).toBe("correct"); // o aluno disse さむいですか; o Flash-Lite ouviu さみ
    expect(verdict("s27", "すむいですか")).toBe("correct"); // vogal trocada
    expect(verdict("s27", "わるいですか")).toBe("unknown"); // outra palavra (consoantes diferentes)
    expect(verdict("s27", "さむいです")).toBe("known_error"); // sem か: erro previsto desde o uso de 22/11
  });
  it("nova tentativa compara só com expect", () => {
    expect(matchRetry(tr("わるいですか"), step("s22").expect!)).toBe(true);
    expect(matchRetry(tr("わるいです"), step("s22").expect!)).toBe(false);
  });
});

describe("pergunta informal com ？", () => {
  it("o ？ não conta na comparação, mas fica no eco", () => {
    expect(matchAttempt(tr("さむい"), { expect: ["さむい？"] }).verdict).toBe("correct");
    expect(matchAttempt(tr("さむい？"), { expect: ["さむい"] }).verdict).toBe("correct");
    expect(canonical("さむい？")).toBe("さむい？");
  });
});

describe("comandos por voz", () => {
  const t = (full_text: string): Transcript => ({ full_text, japanese: [], unclear: false });
  it("acha os comandos", () => {
    expect(detectCommand(t("Pode repetir a pergunta?"))).toBe("repeat");
    expect(detectCommand(t("Não sei. Esqueci essa."))).toBe("dont_know");
    expect(detectCommand(t("Me dá uma dica"))).toBe("hint");
    expect(detectCommand(t("Então, sou a Ana"))).toBe(null);
  });
});
