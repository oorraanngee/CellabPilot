import os, sys, io, re, json, html, time, shlex, base64, zipfile, threading, subprocess, traceback, contextlib, importlib
from collections import deque
from pathlib import Path
import ipywidgets as widgets
from IPython.display import display

os.makedirs("/content/workspace", exist_ok=True)
if "/content/workspace" not in sys.path:
    sys.path.insert(0, "/content/workspace")

# --- Модуль браузера (встроен в ячейку; playwright ставится лениво по кнопке «Старт» в Ячейке 2) ---
CLP_BROWSER_SRC = r'''import sys, os, io, glob, base64, threading, queue, subprocess, importlib, importlib.util

VIEW_W, VIEW_H = 1280, 720

HINT_NOT_INSTALLED = (
    "[Браузер ещё не установлен] Экран браузера сейчас чёрный. "
    "Скажи человеку нажать кнопку «▶ Старт» во вкладке «🌐 Браузер» (Ячейка 2): "
    "зависимости (Chromium) поставятся сами за ~1 минуту, перезапускать ячейки НЕ нужно. "
    "После этого повтори команду."
)
HINT_INSTALLING = (
    "[Браузер сейчас устанавливается] Человек уже нажал «▶ Старт». "
    "Подожди ~1 минуту и повтори команду."
)


def _placeholder(lines):
    try:
        from PIL import Image, ImageDraw, ImageFont
        img = Image.new("RGB", (VIEW_W, VIEW_H), (0, 0, 0))
        d = ImageDraw.Draw(img)
        big = small = None
        for fp in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                   "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
            if os.path.exists(fp):
                big = ImageFont.truetype(fp, 40)
                small = ImageFont.truetype(fp, 24)
                break
        if big is None:
            big = small = ImageFont.load_default()
        y = VIEW_H // 2 - 30 * len(lines)
        for i, ln in enumerate(lines):
            f = big if i == 0 else small
            w = d.textlength(ln, font=f)
            d.text(((VIEW_W - w) / 2, y), ln, fill=(235, 235, 235) if i == 0 else (140, 140, 140), font=f)
            y += 64 if i == 0 else 40
        b = io.BytesIO()
        img.save(b, "JPEG", quality=80)
        return b.getvalue()
    except Exception:
        return b""


class Browser:
    def __init__(self):
        self._started = False
        self._state = "idle"   # idle | installing | starting | ready | error
        self._err = ""
        self._q = queue.Queue()
        self._th = None
        self._lock = threading.Lock()
        self._pw = self._br = self._ctx = self._page = None
        self._pages = []
        self._err = ""

    # ---------- состояние ----------
    def installed(self):
        if importlib.util.find_spec("playwright") is None:
            return False
        return bool(glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium*")))

    def hint(self):
        if self._started:
            return None
        if self._state == "installing":
            return HINT_INSTALLING
        if not self.installed():
            return HINT_NOT_INSTALLED
        return None

    def _ready(self):
        h = self.hint()
        if h:
            return h
        if not self._started:
            try:
                self.ensure_started()
            except Exception as e:
                return f"[Ошибка запуска браузера] {e}"
        return None

    def placeholder_jpeg(self):
        if self._state == "installing":
            return _placeholder(["Идёт установка браузера...", "Это займёт около минуты, ничего перезапускать не нужно"])
        if self._state == "starting":
            return _placeholder(["Запускаю Chromium..."])
        if self._state == "error":
            return _placeholder(["Ошибка запуска браузера", "Нажмите «▶ Старт», чтобы попробовать снова"])
        if not self.installed():
            return _placeholder(["Нажмите кнопку «▶ Старт»", "чтобы загрузить зависимости (Chromium, ~1 мин)"])
        return _placeholder(["Браузер остановлен", "Нажмите кнопку «▶ Старт»"])

    # ---------- установка / запуск ----------
    def _install(self, progress=None):
        say = progress or (lambda m: None)
        self._state = "installing"
        try:
            if importlib.util.find_spec("playwright") is None:
                say("Ставлю Python-пакет playwright...")
                r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "playwright"],
                                   capture_output=True, text=True)
                if r.returncode:
                    raise RuntimeError("pip: " + (r.stderr or r.stdout)[-400:])
                importlib.invalidate_caches()
            say("Скачиваю Chromium и системные библиотеки (~1 мин)...")
            r = subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"],
                               capture_output=True, text=True)
            if r.returncode:
                raise RuntimeError("playwright install: " + (r.stderr or r.stdout)[-400:])
        except Exception:
            self._state = "error"
            raise

    def ensure_started(self, install=False, progress=None):
        with self._lock:
            if self._started:
                return
            if not self.installed():
                if not install:
                    raise RuntimeError(HINT_NOT_INSTALLED)
                self._install(progress)
            self._state = "starting"
            if progress:
                progress("Запускаю Chromium...")
            ready, box = threading.Event(), {}
            self._th = threading.Thread(target=self._loop, args=(ready, box), daemon=True)
            self._th.start()
            ready.wait(90)
            if "err" in box or not ready.is_set():
                self._state = "error"
                raise RuntimeError(box.get("err", "таймаут запуска"))
            self._started = True
            self._state = "ready"

    def _loop(self, ready, box):
        # Playwright живёт в отдельном потоке: в Jupyter sync API внутри event loop не работает
        try:
            from playwright.sync_api import sync_playwright
            self._pw = sync_playwright().start()
            self._br = self._pw.chromium.launch(
                headless=True, args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"])
            self._ctx = self._br.new_context(viewport={"width": VIEW_W, "height": VIEW_H})
            self._ctx.on("page", self._on_new_page)
            self._page = self._ctx.new_page()
            self._pages = [self._page]
            self._page.goto("about:blank")
        except Exception as e:
            box["err"] = str(e)[-600:]
            ready.set()
            return
        ready.set()
        while True:
            try:
                item = self._q.get(timeout=0.15)
            except queue.Empty:
                self._pump()      # без этого sync-Playwright не обрабатывает свои события (новые вкладки и т.п.)
                continue
            if item is None:
                break
            fn, res = item
            try:
                res["v"] = fn(self._cur())
            except Exception as e:
                res["e"] = e
            res["ev"].set()
        try:
            self._br.close()
            self._pw.stop()
        except Exception:
            pass

    # ---------- вкладки ----------
    def _on_new_page(self, pg):
        if pg in self._pages:
            return
        self._pages.append(pg)
        self._page = pg
        pg.on("close", lambda *_: self._page_closed(pg))

    def _page_closed(self, pg):
        if pg in self._pages:
            self._pages.remove(pg)
        if self._page is pg:
            self._page = self._pages[-1] if self._pages else None

    def _cur(self):
        if self._page is None or self._page.is_closed():
            self._pages = [x for x in self._pages if not x.is_closed()]
            if not self._pages:
                self._pages = [self._ctx.new_page()]
            self._page = self._pages[-1]
        return self._page

    def _pump(self):
        try:
            self._cur().wait_for_timeout(15)
        except Exception:
            pass

    def _tabs(self):
        out = []
        for i, pg in enumerate(list(self._pages)):
            try:
                out.append({"i": i, "url": pg.url, "title": (pg.title() or "")[:60], "active": pg is self._page})
            except Exception:
                pass
        return out

    # ---------- настоящий ввод пользователя ----------
    def _apply(self, evs):
        for e in evs:
            try:
                p = self._cur()
                t = e.get("t")
                if t == "move":
                    p.mouse.move(e["x"], e["y"])
                elif t == "down":
                    p.mouse.move(e["x"], e["y"]); p.mouse.down(button=e.get("b", "left"), click_count=int(e.get("cc", 1)))
                elif t == "up":
                    p.mouse.move(e["x"], e["y"]); p.mouse.up(button=e.get("b", "left"), click_count=int(e.get("cc", 1)))
                elif t == "wheel":
                    p.mouse.move(e["x"], e["y"]); p.mouse.wheel(e.get("dx", 0), e.get("dy", 0))
                elif t == "key":
                    p.keyboard.press(e["k"])
                elif t == "text":
                    p.keyboard.type(e["s"])
                elif t == "paste":
                    p.keyboard.insert_text(e["s"])
                elif t in ("goto", "newtab"):
                    u = (e.get("url") or "").strip()
                    if t == "newtab":
                        pg = self._ctx.new_page(); self._on_new_page(pg); p = pg
                    if u:
                        if "://" not in u and not u.startswith("about:"):
                            u = ("https://" + u) if ("." in u and " " not in u) else ("https://www.google.com/search?q=" + u.replace(" ", "+"))
                        p.goto(u, wait_until="commit", timeout=20000)
                elif t == "back":
                    p.go_back(timeout=15000)
                elif t == "fwd":
                    p.go_forward(timeout=15000)
                elif t == "reload":
                    p.reload(timeout=20000)
                elif t == "tab":
                    i = int(e["i"])
                    if 0 <= i < len(self._pages):
                        self._page = self._pages[i]; self._page.bring_to_front()
                elif t == "closetab":
                    i = int(e["i"])
                    if 0 <= i < len(self._pages):
                        self._pages[i].close()
            except Exception:
                pass

    def io(self, events, frame=True, q=55):
        def f(p):
            if events:
                self._apply(events)
            p = self._cur()
            out = {"tabs": self._tabs(), "url": p.url}
            if frame:
                out["frame"] = base64.b64encode(p.screenshot(type="jpeg", quality=q)).decode()
            return out
        return self._do(f, 40)

    def _do(self, fn, timeout=60):
        res = {"ev": threading.Event()}
        self._q.put((fn, res))
        if not res["ev"].wait(timeout):
            raise TimeoutError("браузер не ответил")
        if "e" in res:
            raise res["e"]
        return res.get("v")

    def _act(self, fn, timeout=60):
        h = self._ready()
        if h:
            return h
        try:
            return self._do(fn, timeout)
        except Exception as e:
            return f"[Browser error] {str(e)[:500]}"

    def stop(self):
        if not self._started:
            self._state = "idle"
            return "Browser was not running"
        self._q.put(None)
        if self._th:
            self._th.join(10)
        self._started = False
        self._pages = []
        self._page = None
        self._state = "idle"
        return "Browser stopped"

    # ---------- действия ----------
    def goto(self, url):
        if "://" not in url and not url.startswith("about:"):
            url = "https://" + url
        def f(p):
            p.goto(url, wait_until="domcontentloaded", timeout=30000)
            return f"OK {p.url} | {p.title()}"
        return self._act(f, 45)

    def back(self):
        return self._act(lambda p: (p.go_back(timeout=15000), f"Back -> {p.url}")[1])

    def reload(self):
        return self._act(lambda p: (p.reload(timeout=30000), f"Reloaded {p.url}")[1], 45)

    def click(self, sel):
        def f(p):
            try:
                p.click(sel, timeout=4000)
            except Exception:
                p.get_by_text(sel).first.click(timeout=4000)
            p.wait_for_timeout(400)
            return f"Clicked: {sel}"
        return self._act(f)

    def click_xy(self, x, y):
        return self._act(lambda p: (p.mouse.click(x, y), p.wait_for_timeout(300), f"Clicked ({x},{y})")[2])

    def fill(self, sel, txt):
        return self._act(lambda p: (p.fill(sel, txt, timeout=5000), f"Filled {sel}")[1])

    def type_text(self, text):
        return self._act(lambda p: (p.keyboard.type(text, delay=15), "Typed")[1])

    def press(self, key):
        return self._act(lambda p: (p.keyboard.press(key), f"Pressed {key}")[1])

    def scroll(self, dy):
        return self._act(lambda p: (p.mouse.wheel(0, dy), f"Scrolled {dy}")[1])

    def eval_js(self, js):
        return self._act(lambda p: p.evaluate(js))

    def current_url(self):
        if not self._started:
            return ""
        try:
            return self._do(lambda p: p.url, 10)
        except Exception:
            return ""

    def summary(self):
        js = """() => {
          const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
          const els = [...document.querySelectorAll('a,button,input,textarea,select,[role=button]')].filter(vis).slice(0, 30)
            .map(e => (e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (e.name ? '[name=' + e.name + ']' : '') +
              ' \\"' + ((e.innerText || e.value || e.placeholder || e.getAttribute('aria-label') || '').trim().slice(0, 50)) + '\\"'));
          return {text: (document.body.innerText || '').slice(0, 3000), els};
        }"""
        def f(p):
            d = p.evaluate(js)
            return f"URL: {p.url}\nTitle: {p.title()}\n--- elements ---\n" + "\n".join(d["els"]) + "\n--- text ---\n" + d["text"]
        return self._act(f)

    def screenshot_png(self, path):
        h = self._ready()
        if h:
            raise RuntimeError(h)
        data = self._do(lambda p: p.screenshot(type="png"))
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def screenshot_file(self, path, quality=72):
        h = self._ready()
        if h:
            raise RuntimeError(h)
        data = self._do(lambda p: p.screenshot(type="jpeg", quality=quality))
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def screenshot_jpeg(self, quality=62):
        if not self._started:
            return self.placeholder_jpeg()
        try:
            return self._do(lambda p: p.screenshot(type="jpeg", quality=quality), 20)
        except Exception:
            return self.placeholder_jpeg()


def get_browser():
    g = sys.modules.setdefault("_clp_singleton", type(sys)("_clp_singleton"))
    if not hasattr(g, "inst"):
        g.inst = Browser()
    return g.inst
'''
_old = sys.modules.get("_clp_singleton")
if _old is not None and hasattr(_old, "inst"):
    try: _old.inst.stop()
    except Exception: pass
    del _old.inst
Path("/content/workspace/clp_browser.py").write_text(CLP_BROWSER_SRC, encoding="utf-8")
importlib.invalidate_caches()
sys.modules.pop("clp_browser", None)
from clp_browser import get_browser
brw = get_browser()

_PENDING_IMAGES = []
_EXEC_SEQ = 0
_ALARM_SEQ = 0
_WIDGET_LOCK = threading.Lock()
_ALARM_QUEUE = deque()

# ---------- Учёт активности (его показывает панель «Активность ИИ» в Ячейке 2) ----------
_ACT = sys.modules.get("_clp_activity")
if _ACT is None:
    _ACT = type(sys)("_clp_activity")
    _ACT.listeners = []
    sys.modules["_clp_activity"] = _ACT
_ACT.tasks = {}
_CUR = threading.local()
_PCT_RE = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*%")

def _act_notify():
    for f in list(getattr(_ACT, "listeners", [])):
        try: f()
        except Exception: pass

def _act_describe(lang, code):
    lines = [l.strip() for l in code.splitlines() if l.strip()]
    first = lines[0] if lines else ""
    cut = lambda s, n=90: s if len(s) <= n else s[:n-1] + "…"
    if lang in ("py", "sh"):
        for l in lines[:3]:
            if l.startswith("#") and not l.startswith("#!"):
                return cut(re.sub(r"^(?:что делаю|title)\s*:\s*", "", l.lstrip("#").strip(), flags=re.I))
        return ("Python: " if lang == "py" else "Shell: ") + cut(first, 80)
    if lang == "browser": return "Браузер: " + cut(" → ".join(lines[:3]), 80)
    if lang == "ls":      return "Смотрит папку " + cut(first or "/content/workspace", 70)
    if lang == "read":    return "Читает файл " + cut(first, 70)
    if lang == "write":   return "Пишет файл " + cut(first, 70)
    if lang == "patch":   return "Правит файл " + cut(first, 70)
    if lang == "grep":    return "Ищет в файлах: " + cut(first, 70)
    if lang == "img":     return "Готовит картинку для ИИ: " + cut(first, 60)
    if lang == "bundle":  return "Собирает архив: " + cut(first.split("|")[0].strip(), 60)
    return f"{lang}: " + cut(first)

def _act_start(cmd_id, lang, code, alarm=None):
    t = {"id": str(cmd_id), "lang": lang, "desc": _act_describe(lang, code), "status": "running",
         "bg": alarm is not None, "alarm": alarm, "t0": time.time(), "t1": None, "exit": None, "pct": None, "last": ""}
    _ACT.tasks[t["id"]] = t
    if len(_ACT.tasks) > 40:
        for k in [k for k, v in _ACT.tasks.items() if v["status"] != "running"][:len(_ACT.tasks) - 40]:
            _ACT.tasks.pop(k, None)
    _act_notify()
    return t

def _act_finish(t, exit_code):
    t["status"] = "done" if exit_code == 0 else "error"
    t["exit"], t["t1"] = exit_code, time.time()
    if exit_code == 0: t["pct"] = 100
    _act_notify()

def _track_line(t, line):
    s = line.strip()
    if not s: return
    t["last"] = s[:120]
    found = _PCT_RE.findall(s)
    if found:
        try:
            v = float(found[-1])
            if 0 <= v <= 100: t["pct"] = v
        except ValueError: pass

def progress(pct=None, msg=""):
    # доступно ИИ в py-командах: progress(40, "обработано 4 из 10")
    t = getattr(_CUR, "task", None)
    if t is None: return
    if pct is not None: t["pct"] = max(0.0, min(100.0, float(pct)))
    if msg: t["last"] = str(msg)[:120]
    _act_notify()

class _LogBuf:
    def __init__(self):
        self.head, self.tail, self.cut = [], deque(maxlen=300), False
    def add(self, s):
        if len(self.head) < 80: self.head.append(s)
        else:
            if len(self.tail) == self.tail.maxlen: self.cut = True
            self.tail.append(s)
    def text(self):
        return "".join(self.head) + ("\n[...часть вывода пропущена...]\n" if self.cut else "") + "".join(self.tail)

def send_image(path: str, caption: str = "", _img_list=None):
    p = Path(path)
    if not p.exists():
        print(f"[send_image error] Нет файла: {path}")
        return
    data = base64.b64encode(p.read_bytes()).decode("utf-8")
    ext = p.suffix.lower().lstrip(".") or "png"
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"
    target = _img_list if _img_list is not None else _PENDING_IMAGES
    target.append({"name": p.name, "mime": mime, "data": data, "caption": caption})
    print(f"[image queued: {p.name}]")

def read_lines(path: str, start: int = 1, end: int = 150) -> str:
    p = Path(path)
    if not p.exists():
        return f"[read error] Нет файла: {path}"
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    total = len(lines)
    start = max(1, int(start))
    end = min(total, int(end))
    out = [f"--- {path} ({start}-{end} / {total}) ---"]
    for i in range(start - 1, end):
        out.append(f"{i+1:4d} | {lines[i]}")
    return "\n".join(out)

def patch_file(path: str, old: str, new: str) -> str:
    p = Path(path)
    if not p.exists():
        return f"[patch error] Нет файла: {path}"
    text = p.read_text(encoding="utf-8")
    count = text.count(old)
    if count == 0:
        return f"[patch error] Блок OLD не найден в {path}"
    if count > 1:
        return f"[patch error] Найдено {count} совпадений — расширь контекст OLD"
    p.write_text(text.replace(old, new, 1), encoding="utf-8")
    return f"[patch ok] {path}"

def write_file(path: str, content: str) -> str:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"[write ok] {path} ({len(content)} chars)"

def list_dir(path: str = "/content/workspace") -> str:
    p = Path(path or "/content/workspace")
    if not p.exists():
        return f"[ls error] Нет пути: {path}"
    if p.is_file():
        return f"{p} ({p.stat().st_size} B)"
    items = sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
    lines = [f"--- {p} ({len(items)} items) ---"]
    for it in items[:150]:
        if it.is_dir():
            lines.append(f"  [DIR]  {it.name}/")
        else:
            lines.append(f"  [FILE] {it.name} ({it.stat().st_size} B)")
    if len(items) > 150:
        lines.append(f"  ... ещё {len(items) - 150}")
    return "\n".join(lines)

def grep(pattern: str, path: str = "/content/workspace", max_hits: int = 40) -> str:
    res = subprocess.run(["grep", "-rnI", pattern, path], capture_output=True, text=True)
    lines = res.stdout.splitlines()
    if not lines:
        return "[grep] Ничего не найдено"
    if len(lines) > max_hits:
        return "\n".join(lines[:max_hits]) + f"\n... (ещё {len(lines)-max_hits})"
    return "\n".join(lines)

def make_link(link_path: str, sources: list, base_dir: str = None, zip_name: str = None) -> str:
    lp = Path(link_path)
    lp.parent.mkdir(parents=True, exist_ok=True)
    clean_sources = [str(Path(s).resolve()) for s in sources if str(s).strip()]
    if not clean_sources:
        return "[bundle error] Список файлов пуст"
    if not base_dir:
        try:
            base_dir = os.path.commonpath([str(Path(s).parent) for s in clean_sources])
        except ValueError:
            base_dir = "/"
    if not zip_name:
        zip_name = lp.stem + ".zip"
    if lp.suffix.lower() == ".zip":
        base_p = Path(base_dir)
        cnt = 0
        with zipfile.ZipFile(lp, "w", zipfile.ZIP_DEFLATED) as zf:
            for s in clean_sources:
                sp = Path(s)
                if not sp.exists(): continue
                if sp.is_file():
                    arc = sp.relative_to(base_p) if str(sp).startswith(str(base_p)) else sp.name
                    zf.write(sp, arc)
                    cnt += 1
                else:
                    for sub in sp.rglob("*"):
                        if sub.is_file():
                            arc = sub.relative_to(base_p) if str(sub).startswith(str(base_p)) else sub.name
                            zf.write(sub, arc)
                            cnt += 1
        return f"[zip ok] {lp} ({cnt} files)"
    payload = {"type": "cblink_zip", "zip_name": zip_name, "base_dir": base_dir, "sources": clean_sources}
    lp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return f"[cblink ok] {lp} -> {zip_name} ({len(clean_sources)} sources)"

def sh(cmd: str, timeout: int = 120) -> str:
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
    out = (p.stdout or "") + (("\n[STDERR]\n" + p.stderr) if p.stderr else "")
    return f"[exit={p.returncode}]\n{out}".strip()

def smart_trim(text: str, max_chars: int = 4500) -> str:
    lines = [l.split("\r")[-1] for l in text.splitlines()]
    cleaned = "\n".join(lines)
    if len(cleaned) <= max_chars:
        return cleaned
    head = cleaned[:1800]
    tail = cleaned[-(max_chars - 2000):]
    return f"{head}\n\n... [обрезано {len(cleaned) - len(head) - len(tail)} символов] ...\n\n{tail}"

AGENT_NS = {
    "send_image": send_image,
    "read_lines": read_lines,
    "patch_file": patch_file,
    "write_file": write_file,
    "list_dir": list_dir,
    "grep": grep,
    "make_link": make_link,
    "sh": sh,
    "progress": progress,
    "brw": brw,
    "os": os,
    "Path": Path,
}

cmd_input = widgets.Textarea(placeholder="__AGENT_CMD_IN__", layout=widgets.Layout(width="100%", height="60px"))
exec_btn = widgets.Button(description="__AGENT_EXEC__", button_style="info")
res_html = widgets.HTML(value='<pre id="agent-res-box" style="display:none">{}</pre>')
alarm_html = widgets.HTML(value='<pre id="agent-alarm-box" style="display:none">{}</pre>')
status_lbl = widgets.HTML(value="<b>CelllabPilot Bridge:</b> готов к приёму команд")
poll_btn = widgets.Button(description="__AGENT_POLL__", layout=widgets.Layout(width="1px", height="1px", visibility="hidden", overflow="hidden", margin="0", padding="0"))

def _flush_alarms(_=None):
    # вызывается кликом из расширения (каждые ~3с) -> выполняется в основном потоке ядра, поэтому виджет гарантированно обновляется
    global _ALARM_SEQ
    if not _ALARM_QUEUE:
        return
    payload = _ALARM_QUEUE.popleft()
    with _WIDGET_LOCK:
        _ALARM_SEQ += 1
        payload["seq"] = f"{int(time.time()*1000)}-{_ALARM_SEQ}"
        safe_json = html.escape(json.dumps(payload, ensure_ascii=False))
        alarm_html.value = f'<pre id="agent-alarm-box" data-alarm-seq="{payload["seq"]}" style="display:none">{safe_json}</pre>'
        status_lbl.value = f"<b>CelllabPilot Bridge:</b> 🔔 ALARM #{payload['id']} ({payload['duration_ms']} мс, exit={payload['exit_code']})"

poll_btn.on_click(_flush_alarms)
def _flush_outbox(_):
    p = Path("/content/workspace/.agents/outbox.json")
    if not p.exists(): return
    data = {"rid": None, "agentCmd": json.loads(p.read_text(encoding="utf-8"))}; p.unlink()
    io_out.value = f'<pre id="agent-io-box" data-ioseq="ag{time.time()}" style="display:none">{html.escape(json.dumps(data, ensure_ascii=False))}</pre>'
poll_btn.on_click(lambda b: _flush_outbox(b))

# ---------- Канал ввода/кадров для страницы расширения (панели) ----------
_HIDDEN = dict(width="1px", height="1px", visibility="hidden", overflow="hidden", margin="0", padding="0")
io_in = widgets.Textarea(placeholder="__AGENT_IO_IN__", layout=widgets.Layout(**_HIDDEN))
io_btn = widgets.Button(description="__AGENT_IO__", layout=widgets.Layout(**_HIDDEN))
io_out = widgets.HTML()
_IO_SEQ = 0

def _act_snapshot():
    keys = ("id", "lang", "desc", "status", "bg", "alarm", "t0", "t1", "exit", "pct", "last")
    return [{k: t.get(k) for k in keys} for t in list(_ACT.tasks.values())[-12:]]

def _bg_start():
    brw._err = ""
    try:
        brw.ensure_started(install=True)
    except Exception as e:
        brw._err = str(e)[-300:]
        brw._state = "error"

def _on_io(_):
    global _IO_SEQ
    try:
        req = json.loads(io_in.value)
    except Exception:
        return
    evs = req.get("ev") or []
    for e in evs:
        if e.get("t") == "start" and not brw._started and brw._state not in ("installing", "starting"):
            threading.Thread(target=_bg_start, daemon=True).start()
        elif e.get("t") == "stop":
            brw.stop()
    evs = [e for e in evs if e.get("t") not in ("start", "stop")]
    resp = {"rid": req.get("rid"), "state": brw._state, "installed": brw.installed(), "started": brw._started,
            "err": getattr(brw, "_err", ""), "now": time.time()}
    try:
        if brw._started:
            resp.update(brw.io(evs, req.get("frame", True), int(req.get("q", 55))))
        resp["state"] = brw._state
        resp["act"] = _act_snapshot()
    except Exception as ex:
        resp["err"] = str(ex)[:300]
    _IO_SEQ += 1
    seq = f"{int(time.time()*1000)}-{_IO_SEQ}"
    io_out.value = f'<pre id="agent-io-box" data-ioseq="{seq}" style="display:none">{html.escape(json.dumps(resp, ensure_ascii=False))}</pre>'

_AG = Path("/content/workspace/.agents"); _TH = Path("/content/workspace/.thoughts"); _SEEN = set()
def _on_io_agents(b):
    try: req = json.loads(io_in.value)
    except Exception: req = {}
    a = req.get("agent")
    if a is None: return _on_io(b)
    _AG.mkdir(parents=True, exist_ok=True); _TH.mkdir(parents=True, exist_ok=True)
    (_AG / "state.json").write_text(json.dumps(a["agents"]), encoding="utf-8")
    for t in a["thoughts"]:
        key = (a["role"], t["time"], t["text"])
        if key not in _SEEN:
            _SEEN.add(key)
            with open(_TH / f'{a["role"]}.md', "a", encoding="utf-8") as f:
                f.write(f'\n## Model {t["time"]}\n{t["text"]}\n')
io_btn.on_click(_on_io_agents)

def _run_browser_dsl(code: str, img_list=None) -> str:
    out = []
    for raw in code.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        cmd, _, arg = line.partition(" ")
        cmd = cmd.lower()
        arg = arg.strip()
        if cmd not in ("wait", "stop"):
            h = brw.hint() if cmd == "start" else brw._ready()
            if h:
                out.append(h)
                break
        if cmd == "start":
            brw.ensure_started()
            out.append("Browser started")
        elif cmd == "stop":
            out.append(brw.stop())
        elif cmd == "goto":
            out.append(brw.goto(arg))
        elif cmd == "back":
            out.append(brw.back())
        elif cmd == "reload":
            out.append(brw.reload())
        elif cmd == "click":
            out.append(brw.click(arg))
        elif cmd == "click_xy":
            x, y = map(int, arg.replace(",", " ").split()[:2])
            out.append(brw.click_xy(x, y))
        elif cmd == "fill":
            sel, _, txt = arg.partition("|")
            out.append(brw.fill(sel.strip(), txt.strip()))
        elif cmd == "type":
            out.append(brw.type_text(arg))
        elif cmd == "press":
            out.append(brw.press(arg or "Enter"))
        elif cmd == "scroll":
            out.append(brw.scroll(int(arg or 500)))
        elif cmd == "wait":
            time.sleep(float(arg or 1))
            out.append(f"Waited {arg or 1}s")
        elif cmd == "shot":
            p = brw.screenshot_file("/tmp/clp_shot.jpg")
            send_image(p, _img_list=img_list)
            out.append("Screenshot queued")
        elif cmd == "text":
            out.append(brw.summary())
        elif cmd == "eval":
            out.append(str(brw.eval_js(arg)))
        else:
            out.append(f"[unknown browser cmd: {cmd}]")
    return "\n".join(out)

def _run_dsl(lang: str, code: str, img_list=None) -> str:
    if lang == "sh":
        return sh(code)
    if lang == "browser":
        return _run_browser_dsl(code, img_list=img_list)
    if lang == "ls":
        return "\n".join(list_dir(l.strip().strip('"').strip("'")) for l in (code.splitlines() or ["/content/workspace"]) if l.strip())
    if lang == "read":
        out = []
        for line in code.splitlines():
            line = line.strip()
            if not line: continue
            m = re.match(r'^(.+?)(?:\s+(\d+)-(\d+)|\s+(\d+)\s+(\d+))?$', line)
            path = m.group(1).strip().strip('"').strip("'")
            if m.group(2): s, e = int(m.group(2)), int(m.group(3))
            elif m.group(4): s, e = int(m.group(4)), int(m.group(5))
            else: s, e = 1, 150
            out.append(read_lines(path, s, e))
        return "\n\n".join(out)
    if lang == "write":
        first, _, rest = code.partition("\n")
        return write_file(first.strip().strip('"').strip("'"), rest)
    if lang == "patch":
        first, _, rest = code.partition("\n")
        m = re.search(r"<<<OLD\n([\s\S]*?)\n===\n([\s\S]*?)\n>>>", rest)
        if not m:
            return "[patch error] Формат: первая строка путь, затем <<<OLD ... === ... >>>"
        return patch_file(first.strip().strip('"').strip("'"), m.group(1), m.group(2))
    if lang == "grep":
        parts = shlex.split(code.strip())
        return grep(parts[0], parts[1] if len(parts) > 1 else "/content/workspace")
    if lang == "img":
        for line in code.splitlines():
            if line.strip(): send_image(line.strip().strip('"').strip("'"), _img_list=img_list)
        return "Images processed."
    if lang == "bundle":
        lines = [l.strip() for l in code.splitlines() if l.strip()]
        if len(lines) < 2:
            return "[bundle error] Строка 1: путь.cblink [| base=...] [| zip=...], далее файлы"
        head_parts = [x.strip() for x in lines[0].split("|")]
        link_path = head_parts[0].strip('"').strip("'")
        base_dir, zip_name = None, None
        for opt in head_parts[1:]:
            if opt.startswith("base="): base_dir = opt[5:].strip()
            elif opt.startswith("zip="): zip_name = opt[4:].strip()
        sources = [l.strip('"').strip("'") for l in lines[1:]]
        return make_link(link_path, sources, base_dir=base_dir, zip_name=zip_name)
    return f"[unknown lang: {lang}]"

def _spawn_background(cmd_id: str, lang: str, code: str, alarm_msg: str, task: dict):
    def _worker():
        _CUR.task = task
        t0 = time.time()
        bg_imgs = []
        logs = _LogBuf()
        exit_code = 0

        def bg_print(*args, sep=" ", end="\n"):
            s = sep.join(str(a) for a in args) + end
            logs.add(s)
            _track_line(task, s)

        try:
            if lang == "sh":
                proc = subprocess.Popen(code, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        text=True, bufsize=1, errors="replace")
                for line in proc.stdout:  # \r от tqdm тоже превращается в перевод строки
                    logs.add(line)
                    _track_line(task, line)
                exit_code = proc.wait()
            elif lang == "py":
                bg_ns = {
                    **AGENT_NS,
                    "print": bg_print,
                    "send_image": lambda path, caption="": send_image(path, caption, _img_list=bg_imgs),
                }
                exec(compile(code, f"<bg_cmd_{cmd_id}>", "exec"), bg_ns)
            else:
                bg_print(_run_dsl(lang, code, img_list=bg_imgs))
        except Exception:
            exit_code = 1
            logs.add("\n[STDERR]\n" + traceback.format_exc())

        dt_ms = int((time.time() - t0) * 1000)
        full_out = logs.text().strip() or "(ok)"
        _act_finish(task, exit_code)
        _ALARM_QUEUE.append({
            "id": cmd_id,
            "alarm": alarm_msg,
            "exit_code": exit_code,
            "duration_ms": dt_ms,
            "output": smart_trim(full_out),
            "images": bg_imgs,
        })

    threading.Thread(target=_worker, daemon=True).start()

def _on_exec(_):
    global _EXEC_SEQ
    _PENDING_IMAGES.clear()
    raw = cmd_input.value.strip()
    if not raw:
        return
    try:
        payload = json.loads(raw)
    except Exception:
        payload = {"id": "manual", "lang": "py", "code": raw}

    cmd_id = payload.get("id", "0")
    lang = payload.get("lang", "py")
    code = payload.get("code", "")

    alarm_msg = None
    lines = code.splitlines()
    m_al = re.match(r"^/(?:endalarm|alarm|bg)\b\s*(?:=\s*(.*))?$", lines[0].strip(), re.I) if lines else None
    if m_al:
        alarm_msg = (m_al.group(1) or "").strip().strip('"').strip("'") or "Фоновая задача завершена"
        code = "\n".join(lines[1:])

    task = _act_start(cmd_id, lang, code, alarm_msg)
    _CUR.task = task

    if alarm_msg is not None:
        _spawn_background(cmd_id, lang, code, alarm_msg, task)
        with _WIDGET_LOCK:
            _EXEC_SEQ += 1
            seq = f"{int(time.time()*1000)}-{_EXEC_SEQ}"
            resp = {
                "seq": seq,
                "id": cmd_id,
                "exit_code": 0,
                "duration_ms": 1,
                "output": f'[BG_STARTED #{cmd_id}] Задача запущена в фоне. По завершении придёт ALARM: "{alarm_msg}"',
                "images": [],
            }
            res_html.value = f'<pre id="agent-res-box" data-seq="{seq}" style="display:none">{html.escape(json.dumps(resp, ensure_ascii=False))}</pre>'
            status_lbl.value = f"<b>CelllabPilot Bridge:</b> ⏳ фон #{cmd_id} запущен"
        return

    t0 = time.time()
    buf_out, buf_err = io.StringIO(), io.StringIO()
    exit_code = 0

    try:
        if lang == "py":
            with contextlib.redirect_stdout(buf_out), contextlib.redirect_stderr(buf_err):
                exec(compile(code, f"<cmd_{cmd_id}>", "exec"), AGENT_NS)
        else:
            buf_out.write(_run_dsl(lang, code))
    except Exception:
        exit_code = 1
        traceback.print_exc(file=buf_err)

    dt_ms = int((time.time() - t0) * 1000)
    _act_finish(task, exit_code)
    full_out = buf_out.getvalue()
    if buf_err.getvalue():
        full_out += ("\n[STDERR]\n" if full_out else "[STDERR]\n") + buf_err.getvalue()
    if not full_out.strip():
        full_out = "(ok)"

    with _WIDGET_LOCK:
        _EXEC_SEQ += 1
        seq = f"{int(time.time()*1000)}-{_EXEC_SEQ}"
        resp = {
            "seq": seq,
            "id": cmd_id,
            "exit_code": exit_code,
            "duration_ms": dt_ms,
            "output": smart_trim(full_out),
            "images": list(_PENDING_IMAGES),
        }
        safe_json = html.escape(json.dumps(resp, ensure_ascii=False))
        res_html.value = f'<pre id="agent-res-box" data-seq="{seq}" style="display:none">{safe_json}</pre>'
        status_lbl.value = f"<b>CelllabPilot Bridge:</b> CMD #{cmd_id} ({lang}, {dt_ms} мс, exit={exit_code})"

exec_btn.on_click(_on_exec)
display(widgets.VBox([status_lbl, cmd_input, exec_btn, res_html, alarm_html, poll_btn, io_in, io_btn, io_out]))
