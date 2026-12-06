// Tela: nome do aluno, mapa do curso, lição com o sensei, pausa e fim de lição.
// O texto da lição nunca aparece: o app é um tutor falado.
import { Engine } from "../engine/engine";
import type { Status } from "../engine/ports";
import type { Lesson } from "../engine/types";
import { OPUS, ServerAI, ServerLog, WebMic, WebPlayer, post } from "./adapters";
import { Sensei } from "./sensei";

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!);

// ---------- dados

interface Progress { step: number; total: number; done: boolean; completions?: number }
interface User { id: string; name: string; progress: Record<string, Progress> }
interface LessonInfo { lesson: string; title: string; steps: number; segments: number; audio_missing: number }
interface Course { total: number; blocks: { id: string; title: string; from: number; to: number }[]; lessons: LessonInfo[] }

interface Settings { showHeard: boolean; silence: number }
const DEFAULTS: Settings = { showHeard: false, silence: 2.5 };
const store = {
  get<T>(k: string, d: T): T {
    try {
      const v = localStorage.getItem(k);
      return v ? { ...d, ...JSON.parse(v) } : d;
    } catch {
      return d;
    }
  },
  set(k: string, v: unknown) {
    try {
      if (v === null) localStorage.removeItem(k);
      else localStorage.setItem(k, JSON.stringify(v));
    } catch {
      /* sem armazenamento: tudo bem */
    }
  },
};

const settings = store.get<Settings>("settings", DEFAULTS);
const player = new WebPlayer();
const mic = new WebMic({ silenceAnswerMs: settings.silence * 1000, silenceRepeatMs: 1500, maxMs: 45000 });
const sensei = new Sensei($("sensei"));
const homeSensei = new Sensei($("home-sensei"));
const welcomeSensei = new Sensei($("welcome-sensei"));
const doneSensei = new Sensei($("done-sensei"));

let user: User | null = null;
let course: Course | null = null;
let engine: Engine | null = null;
let lesson: Lesson | null = null;
let stepIndex = 0;
let voice: "pt" | "ja" | "you" | null = null;
let cheer = false;
let wakeLock: { release(): Promise<void> } | null = null;

/** Lição jogável: existe e tem quase todo o áudio (o que falta é gerado na hora, pouco). */
const playable = (l: LessonInfo) => l.audio_missing <= Math.max(5, l.segments * 0.05);

// ---------- telas

type Screen = "welcome" | "home" | "lesson" | "done";
function show(s: Screen) {
  for (const id of ["welcome", "home", "lesson", "done"]) $(id).hidden = id !== s;
  document.body.dataset.screen = s;
  window.scrollTo(0, 0);
}

function toast(msg: string) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.add("on");
  setTimeout(() => t.classList.remove("on"), 3200);
}

// ---------- entrada: nome

function welcome() {
  show("welcome");
  welcomeSensei.mood("happy");
  const input = $<HTMLInputElement>("name");
  input.value = "";
  setTimeout(() => input.focus(), 50);
}

$<HTMLFormElement>("name-form").onsubmit = async (e) => {
  e.preventDefault();
  const name = $<HTMLInputElement>("name").value.trim();
  if (!name) return;
  try {
    await login(name);
    home();
  } catch (err) {
    toast(`Não deu para entrar: ${(err as Error).message}`);
  }
};

async function login(name: string) {
  user = await post<User>("/api/user", JSON.stringify({ name }));
  store.set("user", { name: user.name });
  player.user = user.id;
}

$("switch-user").onclick = () => {
  store.set("user", null);
  user = null;
  welcome();
};

// ---------- início: progresso no curso e mapa das lições

function hello() {
  const h = new Date().getHours();
  return h < 12 ? "おはよう" : h < 18 ? "こんにちは" : "こんばんは";
}

async function home() {
  if (!user) return welcome();
  show("home");
  homeSensei.mood("idle");
  $("hello").textContent = `${hello()}, ${user.name}!`;
  $("switch-user").textContent = `Não é ${user.name}? Trocar`;
  $<HTMLInputElement>("opt-heard").checked = settings.showHeard;
  $<HTMLInputElement>("opt-silence").value = String(settings.silence);
  $("silence-val").textContent = `${settings.silence.toFixed(1)} s`;
  try {
    course = await (await fetch("/api/course")).json();
  } catch {
    $("trail").textContent = "Sem conexão com o servidor.";
    return;
  }
  renderHome();
}

function nextLesson(): { info: LessonInfo; resume: boolean } | null {
  const ls = course!.lessons.filter(playable);
  const p = user!.progress;
  const started = ls.find((l) => p[l.lesson] && !p[l.lesson].done && p[l.lesson].step > 0);
  if (started) return { info: started, resume: true };
  const fresh = ls.find((l) => !p[l.lesson]?.done);
  return fresh ? { info: fresh, resume: false } : ls.length ? { info: ls[ls.length - 1], resume: false } : null;
}

function renderHome() {
  const c = course!;
  const p = user!.progress;
  const done = c.lessons.filter((l) => p[l.lesson]?.done).length;
  const ready = c.lessons.filter(playable).length;
  $("course-count").innerHTML = `<b>${done}</b> de ${c.total} lições`;
  $("course-sub").textContent = `${ready} ${ready === 1 ? "pronta" : "prontas"} para jogar · as outras vêm aos poucos`;
  $<HTMLElement>("course-bar").style.setProperty("--p", String(done / c.total));
  const ring = 2 * Math.PI * 34;
  $("course-ring").setAttribute("stroke-dasharray", `${(ring * done) / c.total} ${ring}`);
  $("course-ring").style.opacity = done ? "1" : "0";
  $("course-pct").textContent = `${Math.round((100 * done) / c.total)}%`;

  const next = nextLesson();
  const cont = $("continue");
  if (next) {
    const pr = p[next.info.lesson];
    const frac = next.resume ? pr.step / pr.total : 0;
    cont.hidden = false;
    cont.innerHTML = `<span class="cont-kicker">${next.resume ? "Continuar de onde parou" : p[next.info.lesson]?.done ? "Revisar" : "Próxima lição"}</span>
      <span class="cont-title">Lição ${next.info.lesson} · ${esc(next.info.title)}</span>
      <span class="minibar" style="--p:${frac}"></span>
      <span class="cont-go">${next.resume ? `passo ${pr.step + 1} de ${pr.total}` : `${next.info.steps} passos`} <b>▶</b></span>`;
    cont.onclick = () => open(next.info, next.resume ? "resume" : "start");
  } else cont.hidden = true;

  const byNum = new Map(c.lessons.map((l) => [Number(l.lesson), l]));
  let html = "";
  for (const b of c.blocks) {
    const nums = Array.from({ length: b.to - b.from + 1 }, (_, i) => b.from + i);
    const have = nums.filter((n) => byNum.has(n));
    const bdone = have.filter((n) => p[byNum.get(n)!.lesson]?.done).length;
    const num = Number(b.id.slice(1));
    if (!have.length) {
      html += `<div class="block future"><div class="block-head"><span class="block-n">${num}</span>
        <span class="block-t">${esc(b.title)}</span><span class="tag">em breve</span></div></div>`;
      continue;
    }
    html += `<div class="block"><div class="block-head"><span class="block-n">${num}</span>
      <span class="block-t">${esc(b.title)}</span><span class="block-c">${bdone}/${nums.length}</span></div><ol class="lessons">`;
    for (const n of nums) {
      const l = byNum.get(n);
      if (!l) {
        html += `<li class="node locked"><span class="dot">${String(n).padStart(2, "0")}</span><span class="node-t">em breve</span></li>`;
        continue;
      }
      const pr = p[l.lesson];
      const ok = playable(l);
      const state = !ok ? "locked" : pr?.done ? "done" : pr && pr.step > 0 ? "started" : next?.info.lesson === l.lesson ? "current" : "open";
      const frac = pr?.done ? 1 : pr ? pr.step / pr.total : 0;
      html += `<li class="node ${state}" ${ok ? `data-n="${l.lesson}" role="button" tabindex="0"` : ""}>
        <span class="dot">${state === "done" ? "✓" : l.lesson}</span>
        <span class="node-t">${esc(l.title)}${!ok ? `<small>áudio em preparação</small>` : state === "started" ? `<small>passo ${pr.step + 1} de ${pr.total}</small>` : pr?.done && (pr.completions ?? 1) > 1 ? `<small>feita ${pr.completions}×</small>` : ""}</span>
        ${state === "started" ? `<span class="ring" style="--p:${frac}"></span>` : ""}</li>`;
    }
    html += "</ol></div>";
  }
  $("trail").innerHTML = html;
  document.querySelectorAll<HTMLElement>(".node[data-n]").forEach((el) => {
    const go = () => {
      const l = byNum.get(Number(el.dataset.n))!;
      const pr = p[l.lesson];
      if (pr && !pr.done && pr.step > 0) ask(l);
      else open(l, "start");
    };
    el.onclick = go;
    el.onkeydown = (e) => (e.key === "Enter" || e.key === " ") && go();
  });
}

/** Lição começada: continuar ou recomeçar? */
function ask(l: LessonInfo) {
  const pr = user!.progress[l.lesson];
  $("sheet-title").textContent = `Lição ${l.lesson} · ${l.title}`;
  $("sheet-text").textContent = `Você parou no passo ${pr.step + 1} de ${pr.total}.`;
  $("sheet").hidden = false;
  $("sheet-resume").onclick = () => ((($("sheet").hidden = true), open(l, "resume")));
  $("sheet-restart").onclick = () => ((($("sheet").hidden = true), open(l, "start")));
}
$("sheet-cancel").onclick = () => ($("sheet").hidden = true);

// ---------- lição

async function open(info: LessonInfo, how: "start" | "resume") {
  player.unlock(); // primeiro toque: libera o áudio no iOS
  try {
    lesson = await (await fetch(`/api/lesson/${info.lesson}`)).json();
  } catch {
    return toast("Não consegui carregar a lição.");
  }
  const saved = user!.progress[info.lesson];
  const from = how === "resume" && saved && saved.step < lesson!.steps.length ? saved.step : 0;
  start(from);
}

async function start(from: number) {
  if (!lesson || !user) return;
  show("lesson");
  $("pause").hidden = true;
  $("error").hidden = true;
  $("l-title").textContent = `Lição ${lesson.lesson}`;
  $("l-sub").textContent = lesson.title;
  $("heard").textContent = "";
  stepIndex = from;
  bar();
  cheer = false;
  setVoice(null);
  pill("", "Preparando…");
  sensei.mood("idle");
  keepAwake(true);
  const ids = lesson.steps.map((s) => s.id);
  try {
    const log = await ServerLog.start(lesson.lesson, lesson.version, user.id);
    log.event({ type: "client", opus: OPUS, user: user.id });
    engine = new Engine(lesson, { player, mic, ai: new ServerAI(user.id), log, onStatus: (s) => status(s, ids) });
    const mine = engine;
    await engine.run(from);
    if (engine === mine && !mine.paused) await finished();
  } catch (e) {
    console.error(e);
    const err = e as Error;
    $("error-text").textContent = err.name === "NotAllowedError" || /permission/i.test(err.message)
      ? "Preciso do microfone para ouvir você. Libere o acesso ao microfone para este site (no iPhone: botão aA na barra de endereço → Ajustes do Site → Microfone) e toque em Tentar de novo."
      : err.message;
    $("error").hidden = false;
    sensei.mood("oops");
  }
}

function bar() {
  const n = lesson!.steps.length;
  $<HTMLElement>("l-bar").style.setProperty("--p", String(stepIndex / n));
  $("l-count").textContent = `${Math.min(stepIndex + 1, n)}/${n}`;
}

function saveProgress(done = false) {
  if (!user || !lesson) return;
  const n = lesson.steps.length;
  const p = (user.progress[lesson.lesson] ??= { step: 0, total: n, done: false });
  p.total = n;
  if (done) {
    p.done = true;
    p.step = 0;
    p.completions = (p.completions ?? 0) + 1;
  } else p.step = stepIndex;
  post("/api/progress", JSON.stringify({ user: user.id, lesson: lesson.lesson, step: stepIndex, total: n, done })).catch((e) =>
    console.error("progresso não salvo:", e));
}

function pill(icon: string, text: string, kind = "") {
  const el = $("pill");
  el.className = `pill ${kind}`;
  el.innerHTML = `${icon ? `<span class="pi">${icon}</span>` : ""}${esc(text)}`;
}

function setVoice(v: typeof voice) {
  voice = v;
  $("stage").dataset.voice = v ?? "";
}

player.onSound = (on) => {
  $("stage").classList.toggle("sound", on);
  sensei.talk(on && voice === "pt");
};

function status(s: Status, ids: string[]) {
  if ("step" in s && s.step) {
    const i = ids.indexOf(s.step);
    if (i >= 0 && i !== stepIndex) {
      stepIndex = i;
      cheer = false;
      bar();
      saveProgress();
    }
  }
  document.body.dataset.state = s.state;
  switch (s.state) {
    case "playing":
      setVoice(s.voice);
      if (s.voice === "pt") {
        sensei.mood(cheer ? "happy" : "talk");
        pill("", "Sensei");
      } else if (s.voice === "ja") {
        sensei.mood(cheer ? "happy" : "listen");
        pill("🇯🇵", "Voz nativa", "ja");
      } else {
        sensei.mood("listen");
        pill("🎧", "Você", "you");
      }
      break;
    case "listening":
      setVoice(null);
      sensei.mood("listen");
      pill("🎙️", s.kind === "repeat" ? "Repita" : "Sua vez!", "mic");
      break;
    case "thinking":
      setVoice(null);
      sensei.mood("think");
      pill("", "Hmm…", "think");
      break;
    case "result": {
      const good = s.verdict === "correct" || s.verdict === "correct_with_note";
      cheer = good;
      sensei.mood(good ? "happy" : s.verdict === "not_caught" ? "think" : "oops");
      if (good) sparkle();
      if (settings.showHeard) {
        const label: Record<string, string> = {
          correct: "✓", correct_with_note: "✓ (nota)", known_error: "erro previsto", wrong: "✗",
          no_attempt: "sem tentativa", off_script: "fora do roteiro", not_caught: "não entendi", command: "comando",
        };
        $("heard").textContent = `${label[s.verdict] ?? s.verdict}${s.heard ? ` · ouvi: ${s.heard}` : ""}${s.source === "ai" ? " · (IA)" : ""}`;
      }
      break;
    }
    case "done":
      setVoice(null);
      break;
  }
}

function sparkle() {
  const host = $("sparkles");
  for (let i = 0; i < 8; i++) {
    const s = document.createElement("span");
    s.textContent = ["✦", "★", "✧", "•"][i % 4];
    const a = (i / 8) * Math.PI * 2 + Math.random() * 0.4;
    s.style.setProperty("--x", `${Math.cos(a) * (70 + Math.random() * 40)}px`);
    s.style.setProperty("--y", `${Math.sin(a) * (60 + Math.random() * 30) - 30}px`);
    host.appendChild(s);
    setTimeout(() => s.remove(), 900);
  }
}

// ---------- pausa

function pause() {
  if (!engine || engine.paused || $("lesson").hidden || !$("error").hidden) return;
  engine.pause();
  player.pause();
  if (mic.listening) mic.press("pause");
  sensei.talk(false);
  sensei.mood("sleep");
  pill("", "Pausado");
  $("pause").hidden = false;
}

function resume() {
  if (!engine) return;
  $("pause").hidden = true;
  player.unlock();
  engine.resume();
  player.resume();
  if (document.body.dataset.state === "listening") sensei.mood("listen");
}

function leave() {
  engine?.stop();
  engine = null;
  if (mic.listening) mic.press("skip");
  player.stop();
  keepAwake(false);
  $("pause").hidden = true;
  home();
}

$("btn-pause").onclick = pause;
$("btn-close").onclick = () => (engine?.paused ? leave() : pause());
$("pause-resume").onclick = resume;
$("pause-leave").onclick = leave;
$("pause-comment").onclick = () => comment(`passo ${lesson?.steps[stepIndex]?.id ?? ""}`);
$("error-retry").onclick = () => start(stepIndex);
$("error-leave").onclick = leave;
document.addEventListener("visibilitychange", () => {
  if (document.hidden) pause(); // tela bloqueada ou outro app: pausa sozinho
  else if (engine && !$("lesson").hidden) keepAwake(true);
});

async function keepAwake(on: boolean) {
  const nav = navigator as Navigator & { wakeLock?: { request(t: "screen"): Promise<{ release(): Promise<void> }> } };
  try {
    if (on && nav.wakeLock && !wakeLock) wakeLock = await nav.wakeLock.request("screen");
    if (!on && wakeLock) {
      await wakeLock.release();
      wakeLock = null;
    }
  } catch {
    wakeLock = null;
  }
}

// ---------- fim da lição

async function finished() {
  saveProgress(true);
  engine = null;
  keepAwake(false);
  show("done");
  doneSensei.mood("happy");
  $("done-title").textContent = `Lição ${lesson!.lesson} concluída!`;
  const nums = course?.lessons.filter(playable).map((l) => l.lesson) ?? [];
  const next = nums[nums.indexOf(lesson!.lesson) + 1];
  $("done-next").textContent = next ? `Próxima: lição ${next} ▶` : "Voltar ao início";
  rating = 0;
  document.querySelectorAll<HTMLButtonElement>(".rate button").forEach((b) => b.classList.remove("on"));
  $<HTMLTextAreaElement>("done-text").value = "";
  confetti();
  $("done-next").onclick = async () => {
    await sendDoneFeedback();
    const info = course?.lessons.find((l) => l.lesson === next);
    if (info) open(info, "start");
    else home();
  };
  $("done-home").onclick = async () => {
    await sendDoneFeedback();
    home();
  };
}

let rating = 0;
document.querySelectorAll<HTMLButtonElement>(".rate button").forEach((b) => {
  b.onclick = () => {
    rating = Number(b.dataset.r);
    document.querySelectorAll(".rate button").forEach((x) => x.classList.toggle("on", x === b));
  };
});

async function sendDoneFeedback() {
  const text = $<HTMLTextAreaElement>("done-text").value.trim();
  if (!rating && !text) return;
  await post("/api/feedback", JSON.stringify({ user: user!.id, lesson: lesson!.lesson, step: "fim", rating, text })).catch(() => {});
  toast("Obrigado pelo comentário!");
}

function confetti() {
  const host = $("confetti");
  host.innerHTML = "";
  const colors = ["#D94B3B", "#F2A65A", "#F6C9D0", "#33406A", "#7FB8A4", "#F5D76E"];
  for (let i = 0; i < 70; i++) {
    const c = document.createElement("i");
    c.style.left = `${Math.random() * 100}%`;
    c.style.background = colors[i % colors.length];
    c.style.animationDelay = `${Math.random() * 0.8}s`;
    c.style.animationDuration = `${2.2 + Math.random() * 1.6}s`;
    c.style.setProperty("--r", `${Math.random() * 720 - 360}deg`);
    c.style.setProperty("--dx", `${Math.random() * 120 - 60}px`);
    host.appendChild(c);
  }
  setTimeout(() => (host.innerHTML = ""), 4500);
}

// ---------- comentários (para quem está testando)

function comment(where: string) {
  $("comment-where").textContent = lesson && !$("lesson").hidden ? `Lição ${lesson.lesson}, ${where}` : "Comentário geral";
  $<HTMLTextAreaElement>("comment-text").value = "";
  $("comment").hidden = false;
  setTimeout(() => $("comment-text").focus(), 50);
}
$("btn-comment").onclick = () => comment("");
$("comment-cancel").onclick = () => ($("comment").hidden = true);
$("comment-send").onclick = async () => {
  const text = $<HTMLTextAreaElement>("comment-text").value.trim();
  if (!text) return;
  const inLesson = lesson && !$("lesson").hidden;
  await post("/api/feedback", JSON.stringify({
    user: user!.id, lesson: inLesson ? lesson!.lesson : "", step: inLesson ? lesson!.steps[stepIndex]?.id : "", text,
  })).then(() => toast("Recebido, obrigado!")).catch(() => toast("Não consegui enviar."));
  $("comment").hidden = true;
};

// ---------- botões da lição

$("btn-done").onclick = () => mic.press("done");
$("btn-repeat").onclick = () => mic.listening && mic.press("repeat");
$("btn-dontknow").onclick = () => mic.listening && mic.press("dont_know");
$("btn-hint").onclick = () => mic.listening && mic.press("hint");
$("btn-skip").onclick = () => (mic.listening ? mic.press("skip") : player.stop());
mic.onLevel = (level, speaking) => {
  $("btn-done").style.setProperty("--lvl", level.toFixed(3));
  $("btn-done").classList.toggle("speaking", speaking);
};
$<HTMLInputElement>("opt-heard").onchange = (e) => {
  settings.showHeard = (e.target as HTMLInputElement).checked;
  store.set("settings", settings);
};
$<HTMLInputElement>("opt-silence").oninput = (e) => {
  settings.silence = Number((e.target as HTMLInputElement).value);
  mic.settings.silenceAnswerMs = settings.silence * 1000;
  $("silence-val").textContent = `${settings.silence.toFixed(1)} s`;
  store.set("settings", settings);
};

// ---------- começo

(async () => {
  await player.load();
  const saved = store.get<{ name: string }>("user", { name: "" });
  if (!saved.name) return welcome();
  try {
    await login(saved.name);
    home();
  } catch {
    welcome();
  }
})();
