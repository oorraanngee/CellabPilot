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
    '⚠️ Сессия Colab устарела или ядро перезапущено — кнопки неактивны. Перезапустите Ячейку 2 (▶)!'
    '</div>'
)
ack_html = widgets.HTML(value='<span id="clp-ack" data-ts="init"></span>')

btn_tab_exp = widgets.Button(description="📂 Проводник", button_style="info", layout=widgets.Layout(width="150px"))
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
# иконки встроены (data URI): с raw.githubusercontent SVG в <img> не грузится, да и сеть для Colab не нужна
_IC_LOGO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAYAAABzenr0AAAWfmNhQlgAABZ+anVtYgAAAB5qdW1kYzJwYQARABCAAACqADibcQNjMnBhAAAAFlhqdW1iAAAAR2p1bWRjMm1hABEAEIAAAKoAOJtxA3VybjpjMnBhOjJkNzgzNjlhLTJmYzctNDg4Yy1hZjk4LTIxODM5N2Q2NWM0YQAAAAOTanVtYgAAAClqdW1kYzJhcwARABCAAACqADibcQNjMnBhLmFzc2VydGlvbnMAAAAAuGp1bWIAAABEanVtZGNib3IAEQAQgAAAqgA4m3ETYzJwYS5pbmdyZWRpZW50LnYzAAAAABhjMnNoVjFBhZfLfiYXdwFMCu5ckgAAAGxjYm9yo2lkYzpmb3JtYXRpaW1hZ2UvcG5namluc3RhbmNlSUR4LHhtcDppaWQ6MTVjNjkxMjMtZGI5Yi00OGU3LWEyMTMtM2Y2MjUzYjJiZWNhbHJlbGF0aW9uc2hpcGhwYXJlbnRPZgAAAeJqdW1iAAAAQWp1bWRjYm9yABEAEIAAAKoAOJtxE2MycGEuYWN0aW9ucy52MgAAAAAYYzJzaHvmL3wTw+IsG6vvH7VQ8gYAAAGZY2JvcqJnYWN0aW9uc4KiZmFjdGlvbmtjMnBhLm9wZW5lZGpwYXJhbWV0ZXJzoWtpbmdyZWRpZW50c4GiY3VybHgtc2VsZiNqdW1iZj1jMnBhLmFzc2VydGlvbnMvYzJwYS5pbmdyZWRpZW50LnYzZGhhc2hYILWSIjduq8P4MUfeky3xLhyDBIeNi90hzPlwFFoEMSf7pGZhY3Rpb254HWNvbS5hbnRocm9waWMuY2xhdWRlLnByb3ZpZGVkanBhcmFtZXRlcnOheB9jb20uYW50aHJvcGljLm9yaWdpbi1jb25maWRlbmNlZ3Vua25vd25rZGVzY3JpcHRpb254ZkNsYXVkZSBwcm92aWRlZCB0aGlzIGZpbGUgYXQgdGhlIHJlcXVlc3Qgb2YgYSB1c2VyIGFuZCBtYXkgaGF2ZSBjcmVhdGVkIG9yIG1vZGlmaWVkIHRoZSBmaWxlIGNvbnRlbnRzLm1zb2Z0d2FyZUFnZW50oWRuYW1lZkNsYXVkZXJhbGxBY3Rpb25zSW5jbHVkZWT1AAAAyGp1bWIAAABAanVtZGNib3IAEQAQgAAAqgA4m3ETYzJwYS5oYXNoLmRhdGEAAAAAGGMyc2ja/uvSav+rfYUCwWr3vzEaAAAAgGNib3KlY2FsZ2ZzaGEyNTZjcGFkTQAAAAAAAAAAAAAAAABkaGFzaFgg58yasCrXm3arZoAX7rVIl9+JWcZGsXUUPv6Rf+Nww6NkbmFtZW5qdW1iZiBtYW5pZmVzdGpleGNsdXNpb25zgaJlc3RhcnQYIWZsZW5ndGgZFooAAAI+anVtYgAAACdqdW1kYzJjbAARABCAAACqADibcQNjMnBhLmNsYWltLnYyAAAAAg9jYm9ypWNhbGdmc2hhMjU2aXNpZ25hdHVyZXhNc2VsZiNqdW1iZj0vYzJwYS91cm46YzJwYToyZDc4MzY5YS0yZmM3LTQ4OGMtYWY5OC0yMTgzOTdkNjVjNGEvYzJwYS5zaWduYXR1cmVqaW5zdGFuY2VJRHgseG1wOmlpZDo4MjY5NmY2Mi1jYTI3LTQ5ZTktYjZhNi02N2EzNmVhYmIxMTVyY3JlYXRlZF9hc3NlcnRpb25zg6JjdXJseC1zZWxmI2p1bWJmPWMycGEuYXNzZXJ0aW9ucy9jMnBhLmluZ3JlZGllbnQudjNkaGFzaFggtZIiN26rw/gxR96TLfEuHIMEh42L3SHM+XAUWgQxJ/uiY3VybHgqc2VsZiNqdW1iZj1jMnBhLmFzc2VydGlvbnMvYzJwYS5hY3Rpb25zLnYyZGhhc2hYICblav37nXY4auzgRmGGqrIBcWDfGK+/6KMcvni4rjq/omN1cmx4KXNlbGYjanVtYmY9YzJwYS5hc3NlcnRpb25zL2MycGEuaGFzaC5kYXRhZGhhc2hYIAFNKKPtZCWODbnLZOCSx64qtwybZC/e8dB+j8Vd2S9MdGNsYWltX2dlbmVyYXRvcl9pbmZvo2RuYW1lb0FudGhyb3BpYyBGaWxlc2d2ZXJzaW9uZTEuMC4wa3NwZWNWZXJzaW9uZTIuNC4wAAAQOGp1bWIAAAAoanVtZGMyY3MAEQAQgAAAqgA4m3EDYzJwYS5zaWduYXR1cmUAAAAQCGNib3LShFkCEqIBJhghWQIKMIICBjCCAY2gAwIBAgIUQOWgCu7COdC+uIP6BkIFPWdVEwAwCgYIKoZIzj0EAwMwSTEXMBUGA1UEChMOQW50aHJvcGljLCBQQkMxLjAsBgNVBAMTJUFudGhyb3BpYyBDb250ZW50IENyZWRlbnRpYWxzIFJvb3QgQ0EwHhcNMjYwODA3MTg0MzU2WhcNMjgwODA2MTk0MzU2WjBEMRcwFQYDVQQKEw5BbnRocm9waWMsIFBCQzEpMCcGA1UEAxMgQW50aHJvcGljIENsYXVkZSBDb250ZW50IFNpZ25pbmcwWTATBgcqhkjOPQIBBggqhkjOPQMBBwNCAASYegpry1AYBRTVNL1CpTlbROnY3dey+UrsF9C3phYrATN3ZHf93Mo8RQN0KOUuOn19P4oWNFWe5n2/She9N7eTo1gwVjAOBgNVHQ8BAf8EBAMCB4AwFQYDVR0lBA4wDAYKKwYBBAGD6F4CATAMBgNVHRMBAf8EAjAAMB8GA1UdIwQYMBaAFM5R4gSBTmRbI/jjxM+aPpzB11zCMAoGCCqGSM49BAMDA2cAMGQCMDFzHRSeAXrSy1WOzkbhPZ6Km2wGTmZ/2gK18k8BQGXyqz88Rdrz6CTX9flAnYNVxgIwcF9c3fVhqmJKpi+UhasNUMko69cyX6STPfta3Q8EjyzDjzoyrol46FP6VFHhvUcJoWNwYWRZDZ4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD2WEDuU4PMyNr6QmuRTi/KxbRc+b3rgNtGTN+NWSMNgDdO5J4qPEhBzxBNhp7MgzEAu04akslkhLmwgzzz2bTzAvQg5/5oGQAAAAFzUkdCAK7OHOkAAAHESURBVHicxZZNTsJAFMd/Q7phR4wb40JwbSIrt+INOIEfJ4Ab0CPoCdATYE8AnEB0bRASExM31IXR3TNjS1KmtPSL8m9I2uH1vV9n3nszFXasSlJDgZbAUEB6NrJy2T09rH9PIEOQTqEAAtfAEGhtMG36NrcgbyDt3AAC2kmf9KoDAxA7M4BAbU3w+Uvt6H1lZG8xA+6AMfBl2PdAmpkAgC4exFKOgvrg8Ox1xergYwaqC0pPvw7mGH4GWQE6gXv9ZToXNkhpGL1sz4HBOkgrFYB4yRT8eluBS3Ldr8mJkKwYBybxiHSaFAqgwg7TKjXAeeB+XkDAWVqAjS9vUKIltGISMIf+6/7KGHRz7QXJJDV/H9BtOygH1CTPErix/04bTZCFUbaJ+oeVECC+An6q6wIvg+sO6eYFyCLHDx6bwFZCZ/FJWf11/darM10HnESteVaAeB1PdcALMqjCjmVFjOdtu/lmQIXL7rRUAF/6dLNUVJltFWBSbHtODzAyntulAih4NA6YHfHOe+UARByr+v5JuTQA25gFPQOLy9n4pBQA5ZVjaCdrfH/ulwIQyIUbtqRKEiPl5UIDeDD6Q26pIp1l0R8nonWV/RlGsgAAAABJRU5ErkJggg=="
_IC_OK = "data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMzIiIGhlaWdodD0iMzIiIHZpZXdCb3g9IjAgMCAzMiAzMiIgZmlsbD0ibm9uZSIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj48Zz48Zz48cGF0aCB0cmFuc2Zvcm09Im1hdHJpeCgxIDAgMCAxIDAgMCkiIGQ9Ik0yOS41IDE2QzI5LjUgMjMuNDU2IDIzLjQ1NiAyOS41IDE2IDI5LjVDOC41NDQgMjkuNSAyLjUgMjMuNDU2IDIuNSAxNkMyLjUgOC41NDQgOC41NDQgMi41IDE2IDIuNUMyMy40NTYgMi41IDI5LjUgOC41NDQgMjkuNSAxNiIgZmlsbD0ibm9uZSIgc3Ryb2tlPSIjODFjOTk1IiBzdHJva2Utd2lkdGg9IjUiLz48L2c+PGc+PGc+PHBhdGggdHJhbnNmb3JtPSJtYXRyaXgoMC43Njc4NzUgMC42NDA1OTkgLTAuNjQwNTk5IDAuNzY3ODc1IDcuOTU1IDE3Ljk0NSkiIGQ9Ik0wIDBMOC45NTQgMCIgZmlsbD0ibm9uZSIgc3Ryb2tlPSIjODFjOTk1IiBzdHJva2Utd2lkdGg9IjMiLz48L2c+PGc+PHBhdGggdHJhbnNmb3JtPSJtYXRyaXgoLTAuNjQxMjk4IDAuNzY3MjkyIDAuNzY3MjkyIDAuNjQxMjk4IDI0LjE2NiAxMC4xNjMpIiBkPSJNMCAwTDE3Ljg1MiAwIiBmaWxsPSJub25lIiBzdHJva2U9IiM4MWM5OTUiIHN0cm9rZS13aWR0aD0iMyIvPjwvZz48L2c+PC9nPjwvc3ZnPgo="
_IC_ERR = "data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMzIiIGhlaWdodD0iMzIiIHZpZXdCb3g9IjAgMCAzMiAzMiIgZmlsbD0ibm9uZSIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj48Zz48Zz48cGF0aCB0cmFuc2Zvcm09Im1hdHJpeCgxIDAgMCAxIDAgMCkiIGQ9Ik0yOS41IDE2QzI5LjUgMjMuNDU2IDIzLjQ1NiAyOS41IDE2IDI5LjVDOC41NDQgMjkuNSAyLjUgMjMuNDU2IDIuNSAxNkMyLjUgOC41NDQgOC41NDQgMi41IDE2IDIuNUMyMy40NTYgMi41IDI5LjUgOC41NDQgMjkuNSAxNiIgZmlsbD0ibm9uZSIgc3Ryb2tlPSIjZjI4YjgyIiBzdHJva2Utd2lkdGg9IjUiLz48L2c+PGc+PHBhdGggdHJhbnNmb3JtPSJtYXRyaXgoMC42NTg5MyAwLjc1MjIwNCAtMC43NTIyMDQgMC42NTg5MyA5LjU2NyA4LjY1NykiIGQ9Ik0wIDBMMTkuNTI1IDAiIGZpbGw9Im5vbmUiIHN0cm9rZT0iI2YyOGI4MiIgc3Ryb2tlLXdpZHRoPSIzIi8+PC9nPjxnPjxwYXRoIHRyYW5zZm9ybT0ibWF0cml4KC0wLjY1ODkzIDAuNzUyMjA0IDAuNzUyMjA0IDAuNjU4OTMgMjIuNDMzIDguNjU3KSIgZD0iTTAgMEwxOS41MjUgMCIgZmlsbD0ibm9uZSIgc3Ryb2tlPSIjZjI4YjgyIiBzdHJva2Utd2lkdGg9IjMiLz48L2c+PC9nPjwvc3ZnPgo="
activity_html = widgets.HTML(value="")

def _fmt_dur(s):
    s = int(max(0, s)); h, r = divmod(s, 3600); m, c = divmod(r, 60)
    return f"{h}ч {m:02d}м" if h else (f"{m}м {c:02d}с" if m else f"{c}с")

def _act_row(t, now):
    running = t["status"] == "running"
    icon = ("🔔" if t["bg"] else "⏳") if running else (f'<img class="ic" src="{_IC_OK}">' if t["status"] == "done" else f'<img class="ic" src="{_IC_ERR}">')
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
    activity_html.value = f'{css}<div class="apanel"><div class="hd" style="color:{color}"><img class="hi" src="{_IC_LOGO}" style="opacity:{1 if running else .5}">{head}</div><div class="bd">{body}</div></div>'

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
        btn_download.description = "📦 Скачать ZIP"
        btn_download.disabled = False
        info_label.value = f"<b>📁 {html.escape(p.name)}</b><br><small style='color:#9aa0a6'>{html.escape(str(p))}</small>"
        hide_previews()
        return

    ext = p.suffix.lower()
    raw_sz = p.stat().st_size
    sz = human_size(raw_sz)
    info_label.value = f"<div style='word-break:break-word;'><b>{html.escape(p.name)}</b> ({sz})<br><small style='color:#9aa0a6'>{html.escape(str(p))}</small></div>"
    btn_download.disabled = False

    if ext == ".cblink":
        btn_download.description = "⬇ Скачать ZIP"
        hide_previews()
        preview_bundle.layout.display = ""
        try:
            zip_name, entries = resolve_cblink(p)
            tot = sum(e[2] for e in entries)
            rows = [
                f"<div style='color:#f28b82;'>✖ {html.escape(arc)}</div>" if sp is None
                else f"<div style='display:flex;justify-content:space-between;padding:2px 0;border-bottom:1px solid #2b2f38;'><span>📄 {html.escape(arc)}</span><span style='color:#9aa0a6'>{human_size(fsz)}</span></div>"
                for sp, arc, fsz in entries
            ]
            preview_bundle.value = (
                f"<div style='background:#181a1f;border:1px solid #3c4049;border-radius:6px;padding:10px;color:#e6e8ec;max-height:290px;overflow-y:auto;'>"
                f"<div style='font-weight:700;margin-bottom:4px;color:#8ab4f8;'>🔗 Ярлык → {html.escape(zip_name)}</div>"
                f"<div style='font-size:11px;color:#9aa0a6;margin-bottom:8px;'>Файлов: {len(entries)} • {human_size(tot)}</div>"
                + "".join(rows) + "</div>"
            )
        except Exception as e:
            preview_bundle.value = f"<span style='color:#f28b82'>Ошибка ярлыка: {html.escape(str(e))}</span>"
        return

    btn_download.description = "⬇ Скачать"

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
        if is_d: icon, sz = "📁", "DIR"
        else:
            try: sz = human_size(it.stat().st_size)
            except Exception: sz = "?"
            icon = "🔗" if ext == ".cblink" else ("📦" if ext == ".zip" else ("🖼" if ext in IMAGE_EXTS else "📄"))
        sel = " win-sel" if selected_path == it else ""
        rows.append(
            f'<div class="win-row{sel}" data-path="{html.escape(str(it), True)}" data-name="{html.escape(it.name, True)}" data-isdir="{1 if is_d else 0}">'
            f'<span class="win-name">{icon} {html.escape(it.name)}</span><span class="win-sz">{sz}</span></div>'
        )
    if not rows:
        rows.append('<div style="color:#6e7681;padding:14px;text-align:center;">Пусто (ПКМ чтобы создать)</div>')
    css = (
        "<style>"
        "#win-exp-root{background:#181a1f;border:1px solid #3c4049;border-radius:6px;height:380px;overflow-y:auto;user-select:none;font-family:system-ui,sans-serif;font-size:13px;color:#e6e8ec;padding:4px;}"
        ".win-row{display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border-radius:4px;cursor:pointer;gap:8px;}"
        ".win-row:hover{background:#262932;}.win-row.win-sel{background:#2b4c7e;color:#fff;}"
        ".win-name{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;flex:1;}"
        ".win-sz{color:#9aa0a6;font-size:11px;flex-shrink:0;}.win-row.win-sel .win-sz{color:#d2e3fc;}"
        "</style>"
    )
    file_list_html.value = f'<div id="win-exp-root" tabindex="0">{css}{"".join(rows)}</div>'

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
    btn_download.description = "⬇ Скачать"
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
        info_label.value = f"<div style='word-break:break-word;'><b style='color:#81c995'>✅ Сохранено: {html.escape(selected_path.name)}</b> ({sz})</div>"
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

def switch_tab(idx):
    btn_tab_exp.button_style = "info" if idx == 0 else ""
    btn_tab_brw.button_style = "info" if idx == 1 else ""
    main_stack.children = [explorer_view if idx == 0 else browser_view]
    if idx == 1 and brw._started:
        refresh_browser_frame()

btn_tab_exp.on_click(lambda _: switch_tab(0))
btn_tab_brw.on_click(lambda _: switch_tab(1))

display(widgets.VBox([
    stale_banner,
    activity_html,
    widgets.HBox([btn_tab_exp, btn_tab_brw], layout=widgets.Layout(margin="0 0 6px 0")),
    main_stack,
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
