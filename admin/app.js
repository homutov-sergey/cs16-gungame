"use strict";
const $ = id => document.getElementById(id);
let state, pick = {}, busy = false, timer, tab = "game";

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

// Что запущено сейчас: на вкладке дополнений перезапускаем именно это
const current = () => ({ mode: state.running_mode, map: state.status.online && state.maps.includes(state.status.map) ? state.status.map : state.settings.map });

function showTab(name) {
  tab = name;
  for (const b of document.querySelectorAll("[data-tab]")) b.setAttribute("aria-pressed", b.dataset.tab === name);
  $("tab-game").hidden = name !== "game"; $("tab-addons").hidden = name !== "addons";
  say("");
  if (state) drawPick();
}

function drawPick() {
  for (const b of document.querySelectorAll("[data-mode]")) b.setAttribute("aria-pressed", b.dataset.mode === pick.mode);
  for (const b of document.querySelectorAll("[data-map]")) b.setAttribute("aria-pressed", b.dataset.map === pick.map);
  const now = current();
  $("launch").textContent = tab === "game" ? `Запустить: ${modeTitle(pick.mode)}, ${pick.map}` : `Перезапустить ${now.map} и применить`;
}

function drawStatus() {
  const s = state.status;
  $("now").textContent = s.online ? s.map : "Сервер недоступен";
  const people = s.online ? s.players.filter(p => !p.bot).length : 0;
  $("sub").textContent = s.online
    ? `${modeTitle(state.running_mode)} · игроков: ${people}, ботов: ${s.players.length - people}, слотов: ${state.slots}` : s.error;
  $("safe").hidden = !state.settings.safe;
  $("players").replaceChildren(...(s.online && s.players.length ? s.players.map(p => {
    const li = el("li", "");
    li.append(el("span", p.name + (p.bot ? " (бот)" : "")), el("span", String(p.frags)));
    return li;
  }) : [el("li", "Никого нет")]));
}

function drawAll() {
  const s = state.settings;
  pick = current();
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
  drawAddons(); drawPick(); drawStatus();
}

const base = path => path.split("/").pop();
const size = n => n < 1048576 ? Math.max(1, Math.round(n / 1024)) + " КБ" : (n / 1048576).toFixed(1) + " МБ";
const none = text => el("p", text, { className: "hint" });

function checks(name, items, on, title = x => x) {
  return items.map(i => {
    const l = el("label", "");
    l.append(el("input", "", { type: "checkbox", name, value: i, checked: on.includes(i) }), title(i));
    return l;
  });
}

function group(title, name, items, on, label) {
  const g = el("div", ""), list = el("div", "", { className: "checks" });
  list.append(...checks(name, items, on, label)); g.append(el("h3", title), list);
  return g;
}

function drawAddons() {
  const s = state.settings, c = state.content;
  $("packages").replaceChildren(...(state.packages.length ? [...state.packages].reverse().map(p => {
    const li = el("li", ""), info = el("div", p.name);
    info.append(el("small", `${size(p.size)}, файлов: ${p.files.length}`));
    li.append(info, el("button", "Удалить", { type: "button", onclick: () => removePackage(p) }));
    return li;
  }) : [el("li", "Пока ничего")]));
  $("plugins").replaceChildren(...(c.plugins.length ? checks("plugins", c.plugins, c.plugins.filter(p => !s.plugins_off.includes(p)))
    : [none("Загрузите .amxx или .sma, они появятся здесь.")]));

  const rows = [];
  for (const [key, title] of [["view", "в руках"], ["hand", "у других игроков"]]) {
    for (const f of c[key]) {
      const l = el("label", ""), sel = el("select", "");
      l.append(el("span", `${base(f)}${twin(f, c[key])}, ${title}`));
      sel.dataset.skin = key; sel.dataset.file = f;
      sel.append(el("option", "Не использовать", { value: "" }), ...state.weapons.map(w => el("option", w, { value: w })));
      sel.value = Object.keys(s[key]).find(w => s[key][w] === f) || "";
      // У оружия может быть только одна модель
      sel.onchange = () => document.querySelectorAll(`[data-skin=${key}]`).forEach(o => { if (o !== sel && o.value === sel.value) o.value = ""; });
      l.append(sel); rows.push(l);
    }
  }
  $("skins").replaceChildren(...(rows.length ? rows : [none("Загрузите модели v_*.mdl (в руках) и p_*.mdl (у других игроков).")]));
  $("models").replaceChildren(...(c.players.length ? [group("Террористы", "players_t", c.players, s.players_t),
    group("Спецназ", "players_ct", c.players, s.players_ct)] : [none("Загрузите модель игрока .mdl.")]));
  $("music").replaceChildren(...(c.music.length ? [group("При входе на сервер", "music_join", c.music, s.music_join, base),
    group("В конце раунда и при победе", "music_end", c.music, s.music_end, base)] : [none("Загрузите .mp3 или .wav.")]));
  $("fastdl").value = s.fastdl;
}

// Одинаковые имена из разных архивов различаем по папке
const twin = (f, all) => all.filter(x => base(x) === base(f)).length > 1 ? ` (${f.split("/").slice(-2)[0]})` : "";

async function removePackage(p) {
  if (busy || !confirm(`Удалить «${p.name}»?`)) return;
  busy = true;
  say("Удаляю…");
  try { await api("remove", { id: p.id }); await refresh(true); busy = false; say("Удалено. Полностью исчезнет после смены карты"); }
  catch (e) { say(e.message, true); }
  busy = false;
}

async function sendFile(file, line) {
  const id = [...crypto.getRandomValues(new Uint8Array(8))].map(b => b.toString(16).padStart(2, "0")).join("");
  const step = 4 * 1048576;
  if (!file.size) throw new Error("файл пустой");
  for (let at = 0; at < file.size; at += step) {
    line.textContent = `${file.name}: загружено ${Math.floor(at / file.size * 100)}%`;
    const r = await fetch(`/api/upload/${id}/${at}`, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: file.slice(at, at + step) });
    if (r.status === 401) { showLogin(); throw new Error("войдите ещё раз"); }
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "ошибка " + r.status);
  }
  line.textContent = `${file.name}: устанавливаю…`;
  return api("install", { upload: id, name: file.name });
}

async function upload(files) {
  if (busy || !files.length) return;
  busy = true;
  $("log").replaceChildren();
  let ok = 0;
  for (const file of files) {
    const line = el("li", file.name);
    $("log").append(line);
    try {
      const r = await sendFile(file, line);
      line.textContent = `${r.name}: установлено, файлов: ${r.files}`;
      line.append(...r.warnings.map(w => el("small", w)));
      ok++;
    } catch (e) { line.textContent = `${file.name}: ${e.message}`; line.className = "error"; }
  }
  $("files").value = "";
  if (ok) await refresh(true);
  busy = false;
  if (ok) { say("Готово. Новые карты уже в списке, остальное заработает после перезапуска карты"); }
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
  if (busy || !state) return say("Подождите, предыдущее действие ещё выполняется");
  busy = true;
  const buttons = [$("launch"), ...document.querySelectorAll("#bots button, #rotation button, #content > button, #unsafe")];
  buttons.forEach(b => b.disabled = true);
  say("Отправляю…");
  try { await api("change", body); say(done); setTimeout(() => refresh(false), body.launch ? 2500 : 300); }
  catch (e) { say(e.message, true); }
  busy = false;
  buttons.forEach(b => b.disabled = false);
}

$("launch").onclick = () => {
  const to = tab === "game" ? pick : current();
  // На вкладке дополнений заодно сохраняем то, что отмечено в форме
  change({ ...(tab === "game" ? {} : formContent()), ...to, launch: true }, `Меняю карту на ${to.map}`);
};
for (const b of document.querySelectorAll("[data-tab]")) b.onclick = () => showTab(b.dataset.tab);
$("unsafe").onclick = () => change({ ...current(), safe: false, launch: true }, "Включаю дополнения");
$("files").onchange = () => upload([...$("files").files]);
$("drop").ondragover = e => { e.preventDefault(); $("drop").classList.add("over"); };
$("drop").ondragleave = () => $("drop").classList.remove("over");
$("drop").ondrop = e => { e.preventDefault(); $("drop").classList.remove("over"); upload([...e.dataTransfer.files]); };

function formContent() {
  const on = name => [...document.querySelectorAll(`#content input[name=${name}]:checked`)].map(i => i.value);
  const skins = key => Object.fromEntries([...document.querySelectorAll(`[data-skin=${key}]`)].filter(x => x.value).map(x => [x.value, x.dataset.file]));
  const plugins = on("plugins");
  return { view: skins("view"), hand: skins("hand"), players_t: on("players_t"), players_ct: on("players_ct"),
    music_join: on("music_join"), music_end: on("music_end"), fastdl: $("fastdl").value.trim(),
    plugins_off: state.content.plugins.filter(p => !plugins.includes(p)) };
}
$("content").onsubmit = e => { e.preventDefault(); change(formContent(), "Сохранено, применится после перезапуска карты"); };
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
showTab("game");
refresh(true);
