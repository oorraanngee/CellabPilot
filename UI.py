import os, sys, json, html, time, shutil, zipfile
from pathlib import Path
import ipywidgets as widgets
from IPython.display import display, HTML

try:
    from google.colab import files as colab_files, drive as colab_drive
    IN_COLAB = True
except ImportError:
    IN_COLAB = False

if "/content/workspace" not in sys.path:
    sys.path.insert(0, "/content/workspace")

try:
    from clp_browser import get_browser
except ImportError:
    raise SystemExit("Сначала запустите Ячейку 1 (она создаёт модуль браузера), потом эту.")
brw = get_browser()

# ======================= ИКОНКИ =======================
# Иконки лежат в репозитории (папка icons/). При запуске ячейка скачивает их и встраивает в страницу (data URI).
# Не скачалось — берётся кэш; нет кэша — остаётся эмодзи из EMOJI. Заменить иконку: поменяй файл в репозитории
# или впиши в ICON_FILES другое имя файла (или полную ссылку https://...). Нет значения в ICON_FILES -> эмодзи.
import urllib.request, concurrent.futures
import base64 as _b64
ICON_REPO = "https://raw.githubusercontent.com/oorraanngee/CellabPilot/refs/heads/main/icons/"
ICON_FILES = {
    "folder": "Folder.svg", "workspace": "Folder_workspace.svg",
    "run": "Watch.svg", "bg": "Bell.svg", "ok": "Check_mark.svg", "err": "Cross.svg", "warn": "Warning.svg",
    "file": "text_file.svg", "zip": "zip_file.svg", "link": "cblink_file.svg", "link404": "Magnifying_glass.svg",
    "pycache": "Folder_pycache.svg", "gd_workspace": "Google_Drive_Folder-Workspace.svg",
    "gd_folder": "Google_Drive_Folder.svg", "gd_system": "Google_Drive_System_Folder.svg", "sys_folder": "System_folder.svg",
    "back": "Left_arrow_white.svg", "fwd": "Right_arrow_white.svg", "up": "Up_arrow_white.svg", "refresh": "Update_white.svg",
    "download": "Download_white.svg", "save": "Floppy_disk.svg", "globe": "Globe_with_meridians.svg",
    # без иконки (остаётся эмодзи): "image"
}
ICON_RECOLOR = {"ok": ("#FFFFFF", "#81c995"), "err": ("#FFFFFF", "#f28b82")}   # белые штрихи -> зелёный / красный
EMOJI = {"run": "⏳", "bg": "🔔", "ok": "✅", "err": "❌", "warn": "⚠️", "folder": "📁", "file": "📄", "link": "🔗",
         "link404": "✖", "zip": "📦", "image": "🖼", "pycache": "📁", "gd_workspace": "📁", "gd_folder": "📁",
         "gd_system": "📁", "sys_folder": "📁", "workspace": "📁", "logo": ""}
_ICON_CACHE = Path("/content/.clp_icon_cache")
try: _ICON_CACHE.mkdir(parents=True, exist_ok=True)
except Exception: pass

def _fetch_icon(key):
    fname = ICON_FILES[key]
    url = fname if fname.startswith("http") else ICON_REPO + fname
    cp = _ICON_CACHE / (key + ".svg")
    data = None
    try:
        with urllib.request.urlopen(url, timeout=8) as r:
            data = r.read()
        try: cp.write_bytes(data)
        except Exception: pass
    except Exception:
        if cp.exists(): data = cp.read_bytes()
    if not data: return key, None
    if key in ICON_RECOLOR:
        data = data.decode("utf-8", "ignore").replace(*ICON_RECOLOR[key]).encode("utf-8")
    return key, "data:image/svg+xml;base64," + _b64.b64encode(data).decode()

with concurrent.futures.ThreadPoolExecutor(8) as _ex:
    _loaded = dict(_ex.map(_fetch_icon, list(ICON_FILES)))
ICONS = {"wordmark": "data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMTYxIiBoZWlnaHQ9IjYwIiB2aWV3Qm94PSIwIDAgMTYxIDYwIiBmaWxsPSJub25lIiB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPjxnPjxnPjxwYXRoIHRyYW5zZm9ybT0ibWF0cml4KDEgMCAwIDEgMCAwKSIgZD0iTTE1LjY5OCA0MC42NDVMMTUuNjk4IDQ1LjE2MVExMy4yODEgNDcuMDQxIDEwLjU5NiA0Ny4wNDFRNi4yOTkgNDcuMDQxIDMuOTU1IDQyLjY0NlExLjYxMSAzOC4yNTIgMS42MTEgMzAuMDk4UTEuNjExIDIxLjk0MyAzLjk2NyAxNy4zNTRRNi4zMjMgMTIuNzY0IDEwLjY5MyAxMi43NjRRMTIuNzkzIDEyLjc2NCAxNS4zMDggMTQuNDk3TDE1LjMwOCAxOC44NDNRMTMuMTU5IDE2Ljc0MyAxMS4wMTEgMTYuNzQzUTguNDIzIDE2Ljc0MyA3LjI2MyAxOS43ODNRNi4xMDQgMjIuODIyIDYuMTA0IDI5LjkwMlE2LjEwNCAzNi45MDkgNy4yNzUgMzkuOTg1UTguNDQ3IDQzLjA2MiAxMS4xNTcgNDMuMDYyUTEzLjAxMyA0My4wNjIgMTUuNjk4IDQwLjY0NVpNMzAuMDA1IDQxLjQwMUwzMC4wMDUgNDUuMjU5UTI3LjkzIDQ3LjIxMiAyNS40MzkgNDcuMjEyUTIyLjA3IDQ3LjIxMiAyMC4yMTUgNDQuMTg1UTE4LjM1OSA0MS4xNTcgMTguMzU5IDM1LjQ5M1ExOC4zNTkgMjkuOTc2IDE5Ljk4MyAyNi45MTJRMjEuNjA2IDIzLjg0OCAyNC41MTIgMjMuODQ4UTMwLjU2NiAyMy44NDggMzAuNDQ0IDM2LjM5NkwyMi4yNDEgMzYuMzk2UTIyLjI0MSA0My41OTkgMjYuMTk2IDQzLjU5OVEyOC4zNDUgNDMuNTk5IDMwLjAwNSA0MS40MDFaTTIyLjE5MiAzMy40OTFMMjYuNTYzIDMzLjQ5MVEyNi41NjMgMjcuMjQxIDI0LjI5MiAyNy4yNDFRMjIuMTkyIDI3LjI0MSAyMi4xOTIgMzMuNDkxWk03My40NjIgNDIuNUw3My40NjIgNDUuNDU0UTcxLjYzMSA0Ny4wOSA3MC40MzUgNDcuMDlRNjguMjYyIDQ3LjA5IDY3LjU3OCA0NC4zMDdRNjUuNDMgNDcuMjEyIDYzLjMzIDQ3LjIxMlE2MS41OTcgNDcuMjEyIDYwLjI5MSA0NS41NFE1OC45ODQgNDMuODY3IDU4Ljk4NCA0MS41OTdRNTguOTg0IDM4Ljk4NCA2MC44MTUgMzcuMTUzUTYyLjY0NiAzNS4zMjIgNjcuNDMyIDMyLjU2M0w2Ny40MzIgMzAuNDM5UTY3LjQzMiAyNy41NTkgNjUuMTEyIDI3LjU1OVE2Mi43NDQgMjcuNTU5IDU5LjUyMSAzMS4xOTZMNTkuNTIxIDI2LjcwNFE2Mi41IDIzLjg0OCA2NS40MyAyMy44NDhRNjcuODcxIDIzLjg0OCA2OS41OTIgMjUuNDU5UTcxLjMxMyAyNy4wNyA3MS4zMTMgMjkuODA1TDcxLjMxMyA0Mi4zMDVRNzEuMzEzIDQzLjU5OSA3MS45MjQgNDMuNTk5UTcyLjI5IDQzLjU5OSA3My40NjIgNDIuNVpNNjcuNDMyIDQwLjk2Mkw2Ny40MzIgMzUuMjQ5UTYyLjgxNyAzOC4wMzIgNjIuODE3IDQxLjAxMVE2Mi44MTcgNDIuMTA5IDYzLjM1NCA0Mi44MDVRNjMuODkyIDQzLjUwMSA2NC43MjIgNDMuNTAxUTY1Ljc0NyA0My41MDEgNjYuNTg5IDQyLjM5UTY3LjQzMiA0MS4yNzkgNjcuNDMyIDQwLjk2MlpNNzYuMzE4IDQ2LjYwMkw3Ni4zMTggMTMuMjAzTDgwLjIyNSAxMy4yMDNMODAuMjI1IDI1LjYwNUw4MC4zMjIgMjUuNjA1UTgxLjM3MiAyMy44NDggODMuNzE2IDIzLjg0OFE4Ni4zNzcgMjMuODQ4IDg4LjE5NiAyNi43NzdROTAuMDE1IDI5LjcwNyA5MC4wMTUgMzUuMjk4UTkwLjAxNSA0MC44NCA4OC4yMDggNDMuODkyUTg2LjQwMSA0Ni45NDMgODMuNjE4IDQ2Ljk0M1E4MS42NDEgNDYuOTQzIDgwLjIyNSA0NS4zMDhMODAuMjI1IDQ2LjYwMlpNODAuMjI1IDI5LjYwOUw4MC4yMjUgNDEuMTA4UTgxLjI1IDQzLjI1NyA4Mi44NjEgNDMuMjU3UTg2LjAzNSA0My4yNTcgODYuMDM1IDM1LjI0OVE4Ni4wMzUgMzEuNTYzIDg1LjEzMiAyOS41NjFRODQuMjI5IDI3LjU1OSA4Mi42MTcgMjcuNTU5UTgxLjYxNiAyNy41NTkgODAuOTIgMjguNDc0UTgwLjIyNSAyOS4zOSA4MC4yMjUgMjkuNjA5WiIgZmlsbD0iI0ZGRkZGRiIvPjxwYXRoIHRyYW5zZm9ybT0ibWF0cml4KDEgMCAwIDEgMCAwKSIgZD0iTTEwMC4wOTggMzMuNzExTDEwMC4wOTggNDYuNjAyTDkyLjYwMyA0Ni42MDJMOTIuNjAzIDExLjU5MkwxMDAuNjg0IDExLjU5MlExMDUuNDkzIDExLjU5MiAxMDcuODI1IDEyLjgxM1ExMTAuMTU2IDE0LjAzMyAxMTAuMTU2IDE3Ljc5M0wxMTAuMTU2IDI3LjUxUTExMC4xNTYgMzAuOTUyIDEwOC4yNTIgMzIuMzhRMTA2LjM0OCAzMy44MDkgMTAwLjA5OCAzMy43MTFaTTEwMi42NjEgMjYuODUxTDEwMi42NjEgMTguNDUyUTEwMi42NjEgMTYuNTk3IDEwMC4wOTggMTYuNTk3TDEwMC4wOTggMjguNzA2UTEwMi42NjEgMjguNzA2IDEwMi42NjEgMjYuODUxWk0xMjYuNzgyIDQ2LjYwMkwxMTkuODI0IDQ2LjYwMkwxMTkuODI0IDExLjU5MkwxMjYuNzgyIDExLjU5MlpNMTU5Ljc2NiA0Ni42MDJMMTU1LjM3MSA0Ni42MDJRMTUwLjY1OSA0Ni42MDIgMTQ5LjczMSA0NS4xODZRMTQ4LjgwNCA0My43NyAxNDguODA0IDM5Ljc0MUwxNDguODA0IDIyLjQ1NkwxNDUuNzAzIDIyLjQ1NkwxNDUuNzAzIDE4LjI1N0wxNDguODA0IDE4LjI1N0wxNDguODA0IDEyLjU0NEwxNTUuNzYyIDEyLjU0NEwxNTUuNzYyIDE4LjI1N0wxNTkuNTIxIDE4LjI1N0wxNTkuNTIxIDIyLjQ1NkwxNTUuNzYyIDIyLjQ1NkwxNTUuNzYyIDM5LjY5MlExNTUuNzYyIDQwLjkzOCAxNTYuNTA2IDQxLjM2NVExNTcuMjUxIDQxLjc5MiAxNTkuNzY2IDQxLjc5MloiIGZpbGw9IiNGRkZGRkYiLz48cGF0aCB0cmFuc2Zvcm09Im1hdHJpeCgxIDAgMCAxIDAgMCkiIGQ9Ik0xMTguMzExIDE2LjY5NEwxMTEuMzUzIDE2LjY5NEwxMTEuMzUzIDExLjU5MkwxMTguMzExIDExLjU5MlpNMTE4LjMxMSA0Ni42MDJMMTExLjM1MyA0Ni42MDJMMTExLjM1MyAxOC4yNTdMMTE4LjMxMSAxOC4yNTdaIiBmaWxsPSIjRkZGRkZGIi8+PC9nPjxnPjxwYXRoIHRyYW5zZm9ybT0ibWF0cml4KDEgMCAwIDEgNTEgMTIuNykiIGQ9Ik0wIDBMNC4xMyAwTDQuMTMgMzQuM0wwIDM0LjNaIiBmaWxsPSIjMDAwMEZGIi8+PC9nPjxnPjxwYXRoIHRyYW5zZm9ybT0ibWF0cml4KDEgMCAwIDEgMzQuNSAxMi43KSIgZD0iTTAgMEw0LjEzIDBMNC4xMyAzNC4zTDAgMzQuM1oiIGZpbGw9IiNGRjAwMDAiLz48L2c+PGc+PHBhdGggdHJhbnNmb3JtPSJtYXRyaXgoMSAwIDAgMSA0Mi43IDEyLjcpIiBkPSJNMCAwTDQuMTMgMEw0LjEzIDM0LjNMMCAzNC4zWiIgZmlsbD0iIzAwRkYwMCIvPjwvZz48Zz48cGF0aCB0cmFuc2Zvcm09Im1hdHJpeCgxIDAgMCAxIDEyOC4yNSAxMi4wNykiIGQ9Ik0wIDI4Ljk0OUwwIDUuOTgxQzAgMS45OTQgMi43NTkgMCA4LjI3NiAwQzEwLjQwOCAwIDEyLjI4NCAwLjQ2NCAxMy45MDMgMS4zOTFDMTUuNTIzIDIuMzE5IDE2LjMzMyAzLjc2OCAxNi4zMzMgNS43MzdMMTYuMzMzIDI5LjE5M0MxNi4zMzMgMzMuMDE4IDEzLjY0NyAzNC45MyA4LjI3NiAzNC45M0MyLjc1OSAzNC45MyAwIDMyLjkzNiAwIDI4Ljk0OVpNOS4zNzUgMjkuMTQ0TDkuMzc1IDUuNzg2QzkuMzc1IDQuODU4IDguOTc2IDQuMzk0IDguMTc4IDQuMzk0QzcuMzY1IDQuMzk0IDYuOTU4IDQuODU4IDYuOTU4IDUuNzg2TDYuOTU4IDI5LjE0NEM2Ljk1OCAzMC4xMDQgNy4zNjUgMzAuNTg0IDguMTc4IDMwLjU4NEM4Ljk3NiAzMC41ODQgOS4zNzUgMzAuMTA0IDkuMzc1IDI5LjE0NFoiIGZpbGw9IiNGRkZGRkYiLz48L2c+PC9nPjwvc3ZnPgo=", "logo": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAYAAABzenr0AAABsElEQVR42tWWO1LCUBSGv8vQ0GUce8HaGbMDcQc0tD5WgDsgS9AVgDWFsILACowuAOKMlQ2hcLQ7FgkzSQh53MQw/Jk093X+Oec/DzgWCHQFbAEZWkjks4YCIiCvIDbIIO+7jZzG7wAb6GYcNYMzjyArkF5pAgI9YKThtDbwAmJpExAwEox/vBtnn5GVk7ULPAELYBM7PwQxdeNubYMb/FMAJn07ooFJ3w7daoNMo9dkpRuCsJg2+FrIgHJB9YC3aDikW4iA+GIyQkuWAq+AA8cJmijkgTjjecEIOpUSULsP6mRFIQJXYeVXYNDVLkT7LmcgVwgbKQIsU7hN4Da26JXxQF7DRtAH7NjGDFSihpo5X05Pv2XHBFnH0jZX/WhqplQUPy1jz84GeADlleqGmpj53VGN0w41NRUdRevXC0rvPMgYZ1/MdQmk43zpgLrWufqfIShFwDkogYSud1m3Bwimmy2MQxBwqi3PxQnEm0evVgLKn//CA+ZA/LG7Ng8kjVUjqVgPWQSsmBdMYH3jLi5qIRCk404n63x/ndblga0W7g+RhmESY6ADPMfqw/HjD5CbivbjkVzyAAAAAElFTkSuQmCC"}
ICONS.update({k: v for k, v in _loaded.items() if v})
_missing = [k for k in ICON_FILES if k not in ICONS]
if _missing:
    print("Иконки не загрузились (вместо них эмодзи):", ", ".join(_missing))

def ic(name, cls=""):
    if name in ICONS:
        return f'<span class="clpi clpi-{name} {cls}"></span>'
    return EMOJI.get(name, "")

GD_SYSTEM_NAMES = {"Colab Notebooks", ".Trash", ".shortcut-targets-by-id", ".Encrypted"}
COLAB_SYSTEM_NAMES = {"sample_data", ".config", ".clp_icon_cache", ".ipynb_checkpoints"}

def folder_icon(p):
    s = str(p)
    if p.name == "__pycache__": return "pycache"
    if s == "/content/workspace": return "workspace"
    if s == "/content/drive/MyDrive/workspace": return "gd_workspace"
    if s == "/content/drive" or s.startswith("/content/drive/"):
        return "gd_system" if (p.name in GD_SYSTEM_NAMES or p.name.startswith(".Trash")) else "gd_folder"
    if not (s == "/content" or s.startswith("/content/")): return "sys_folder"
    if p.parent == Path("/content") and p.name in COLAB_SYSTEM_NAMES: return "sys_folder"
    return "folder"

def _cblink_broken(p):
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return any(not Path(s).exists() for s in data.get("sources", []))
    except Exception:
        return False
# =======================================================

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico"}
BINARY_EXTS = {
    ".pt", ".pth", ".ckpt", ".safetensors", ".onnx", ".bin", ".npy", ".npz",
    ".pkl", ".pickle", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar", ".pdf",
    ".doc", ".docx", ".xls", ".xlsx", ".mp4", ".mkv", ".avi", ".mov", ".mp3",
    ".wav", ".ogg", ".flac", ".exe", ".dll", ".so", ".dylib", ".whl", ".db",
    ".sqlite", ".sqlite3", ".parquet", ".feather", ".ttf", ".otf", ".woff2"
}

current_dir = Path("/content/workspace") if Path("/content/workspace").exists() else Path("/content")
back_stack, fwd_stack = [], []
selected_path = None
clipboard_item = None

stale_banner = widgets.HTML(
    '<div id="clp-stale-banner" style="display:none;background:#7f1d1d;color:#fecaca;border:1px solid #ef4444;border-radius:6px;padding:8px 12px;margin-bottom:6px;font-weight:700;">'
    + ic('warn') + ' Сессия Colab устарела или ядро перезапущено — кнопки неактивны. Перезапустите Ячейку 2 (▶)!'
    '</div>'
)
ack_html = widgets.HTML(value='<span id="clp-ack" data-ts="init"></span>')

btn_tab_exp = widgets.Button(description="📂 Проводник", button_style="", layout=widgets.Layout(width="150px"))
btn_tab_brw = widgets.Button(description="🌐 Браузер", button_style="", layout=widgets.Layout(width="140px"))

btn_back = widgets.Button(description="◀", layout=widgets.Layout(width="42px"), disabled=True)
btn_fwd = widgets.Button(description="▶", layout=widgets.Layout(width="42px"), disabled=True)
btn_up = widgets.Button(description="⬆", layout=widgets.Layout(width="42px"))
btn_refresh = widgets.Button(description="↻", layout=widgets.Layout(width="42px"))
path_bar = widgets.Text(value=str(current_dir), layout=widgets.Layout(width="auto", flex="1"))

btn_ws = widgets.Button(description="📁 workspace", layout=widgets.Layout(width="115px"))
btn_root = widgets.Button(description="📁 /content", layout=widgets.Layout(width="105px"))
btn_drive = widgets.Button(description="💾 Drive", layout=widgets.Layout(width="95px"))
uploader = widgets.FileUpload(description="⬆ Загрузить", multiple=True, button_style="primary")

bridge_in = widgets.Text(
    placeholder="__EXP_BRIDGE_IN__",
    layout=widgets.Layout(width="1px", height="1px", visibility="hidden", overflow="hidden", margin="0", padding="0")
)
bridge_btn = widgets.Button(
    description="__EXP_BRIDGE_GO__",
    layout=widgets.Layout(width="1px", height="1px", visibility="hidden", overflow="hidden", margin="0", padding="0")
)

file_list_html = widgets.HTML(value="")
btn_download = widgets.Button(description="⬇ Скачать", button_style="success", disabled=True, layout=widgets.Layout(width="140px"))
btn_save = widgets.Button(description="💾 Сохранить", button_style="warning", disabled=True, layout=widgets.Layout(width="130px"))
btn_copy_txt = widgets.Button(description="📋 Копировать текст", disabled=True, layout=widgets.Layout(width="160px"))
info_label = widgets.HTML(value="<div style='color:#cfd4dc;'>Двойной клик — открыть • ПКМ — меню</div>")
action_out = widgets.Output()

preview_text = widgets.Textarea(
    value="", placeholder="__WIN_EDITOR_TXT__",
    layout=widgets.Layout(width="100%", height="300px", display="none"), disabled=False
)
preview_img = widgets.Image(value=b"", layout=widgets.Layout(max_width="100%", max_height="300px", object_fit="contain", display="none"))
preview_bundle = widgets.HTML(value="", layout=widgets.Layout(width="100%", display="none"))

brw_start_btn = widgets.Button(description="▶ Старт", button_style="success", layout=widgets.Layout(width="100px"))
brw_stop_btn = widgets.Button(description="⏹ Стоп", button_style="danger", layout=widgets.Layout(width="85px"))
brw_back_btn = widgets.Button(description="◀", layout=widgets.Layout(width="40px"))
brw_reload_btn = widgets.Button(description="↻", layout=widgets.Layout(width="40px"))
brw_url = widgets.Text(value="https://example.com", layout=widgets.Layout(width="auto", flex="1"))
brw_go_btn = widgets.Button(description="Перейти", button_style="info", layout=widgets.Layout(width="90px"))
brw_stream_tgl = widgets.ToggleButton(value=False, description="📡 Стрим: ВЫКЛ", layout=widgets.Layout(width="135px"))

brw_type_inp = widgets.Text(placeholder="Текст для ввода в активное поле на странице...", layout=widgets.Layout(width="auto", flex="1"))
brw_type_btn = widgets.Button(description="Ввести", layout=widgets.Layout(width="85px"))
brw_enter_btn = widgets.Button(description="↵ Enter", layout=widgets.Layout(width="80px"))
brw_up_btn = widgets.Button(description="▲", layout=widgets.Layout(width="42px"))
brw_dn_btn = widgets.Button(description="▼", layout=widgets.Layout(width="42px"))

brw_status = widgets.HTML(value="<span style='color:#9aa0a6'>Нажми «▶ Старт» — при первом запуске сам установится Chromium (~1 мин), перезапускать ячейки не нужно.</span>")
brw_img = widgets.Image(value=b"", format="jpeg", layout=widgets.Layout(width="100%", max_height="460px", object_fit="contain", border="1px solid #3c4049"))
brw_stage = widgets.Box([brw_img], layout=widgets.Layout(width="100%"))
brw_stage.add_class("clp-brw-stage")
brw_img.value = brw.placeholder_jpeg()

# ---------- Панель «Активность ИИ» ----------
_ACT = sys.modules.get("_clp_activity")
if _ACT is None:
    _ACT = type(sys)("_clp_activity")
    _ACT.tasks = {}
    sys.modules["_clp_activity"] = _ACT
activity_html = widgets.HTML(value="")

def _fmt_dur(s):
    s = int(max(0, s)); h, r = divmod(s, 3600); m, c = divmod(r, 60)
    return f"{h}ч {m:02d}м" if h else (f"{m}м {c:02d}с" if m else f"{c}с")

def _act_row(t, now):
    running = t["status"] == "running"
    icon = (ic("bg") if t["bg"] else ic("run")) if running else (ic("ok") if t["status"] == "done" else ic("err"))
    tag = "фон" if t["bg"] else t["lang"]
    pct = t.get("pct")
    if running:
        el = f'<span class="clp-el" data-e0="{now - t["t0"]:.1f}">{_fmt_dur(now - t["t0"])}</span>'
        pct_txt = f" · {pct:.0f}%" if pct is not None else ""
        bar = (f'<div class="ab"><i style="width:{pct:.0f}%"></i></div>' if pct is not None
               else '<div class="ab ind"><i></i></div>')
    else:
        el = _fmt_dur((t["t1"] or now) - t["t0"]); pct_txt = ""; bar = ""
    last = f'<div class="al">{html.escape(t.get("last") or "")}</div>' if running and t.get("last") else ""
    alarm = (f'<div class="al">🔔 Придёт будильник: «{html.escape(t["alarm"])}»</div>' if running and t.get("alarm") else "")
    cls = " ae" if t["status"] == "error" else ""
    return (f'<div class="ar{cls}"><div class="at"><span>{icon} <b>#{html.escape(t["id"])}</b> '
            f'<span class="tag">{html.escape(tag)}</span> {html.escape(t["desc"])}</span>'
            f'<span class="am">{el}{pct_txt}</span></div>{bar}{last}{alarm}</div>')

def render_activity():
    now = time.time()
    tasks = list(_ACT.tasks.values())
    running = [t for t in tasks if t["status"] == "running"]
    finished = [t for t in tasks if t["status"] != "running"][-5:][::-1]
    if running:
        bgn = sum(1 for t in running if t["bg"])
        head = f"ИИ работает • задач в работе: {len(running)}" + (f" (из них в фоне: {bgn})" if bgn else "")
        color = "#81c995"
    else:
        head = "ИИ сейчас ничего не выполняет" if tasks else "ИИ ещё не присылал команд — тут будет видно, что он делает"
        color = "#9aa0a6"
    body = "".join(_act_row(t, now) for t in running)
    if finished:
        body += '<div class="ah">Недавно завершено</div>' + "".join(_act_row(t, now) for t in finished)
    css = (
        "<style>"
        ".apanel{background:#181a1f;border:1px solid #3c4049;border-radius:8px;padding:8px 10px;margin-bottom:8px;font-family:system-ui,sans-serif;font-size:12.5px;color:#e6e8ec;}"
        ".apanel .hd{font-weight:700;margin-bottom:4px;}.apanel .bd{max-height:230px;overflow-y:auto;}"
        ".ar{padding:4px 0;border-top:1px solid #262932;}.ar.ae .at{color:#f28b82;}"
        ".at{display:flex;justify-content:space-between;gap:10px;}.am{color:#9aa0a6;white-space:nowrap;font-variant-numeric:tabular-nums;}"
        ".tag{background:#2b2f38;border-radius:4px;padding:0 5px;font-size:11px;color:#8ab4f8;}"
        ".ab{height:5px;background:#2b2f38;border-radius:3px;margin:4px 0 2px;overflow:hidden;position:relative;}"
        ".ab i{display:block;height:100%;background:#81c995;border-radius:3px;transition:width .3s;}"
        ".ab.ind i{width:30%;position:absolute;background:#8ab4f8;animation:clpslide 1.2s linear infinite;}"
        "@keyframes clpslide{from{left:-30%}to{left:100%}}"
        ".al{color:#9aa0a6;font-family:ui-monospace,Consolas,monospace;font-size:11px;word-break:break-word;}"
        ".ic{width:14px;height:14px;vertical-align:-2px;}.hi{width:20px;height:20px;vertical-align:-5px;margin-right:7px;}"
        ".ah{color:#6e7681;font-size:11px;margin:6px 0 0;}"
        "</style>"
    )
    activity_html.value = f'{css}<div class="apanel"><div class="hd" style="color:{color}"><span style="opacity:{1 if running else .5}">{ic("logo", "hi")}</span>{head}</div><div class="bd">{body}</div></div>'

_ACT.listeners = [render_activity]
render_activity()

def bump_ack():
    ack_html.value = f'<span id="clp-ack" data-ts="{time.time():.4f}"></span>'

def human_size(n: int) -> str:
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024: return f"{n:.0f} {u}"
        n /= 1024
    return f"{n:.1f} TB"

def hide_previews():
    preview_img.layout.display = "none"
    preview_text.layout.display = "none"
    preview_bundle.layout.display = "none"
    btn_save.disabled = True
    btn_copy_txt.disabled = True

def resolve_cblink(link_path: Path):
    data = json.loads(link_path.read_text(encoding="utf-8"))
    base_dir = Path(data.get("base_dir", "/content/workspace"))
    zip_name = data.get("zip_name") or (link_path.stem + ".zip")
    entries = []
    for src in data.get("sources", []):
        sp = Path(src)
        if not sp.exists():
            entries.append((None, str(sp), 0))
        elif sp.is_file():
            try: arc = str(sp.relative_to(base_dir))
            except ValueError: arc = sp.name
            entries.append((sp, arc, sp.stat().st_size))
        else:
            for sub in sorted(sp.rglob("*")):
                if sub.is_file():
                    try: arc = str(sub.relative_to(base_dir))
                    except ValueError: arc = str(sub.relative_to(sp.parent))
                    entries.append((sub, arc, sub.stat().st_size))
    return zip_name, entries

def show_item(p: Path):
    global selected_path
    selected_path = p
    if not p.exists():
        info_label.value = f"<span style='color:#f28b82'>Не найден: {html.escape(str(p))}</span>"
        btn_download.disabled = True
        hide_previews()
        return

    if p.is_dir():
        btn_download.description = "Скачать ZIP"
        btn_download.disabled = False
        info_label.value = f"<b>{ic(folder_icon(p))} {html.escape(p.name)}</b><br><small style='color:#9aa0a6'>{html.escape(str(p))}</small>"
        hide_previews()
        return

    ext = p.suffix.lower()
    raw_sz = p.stat().st_size
    sz = human_size(raw_sz)
    info_label.value = f"<div style='word-break:break-word;'><b>{html.escape(p.name)}</b> ({sz})<br><small style='color:#9aa0a6'>{html.escape(str(p))}</small></div>"
    btn_download.disabled = False

    if ext == ".cblink":
        btn_download.description = "Скачать ZIP"
        hide_previews()
        preview_bundle.layout.display = ""
        try:
            zip_name, entries = resolve_cblink(p)
            tot = sum(e[2] for e in entries)
            rows = [
                f"<div style='color:#f28b82;'>{ic('link404')} {html.escape(arc)} <span style='color:#9aa0a6'>— файл не найден</span></div>" if sp is None
                else f"<div style='display:flex;justify-content:space-between;padding:2px 0;border-bottom:1px solid #2b2f38;'><span>{ic('file')} {html.escape(arc)}</span><span style='color:#9aa0a6'>{human_size(fsz)}</span></div>"
                for sp, arc, fsz in entries
            ]
            preview_bundle.value = (
                f"<div style='background:#181a1f;border:1px solid #3c4049;border-radius:6px;padding:10px;color:#e6e8ec;max-height:290px;overflow-y:auto;'>"
                f"<div style='font-weight:700;margin-bottom:4px;color:#8ab4f8;'>{ic('link')} Ярлык → {html.escape(zip_name)}</div>"
                f"<div style='font-size:11px;color:#9aa0a6;margin-bottom:8px;'>Файлов: {len(entries)} • {human_size(tot)}</div>"
                + "".join(rows) + "</div>"
            )
        except Exception as e:
            preview_bundle.value = f"<span style='color:#f28b82'>Ошибка ярлыка: {html.escape(str(e))}</span>"
        return

    btn_download.description = "Скачать"

    if ext == ".zip":
        hide_previews()
        preview_bundle.layout.display = ""
        try:
            with zipfile.ZipFile(p, "r") as zf:
                infos = zf.infolist()
                rows = [
                    f"<div style='display:flex;justify-content:space-between;padding:2px 0;border-bottom:1px solid #2b2f38;'><span>{'📁' if i.is_dir() else '📄'} {html.escape(i.filename)}</span><span style='color:#9aa0a6'>{human_size(i.file_size)}</span></div>"
                    for i in infos
                ]
                preview_bundle.value = (
                    f"<div style='background:#181a1f;border:1px solid #3c4049;border-radius:6px;padding:10px;color:#e6e8ec;max-height:290px;overflow-y:auto;'>"
                    f"<div style='font-weight:700;margin-bottom:6px;color:#81c995;'>📦 Архив ({len(infos)})</div>"
                    + "".join(rows) + "</div>"
                )
        except Exception as e:
            preview_bundle.value = f"<span style='color:#f28b82'>Ошибка архива: {html.escape(str(e))}</span>"
        return

    if ext in IMAGE_EXTS:
        hide_previews()
        preview_img.format = ext.lstrip(".")
        preview_img.value = p.read_bytes()
        preview_img.layout.display = ""
        return

    hide_previews()
    preview_text.layout.display = ""
    if ext in BINARY_EXTS:
        preview_text.value = f"[Бинарный файл ({ext or 'bin'}), {sz}]"
        return
    try:
        with open(p, "rb") as f:
            if b"\x00" in f.read(2048):
                preview_text.value = f"[Бинарные данные, {sz}]"
                return
        if raw_sz > 2_000_000:
            preview_text.value = f"[Файл слишком большой для редактора ({sz}).]"
            return
        preview_text.value = p.read_text(encoding="utf-8", errors="replace")
        btn_save.disabled = False
        btn_copy_txt.disabled = False
    except Exception as e:
        preview_text.value = f"Ошибка чтения: {e}"

def render_list():
    try:
        items = sorted(current_dir.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    except PermissionError:
        file_list_html.value = "<div style='color:#f28b82;padding:8px;'>Нет прав доступа</div>"
        return
    rows = []
    for it in items:
        is_d = it.is_dir()
        ext = it.suffix.lower()
        if is_d: icon, sz = ic(folder_icon(it)), "DIR"
        else:
            try: sz = human_size(it.stat().st_size)
            except Exception: sz = "?"
            icon = ic("link404" if _cblink_broken(it) else "link") if ext == ".cblink" else (ic("zip") if ext == ".zip" else (ic("image") if ext in IMAGE_EXTS else ic("file")))
        sel = " win-sel" if selected_path == it else ""
        rows.append(
            f'<div class="win-row{sel}" data-path="{html.escape(str(it), True)}" data-name="{html.escape(it.name, True)}" data-isdir="{1 if is_d else 0}">'
            f'<span class="win-name">{icon} {html.escape(it.name)}</span><span class="win-sz">{sz}</span></div>'
        )
    if not rows:
        rows.append('<div style="color:#6e7681;padding:14px;text-align:center;">Пусто (ПКМ чтобы создать)</div>')
    css = (
        "<style>"
        "#win-exp-root{background:#101216;border:1px solid #2a2e38;border-radius:8px;height:380px;overflow-y:auto;user-select:none;font-family:system-ui,sans-serif;font-size:13px;color:#e6e8ec;padding:4px;outline:none;}"
        "#win-exp-root::-webkit-scrollbar{width:8px}#win-exp-root::-webkit-scrollbar-thumb{background:#2f3440;border-radius:4px}"
        ".win-row{display:flex;justify-content:space-between;align-items:center;padding:6px 9px;border-radius:6px;cursor:pointer;gap:8px;border:1px solid transparent;}"
        ".win-row:hover{background:#1b1e25;}.win-row.win-sel{background:#1c2f4d;border-color:#2b5aa8;color:#fff;}"
        ".win-name{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;flex:1;}.win-name img{width:16px;height:16px;vertical-align:-3px;}"
        ".win-sz{color:#8b929c;font-size:11px;flex-shrink:0;}.win-row.win-sel .win-sz{color:#bcd3f5;}"
        ".win-foot{color:#6e7681;font-size:11px;padding:5px 4px 0;font-family:system-ui,sans-serif;}"
        "</style>"
    )
    file_list_html.value = f'<div id="win-exp-root" tabindex="0">{css}{"".join(rows)}</div><div class="win-foot">Элементов: {len(items)}</div>'

def navigate(target: Path, rec: bool = True):
    global current_dir, selected_path
    if not target.exists() or not target.is_dir():
        info_label.value = f"<span style='color:#f28b82'>Нет папки: {html.escape(str(target))}</span>"
        return
    res = target.resolve()
    if rec and res != current_dir:
        back_stack.append(current_dir)
        fwd_stack.clear()
    current_dir = res
    selected_path = None
    btn_download.disabled = True
    btn_download.description = "Скачать"
    hide_previews()
    path_bar.value = str(current_dir)
    btn_back.disabled = not back_stack
    btn_fwd.disabled = not fwd_stack
    btn_up.disabled = (current_dir == current_dir.parent)
    render_list()

def download_target(p: Path):
    if not p or not p.exists(): return
    with action_out:
        action_out.clear_output()
        if not IN_COLAB: return
        if p.is_dir():
            zp = Path("/tmp") / f"{p.name}.zip"
            with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as zf:
                for sub in p.rglob("*"):
                    if sub.is_file(): zf.write(sub, sub.relative_to(p.parent))
            colab_files.download(str(zp))
        elif p.suffix.lower() == ".cblink":
            zname, entries = resolve_cblink(p)
            zp = Path("/tmp") / zname
            with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as zf:
                for sp, arc, _ in entries:
                    if sp and sp.exists(): zf.write(sp, arc)
            colab_files.download(str(zp))
        else:
            colab_files.download(str(p))

def unique_dest(dest: Path) -> Path:
    if not dest.exists(): return dest
    stem, suf = dest.stem, dest.suffix
    i = 1
    while True:
        cand = dest.parent / f"{stem}_copy{'' if i == 1 else i}{suf}"
        if not cand.exists(): return cand
        i += 1
def on_save(_):
    if not selected_path or not selected_path.is_file(): return
    try:
        selected_path.write_text(preview_text.value, encoding="utf-8")
        sz = human_size(selected_path.stat().st_size)
        info_label.value = f"<div style='word-break:break-word;'><b style='color:#81c995'>{ic('ok')} Сохранено: {html.escape(selected_path.name)}</b> ({sz})</div>"
        render_list()
    except Exception as e:
        info_label.value = f"<span style='color:#f28b82'>Ошибка сохранения: {html.escape(str(e))}</span>"

def refresh_browser_frame():
    if not brw._started: return
    try:
        brw_img.value = brw.screenshot_jpeg(62)
        u = brw.current_url()
        if u: brw_url.value = u
        brw_status.value = f"<span style='color:#81c995'>● Онлайн</span> • {html.escape(u)}"
    except Exception as e:
        brw_status.value = f"<span style='color:#f28b82'>Ошибка кадра: {html.escape(str(e))}</span>"

def on_brw_start(_=None):
    if brw._started:
        refresh_browser_frame()
        return True
    def progress(msg):
        brw_status.value = f"<span style='color:#fbbc04'>⏳ {html.escape(msg)}</span>"
        brw_img.value = brw.placeholder_jpeg()
    brw_start_btn.disabled = True
    brw_status.value = "<span style='color:#fbbc04'>⏳ Подготовка...</span>"
    try:
        brw.ensure_started(install=True, progress=progress)
        refresh_browser_frame()
        return True
    except Exception as e:
        brw_status.value = f"<span style='color:#f28b82'>Ошибка старта: {html.escape(str(e))}</span>"
        brw_img.value = brw.placeholder_jpeg()
        return False
    finally:
        brw_start_btn.disabled = False

def on_brw_stop(_):
    brw_stream_tgl.value = False
    msg = brw.stop()
    brw_img.value = brw.placeholder_jpeg()
    brw_status.value = f"<span style='color:#9aa0a6'>{html.escape(msg)}</span>"

def go_url(_=None):
    if not on_brw_start():
        return
    brw.goto(brw_url.value)
    refresh_browser_frame()

def on_stream_toggle(ch):
    brw_stream_tgl.description = "📡 Стрим: ВКЛ" if ch["new"] else "📡 Стрим: ВЫКЛ"
    brw_stream_tgl.button_style = "success" if ch["new"] else ""
    if ch["new"] and brw._started:
        refresh_browser_frame()

def on_bridge(_):
    global clipboard_item
    bump_ack()
    raw = bridge_in.value.strip()
    if not raw: return
    try: msg = json.loads(raw)
    except Exception: return
    act = msg.get("act")
    target = Path(msg["path"]) if msg.get("path") else None

    if act == "ping":
        return
    elif act == "activity":
        render_activity()
        return
    elif act == "brw_frame":
        if brw._started and brw_stream_tgl.value:
            refresh_browser_frame()
        return
    elif act == "brw_click":
        if brw._started:
            brw.click_xy(int(msg["x"]), int(msg["y"]))
            refresh_browser_frame()
        return
    elif act == "select" and target: show_item(target)
    elif act == "open" and target:
        if target.is_dir(): navigate(target, True)
        else: show_item(target)
    elif act == "download" and target: download_target(target)
    elif act == "refresh": navigate(current_dir, False)
    elif act == "up": navigate(current_dir.parent, True)
    elif act == "copy_item" and target and target.exists():
        clipboard_item = {"path": target, "mode": "copy"}
        info_label.value = f"<span style='color:#8ab4f8'>📋 В буфере: {html.escape(target.name)}</span>"
    elif act == "cut_item" and target and target.exists():
        clipboard_item = {"path": target, "mode": "cut"}
        info_label.value = f"<span style='color:#fbbc04'>✂ Вырезано: {html.escape(target.name)}</span>"
    elif act == "paste_item":
        if not clipboard_item or not clipboard_item["path"].exists():
            info_label.value = "<span style='color:#fbbc04'>Буфер проводника пуст</span>"
            return
        src = clipboard_item["path"]
        dest = unique_dest(current_dir / src.name)
        if clipboard_item["mode"] == "copy":
            if src.is_dir(): shutil.copytree(src, dest)
            else: shutil.copy2(src, dest)
        else:
            if src.parent == current_dir: return
            shutil.move(str(src), str(dest))
            clipboard_item = None
        navigate(current_dir, False)
    elif act == "new_folder" and (msg.get("name") or "").strip():
        (current_dir / msg["name"].strip()).mkdir(parents=True, exist_ok=True)
        navigate(current_dir, False)
    elif act == "new_file" and (msg.get("name") or "").strip():
        fp = current_dir / msg["name"].strip()
        fp.parent.mkdir(parents=True, exist_ok=True)
        if not fp.exists(): fp.write_text("", encoding="utf-8")
        navigate(current_dir, False)
        show_item(fp)
    elif act == "rename" and target and target.exists() and (msg.get("name") or "").strip():
        dest = target.parent / msg["name"].strip()
        target.rename(dest)
        navigate(current_dir, False)
        if dest.is_file(): show_item(dest)
    elif act == "delete" and target and target.exists():
        if target.is_dir(): shutil.rmtree(target)
        else: target.unlink()
        navigate(current_dir, False)

def on_upload(change):
    val = change.get("new")
    if not val: return
    saved = []
    items = val.items() if isinstance(val, dict) else [(i["name"], i) for i in val]
    for fn, inf in items:
        (current_dir / fn).write_bytes(bytes(inf["content"]))
        saved.append(fn)
    try: uploader.value.clear() if isinstance(uploader.value, dict) else setattr(uploader, "value", ())
    except Exception: pass
    if saved:
        info_label.value = f"<span style='color:#81c995'>Загружено: {html.escape(', '.join(saved))}</span>"
        navigate(current_dir, False)

def on_drive(_):
    dp = Path("/content/drive/MyDrive")
    if dp.exists(): navigate(dp, True)
    elif IN_COLAB:
        with action_out:
            action_out.clear_output()
            colab_drive.mount("/content/drive")
        if dp.exists(): navigate(dp, True)

btn_back.on_click(lambda _: (fwd_stack.append(current_dir), navigate(back_stack.pop(), False)) if back_stack else None)
btn_fwd.on_click(lambda _: (back_stack.append(current_dir), navigate(fwd_stack.pop(), False)) if fwd_stack else None)
btn_up.on_click(lambda _: navigate(current_dir.parent, True))
btn_refresh.on_click(lambda _: navigate(current_dir, False))
btn_ws.on_click(lambda _: navigate(Path("/content/workspace"), True))
btn_root.on_click(lambda _: navigate(Path("/content"), True))
btn_drive.on_click(on_drive)
btn_download.on_click(lambda _: download_target(selected_path))
btn_save.on_click(on_save)
uploader.observe(on_upload, names="value")
path_bar.on_submit(lambda w: navigate(Path(w.value), True))
bridge_btn.on_click(on_bridge)

brw_start_btn.on_click(on_brw_start)
brw_stop_btn.on_click(on_brw_stop)
brw_stream_tgl.observe(on_stream_toggle, names="value")
brw_back_btn.on_click(lambda _: (brw.back(), refresh_browser_frame()) if brw._started else None)
brw_reload_btn.on_click(lambda _: (brw.reload(), refresh_browser_frame()) if brw._started else None)
brw_go_btn.on_click(go_url)
brw_url.on_submit(go_url)
brw_type_btn.on_click(lambda _: (brw.type_text(brw_type_inp.value), setattr(brw_type_inp, "value", ""), refresh_browser_frame()) if brw._started else None)
brw_enter_btn.on_click(lambda _: (brw.press("Enter"), refresh_browser_frame()) if brw._started else None)
brw_up_btn.on_click(lambda _: (brw.scroll(-450), refresh_browser_frame()) if brw._started else None)
brw_dn_btn.on_click(lambda _: (brw.scroll(450), refresh_browser_frame()) if brw._started else None)

explorer_view = widgets.VBox([
    widgets.HBox([btn_back, btn_fwd, btn_up, btn_refresh, path_bar], layout=widgets.Layout(width="100%")),
    widgets.HBox([btn_ws, btn_root, btn_drive, uploader], layout=widgets.Layout(width="100%", margin="4px 0")),
    widgets.HBox([
        widgets.Box([file_list_html], layout=widgets.Layout(width="48%", min_width="250px")),
        widgets.VBox([
            widgets.HBox([btn_download, btn_save, btn_copy_txt]),
            info_label, preview_bundle, preview_img, preview_text, action_out
        ], layout=widgets.Layout(width="52%", padding="0 0 0 10px", overflow="hidden"))
    ], layout=widgets.Layout(width="100%"))
], layout=widgets.Layout(width="100%"))

browser_view = widgets.VBox([
    widgets.HBox([brw_start_btn, brw_stop_btn, brw_back_btn, brw_reload_btn, brw_url, brw_go_btn, brw_stream_tgl], layout=widgets.Layout(width="100%")),
    widgets.HBox([brw_type_inp, brw_type_btn, brw_enter_btn, brw_up_btn, brw_dn_btn], layout=widgets.Layout(width="100%", margin="4px 0")),
    brw_status,
    brw_stage
], layout=widgets.Layout(width="100%"))

main_stack = widgets.VBox([explorer_view], layout=widgets.Layout(width="100%"))

btn_tab_ai = widgets.Button(description="Модели", layout=widgets.Layout(width="140px"))
ai_info = widgets.HTML()
ai_role = widgets.Dropdown(options=[("главная","main"),("средняя","mid"),("исполнитель","worker")], description="Кому")
ai_text = widgets.Text(placeholder="сообщение или id модели (gemini-…)", layout=widgets.Layout(width="60%"))
ai_send = widgets.Button(description="Отправить"); ai_model = widgets.Button(description="Сменить модель"); ai_ref = widgets.Button(description="Обновить")
def render_agents(_=None):
    import html as h
    root = Path("/content/workspace"); st = root / ".agents/state.json"
    agents = json.loads(st.read_text(encoding="utf-8")) if st.exists() else {}
    out = [] if agents else ["<p>Назначь роли во вкладках AI Studio (список слева внизу).</p>"]
    for r, m in agents.items():
        f = root / f".thoughts/{r}.md"
        th = f.read_text(encoding="utf-8")[-6000:] if f.exists() else "рассуждений пока нет"
        out.append(f"<details><summary><b>{r}</b> — {h.escape(m)}</summary><pre style='white-space:pre-wrap;max-height:300px;overflow:auto'>{h.escape(th)}</pre></details>")
    ai_info.value = "".join(out)
def _outbox(verb):
    p = Path("/content/workspace/.agents"); p.mkdir(parents=True, exist_ok=True)
    (p / "outbox.json").write_text(json.dumps({"verb": verb, "to": ai_role.value, "arg": ai_text.value.strip()}), encoding="utf-8")
    ai_text.value = ""
ai_send.on_click(lambda _: _outbox("send")); ai_model.on_click(lambda _: _outbox("model")); ai_ref.on_click(render_agents)
agents_view = widgets.VBox([widgets.HBox([ai_role, ai_text]), widgets.HBox([ai_send, ai_model, ai_ref]), ai_info])
def switch_tab(idx):
    btn_tab_ai.button_style = "info" if idx == 2 else ""
    btn_tab_exp.button_style = "info" if idx == 0 else ""
    btn_tab_brw.button_style = "info" if idx == 1 else ""
    main_stack.children = [[explorer_view, browser_view, agents_view][idx]]
    if idx == 2: render_agents()
    if idx == 1 and brw._started:
        refresh_browser_frame()

btn_tab_exp.on_click(lambda _: switch_tab(0))
btn_tab_brw.on_click(lambda _: switch_tab(1))
btn_tab_ai.on_click(lambda _: switch_tab(2))


# ======================= ОФОРМЛЕНИЕ =======================
THEME_CSS = """<style>
.clp-btn{background-color:#232730!important;color:#e6e8ec!important;border:1px solid #30343f!important;border-radius:7px!important;box-shadow:none!important;
  font-family:system-ui,sans-serif!important;font-size:12.5px!important;height:30px!important;line-height:28px!important;padding:0 10px!important;
  margin:2px 3px 2px 0!important;transition:background .12s,border-color .12s!important;cursor:pointer;}
.clp-btn:hover:not(:disabled){background-color:#2c313c!important;border-color:#434956!important;}
.clp-btn:disabled{opacity:.38!important;cursor:default!important;}
.clp-btn.clp-primary{background-color:#17335f!important;border-color:#2b5aa8!important;color:#d6e6ff!important;}
.clp-btn.clp-primary:hover:not(:disabled){background-color:#1d417a!important;}
.clp-btn.clp-ok{background-color:#13351f!important;border-color:#1e8e3e!important;color:#c7f0d4!important;}
.clp-btn.clp-ok:hover:not(:disabled){background-color:#194628!important;}
.clp-btn.clp-warn{background-color:#3d2f0a!important;border-color:#a37a14!important;color:#fde9a8!important;}
.clp-btn.clp-bad{background-color:#3d1517!important;border-color:#a8302d!important;color:#f8c4c1!important;}
.clp-btn.mod-success,.clp-btn.mod-active{background-color:#13351f!important;border-color:#1e8e3e!important;color:#c7f0d4!important;}
.clp-tab{background-color:transparent!important;border:none!important;border-bottom:2px solid transparent!important;border-radius:0!important;box-shadow:none!important;
  color:#8b929c!important;height:36px!important;font-size:13px!important;font-weight:600!important;font-family:system-ui,sans-serif!important;margin:0 6px 0 0!important;cursor:pointer;}
.clp-tab:hover{color:#e6e8ec!important;}
.clp-tab.mod-info{color:#8ab4f8!important;border-bottom-color:#8ab4f8!important;}
.clp-tabs{border-bottom:1px solid #2a2e38;margin:0 0 10px 0!important;}
.clp-input input,.clp-input textarea,input.clp-input,textarea.clp-input{background-color:#101216!important;color:#e6e8ec!important;border:1px solid #2f3440!important;border-radius:7px!important;
  box-shadow:none!important;font-family:system-ui,sans-serif!important;font-size:12.5px!important;}
.clp-input textarea,textarea.clp-input{font-family:ui-monospace,Consolas,monospace!important;font-size:12px!important;}
.clp-input input:focus,.clp-input textarea:focus{border-color:#8ab4f8!important;outline:none!important;}
.clp-card{background-color:#181b21;border:1px solid #2a2e38;border-radius:10px;padding:10px 12px;}
.clp-head{display:flex;align-items:center;justify-content:space-between;margin:0 0 10px 0;font-family:system-ui,sans-serif;}
.clp-head .wm{height:30px;display:block;}.clp-head .sub{color:#6e7681;font-size:11.5px;}
.clp-side{padding-left:10px;}
</style>"""

_ICON_CSS = (
    ".clpi{display:inline-block;width:16px;height:16px;background-size:contain;background-repeat:no-repeat;background-position:center;vertical-align:-3px;}"
    ".clpi.hi{width:20px!important;height:20px!important;margin-right:7px;vertical-align:-5px;}"
    ".clp-ib{background-repeat:no-repeat!important;background-size:16px 16px!important;background-position:9px center!important;padding-left:32px!important;}"
    ".clp-ib.clp-ib-only{background-position:center!important;padding:0!important;}"
    + "".join(f'.clpi-{k},.clp-ibi-{k}{{background-image:url("{v}")!important;}}' for k, v in ICONS.items() if k != "wordmark")
)
css_html = widgets.HTML(THEME_CSS.replace("</style>", _ICON_CSS + "</style>"))
header_html = widgets.HTML(
    f'<div class="clp-head"><img class="wm" src="{ICONS["wordmark"]}" alt="CelllabPilot">'
    f'<span class="sub">мост Colab ↔ AI Studio</span></div>')

def _skin(widgets_list, kind=""):
    for w in widgets_list:
        w.button_style = ""
        w.add_class("clp-btn")
        if kind: w.add_class("clp-" + kind)

_skin([btn_back, btn_fwd, btn_up, btn_refresh, btn_ws, btn_root, btn_drive, btn_copy_txt,
       brw_back_btn, brw_reload_btn, brw_type_btn, brw_enter_btn, brw_up_btn, brw_dn_btn, brw_stream_tgl])
_skin([uploader, brw_go_btn], "primary")
_skin([btn_download, brw_start_btn], "ok")
_skin([btn_save], "warn")
_skin([brw_stop_btn], "bad")
def _btn_icon(btn, key, only=False, text=None):
    if key not in ICONS: return          # иконка не загрузилась -> остаётся эмодзи в подписи
    btn.add_class("clp-ib"); btn.add_class("clp-ibi-" + key)
    if only:
        btn.add_class("clp-ib-only"); btn.description = ""
    elif text is not None:
        btn.description = text

_btn_icon(btn_back, "back", True); _btn_icon(btn_fwd, "fwd", True); _btn_icon(btn_up, "up", True); _btn_icon(btn_refresh, "refresh", True)
_btn_icon(brw_back_btn, "back", True); _btn_icon(brw_reload_btn, "refresh", True)
_btn_icon(btn_download, "download", text="Скачать"); _btn_icon(btn_save, "save", text="Сохранить")
_btn_icon(btn_drive, "gd_folder", text="Drive"); _btn_icon(btn_root, "sys_folder", text="/content")
_btn_icon(btn_tab_brw, "globe", text="Браузер"); _btn_icon(btn_ws, "workspace", text="workspace")
_btn_icon(btn_tab_ai, "logo", text="Модели")
for _w in (btn_tab_exp, btn_tab_brw, btn_tab_ai):
    _w.add_class("clp-tab")
btn_tab_exp.button_style = "info"   # активная вкладка подсвечивается классом mod-info (его же ставит switch_tab)
for _w in (path_bar, brw_url, brw_type_inp, preview_text):
    _w.add_class("clp-input")
tabs_row = widgets.HBox([btn_tab_exp, btn_tab_brw, btn_tab_ai]); tabs_row.add_class("clp-tabs")
content_card = widgets.VBox([main_stack], layout=widgets.Layout(width="100%")); content_card.add_class("clp-card")

display(widgets.VBox([
    css_html,
    header_html,
    stale_banner,
    activity_html,
    tabs_row,
    content_card,
    widgets.HBox([bridge_in, bridge_btn, ack_html])
], layout=widgets.Layout(width="100%")))
navigate(current_dir, False)

JS_CODE = (
    "<script>(()=>{"
    "if(window.__winExpReady)return;window.__winExpReady=true;"
    "const m=document.createElement('div');"
    "m.style.cssText='position:fixed;display:none;z-index:99999;background:#202228;border:1px solid #444a57;border-radius:7px;padding:4px;min-width:190px;box-shadow:0 8px 24px rgba(0,0,0,.6);font-family:system-ui,sans-serif;font-size:13px;color:#e6e8ec;';"
    "document.body.appendChild(m);"
    "const md=document.createElement('div');"
    "md.style.cssText='position:fixed;inset:0;display:none;z-index:100000;background:rgba(0,0,0,.55);align-items:center;justify-content:center;font-family:system-ui,sans-serif;';"
    "md.innerHTML='<div style=\"background:#202228;border:1px solid #444a57;border-radius:8px;padding:14px;width:290px;color:#e6e8ec;\"><div id=\"wm-t\" style=\"font-weight:700;margin-bottom:8px;\"></div><input id=\"wm-i\" style=\"width:100%;box-sizing:border-box;padding:7px;background:#121317;color:#fff;border:1px solid #4a505e;border-radius:5px;margin-bottom:10px;\"><div id=\"wm-m\" style=\"font-size:12px;color:#f28b82;margin-bottom:10px;display:none;\"></div><div style=\"display:flex;justify-content:flex-end;gap:8px;\"><button id=\"wm-c\" style=\"padding:5px 12px;background:#2d313b;color:#fff;border:none;border-radius:5px;cursor:pointer;\">Отмена</button><button id=\"wm-o\" style=\"padding:5px 14px;background:#1a73e8;color:#fff;border:none;border-radius:5px;cursor:pointer;\">ОК</button></div></div>';"
    "document.body.appendChild(md);"
    "let ackTimer=null, lastAck='', frameBusy=false;"
    "function checkAck(timeoutMs=2400){const a=document.getElementById('clp-ack');const cur=a?a.dataset.ts:'';clearTimeout(ackTimer);ackTimer=setTimeout(()=>{const a2=document.getElementById('clp-ack');const now=a2?a2.dataset.ts:'';const b=document.getElementById('clp-stale-banner');if(b&&now===cur)b.style.display='block';},timeoutMs);}"
    "new MutationObserver(()=>{const b=document.getElementById('clp-stale-banner');const a=document.getElementById('clp-ack');if(a&&a.dataset.ts!==lastAck){lastAck=a.dataset.ts;clearTimeout(ackTimer);frameBusy=false;if(b)b.style.display='none';}}).observe(document.body,{childList:true,subtree:true,attributes:true});"
    "function send(p,watch=true){const i=document.querySelector('input[placeholder=\"__EXP_BRIDGE_IN__\"]'),b=Array.from(document.querySelectorAll('button')).find(x=>x.textContent.trim()==='__EXP_BRIDGE_GO__');if(!i||!b){const sb=document.getElementById('clp-stale-banner');if(sb)sb.style.display='block';return;}p._ts=Date.now();Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(i,JSON.stringify(p));i.dispatchEvent(new Event('input',{bubbles:true}));i.dispatchEvent(new Event('change',{bubbles:true}));if(watch)checkAck(2500);setTimeout(()=>b.click(),70);}"
    "setTimeout(()=>send({act:'ping'},true),900);"
    "const fmt=s=>{s=Math.floor(s);const h=Math.floor(s/3600),m=Math.floor(s%3600/60),c=s%60;return h?h+'ч '+String(m).padStart(2,'0')+'м':(m?m+'м '+String(c).padStart(2,'0')+'с':c+'с');};"
    "setInterval(()=>{document.querySelectorAll('.clp-el').forEach(el=>{if(!el.dataset.seen)el.dataset.seen=Date.now();el.textContent=fmt(parseFloat(el.dataset.e0)+(Date.now()-el.dataset.seen)/1000);});},1000);"
    "let actBusy=false;setInterval(()=>{if(actBusy||!document.querySelector('.clp-el'))return;actBusy=true;send({act:'activity'},false);setTimeout(()=>{actBusy=false;},2000);},2000);"
    "setInterval(()=>{if(frameBusy)return;const st=document.querySelector('.clp-brw-stage');const tgl=Array.from(document.querySelectorAll('button')).find(x=>x.textContent.includes('Стрим: ВКЛ'));if(st&&st.offsetParent!==null&&tgl){frameBusy=true;send({act:'brw_frame'},false);setTimeout(()=>{frameBusy=false;},2000);}},750);"
    "function ask(t,v,cm,fn){document.getElementById('wm-t').textContent=t;const inp=document.getElementById('wm-i'),msg=document.getElementById('wm-m'),ok=document.getElementById('wm-o');if(cm){inp.style.display='none';msg.style.display='block';msg.textContent=cm;ok.style.background='#c5221f';}else{inp.style.display='block';inp.value=v||'';msg.style.display='none';ok.style.background='#1a73e8';}md.style.display='flex';if(!cm)setTimeout(()=>{inp.focus();inp.select();},20);const cl=()=>md.style.display='none';document.getElementById('wm-c').onclick=cl;ok.onclick=()=>{cl();fn(inp.value);};inp.onkeydown=e=>{if(e.key==='Enter'){cl();fn(inp.value);}else if(e.key==='Escape')cl();};}"
    "function item(l,fn){const d=document.createElement('div');d.textContent=l;d.style.cssText='padding:6px 10px;border-radius:4px;cursor:pointer;';d.onmouseenter=()=>d.style.background='#2d3340';d.onmouseleave=()=>d.style.background='transparent';d.onclick=()=>{m.style.display='none';fn();};m.appendChild(d);}"
    "document.addEventListener('mousedown',e=>{if(!e.isTrusted)return;if(!m.contains(e.target)&&e.button!==2)m.style.display='none';const cb=e.target.closest('button');if(cb&&cb.textContent.includes('Копировать текст')){const ed=document.querySelector('textarea[placeholder=\"__WIN_EDITOR_TXT__\"]');if(ed)navigator.clipboard?.writeText(ed.value);}});"
    "document.addEventListener('click',e=>{if(!e.isTrusted)return;const img=e.target.closest('.clp-brw-stage img');if(img){const r=img.getBoundingClientRect();const x=Math.round((e.clientX-r.left)*1280/r.width),y=Math.round((e.clientY-r.top)*720/r.height);send({act:'brw_click',x,y});return;}const r=e.target.closest('#win-exp-root .win-row');if(r){document.querySelectorAll('#win-exp-root .win-row.win-sel').forEach(x=>x.classList.remove('win-sel'));const now=Date.now();if(window.__lrP===r.dataset.path&&now-window.__lrT<550){window.__lrT=0;send({act:'open',path:r.dataset.path});return;}window.__lrP=r.dataset.path;window.__lrT=now;r.classList.add('win-sel');send({act:'select',path:r.dataset.path});}});"
    "document.addEventListener('keydown',e=>{if(!e.target.closest||!e.target.closest('#win-exp-root'))return;const s=document.querySelector('#win-exp-root .win-row.win-sel');if(e.key==='Enter'&&s){send({act:'open',path:s.dataset.path});}else if(e.key==='Backspace'){e.preventDefault();send({act:'up'});}});"
    "document.addEventListener('contextmenu',e=>{if(!e.target.closest('#win-exp-root'))return;e.preventDefault();m.innerHTML='';const r=e.target.closest('.win-row');if(r){document.querySelectorAll('#win-exp-root .win-row.win-sel').forEach(x=>x.classList.remove('win-sel'));r.classList.add('win-sel');const p=r.dataset.path,nm=r.dataset.name,d=r.dataset.isdir==='1';send({act:'select',path:p});item(d?'📂 Открыть':'📄 Открыть',()=>send({act:'open',path:p}));item(d||p.endsWith('.cblink')?'📦 Скачать ZIP':'⬇ Скачать',()=>send({act:'download',path:p}));item('📋 Копировать',()=>send({act:'copy_item',path:p}));item('✂ Вырезать',()=>send({act:'cut_item',path:p}));item('✏ Переименовать',()=>ask('Переименовать',nm,null,v=>send({act:'rename',path:p,name:v})));item('🔗 Копировать путь',()=>navigator.clipboard?.writeText(p));item('🗑 Удалить',()=>ask('Удалить?','','Удалить '+nm+'?',()=>send({act:'delete',path:p})));const s=document.createElement('div');s.style.cssText='height:1px;background:#343944;margin:4px 0;';m.appendChild(s);}item('📥 Вставить сюда',()=>send({act:'paste_item'}));item('📄 Новый файл',()=>ask('Новый файл','new.py',null,v=>send({act:'new_file',name:v})));item('📁 Новая папка',()=>ask('Новая папка','folder',null,v=>send({act:'new_folder',name:v})));item('↻ Обновить',()=>send({act:'refresh'}));m.style.display='block';m.style.left=Math.max(4,Math.min(e.clientX,window.innerWidth-200))+'px';m.style.top=Math.max(4,Math.min(e.clientY,window.innerHeight-280))+'px';});"
    "})();</script>"
)
display(HTML(JS_CODE))
