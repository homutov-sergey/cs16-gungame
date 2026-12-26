"use strict";
const $ = id => document.getElementById(id);
let state, pick = {}, busy = false, timer;

async function api(path, body) {
  let r;
  try {
    r = await fetch("/api/" + path, body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch { throw new Error("Нет связи с админкой"); }
  const data = await r.json().catch(() => ({}));
  if (r.status === 401) { showLogin(); throw new Error("Войдите ещё раз"); }
  if (!r.ok) throw new Error(data.error || "Ошибка " + r.status);
  return data;
}

function showLogin() {
  clearTimeout(timer);
  $("app").hidden = true; $("login").hidden = false; $("password").focus();
}

function el(tag, text, props = {}) {
  const e = Object.assign(document.createElement(tag), props);
  e.textContent = text;
  return e;
}

function say(text, bad) { $("message").textContent = text; $("message").className = bad ? "error" : ""; }
const modeTitle = id => state.modes.find(m => m.id === id).title;

function drawPick() {
  for (const b of document.querySelectorAll("[data-mode]")) b.setAttribute("aria-pressed", b.dataset.mode === pick.mode);
  for (const b of document.querySelectorAll("[data-map]")) b.setAttribute("aria-pressed", b.dataset.map === pick.map);
  $("launch").textContent = `Запустить: ${modeTitle(pick.mode)}, ${pick.map}`;
}

function drawStatus() {
  const s = state.status;
  $("now").textContent = s.online ? s.map : "Сервер недоступен";
  const people = s.online ? s.players.filter(p => !p.bot).length : 0;
  $("sub").textContent = s.online
    ? `${modeTitle(state.running_mode)} · игроков: ${people}, ботов: ${s.players.length - people}, слотов: ${state.slots}` : s.error;
  $("players").replaceChildren(...(s.online && s.players.length ? s.players.map(p => {
    const li = el("li", "");
    li.append(el("span", p.name + (p.bot ? " (бот)" : "")), el("span", String(p.frags)));
    return li;
  }) : [el("li", "Никого нет")]));
}

function drawAll() {
  const s = state.settings;
  pick = { mode: s.mode, map: state.status.online && state.maps.includes(state.status.map) ? state.status.map : s.map };
  $("modes").replaceChildren(...state.modes.map(m => {
    const b = el("button", "", { type: "button", onclick: () => { pick.mode = m.id; drawPick(); } });
    b.dataset.mode = m.id; b.append(el("strong", m.title), el("small", m.note));
    return b;
  }));
  $("maps").replaceChildren(...state.maps.map(m => {
    const b = el("button", m, { type: "button", onclick: () => { pick.map = m; drawPick(); } });
    b.dataset.map = m;
    return b;
  }));
  $("rotation-list").replaceChildren(...state.maps.map(m => {
    const l = el("label", "");
    l.append(el("input", "", { type: "checkbox", value: m, checked: s.rotation.includes(m) }), m);
    return l;
  }));
  $("count").max = state.slots - 1; $("count").value = s.bots; $("count-out").textContent = s.bots;
  $("difficulty").value = s.difficulty;
  drawPick(); drawStatus();
}

async function refresh(full) {
  clearTimeout(timer);
  try {
    state = await api("state");
    $("login").hidden = true; $("app").hidden = false;
    full ? drawAll() : drawStatus();
  } catch (e) {
    if (!$("login").hidden) return;
    $("app").hidden = false; $("now").textContent = e.message; $("sub").textContent = "";
    full = full || !state;
  }
  timer = setTimeout(() => refresh(full && !state), 5000);
}

async function change(body, done) {
  if (busy || !state) return;
  busy = true;
  const buttons = [$("launch"), ...document.querySelectorAll("#bots button, #rotation button")];
  buttons.forEach(b => b.disabled = true);
  say("Отправляю…");
  try { await api("change", body); say(done); setTimeout(() => refresh(false), body.launch ? 2500 : 300); }
  catch (e) { say(e.message, true); }
  busy = false;
  buttons.forEach(b => b.disabled = false);
}

$("launch").onclick = () => change({ ...pick, launch: true }, `Меняю карту на ${pick.map}`);
$("count").oninput = () => { $("count-out").textContent = $("count").value; };
$("bots").onsubmit = e => {
  e.preventDefault();
  change({ bots: +$("count").value, difficulty: +$("difficulty").value }, "Настройки ботов применены");
};
$("rotation").onsubmit = e => {
  e.preventDefault();
  change({ rotation: [...document.querySelectorAll("#rotation-list input:checked")].map(i => i.value) },
    "Ротация сохранена, сработает со следующей карты");
};
$("login").onsubmit = async e => {
  e.preventDefault();
  $("login-error").textContent = "";
  try { await api("login", { password: $("password").value }); $("password").value = ""; refresh(true); }
  catch (err) { $("login-error").textContent = err.message; }
};
$("logout").onclick = async () => { try { await api("logout", {}); } finally { showLogin(); } };
refresh(true);
