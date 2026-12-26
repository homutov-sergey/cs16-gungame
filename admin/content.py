"""Дополнения: установка, хранение и раздача карт, плагинов, моделей и звуков.

Каждая установка хранится отдельным пакетом в /data/packages/<id>/files (дерево от cstrike/)
и копируется в игру. Файлы самой игры никогда не перезаписываются.
"""
import json, os, re, resource, secrets, shutil, struct, subprocess, time
from pathlib import Path

HLDS = Path(os.environ.get("HLDS_DIR", "/hlds"))
CS = HLDS / "cstrike"
DATA = Path(os.environ.get("DATA_DIR", "/data"))
PACKAGES, UPLOADS = DATA / "packages", DATA / "uploads"
SCRIPTING = CS / "addons/amxmodx/scripting"

MAX_UPLOAD, MAX_UNPACKED, MAX_FILES = 300 << 20, 800 << 20, 5000
ARCHIVES = {".zip", ".rar", ".7z"}
GAME_DIRS = {"maps", "models", "sound", "sprites", "gfx", "overviews", "addons"}
DOWNLOADABLE = {".bsp", ".res", ".wad", ".mdl", ".spr", ".wav", ".mp3", ".tga", ".bmp", ".txt"}
PART = re.compile(r"[A-Za-z0-9_\-+$!.()\[\]&@~ ]{1,64}")
MAP_NAME = re.compile(r"[A-Za-z0-9_\-+$!.]{1,31}")
WEAPONS = ("p228 scout hegrenade xm1014 c4 mac10 aug smokegrenade elite fiveseven ump45 sg550 galil famas usp glock18 awp "
           "mp5navy m249 m3 m4a1 tmp g3sg1 flashbang deagle sg552 ak47 knife p90").split()
ALIASES = {"mp5": "mp5navy", "glock": "glock18"}


class Bad(Exception):
    """Ошибка, которую можно показать пользователю."""


# ---------- Какие файлы и куда можно ставить ----------
def allowed(rel):
    parts, ext = rel.split("/"), Path(rel).suffix.lower()
    if any(not PART.fullmatch(p) or p.strip(". ") != p for p in parts) or len(rel) > 100:
        return False
    top = parts[0].lower()
    if top != "addons" and len(rel) > 63:  # предел движка
        return False
    if len(parts) == 1:
        return ext == ".wad"
    if top == "maps":
        return len(parts) == 2 and (ext in {".res", ".txt"} or ext == ".bsp" and bool(MAP_NAME.fullmatch(Path(rel).stem)))
    if top == "models":
        return ext in {".mdl", ".spr"}
    if top == "sound":
        return ext in {".wav", ".mp3"}
    if top == "sprites":
        return ext in {".spr", ".txt"}
    if top == "gfx":
        return ext in {".tga", ".bmp"}
    if top == "overviews":
        return ext in {".bmp", ".tga", ".txt"}
    low = rel.lower()
    if low.startswith("addons/amxmodx/plugins/"):
        return len(parts) == 4 and ext == ".amxx" and " " not in rel
    if low.startswith("addons/amxmodx/scripting/"):
        return ext in {".sma", ".inc", ".inl"}
    if low.startswith("addons/amxmodx/configs/"):
        return ext in {".ini", ".cfg", ".txt"} and not parts[-1].lower().startswith("plugins")
    if low.startswith("addons/amxmodx/data/lang/"):
        return ext == ".txt"
    return low.startswith("addons/yapb/data/graph/") and ext == ".graph"


LATIN = dict(zip("абвгдезийклмнопрстуфыэёіїєґ", "abvgdeziyklmnoprstufyeeiieg"),
             ж="zh", х="h", ц="c", ч="ch", ш="sh", щ="sch", ю="yu", я="ya", ь="", ъ="")


def guess(name):
    """Куда положить отдельный файл без структуры папок."""
    name = "".join(LATIN.get(c.lower(), c) for c in name)
    name = re.sub(r"[^A-Za-z0-9_\-+$!.]", "_", name)
    stem, ext = Path(name).stem, Path(name).suffix.lower()
    if ext in {".bsp", ".res"}:
        return f"maps/{name}"
    if ext == ".wad":
        return name
    if ext == ".amxx":
        return f"addons/amxmodx/plugins/{name}"
    if ext == ".sma":
        return f"addons/amxmodx/scripting/{name}"
    if ext == ".graph":
        return f"addons/yapb/data/graph/{name}"
    if ext in {".mp3", ".wav"}:
        return f"sound/custom/{name}"
    if ext == ".mdl":
        return f"models/{name}" if re.match(r"[vpw]_", stem.lower()) else f"models/player/{stem}/{name}"
    return None


def place(rel):
    """Путь из архива -> путь внутри cstrike."""
    parts = [p for p in rel.split("/") if p]
    low = [p.lower() for p in parts]
    if "cstrike" in low[:-1]:
        parts = parts[low.index("cstrike") + 1:]
        low = low[-len(parts):]
    for i, p in enumerate(low[:-1]):
        if p in GAME_DIRS:
            return "/".join([p] + parts[i + 1:])
    return guess(parts[-1])


# ---------- Пакеты ----------
def packages():
    found = []
    for meta in PACKAGES.glob("*/meta.json"):
        try:
            found.append({**json.loads(meta.read_text()), "id": meta.parent.name})
        except (OSError, ValueError):
            continue
    return sorted(found, key=lambda p: p["time"])


def owned():
    return {f: p["id"] for p in packages() for f in p["files"]}


def pick(files, prefix, exts):
    return sorted(f for f in files if f.lower().startswith(prefix) and Path(f).suffix.lower() in exts)


def content():
    """Всё установленное, разложенное по назначению."""
    files = owned()
    models = pick(files, "models/", {".mdl"})
    players = {}
    for f in models:
        p = f.split("/")
        if len(p) == 4 and p[1].lower() == "player" and p[3] == f"{p[2]}.mdl" and len(p[2]) < 32 and " " not in p[2]:
            players[p[2]] = f
    return {
        "maps": [Path(f).stem for f in pick(files, "maps/", {".bsp"})],
        "plugins": [Path(f).name for f in pick(files, "addons/amxmodx/plugins/", {".amxx"})],
        "view": [f for f in models if Path(f).name.lower().startswith("v_")],
        "hand": [f for f in models if Path(f).name.lower().startswith("p_")],
        "players": sorted(players),
        "music": pick(files, "sound/", {".mp3", ".wav"}),
    }


def weapon_of(path):
    stem = Path(path).stem.lower()[2:]
    names = sorted([*WEAPONS, *ALIASES], key=len, reverse=True)
    hit = next((n for n in names if re.match(rf"{n}(?![a-z0-9])", stem)), None)
    return ALIASES.get(hit, hit)


def is_stock(rel, mine):
    return rel not in mine and ((CS / rel).exists() or (HLDS / "valve" / rel).exists())


def sync():
    """Копирует файлы пакетов в игру (после пересоздания контейнера их там нет)."""
    for p in packages():
        for rel in p["files"]:
            src, dst = PACKAGES / p["id"] / "files" / rel, CS / rel
            if src.is_file() and not (dst.is_file() and dst.stat().st_size == src.stat().st_size):
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)


def unpack(archive, target):
    def limits():
        resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_UPLOAD, MAX_UPLOAD))
        resource.setrlimit(resource.RLIMIT_AS, (1 << 30, 1 << 30))
    proc = subprocess.Popen(["bsdtar", "-xf", str(archive), "-C", str(target), "--no-same-permissions", "--no-same-owner"],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=limits,
                            env={"PATH": os.environ["PATH"], "LC_ALL": "C.UTF-8"})
    deadline = time.time() + 180
    while proc.poll() is None:
        time.sleep(0.1)
        size = count = 0
        for root, _, names in os.walk(target):
            count += len(names)
            for n in names:
                try:
                    size += os.lstat(os.path.join(root, n)).st_size
                except OSError:
                    pass
        if size > MAX_UNPACKED or count > MAX_FILES or time.time() > deadline:
            proc.kill()
            proc.wait()
            raise Bad("Архив слишком большой после распаковки")
    if proc.returncode:
        raise Bad("Архив повреждён, защищён паролем или в неподдерживаемом формате")


def compile_plugin(source, output):
    try:
        r = subprocess.run(["./amxxpc", str(source), "-iinclude", f"-i{source.parent}", f"-i{source.parent / 'include'}", f"-o{output}"],
                           cwd=SCRIPTING, capture_output=True, timeout=60, stdin=subprocess.DEVNULL)
        log = r.stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        log = "error 000: компиляция длилась слишком долго"
    if re.search(r"error \d+|Compilation aborted", log) or not re.search(r"(?m)^Done", log) or not output.is_file():
        output.unlink(missing_ok=True)
        errors = [l.replace(str(source.parent) + "/", "") for l in log.splitlines() if re.search(r"error \d+", l)]
        return errors[0][:200] if errors else "компилятор не создал файл"
    return None


def entities(bsp):
    """Первая сущность карты (worldspawn): нужные WAD и небо."""
    with open(bsp, "rb") as f:
        head = f.read(12)
        if len(head) < 12 or struct.unpack("<i", head[:4])[0] != 30:
            raise ValueError("не карта GoldSrc")
        offset, size = struct.unpack("<ii", head[4:])
        # У карт Blue Shift первые два блока переставлены, для CS это не встречается
        f.seek(max(offset, 0))
        block = f.read(min(max(size, 0), 1 << 20)).split(b"}")[0].decode("latin-1")
    return {k.lower(): v for k, v in re.findall(r'"([^"]*)"\s*"([^"]*)"', block)}


def make_res(root, bsp, known):
    """Без .res игроки не скачают текстуры и небо новой карты."""
    info = entities(bsp)
    wanted = [w.replace("\\", "/").split("/")[-1] for w in info.get("wad", "").split(";") if w]
    if info.get("skyname"):
        wanted += [f"gfx/env/{info['skyname']}{side}.tga" for side in ("bk", "dn", "ft", "lf", "rt", "up")]
    lower = {k.lower(): k for k in known}
    files = [lower[w.lower()] for w in wanted if w.lower() in lower]
    missing = [w for w in wanted if w.lower().endswith(".wad") and w.lower() not in lower
               and not any((d / w.lower()).exists() or (d / w).exists() for d in (CS, HLDS / "valve"))]
    res = bsp.with_suffix(".res")
    if files and not res.exists():
        res.write_text("\n".join(files) + "\n")
    return missing


def install(upload, name):
    """Ставит загруженный файл. Возвращает (пакет, предупреждения)."""
    name = Path(name.replace("\\", "/")).name[:80]
    ext = Path(name).suffix.lower()
    pid = secrets.token_hex(4)
    work, root = UPLOADS / f"{pid}.dir", PACKAGES / pid / "files"
    warnings, skipped, mine = [], [], owned()
    try:
        root.mkdir(parents=True)
        if ext in ARCHIVES:
            work.mkdir(parents=True)
            unpack(upload, work)
            sources = [(str(f.relative_to(work)), f) for f in sorted(work.rglob("*")) if f.is_file() and not f.is_symlink()]
        else:
            sources = [(name, upload)]

        for original, src in sources:
            rel = place(original.replace("\\", "/"))
            if rel and re.match(r"models/([vp]_[^/]+|player/([^/]+)/\2t?)\.mdl$", rel, re.I) and (is_stock(rel, mine) or rel in mine):
                # Замена стандартной модели: кладём рядом под своим именем, её подставит плагин
                p = rel.split("/")
                if len(p) == 2:
                    rel = f"models/custom/{pid}/{p[1]}"
                else:
                    rel = f"models/player/{p[2]}_{pid}/{p[3].replace(p[2], f'{p[2]}_{pid}', 1)}"
            if not rel or not allowed(rel):
                skipped.append(Path(original).name)
            elif rel in mine:
                warnings.append(f"{rel}: уже установлен")
            elif is_stock(rel, mine):
                warnings.append(f"{rel}: есть в игре, не заменён")
            elif not (root / rel).exists():
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), root / rel)

        for sma in sorted(root.glob("addons/amxmodx/scripting/*.sma")):
            rel = f"addons/amxmodx/plugins/{sma.stem}.amxx"
            if (root / rel).exists() or rel in mine or is_stock(rel, mine) or not allowed(rel):
                continue
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            error = compile_plugin(sma, root / rel)
            if error:
                warnings.append(f"{sma.name}: не скомпилирован, {error}")

        known = {str(f.relative_to(root)) for f in root.rglob("*") if f.is_file()} | set(mine)
        for bsp in sorted(root.glob("maps/*.bsp")):
            try:
                missing = make_res(root, bsp, known)
                if missing:
                    warnings.append(f"{bsp.name}: не хватает {', '.join(missing[:5])}, карта может не запуститься")
            except (ValueError, struct.error):
                bsp.unlink()
                warnings.append(f"{bsp.name}: это не карта CS 1.6")

        files = sorted(str(f.relative_to(root)) for f in root.rglob("*") if f.is_file())
        if skipped:
            warnings.append("Пропущены неподходящие файлы: " + ", ".join(skipped[:8]) + (f" и ещё {len(skipped) - 8}" if len(skipped) > 8 else ""))
        if not [f for f in files if not f.startswith("addons/amxmodx/scripting/")]:
            raise Bad("Нечего устанавливать. " + ". ".join(warnings))
        meta = {"name": name, "time": time.time(), "files": files, "size": sum((root / f).stat().st_size for f in files)}
        (PACKAGES / pid / "meta.json").write_text(json.dumps(meta))
        sync_one(pid, files)
        return {**meta, "id": pid}, warnings
    except BaseException:
        shutil.rmtree(PACKAGES / pid, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(work, ignore_errors=True)
        Path(upload).unlink(missing_ok=True)


def sync_one(pid, files):
    for rel in files:
        (CS / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(PACKAGES / pid / "files" / rel, CS / rel)


def remove(pid):
    package = next((p for p in packages() if p["id"] == pid), None)
    if not package:
        raise Bad("Дополнение не найдено")
    for rel in package["files"]:
        (CS / rel).unlink(missing_ok=True)
    shutil.rmtree(PACKAGES / pid)


# ---------- Загрузка частями (прокси обрывают долгие запросы) ----------
def upload_path(uid):
    if not isinstance(uid, str) or not re.fullmatch(r"[0-9a-f]{16}", uid):
        raise Bad("Неверный номер загрузки")
    return UPLOADS / uid


def add_chunk(uid, offset, stream, length):
    path = upload_path(uid)
    UPLOADS.mkdir(parents=True, exist_ok=True)
    for old in UPLOADS.iterdir():
        if old.is_file() and old.stat().st_mtime < time.time() - 3600:
            old.unlink(missing_ok=True)
    if offset + length > MAX_UPLOAD:
        raise Bad(f"Файл больше {MAX_UPLOAD >> 20} МБ")
    if shutil.disk_usage(UPLOADS).free < length + (500 << 20):
        raise Bad("На сервере заканчивается место")
    if (path.stat().st_size if path.exists() else 0) < offset:
        raise Bad("Загрузка прервалась, начните заново")
    with open(path, "r+b" if path.exists() else "wb") as f:
        f.seek(offset)
        f.truncate()
        while length:
            part = stream.read(min(length, 1 << 16))
            if not part:
                raise Bad("Загрузка прервалась")
            f.write(part)
            length -= len(part)


def download_file(path):
    """Файл для быстрой загрузки игроками или None."""
    rel = path.lstrip("/")
    if Path(rel).suffix.lower() not in DOWNLOADABLE or rel.startswith("addons/"):
        return None
    if rel in owned() or re.fullmatch(r"sound/regg/\w+\.wav", rel):
        return CS / rel
    return None
