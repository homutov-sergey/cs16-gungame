#!/usr/bin/env python3
"""Настройки и веб-админка сервера. Только стандартная библиотека.

admin.py render  записать конфиги игры и вывести "порт слоты карта"
admin.py serve   запустить веб-интерфейс (8080) и раздачу файлов игрокам (27015/tcp)
admin.py safe    отключить дополнения после серии падений сервера
"""
import hashlib, hmac, json, os, re, shutil, socket, sys, threading, time
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

import content
from content import CS, DATA, WEAPONS, Bad

SAVED = DATA / "settings.json"
AMXX = CS / "addons/amxmodx/configs"

NO_ROUNDS = {"mp_round_infinite": 1, "mp_roundover": 0}
# gg: regg_mode или None (GunGame выключен); yb_csdm_mode: 1 возрождение, 2 возрождение + FFA, 3 обычные раунды
MODES = {
    "gungame":      {"title": "GunGame", "note": "Каждый сам проходит оружие, команды остаются", "gg": 0, "csdm": 1, "cvars": {}},
    "gungame_team": {"title": "GunGame командный", "note": "Команда проходит оружие вместе", "gg": 1, "csdm": 1, "cvars": {}},
    "gungame_ffa":  {"title": "GunGame FFA", "note": "Каждый против каждого", "gg": 2, "csdm": 2, "cvars": {}},
    "deathmatch":   {"title": "Deathmatch", "note": "Случайное оружие, мгновенное возрождение", "gg": None, "csdm": 1, "cvars": {
        **NO_ROUNDS, "mp_freezetime": 0, "mp_forcerespawn": 1, "mp_respawn_immunitytime": 2, "mp_refill_bpammo_weapons": 3,
        "mp_free_armor": 2, "mp_buytime": 0, "mp_give_player_c4": 0, "mp_weapondrop": 0, "mp_default_weapons_random": 1,
        "mp_t_default_weapons_primary": "ak47 m4a1 awp mp5navy galil famas p90 m3",
        "mp_ct_default_weapons_primary": "ak47 m4a1 awp mp5navy galil famas p90 m3",
        "mp_t_default_weapons_secondary": "deagle usp glock18", "mp_ct_default_weapons_secondary": "deagle usp glock18"}},
    "classic":      {"title": "Классика", "note": "Раунды, закупка, бомба и заложники", "gg": None, "csdm": 3, "cvars": {
        "mp_freezetime": 3, "mp_respawn_immunitytime": 0}},
}
GG_CVARS = {"mp_freezetime": 0, "mp_respawn_immunitytime": 2}


def available_maps():
    return sorted(p.stem for p in (CS / "maps").glob("*.bsp") if content.MAP_NAME.fullmatch(p.stem))


def number(name, value, low, high):
    try:
        if isinstance(value, bool) or isinstance(value, float):
            raise ValueError
        value = int(value)
    except (TypeError, ValueError):
        raise Bad(f"{name}: нужно целое число от {low} до {high}")
    if not low <= value <= high:
        raise Bad(f"{name}: допустимо от {low} до {high}")
    return value


def text(name):
    value = os.environ.get(name, "")
    if any(c in value for c in '";') or any(ord(c) < 32 for c in value):
        raise Bad(f"{name}: нельзя использовать кавычки, ';' и переносы строк")
    return value


def slots():
    return number("MAX_PLAYERS", os.environ.get("MAX_PLAYERS") or 20, 2, 32)


def port():
    return number("PORT", os.environ.get("PORT") or 27015, 1, 65535)


def check(s):
    maps = available_maps()
    if not isinstance(s["mode"], str) or s["mode"] not in MODES:
        raise Bad("Неизвестный режим. Доступны: " + ", ".join(MODES))
    if s["map"] not in maps:
        raise Bad(f"Карта «{s['map']}» не найдена на сервере")
    rotation = s["rotation"]
    if not isinstance(rotation, list) or not rotation or any(m not in maps for m in rotation):
        raise Bad("В ротации должна быть хотя бы одна карта, и все карты должны быть на сервере")
    fastdl = s["fastdl"]
    if not isinstance(fastdl, str) or not re.fullmatch(r"([A-Za-z0-9.\-]{1,80}(:\d{1,5})?)?", fastdl):
        raise Bad("Адрес для загрузки: укажите только IP или домен, например 203.0.113.5")
    have = content.content()

    def chosen(key, available):
        items = s[key]
        if not isinstance(items, list):
            raise Bad("Неверный запрос")
        return [x for x in available if x in items]

    def skins(key):
        items = s[key]
        if not isinstance(items, dict):
            raise Bad("Неверный запрос")
        return {w: items[w] for w in WEAPONS if isinstance(items.get(w), str) and items[w] in have[key]}

    return {"view": skins("view"), "hand": skins("hand"),
            "players_t": chosen("players_t", have["players"]), "players_ct": chosen("players_ct", have["players"]),
            "music_join": chosen("music_join", have["music"]), "music_end": chosen("music_end", have["music"]),
            "plugins_off": chosen("plugins_off", have["plugins"]), "fastdl": fastdl, "safe": s["safe"] is True,
            "mode": s["mode"], "map": s["map"], "rotation": list(dict.fromkeys(rotation)),
            "bots": number("Число ботов", s["bots"], 0, slots() - 1),
            "difficulty": number("Сложность ботов", s["difficulty"], 0, 4),
            "warmup": number("Разминка", s["warmup"], 0, 600)}


def load():
    maps, env = available_maps(), os.environ.get
    base = check({
        "mode": env("GAME_MODE") or "gungame", "map": env("START_MAP") or "de_dust2",
        "rotation": [m for m in (CS / "default_maps.txt").read_text().split() if m in maps],
        "bots": env("BOT_COUNT") or 10, "difficulty": env("BOT_DIFFICULTY") or 3, "warmup": env("WARMUP_TIME") or 30,
        "view": {}, "hand": {}, "players_t": [], "players_ct": [], "music_join": [], "music_end": [],
        "plugins_off": [], "fastdl": env("PUBLIC_ADDRESS") or "", "safe": False})
    try:
        saved = json.loads(SAVED.read_text())
        s = {**base, **{k: v for k, v in saved.items() if k in base}}
        # Карты могли удалить: заменяем их, а не теряем остальные настройки
        s["rotation"] = [m for m in s["rotation"] if m in maps] or base["rotation"]
        if s["map"] not in maps:
            s["map"] = base["map"]
        return check(s)
    except FileNotFoundError:
        return base
    except (OSError, ValueError, AttributeError, TypeError, Bad) as e:
        print(f"Сохранённые настройки не подошли ({e}), беру переменные окружения", file=sys.stderr)
        return base


def write(path, content):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(content)
    os.replace(tmp, path)


def set_cvars(path, cvars):
    content = path.read_text()
    for name, value in cvars.items():
        content, n = re.subn(rf'(?m)^{name}\s.*$', f'{name} "{value}"', content)
        if not n:
            raise RuntimeError(f"в {path} нет {name}")
    write(path, content)


def render(s):
    mode = MODES[s["mode"]]
    gungame = mode["gg"] is not None
    cvars = {**(GG_CVARS if gungame else {}), **mode["cvars"]}
    host = s["fastdl"]
    if host and ":" not in host:
        host += f":{os.environ.get('PUBLIC_PORT') or 27015}"
    cvars["sv_downloadurl"] = f"http://{host}/" if host else ""
    write(CS / "mode.cfg", "".join(f'{k} "{v}"\n' for k, v in cvars.items()))
    render_content(s)
    write(AMXX / "plugins-regg.ini", (AMXX / "regg/plugins.list").read_text() if gungame else "; GunGame выключен\n")
    if gungame:
        set_cvars(AMXX / "regg/regg-main.cfg",
                  {"regg_mode": mode["gg"], "regg_warmup_time": s["warmup"], "regg_mapchange_type": 0})
    classic = s["mode"] == "classic"
    set_cvars(CS / "addons/yapb/conf/yapb.cfg", {
        "yb_quota": s["bots"], "yb_quota_mode": "fill", "yb_difficulty": s["difficulty"], "yb_csdm_mode": mode["csdm"],
        "yb_botbuy": int(classic), "yb_ignore_objectives": int(not classic)})
    rotation = "\n".join(s["rotation"]) + "\n"
    write(AMXX / "maps.ini", rotation)
    write(CS / "mapcycle.txt", rotation)


def render_content(s):
    plugins, lines = [], []
    if not s["safe"]:
        plugins = ["admin_content.amxx"] + [p for p in content.content()["plugins"] if p not in s["plugins_off"]]
        lines = [f'{kind} {w} "{path}"' for kind, key in (("view", "view"), ("hand", "hand")) for w, path in s[key].items()]
        lines += [f'model {team} "{m}"' for team in ("t", "ct") for m in s[f"players_{team}"]]
        lines += [f'music {when} "{m}"' for when in ("join", "end") for m in s[f"music_{when}"]]
    write(AMXX / "plugins-custom.ini", "\n".join(plugins or ["; дополнений нет"]) + "\n")
    write(AMXX / "admin-content.ini", "\n".join(lines or ["; пусто"]) + "\n")


# ---------- RCON (протокол GoldSrc, UDP) ----------
HEAD = b"\xff\xff\xff\xff"
rcon_lock = threading.Lock()


def rcon(command, wait=2.0):
    """wait=0: не ждать ответа (сервер занят сменой карты)."""
    with rcon_lock, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.settimeout(2)
            sock.connect(("127.0.0.1", port()))
            sock.send(HEAD + b"challenge rcon\n")
            m = re.match(rb"\xff{4}challenge rcon (\d+)", sock.recv(4096))
            if not m:
                raise Bad("Игровой сервер ответил неожиданно")
            sock.send(HEAD + b'rcon %s "%s" %s\n' % (m[1], os.environ["RCON_PASSWORD"].encode(), command.encode()))
            if not wait:
                return ""
            sock.settimeout(wait)
            out = b""
            try:
                while True:
                    part = sock.recv(8192)
                    out += part[5:] if part.startswith(HEAD) else part
                    sock.settimeout(0.15)
            except socket.timeout:
                pass
        except OSError:
            raise Bad("Игровой сервер не отвечает. Возможно, он ещё запускается или меняет карту")
    out = out.replace(b"\0", b"").decode("utf-8", "replace")
    if "Bad rcon_password" in out:
        raise Bad("Сервер не принял пароль RCON")
    return out


def status():
    try:
        out = rcon("status")
    except Bad as e:
        return {"online": False, "error": str(e)}
    m = re.search(r"(?m)^map\s*:\s*(\S+)", out)
    if not m:
        return {"online": False, "error": "Сервер загружает карту"}
    players = [{"name": n, "bot": uid == "BOT", "frags": int(f)}
               for n, uid, f in re.findall(r'(?m)^#\s*\d+\s+"(.*)"\s+\d+\s+(\S+)\s+(-?\d+)', out)]
    return {"online": True, "map": m[1], "players": players}


# ---------- Веб ----------
PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
KEY = hashlib.sha256(b"cs16-admin:" + PASSWORD.encode()).digest()
TTL = 14 * 86400
login_lock, change_lock = threading.Lock(), threading.Lock()
running = {}  # режим, с которым загружена текущая карта


def sign(expires):
    return f"{expires}.{hmac.new(KEY, str(expires).encode(), 'sha256').hexdigest()}"


def valid(token):
    expires = token.partition(".")[0]
    return expires.isdecimal() and hmac.compare_digest(token.encode(), sign(expires).encode()) and int(expires) > time.time()


def state():
    s = load()
    return {"settings": s, "running_mode": running["mode"], "maps": available_maps(), "slots": slots(), "status": status(),
            "content": content.content(), "weapons": WEAPONS,
            "packages": [{k: p[k] for k in ("id", "name", "size", "files")} for p in content.packages()],
            "modes": [{"id": k, "title": v["title"], "note": v["note"]} for k, v in MODES.items()]}


def change(data):
    """Сохраняет настройки. launch=true дополнительно запускает карту с выбранным режимом."""
    fields = {"mode", "map", "rotation", "bots", "difficulty", "warmup", "view", "hand", "players_t", "players_ct",
              "music_join", "music_end", "plugins_off", "fastdl", "safe"}
    if not isinstance(data, dict) or set(data) - fields - {"launch"}:
        raise Bad("Неверный запрос")
    launch = data.pop("launch", False) is True
    if not launch and {"mode", "map"} & set(data):
        raise Bad("Режим и карта меняются только вместе с запуском")
    with change_lock:
        s = check({**load(), **data})
        if launch:
            rcon("version")  # сервер должен отвечать до того, как мы что-то изменим
        write(SAVED, json.dumps(s))
        render(s)
        if launch or {"bots", "difficulty"} & set(data):
            rcon(f"yb_quota {s['bots']}")
            rcon(f"yb_difficulty {s['difficulty']}")
        if launch:
            rcon(f"changelevel {s['map']}", wait=0)
            running["mode"] = s["mode"]


def install(data):
    if not isinstance(data, dict) or not isinstance(data.get("name"), str):
        raise Bad("Неверный запрос")
    path = content.upload_path(data.get("upload"))
    if not path.is_file():
        raise Bad("Файл не загружен")
    with change_lock:
        package, warnings = content.install(path, data["name"])
        s, new = load(), set(package["files"])
        have = content.content()
        # Скин с понятным именем (v_ak47.mdl) сразу назначаем оружию
        for key in ("view", "hand"):
            for f in have[key]:
                weapon = content.weapon_of(f)
                if f in new and weapon:
                    s[key][weapon] = f
        s = check(s)
        write(SAVED, json.dumps(s))
        render(s)
    return {"name": package["name"], "files": len(new), "warnings": warnings}


def remove(data):
    pid = data.get("id") if isinstance(data, dict) else None
    with change_lock:
        package = next((p for p in content.packages() if p["id"] == pid), None)
        now = status()
        if package and now["online"] and f"maps/{now['map']}.bsp" in package["files"]:
            raise Bad("Эта карта сейчас запущена. Сначала смените карту")
        content.remove(pid)
        s = load()
        write(SAVED, json.dumps(s))
        render(s)


class FastDL(BaseHTTPRequestHandler):
    """Раздаёт игрокам файлы дополнений. Только чтение, без доступа к настройкам."""
    server_version, sys_version, timeout = "files", "", 30

    def log_message(self, *_):
        pass

    def do_GET(self, body=True):
        path = content.download_file(unquote(self.path.partition("?")[0]))
        if not path or not path.is_file():
            return self.send_error(404)
        with open(path, "rb") as f:
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(os.fstat(f.fileno()).st_size))
            self.end_headers()
            if body:
                shutil.copyfileobj(f, self.wfile)

    def do_HEAD(self):
        self.do_GET(body=False)


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version, timeout = "admin", "", 15

    def log_message(self, *_):
        pass

    def reply(self, code, body, kind="application/json", cookie=None):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                         "img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        if cookie is not None:
            secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
            self.send_header("Set-Cookie", f"session={cookie}; Path=/; HttpOnly; SameSite=Strict{secure}")
        self.end_headers()
        self.wfile.write(body)

    def authed(self):
        try:
            c = SimpleCookie(self.headers.get("Cookie", "")).get("session")
        except CookieError:
            return False
        return bool(c) and valid(c.value)

    def do_GET(self):
        files = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/style.css": ("style.css", "text/css")}
        if self.path in files:
            name, kind = files[self.path]
            return self.reply(200, (Path(__file__).parent / name).read_bytes(), kind)
        if self.path != "/api/state":
            return self.reply(404, {"error": "Не найдено"})
        if not self.authed():
            return self.reply(401, {"error": "Нужно войти"})
        self.reply(200, state())

    def do_POST(self):
        try:
            if self.path.startswith("/api/upload/"):
                return self.upload()
            # JSON нельзя отправить обычной формой с чужого сайта
            if self.headers.get_content_type() != "application/json":
                raise Bad("Нужен JSON")
            length = number("Длина запроса", self.headers.get("Content-Length"), 0, 20000)
            try:
                data = json.loads(self.rfile.read(length))
            except ValueError:
                raise Bad("Неверный JSON")
            if self.path == "/api/login":
                given = data.get("password") if isinstance(data, dict) else None
                with login_lock:  # не больше одной неверной попытки в секунду на весь сервер
                    ok = isinstance(given, str) and hmac.compare_digest(given.encode("utf-8", "replace"), PASSWORD.encode())
                    if not ok:
                        time.sleep(1)
                if not ok:
                    return self.reply(403, {"error": "Неверный пароль"})
                return self.reply(200, {}, cookie=sign(int(time.time()) + TTL) + f"; Max-Age={TTL}")
            if not self.authed():
                return self.reply(401, {"error": "Нужно войти"})
            if self.path == "/api/logout":
                return self.reply(200, {}, cookie="; Max-Age=0")
            if self.path == "/api/install":
                return self.reply(200, install(data))
            if self.path == "/api/remove":
                remove(data)
                return self.reply(200, {})
            if self.path == "/api/change":
                change(data)
                return self.reply(200, {})
            self.reply(404, {"error": "Не найдено"})
        except Bad as e:
            self.reply(400, {"error": str(e)})


    def upload(self):
        """/api/upload/<номер>/<смещение>, тело: часть файла."""
        if not self.authed():
            self.close_connection = True
            return self.reply(401, {"error": "Нужно войти"})
        if self.headers.get_content_type() != "application/octet-stream":
            raise Bad("Неверный тип данных")
        length = number("Длина части", self.headers.get("Content-Length"), 1, 8 << 20)
        uid, _, offset = self.path[len("/api/upload/"):].partition("/")
        content.add_chunk(uid, number("Смещение", offset, 0, content.MAX_UPLOAD), self.rfile, length)
        self.reply(200, {})


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "render":
        content.sync()
        s = load()
        write(CS / "env.cfg", f'hostname "{text("SERVER_NAME") or "GunGame + Bots"}"\n'
              f'sv_password "{text("SERVER_PASSWORD")}"\nrcon_password "{text("RCON_PASSWORD")}"\n')
        render(s)
        print(port(), slots(), s["map"])
    elif command == "serve":
        if not PASSWORD:
            raise Bad("ADMIN_PASSWORD не задан")
        running["mode"] = load()["mode"]
        shutil.rmtree(content.UPLOADS, ignore_errors=True)  # недокачанное с прошлого запуска
        fastdl = ThreadingHTTPServer(("0.0.0.0", port()), FastDL)
        threading.Thread(target=fastdl.serve_forever, daemon=True).start()
        ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("ADMIN_PORT") or 8080)), Handler).serve_forever()
    elif command == "safe":
        s = load()
        s["safe"] = True
        s["map"] = next(m for m in (CS / "default_maps.txt").read_text().split() if m in available_maps())
        write(SAVED, json.dumps(s))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    try:
        main()
    except Bad as e:
        sys.exit(f"Ошибка: {e}")
