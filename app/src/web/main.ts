// Tela mínima: escolher a lição, rodar o motor, botões de comando.
import { Engine } from "../engine/engine";
import type { Status } from "../engine/ports";
import type { Lesson } from "../engine/types";
import { OPUS, ServerAI, ServerLog, WebMic, WebPlayer } from "./adapters";

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;

interface Settings {
  showHeard: boolean;
  silence: number; // segundos
}
const DEFAULTS: Settings = { showHeard: true, silence: 2.5 };
function loadSettings(): Settings {
  try {
    return { ...DEFAULTS, ...JSON.parse(localStorage.getItem("settings") ?? "{}") };
  } catch {
    return DEFAULTS;
  }
}
function saveSettings(s: Settings) {
  try {
    localStorage.setItem("settings", JSON.stringify(s));
  } catch {
    /* sem armazenamento: tudo bem */
  }
}

const settings = loadSettings();
const player = new WebPlayer();
const mic = new WebMic({ silenceAnswerMs: settings.silence * 1000, silenceRepeatMs: 1500, maxMs: 45000 });
let engine: Engine | null = null;
let lesson: Lesson | null = null;

function show(screen: "home" | "lesson") {
  $("home").hidden = screen !== "home";
  $("lesson").hidden = screen !== "lesson";
}

async function home() {
  show("home");
  $<HTMLInputElement>("opt-heard").checked = settings.showHeard;
  $<HTMLInputElement>("opt-silence").value = String(settings.silence);
  $("silence-val").textContent = `${settings.silence.toFixed(1)} s`;
  const list = await (await fetch("/api/lessons")).json();
  $("lessons").innerHTML = list
    .map((l: { lesson: string; title: string; steps: number; audio_missing: number }) =>
      `<button class="lesson-btn" data-n="${l.lesson}"><b>${l.lesson}</b> ${escapeHtml(l.title)}<small>${l.steps} passos${
        l.audio_missing ? ` · ⚠ ${l.audio_missing} falas sem áudio (geradas na hora)` : ""}</small></button>`)
    .join("");
  document.querySelectorAll<HTMLButtonElement>(".lesson-btn").forEach((b) => (b.onclick = () => pick(b.dataset.n!)));
}

async function pick(n: string) {
  player.unlock(); // primeiro toque: libera o áudio no iOS
  lesson = await (await fetch(`/api/lesson/${n}`)).json();
  const saved = Number(safeGet(`progress-${n}`) ?? 0);
  const from = saved > 0 && saved < lesson!.steps.length && confirm(`Continuar do passo ${lesson!.steps[saved].id}? (Cancelar = do começo)`) ? saved : 0;
  start(from);
}

async function start(from: number) {
  if (!lesson) return;
  show("lesson");
  $("title").textContent = `${lesson.lesson} · ${lesson.title}`;
  $("heard").textContent = "";
  const log = await ServerLog.start(lesson.lesson, lesson.version);
  log.event({ type: "client", opus: OPUS });
  const ids = lesson.steps.map((s) => s.id);
  engine = new Engine(lesson, { player, mic, ai: new ServerAI(), log, onStatus: (s) => status(s, ids) });
  try {
    await engine.run(from);
  } catch (e) {
    status({ state: "result", step: "", verdict: `erro: ${(e as Error).message}` }, ids);
    console.error(e);
    return;
  }
}

function status(s: Status, ids: string[]) {
  const body = document.body;
  body.dataset.state = s.state;
  if ("step" in s && s.step) {
    const i = ids.indexOf(s.step);
    if (i >= 0) {
      $("progress").textContent = `${s.step} · ${i + 1}/${ids.length}`;
      safeSet(`progress-${lesson!.lesson}`, String(i));
    }
  }
  switch (s.state) {
    case "playing":
      $("state").innerHTML = "🔊<small>ouça</small>";
      break;
    case "listening":
      $("state").innerHTML = s.kind === "repeat" ? "🎙️<small>repita</small>" : "🎙️<small>sua vez</small>";
      break;
    case "thinking":
      $("state").innerHTML = "…<small>pensando</small>";
      break;
    case "result":
      if (settings.showHeard) {
        const label: Record<string, string> = {
          correct: "✓", correct_with_note: "✓ (nota)", known_error: "erro previsto", wrong: "✗",
          no_attempt: "sem tentativa", off_script: "fora do roteiro", not_caught: "não entendi", command: "comando",
        };
        $("heard").textContent = `${label[s.verdict] ?? s.verdict}${s.heard ? ` · ouvi: ${s.heard}` : ""}${s.source === "ai" ? " · (IA)" : ""}`;
      }
      break;
    case "done":
      $("state").textContent = "Fim";
      safeSet(`progress-${lesson!.lesson}`, "0");
      break;
  }
}

function escapeHtml(s: string) {
  return s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!);
}
function safeGet(k: string) {
  try {
    return localStorage.getItem(k);
  } catch {
    return null;
  }
}
function safeSet(k: string, v: string) {
  try {
    localStorage.setItem(k, v);
  } catch {
    /* ignora */
  }
}

// ---------- botões

$("btn-done").onclick = () => mic.press("done");
$("btn-repeat").onclick = () => (mic.listening ? mic.press("repeat") : undefined);
$("btn-dontknow").onclick = () => (mic.listening ? mic.press("dont_know") : undefined);
$("btn-hint").onclick = () => (mic.listening ? mic.press("hint") : undefined);
$("btn-skip").onclick = () => {
  if (mic.listening) mic.press("skip");
  else player.stop();
};
$("btn-stop").onclick = () => {
  engine?.stop();
  mic.press("skip");
  player.stop();
  home();
};
mic.onLevel = (level, speaking) => {
  $("level").style.transform = `scaleX(${level})`;
  $("level").classList.toggle("speaking", speaking);
};
$<HTMLInputElement>("opt-heard").onchange = (e) => {
  settings.showHeard = (e.target as HTMLInputElement).checked;
  saveSettings(settings);
};
$<HTMLInputElement>("opt-silence").oninput = (e) => {
  settings.silence = Number((e.target as HTMLInputElement).value);
  mic.settings.silenceAnswerMs = settings.silence * 1000;
  $("silence-val").textContent = `${settings.silence.toFixed(1)} s`;
  saveSettings(settings);
};

player.load().then(home);
