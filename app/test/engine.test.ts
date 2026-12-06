import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import { Engine } from "../src/engine/engine";
import type { AI, Clip, Heard, Log, Mic, Player } from "../src/engine/ports";
import type { Evaluation, Lesson, Segment, Transcript } from "../src/engine/types";

const full: Lesson = parse(readFileSync(new URL("../../roteiro/licao-01.yaml", import.meta.url), "utf-8"));
const only = (...ids: string[]): Lesson => ({ ...full, steps: full.steps.filter((s) => ids.includes(s.id)) });

/** Aluno falso: cada resposta é uma lista de kana ou um comando. */
function harness(answers: (string[] | "repeat" | "dont_know" | "skip" | "pause")[], evaluation?: Partial<Evaluation>) {
  const played: string[] = [];
  const events: Record<string, unknown>[] = [];
  let evaluated = 0;
  const clips = new Map<Clip, Transcript>();
  const player: Player = {
    play: async (s: Segment) => void played.push("pt" in s ? `pt:${s.pt}` : "ja" in s ? `ja:${s.ja}` : "PAUSE"),
    playClip: async () => void played.push("CLIP"),
    speak: async (t) => void played.push(`tts:${t}`),
  };
  const mic: Mic = {
    listen: async (): Promise<Heard> => {
      const a = answers.shift();
      if (a === undefined) throw new Error("o motor pediu mais respostas do que o teste deu");
      if (typeof a === "string") return { kind: "command", command: a };
      const clip: Clip = { data: new Blob(), mime: "audio/mp4", durationMs: 1000 };
      clips.set(clip, { full_text: a.join(" "), japanese: a.map((kana) => ({ kana, romaji: "" })), unclear: false });
      return { kind: "audio", clip };
    },
  };
  const ai: AI = {
    transcribe: async (c) => clips.get(c)!,
    evaluate: async () => {
      evaluated++;
      return { verdict: "wrong", attempt: "", errors: [], feedback_pt: "Quase.", ...evaluation };
    },
  };
  const log: Log = { event: (e) => void events.push(e), saveClip: async (n) => `${n}.m4a` };
  return { deps: { player, mic, ai, log, wait: async () => {} }, played, events, evaluated: () => evaluated, left: () => answers.length };
}

describe("motor", () => {
  it("explain toca e segue; fim da lição", async () => {
    const h = harness([]);
    await new Engine(only("s01"), h.deps).run();
    expect(h.played[0]).toMatch(/^pt:Oi! Antes de tudo/);
    expect(h.played.at(-1)).toBe("pt:Até a próxima!");
  });

  it("model: grava, toca o nativo e depois o aluno, sem IA", async () => {
    const h = harness([["です"]]);
    await new Engine(only("s04"), h.deps).run();
    const i = h.played.indexOf("CLIP");
    expect(h.played[i - 1]).toBe("ja:です");
    expect(h.played.slice(i + 1, i + 2)[0]).toMatch(/^pt:Repara que o u do fim/); // note depois
    expect(h.events.some((e) => e.type === "repeat")).toBe(true);
    expect(h.evaluated()).toBe(0);
  });

  it("elicit certo: affirm + eco, sem chamada 2", async () => {
    const h = harness([["あなです"]]);
    await new Engine(only("s06"), h.deps).run();
    expect(h.played).toContain("ja:アナです");
    expect(h.evaluated()).toBe(0);
    expect(h.events.find((e) => e.type === "attempt")).toMatchObject({ verdict: "correct", source: "local" });
  });

  it("contexto é dito antes da pergunta", async () => {
    const h = harness([["まりおさんです"]]);
    await new Engine(only("s09"), h.deps).run();
    expect(h.played[0]).toMatch(/^pt:Outra situação/);
    expect(h.played[1]).toMatch(/^pt:Como você diria agora/);
  });

  it("erro previsto: dica do próprio erro e nova tentativa certa", async () => {
    const h = harness([["ですあな"], ["あなです"]]);
    await new Engine(only("s06"), h.deps).run();
    expect(h.played).toContain("pt:Quase! Em japonês é Ana sou. O です fica no fim.");
    expect(h.events.find((e) => e.type === "retry")).toMatchObject({ ok: true });
    expect(h.evaluated()).toBe(0);
  });

  it("erro não previsto: chamada 2, dica, erra de novo, forma certa e repetição", async () => {
    const h = harness([["さむいです"], ["さむいです"], ["わるいです"]]);
    await new Engine(only("s20"), h.deps).run();
    expect(h.evaluated()).toBe(1);
    expect(h.played).toContain("tts:Quase.");
    expect(h.played).toContain("pt:A forma certa é:");
    expect(h.events.filter((e) => e.type === "repeat")).toHaveLength(1);
    expect(h.left()).toBe(0);
  });

  it("erro previsto, erra de novo: dica mais forte (hints[0]) e segunda tentativa", async () => {
    // s09 na sessão de 22/11: マリオです duas vezes; a dica do erro não levou ao さん
    const h = harness([["まりおです"], ["まりおです"], ["まりおさんです"]]);
    await new Engine(only("s09"), h.deps).run();
    const hint = h.played.findIndex((p) => p.startsWith("pt:Hum, pensa em quem é o Mario"));
    const stronger = h.played.findIndex((p) => p === "pt:" + (full.steps.find((s) => s.id === "s09") as any).hints[0].pt);
    expect(hint).toBeGreaterThan(-1);
    expect(stronger).toBeGreaterThan(hint);
    expect(h.events.filter((e) => e.type === "retry").map((e) => e.ok)).toEqual([false, true]);
    expect(h.events.some((e) => e.type === "repeat")).toBe(false);
  });

  it("'repete' toca a pergunta de novo; 'não sei' vai para a dica", async () => {
    const h = harness(["repeat", "dont_know", ["まりおです"]]);
    await new Engine(only("s07"), h.deps).run();
    expect(h.played.filter((p) => p.startsWith("pt:Como você diria: é o Mario?")).length).toBe(2);
    expect(h.played).toContain("pt:O nome, Mario. Depois, です.");
  });

  it("chamada 2 diz que está certo: aceita", async () => {
    const h = harness([["いいですね"]], { verdict: "correct" });
    await new Engine(only("s14"), h.deps).run();
    expect(h.evaluated()).toBe(1);
    expect(h.played).toContain("ja:いいです");
  });

  it("s22: só か é erro previsto; a frase inteira picotada é certa", async () => {
    const h = harness([["か"], ["わるい", "です", "か"]]);
    await new Engine(only("s22"), h.deps).run();
    expect(h.played).toContain("pt:Isso é só o ponto de interrogação. Agora diga a frase toda, é ruim, com ele no fim.");
    expect(h.events.find((e) => e.type === "retry")).toMatchObject({ ok: true });
  });

  it("pausa: nada novo toca até retomar; pausa na escuta descarta e ouve de novo", async () => {
    const h = harness(["pause", ["あなです"]]);
    const e = new Engine(only("s06"), h.deps);
    e.pause();
    const run = e.run();
    await new Promise((r) => setTimeout(r, 20));
    expect(h.played).toEqual([]);
    e.resume();
    await run;
    expect(h.left()).toBe(0);
    expect(h.played).toContain("ja:アナです");
    expect(h.events.find((x) => x.type === "attempt")).toMatchObject({ verdict: "correct" });
  });

  it("parar durante a pausa encerra sem tocar mais nada", async () => {
    const h = harness([]);
    const e = new Engine(only("s01", "s06"), h.deps);
    e.pause();
    const run = e.run();
    e.stop();
    await run;
    expect(h.played).toEqual([]);
  });

  it("lição inteira roda com respostas certas", async () => {
    const answers = full.steps.flatMap((s) =>
      s.type === "model" ? [[s.expect[0]]] : s.type === "elicit" ? [[s.expect![0]]] : []);
    const h = harness(answers);
    await new Engine(full, h.deps).run();
    expect(h.left()).toBe(0);
    expect(h.evaluated()).toBe(0);
  });
});
