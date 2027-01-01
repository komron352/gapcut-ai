"use strict";
const $ = id => document.getElementById(id);
const ICON = {
  menu: "M4 7h16M4 12h16M4 17h16", bell: "M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15zM10 21h4", bolt: "M13 3L5 14h6l-1 7 8-11h-6z", next: "M9 5l7 7-7 7",
  plus: "M12 5v14M5 12h14", send: "M5 12h14M13 6l6 6-6 6", home: "M4 11l8-7 8 7v9h-5v-6H9v6H4z", layers: "M12 3l9 5-9 5-9-5zM3 12.5l9 5 9-5M3 17l9 5 9-5",
  clock: "M12 7v5l3 2M4 12a8 8 0 1 0 3-6.200M4 4v4h4", user: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM5 21v-1a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v1",
  mic: "M12 3a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zM6 11a6 6 0 0 0 12 0M12 17v4M9 21h6", stop: "M7 7h10v10H7z",
  chat: "M4 5h16v11H11l-4 4v-4H4zM8.500 10.500h.01M12 10.500h.01M15.500 10.500h.01", image: "M4 5h16v14H4zM4 16l5-5 4 4 2-2 5 5M15 9h.01", video: "M4 5h16v14H4zM10 9l5 3-5 3z",
  wave: "M3 11v2M6 9v6M9 6v12M12 3v18M15 7v10M18 9v6M21 11v2", box: "M12 3l8 4.500v9L12 21l-8-4.500v-9zM4 7.500l8 4.500 8-4.500M12 12v9", grid: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z",
  phone: "M6 3h3l2 5-2.500 1.500a11 11 0 0 0 5 5L15 12l5 2v3a3 3 0 0 1-3 3A14 14 0 0 1 3 6a3 3 0 0 1 3-3z", date: "M4 6h16v14H4zM4 10h16M8 3v5M16 3v5", alarm: "M12 21a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM12 9v4l3 2M4 5l3-2M20 5l-3-2",
  light: "M9 3h6v4l-1 3v11h-4V10L9 7zM12 13v2", map: "M12 21s7-6.500 7-11a7 7 0 0 0-14 0c0 4.500 7 11 7 11zM12 12a2 2 0 1 0 0-4 2 2 0 0 0 0 4z", find: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM16 16l5 5",
  battery: "M3 8h15v8H3zM21 11v2M6 11v2M9 11v2", app: "M7 3h10v18H7zM11 18h2", mail: "M21 4L3 11l6 2.500L12 20zM9 13.500L21 4", play: "M8 5l11 7-11 7z", mark: "M7 4h10v16l-5-4-5 4z", trash: "M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13",
  pen: "M4 20l1-5L16 4l4 4L9 19zM14 6l4 4", globe: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18", list: "M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01", bulb: "M9 18h6M10 21h4M8 14a6 6 0 1 1 8 0l-1 2H9z", key: "M15 9h.01M14 15a6 6 0 1 0-5-3l-6 6v3h4v-2h2v-2h2z", ok: "M5 13l5 5L20 7"
};
const svg = name => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[name]}"/></svg>`;
document.querySelectorAll("[data-i]").forEach(e => {
  if (e.tagName === "svg") { e.setAttribute("viewBox", "0 0 24 24"); e.innerHTML = `<path d="${ICON[e.dataset.i]}"/>`; }
  else e.insertAdjacentHTML("afterbegin", svg(e.dataset.i));
});
const STATUS = { idle: "Гап занед…", listening: "Гӯш мекунам…", recognizing: "Мефаҳмам…", thinking: "Фикр мекунам…", executing: "Иҷро мекунам…", speaking: "Ҷавоб медиҳам" };
const DOING = { web_search: "Дар интернет меҷӯям", set_alarm: "Зангдорро мегузорам", set_timer: "Вақтсанҷро мегузорам", open_app: "Барномаро мекушоям", open_calendar: "Тақвимро мекушоям", dial: "Рақамро омода мекунам", write_sms: "Паёмро менависам", open_url: "Саҳифаро мекушоям", open_map: "Харитаро мекушоям", flashlight: "Чароғро идора мекунам", battery: "Батареяро мебинам", calculator: "Ҳисоб мекунам" };
const DID = { web_search: "Дар интернет ҷуст", set_alarm: "Зангдорро гузошт", set_timer: "Вақтсанҷро гузошт", open_app: "Барномаро кушод", open_calendar: "Тақвимро кушод", dial: "Рақамро омода кард", write_sms: "Паёмро навишт", open_url: "Саҳифаро кушод", open_map: "Харитаро кушод", flashlight: "Чароғро идора кард", battery: "Батареяро дид", calculator: "Ҳисоб кард" };
const SITES = { groq: ["https://console.groq.com/keys", "openai/gpt-oss-120b"], openrouter: ["https://openrouter.ai/settings/keys", "google/gemma-4-31b-it:free"] };
// icon, title, subtitle, where it leads, gold?
const TILES = [["chat", "AI Чат", "Суҳбат бо AI", "chat"], ["image", "Сохтани акс", "бо AI", "soon", 1], ["video", "Сохтани видео", "ва монтаж", "soon"], ["wave", "Монтажи худкор", "видео, субтитр", "soon"],
  ["mic", "Фармонҳои овозӣ", "Бо телефон", "commands", 1], ["layers", "Лоиҳаҳои ман", "Матнҳо", "projects"], ["box", "Асбобҳои AI", "Тарҷума, матн", "tools"], ["grid", "Танзимот", "Калид, овоз", "profile"]];
// icon, title, text; a text that ends with "…" is finished by the user
const ORDERS = [["phone", "Занг зан", "Ба ин рақам занг зан: …"], ["date", "Тақвимро кушо", "Тақвимро кушо"], ["mail", "Паём навис", "Паём навис: …"], ["alarm", "Зангдор гузор", "Маро пагоҳ соати 7 бедор кун"],
  ["light", "Чароғро гирон", "Чароғро гирон"], ["light", "Чароғро хомӯш кун", "Чароғро хомӯш кун"], ["clock", "Вақтсанҷи 5 дақиқа", "Вақтсанҷро ба 5 дақиқа гузор"], ["app", "YouTube-ро кушо", "YouTube-ро кушо"], ["map", "Харитаро кушо", "Дар харита Боғи Рӯдакии Душанберо нишон деҳ"],
  ["battery", "Батарея чанд фоиз?", "Батарея чанд фоиз аст?"], ["find", "Хабарҳои имрӯз", "Имрӯз дар Тоҷикистон чӣ хабар?"]];
const KITS = [["globe", "Тарҷума", "Матнро ба забони дигар гардонед", "Инро ба забони русӣ тарҷума кун: …"], ["pen", "Навиштани матн", "Пост, нома ё эълон", "Барои Инстаграм пости кӯтоҳ навис дар бораи …"], ["list", "Хулоса", "Матни дарозро кӯтоҳ кунед", "Ин матнро дар се ҷумла хулоса кун: …"],
  ["ok", "Ислоҳи хатоҳо", "Имло ва услуби тоҷикӣ", "Хатоҳои ин матнро ислоҳ кун: …"], ["bulb", "Ғояҳо", "Фикрҳои нав барои кор", "Ба ман 5 ғоя деҳ барои …"], ["video", "Сенарияи видео", "Матн барои видеои кӯтоҳ", "Барои видеои 30-сонияӣ сенария навис дар бораи …"]];

const load = (name, empty) => { try { return JSON.parse(localStorage[name]) || empty; } catch (e) { return empty; } };
let settings = JSON.parse(Android.settings()), rights = JSON.parse(Android.rights());
let asked = false; // the person pressed the microphone, not just a pause after an answer
let chats = load("chats", []), saved = load("saved", []);
let chat = null, state = "idle", page = "home", turn = 0, back = false, notices = [];
const keep = () => { chats = chats.filter(c => c.messages.length).slice(0, 40); localStorage.chats = JSON.stringify(chats); localStorage.saved = JSON.stringify(saved); };
const wait = ms => new Promise(r => setTimeout(r, ms));
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; };

/* ---- state: the only place that changes it ---- */
function setState(next) {
  if (state === next) return;
  state = next;
  const body = document.body.classList;
  body.remove(...Object.keys(STATUS), "done");
  body.add(next);
  if (next !== "idle") body.add("busy");
  Core.success(false);
  Core.state(next);
  paint();
}
function paint(text) {
  $("status").textContent = text || (state === "idle" && rights.always ? "«Ҷарвис» гӯед…" : STATUS[state]);
  $("sub").textContent = text || (state === "idle" ? "Омода" : STATUS[state]);
  const icon = state === "idle" ? "mic" : "stop";
  for (const e of [$("talk").firstChild, $("mic").firstElementChild]) { e.setAttribute("viewBox", "0 0 24 24"); e.innerHTML = `<path d="${ICON[icon]}"/>`; }
  $("mic").setAttribute("aria-label", state === "idle" ? "Гап задан" : "Қатъ кардан");
  document.body.style.setProperty("--level", 0);
}
function live(asked, answer) { $("asked").textContent = asked || ""; $("answer").textContent = answer || ""; }
const calmDown = () => document.body.classList.remove("busy");

/* ---- pages ---- */
function go(next, quiet) {
  if (next === "soon") return sheet("Ҳоло тайёр нест", "Сохтани акс, видео ва монтаж дар ин версия кор намекунад. Чат, овоз, ҷустуҷӯ ва фармонҳои телефон кор мекунанд.");
  if (!quiet) Android.haptic("tap");
  if (state === "idle") calmDown();
  page = next;
  document.querySelectorAll(".page").forEach(p => p.classList.toggle("open", p.id === next));
  const tab = { chat: "history", commands: "home", tools: "home" }[next] || next;
  document.querySelectorAll("nav [data-go]").forEach(b => b.classList.toggle("on", b.dataset.go === tab));
  ({ chat: drawChat, projects: drawSaved, history: drawChats, profile: drawSettings }[next] || (() => { }))();
  Core.place(next === "chat" ? $("small") : next === "home" ? $("stage") : null);
}
function row([icon, title, small], act, remove) {
  const box = el("div", "glass row"), main = el("button");
  box.innerHTML = svg(icon);
  main.style.cssText = "flex:1;min-width:0;text-align:left;min-height:44px";
  const text = el("div");
  text.append(el("b", "", title), el("small", "", small));
  main.append(text);
  main.onclick = act;
  box.append(main);
  if (remove) { const x = el("button", "x"); x.innerHTML = svg("trash"); x.setAttribute("aria-label", "Нест кардан"); x.onclick = remove; box.append(x); }
  return box;
}
/** A finished command runs at once; one with "…" goes to the chat to be completed. */
function order(text) {
  if (!text.endsWith("…")) { go("home", true); return ask(text); }
  go("chat", true);
  $("text").value = text.slice(0, -1);
  $("text").focus();
}
function drawSaved() {
  $("saved").replaceChildren(...saved.map((s, i) => row(["mark", s.text, new Date(s.time).toLocaleDateString("ru")], () => sheet("Матни нигоҳдошта", s.text, [["Бо овоз хондан", () => say(s.text)]]), () => { saved.splice(i, 1); keep(); drawSaved(); })));
  if (!saved.length) $("saved").append(el("p", "empty", "Ҳоло холӣ аст. Дар чат зери ҷавоб нишонаро пахш кунед, он ин ҷо меояд."));
}
function drawChats() {
  $("chats").replaceChildren(...chats.filter(c => c.messages.length).map(c => row(["chat", c.messages[0].text, new Date(c.time).toLocaleString("ru", { day: "numeric", month: "numeric", hour: "2-digit", minute: "2-digit" })],
    () => { if (state === "idle") chat = c; go("chat"); }, () => { chats = chats.filter(x => x !== c); if (chat === c) chat = null; keep(); drawChats(); })));
  if (!$("chats").children.length) $("chats").append(el("p", "empty", "Ҳоло суҳбат нест. Микрофонро пахш карда, чизе пурсед."));
}
function drawChat() {
  $("log").replaceChildren(...(chat ? chat.messages : []).map(bubble));
  if (!$("log").children.length) $("log").append(el("p", "empty", "Савол нависед ё микрофонро пахш кунед."));
  $("log").scrollTop = 1e6;
}
function bubble(m) {
  if (m.role === "user") return el("div", "me", m.text);
  if (m.role === "error") return el("div", "bad", m.text);
  const box = el("div", "it"), did = [...new Set(m.tools || [])].map(t => DID[t]).filter(Boolean).join(" · ");
  if (did) box.append(el("div", "did", did));
  box.append(el("p", "", m.text));
  const acts = el("div", "acts"), play = el("button"), mark = el("button");
  play.innerHTML = svg("play"); play.setAttribute("aria-label", "Бо овоз хондан"); play.onclick = () => say(m.text);
  mark.innerHTML = svg("mark"); mark.setAttribute("aria-label", "Ба лоиҳаҳо нигоҳ доштан");
  const isSaved = () => saved.some(s => s.text === m.text);
  mark.classList.toggle("on", isSaved());
  mark.onclick = () => { Android.haptic("tap"); if (isSaved()) saved = saved.filter(s => s.text !== m.text); else saved.unshift({ text: m.text, time: Date.now() }); keep(); mark.classList.toggle("on", isSaved()); };
  acts.append(play, mark);
  box.append(acts);
  return box;
}
function drawSettings() {
  $("name").value = settings.name || "";
  $("provider").value = settings.provider || "groq";
  $("key").value = settings.key || "";
  $("model").value = settings.model || "";
  $("model").placeholder = SITES[$("provider").value][1];
  $("voice").checked = settings.voice !== false;
  drawRights();
}
function drawRights() {
  $("always").checked = rights.always;
  $("windows").style.display = rights.always && !rights.windows ? "" : "none";
  $("battery").style.display = rights.always && !rights.battery ? "" : "none";
}
/** Android gives these two permissions only in its own windows, one after another. */
function offerRights() {
  if (!rights.always) return;
  if (!rights.battery) return sheet("Қадами охирин: батарея", "Иҷозат диҳед, ки Android Ҷарвисро дар пасзамина хомӯш накунад.", [["Иҷозат додан", () => { offering = true; Android.allow("battery"); }]]);
  if (!rights.windows) return sheet("Кушодани барномаҳо", "То «Ҷарвис, YouTube-ро кушо» аз дохили барномаи дигар кор кунад, дар рӯйхат Ҷарвисро ёбед ва иҷозат диҳед.", [["Иҷозат додан", () => { offering = true; Android.allow("windows"); }]]);
  sheet("Тайёр!", "Акнун дар ҳар ҷо «Ҷарвис» гӯед. Барои хомӯш кардан огоҳиномаи Ҷарвисро истифода баред.");
}
let offering = false;
function sheet(title, text, actions = []) {
  $("title").textContent = title;
  $("sheet").children[1].textContent = text;
  $("sheet").children[2].replaceChildren(...[...actions, ["Хуб", () => { }]].map(([name, act], i, all) => {
    const b = el("button", i === all.length - 1 ? "wipe" : "save", name);
    if (i === all.length - 1) b.style.color = "var(--ink)"; else b.style.marginTop = "6px";
    b.onclick = () => { shut(); act(); };
    return b;
  }));
  document.body.classList.add("sheet");
}
const shut = () => document.body.classList.remove("sheet");
function checkNotices() {
  notices = notices.filter(n => n !== NO_KEY);
  if (!settings.key) notices.unshift(NO_KEY);
  document.body.classList.toggle("notice", notices.length > 0);
}
const NO_KEY = "Калиди ройгони AI гузошта нашудааст. Бе он Ҷарвис ҷавоб дода наметавонад.";

/* ---- talking ---- */
function say(text) { setState("thinking"); paint("Овозро омода мекунам…"); live("", text); Android.speak(text); }
function listen() {
  if (page !== "chat") go("home", true);
  live("", "");
  setState("listening");
  paint("Як лаҳза…");
  asked = true;
  Android.haptic("start");
  Android.listen();
}
function ask(text) {
  text = text.trim();
  if (!text) { calmDown(); return setState("idle"); }
  if (!settings.key) { setState("idle"); calmDown(); return sheet("Калиди AI лозим аст", NO_KEY, [["Гузоштани калид", () => go("profile")]]); }
  if (!chat) { chat = { time: Date.now(), messages: [] }; chats.unshift(chat); }
  const past = chat.messages.filter(m => m.role !== "error").slice(-12).map(m => ({ role: m.role, text: m.text }));
  chat.messages.push({ role: "user", text });
  keep();
  live(text, "");
  setState("thinking");
  if (page === "chat") drawChat();
  Android.ask(++turn, text, JSON.stringify(past));
}
function stop() {
  Android.haptic("tap");
  if (state === "listening") return Android.stopListening(); // what was said is still understood
  turn++;
  Android.cancel();
  setState("idle");
  calmDown();
}
let steps = Promise.resolve(); // tool events are shown one after another, each long enough to be seen
function toolEvent({ id, name, phase, ok }) {
  if (id !== turn) return;
  steps = steps.then(async () => {
    if (id !== turn) return;
    const [icon, text] = [$("step").firstElementChild, $("step").lastElementChild];
    icon.setAttribute("viewBox", "0 0 24 24");
    if (phase === "start") {
      setState("executing");
      icon.innerHTML = `<path d="${ICON.bolt}"/>`;
      text.textContent = DOING[name] || STATUS.executing;
      await wait(450);
    } else {
      if (ok) {
        document.body.classList.add("done");
        icon.innerHTML = `<path d="${ICON.ok}"/>`;
        text.textContent = DID[name] || "Тайёр";
        Core.success(true);
        Android.haptic("done");
        await wait(950);
      }
      if (id === turn) setState("thinking");
    }
  });
}
function reply({ id, data }) {
  steps = steps.then(() => {
    if (id !== turn || !chat) return;
    if (data.error) {
      chat.messages.push({ role: "error", text: data.error });
      keep();
      live($("asked").textContent, data.error);
      setState("idle");
      if (data.settings) go("profile");
    } else {
      chat.messages.push({ role: "assistant", text: data.text, tools: data.tools });
      keep();
      live($("asked").textContent, data.text);
      if (settings.voice === false) setState("idle");
      else { paint("Овозро омода мекунам…"); Android.speak(data.text); }
    }
    if (page === "chat") drawChat();
  });
}
/** Everything that comes from the phone. */
const J = {
  on(event, data) {
    if (event === "sound") {
      if (state !== "listening" && state !== "speaking") return;
      Core.sound(data[0], data[1]);
      document.body.style.setProperty("--level", data[0]);
    } else if (event === "state") {
      if (data === "idle") { if (state === "speaking" || state === "thinking") setState("idle"); }
      else if (data === "speaking" || state === "listening") { setState(data); paint(); }
    } else if (event === "heard") {
      if (state !== "listening" && state !== "recognizing") return;
      if (data) return ask(data);
      setState("idle");
      if (asked) live("", "Нашунидам. Бори дигар гӯед.");
      else calmDown();
    } else if (event === "wake" || event === "follow") {
      if (state !== "idle") return;
      asked = false;
      if (event === "wake") { shut(); if (page !== "chat") go("home", true); live("", ""); Android.haptic("start"); }
      setState("listening");
    } else if (event === "rest") {
      if (state === "listening" || state === "recognizing") { setState("idle"); calmDown(); }
    } else if (event === "rights") {
      rights = JSON.parse(Android.rights());
      drawRights();
      if (state === "idle") paint();
      if (data === "on" || offering) { offering = false; offerRights(); }
    } else if (event === "pending") {
      const talk = JSON.parse(Android.pending());
      if (!talk.length) return;
      if (!chat) { chat = { time: Date.now(), messages: [] }; chats.unshift(chat); }
      chat.messages.push(...talk.map(({ role, text, tools }) => ({ role, text, tools })));
      keep();
      if (page === "chat") drawChat();
      if (page === "history") drawChats();
    } else if (event === "tool") toolEvent(data);
    else if (event === "reply") reply(data);
    else if (event === "error") { setState("idle"); live("", data); document.body.classList.add("busy"); if (page !== "home") sheet("Хато", data); }
    else if (event === "broken") { notices.push(data); checkNotices(); }
  },
  back() { // the phone's Back button; false = leave the app
    if (document.body.classList.contains("sheet")) return shut(), true;
    if (state !== "idle") return turn++, Android.cancel(), setState("idle"), calmDown(), true;
    if (page !== "home") return go("home"), true;
    if (document.body.classList.contains("busy")) return calmDown(), true;
    return false;
  }
};

/* ---- buttons ---- */
const DO = {
  shut, menu: () => sheet("Ҷарвис", "Ёрдамчии овозӣ ба забони тоҷикӣ", [["Суҳбати нав", DO.fresh], ["Асбобҳои AI", () => go("tools")], ["Дар бораи барнома", about]]),
  notices: () => sheet("Огоҳиҳо", notices.join("\n\n") || "Ҳама чиз дар тартиб аст.", settings.key ? [] : [["Гузоштани калид", () => go("profile")]]),
  fresh() { if (state !== "idle") stop(); chat = null; go("chat"); },
  getkey: () => Android.openLink(SITES[$("provider").value][0]),
  save() {
    settings = { ...settings, name: $("name").value.trim(), provider: $("provider").value, key: $("key").value.trim(), model: $("model").value.trim(), voice: $("voice").checked };
    Android.saveSettings(JSON.stringify(settings));
    Android.haptic("done");
    checkNotices();
    go("home", true);
  },
  wipe() { sheet("Ҳамаи суҳбатҳо нест шаванд?", "Инро бозгардондан мумкин нест. Лоиҳаҳои нигоҳдошта мемонанд.", [["Нест кардан", () => { turn++; chats = []; chat = null; keep(); Android.haptic("done"); }]]); }
};
const about = () => sheet("Дар бораи барнома", "Ядро: OpenJarvis (Apache 2.0). Шунавоӣ: Tajik Parakeet аз Peacockery (CC BY 4.0). Овоз: Meta MMS (CC BY-NC 4.0, танҳо барои истифодаи ғайритиҷоратӣ).");
document.addEventListener("click", e => {
  const b = e.target.closest("[data-go],[data-do]");
  if (!b) return;
  if (b.dataset.go) go(b.dataset.go); else { if (b.dataset.do !== "save") Android.haptic("tap"); DO[b.dataset.do](); }
});
$("mic").onclick = $("talk").onclick = () => state === "idle" ? listen() : stop();
$("form").onsubmit = e => {
  e.preventDefault();
  if (state !== "idle" && state !== "speaking") return;
  const text = $("text").value;
  if (!text.trim()) return;
  $("text").value = "";
  $("text").blur();
  ask(text);
};
$("always").onchange = e => Android.always(e.target.checked);
$("windows").onclick = () => { offering = true; Android.allow("windows"); };
$("battery").onclick = () => { offering = true; Android.allow("battery"); };
$("provider").onchange = () => { $("key").value = $("model").value = ""; $("model").placeholder = SITES[$("provider").value][1]; };
document.addEventListener("focusin", e => document.body.classList.toggle("typing", e.target.matches("input:not([type=checkbox])")));
document.addEventListener("focusout", () => document.body.classList.remove("typing"));

$("tiles").append(...TILES.map(([icon, title, small, to, gold]) => { const b = el("button", "glass tile" + (gold ? " g" : "")); b.innerHTML = svg(icon); b.append(el("b", "", title), el("span", "", small)); b.onclick = () => { if (to === "soon") Android.haptic("tap"); go(to); }; return b; }));
$("chips").append(...ORDERS.slice(0, 5).map(([icon, title, text]) => { const b = el("button", "glass chip"); b.innerHTML = svg(icon); b.append(title); b.onclick = () => order(text); return b; }));
$("orders").append(...ORDERS.map(([icon, title, text]) => row([icon, title, "«" + text + "»"], () => order(text))));
$("kits").append(...KITS.map(([icon, title, small, text]) => row([icon, title, small], () => order(text))));
document.body.classList.add("idle");
paint();
Core.start($("core"));
go("home", true);
checkNotices();
if (!rights.always && !localStorage.offered) {
  localStorage.offered = 1;
  sheet("Бо ном бедор шавад?", "Як бор гиронед, баъд дар ҳар ҷо «Ҷарвис» гӯед ва савол диҳед. Микрофон ҳамеша кушода мемонад, вале номро худи телефон мешиносад. Батарея каме зудтар тамом мешавад.", [["Гирондан", () => Android.always(true)]]);
}
