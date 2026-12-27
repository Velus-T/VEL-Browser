import base64
import binascii
import http.cookiejar
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import parse_qsl, quote, unquote_to_bytes, urlencode, urlparse, urlunparse

import webview
try:
    import psutil
except (ImportError, OSError) as e:
    psutil = None
    print(f"[VEL SYSTEM STATS] psutil không khả dụng, sẽ dùng mô phỏng: {e}")

BASE_DIR = Path(__file__).resolve().parent
UI_DIR = BASE_DIR / "ui"
HOME_PATH = UI_DIR / "home.html"
CHROME_JS_PATH = UI_DIR / "chrome.js"
DOWNLOAD_DIR = BASE_DIR / "downloads"
BIN_DIR = BASE_DIR / "bin"
PROFILE_DIR = BASE_DIR / "browser_profile"
CONFIG_PATH = BASE_DIR / "vel_config.json"
HISTORY_PATH = BASE_DIR / "vel_history.json"
COOKIES_FILE = BASE_DIR / "cookies.txt"

DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
UI_DIR.mkdir(parents=True, exist_ok=True)
PROFILE_DIR.mkdir(parents=True, exist_ok=True)

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
HOME_URI = HOME_PATH.resolve().as_uri() if HOME_PATH.exists() else "https://www.tiktok.com"
UA_HEADER = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

DEFAULT_CONFIG = {
    "theme": "crimson",
    "quality": "best",
    "cookie_browser": "none",
    "sfx": True,
    "glow": "high",
    "focus_mode": False,
    "overlay_btn": True,
    "overlay_pos": "inside",
    "performance_mode": "full",
}

DEFAULT_TABS = [
    {"id": "home", "title": "VEL DECK", "url": "vel://home", "pinned": True},
    {"id": "tiktok", "title": "TikTok", "url": "https://www.tiktok.com", "pinned": False},
    {"id": "instagram", "title": "Instagram", "url": "https://www.instagram.com", "pinned": False},
    {"id": "x", "title": "X", "url": "https://x.com", "pinned": False},
]

FEED_HOSTS = {
    "instagram.com",
    "tiktok.com",
    "x.com",
    "twitter.com",
    "youtube.com",
    "reddit.com",
    "twitch.tv",
    "facebook.com",
}

TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "igsh",
    "igshid",
    "fqnt",
    "img_index",
}

VIDEO_EXTS = {"mp4", "webm", "mov", "mkv", "m4v"}
IMAGE_EXTS = {"jpg", "jpeg", "png", "webp", "gif", "bmp", "avif"}
CONTENT_TYPE_EXT = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/bmp": ".bmp",
    "image/avif": ".avif",
    "video/mp4": ".mp4",
    "video/webm": ".webm",
    "video/quicktime": ".mov",
}
MAX_DATA_URL_BYTES = 36 * 1024 * 1024


def load_json(path: Path, fallback):
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"[VEL] Khong doc duoc {path.name}: {e}")
    return fallback


def save_json(path: Path, data):
    try:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as e:
        print(f"[VEL] Khong ghi duoc {path.name}: {e}")


def find_ffmpeg():
    local_bin = BIN_DIR / "ffmpeg.exe"
    if local_bin.exists():
        return str(local_bin)
    return shutil.which("ffmpeg")


def build_cookie_args(cookie_browser: str):
    """Tra ve (danh_sach_tham_so, thong_bao_loi)."""
    if not cookie_browser or cookie_browser == "none":
        return [], ""
    if cookie_browser == "cookies_txt":
        if COOKIES_FILE.exists():
            return ["--cookies", str(COOKIES_FILE)], ""
        return [], "Thiếu file VEL/cookies.txt"
    if cookie_browser == "opera_gx":
        appdata = os.environ.get("APPDATA", "")
        gx_base = Path(appdata) / "Opera Software" / "Opera GX Stable"
        gx_default = gx_base / "Default"
        if (gx_default / "Network" / "Cookies").exists() or (gx_default / "Cookies").exists():
            return ["--cookies-from-browser", f"opera:{gx_default}"], ""
        if gx_base.exists():
            return ["--cookies-from-browser", f"opera:{gx_base}"], ""
        return [], "Không tìm thấy profile Opera GX"
    return ["--cookies-from-browser", cookie_browser], ""


def build_urllib_opener(cookie_browser: str):
    handlers = []
    if cookie_browser == "cookies_txt" and COOKIES_FILE.exists():
        try:
            jar = http.cookiejar.MozillaCookieJar()
            jar.load(str(COOKIES_FILE), ignore_discard=True, ignore_expires=True)
            handlers.append(urllib.request.HTTPCookieProcessor(jar))
        except Exception as e:
            print(f"[VEL] Bo qua cookies.txt cho urllib: {e}")
    return urllib.request.build_opener(*handlers)


def _fetch_direct_bytes(opener, url: str, headers: dict, kind: str, name: str, index: int) -> Path:
    """Tải trực tiếp theo luồng, giữ xác thực TLS mặc định của urllib."""
    if not url.startswith(("http://", "https://")):
        raise ValueError("URL tải trực tiếp không hợp lệ")

    req = urllib.request.Request(url, headers=headers)
    with opener.open(req, timeout=25) as resp:
        content_type = resp.headers.get("Content-Type", "")
        default_ext = ".mp4" if kind == "video" else ".jpg"
        ext = guess_ext(url, content_type, default_ext)
        raw_stem = name or Path(urlparse(url).path).stem or f"vel_{int(time.time())}_{index}"
        stem = sanitize_filename(raw_stem, f"vel_{index}")
        dest = unique_dest_path(DOWNLOAD_DIR, stem, ext)
        with dest.open("wb") as output:
            shutil.copyfileobj(resp, output, length=65536)
    return dest


def save_data_url_to_disk(data_url: str, name: str, index: int = 1) -> Path:
    """Giải mã và lưu media data URL, giới hạn dữ liệu tối đa 36 MB."""
    if not isinstance(data_url, str) or not data_url.lower().startswith("data:"):
        raise ValueError("Data URL không hợp lệ")

    metadata, separator, payload = data_url[5:].partition(",")
    if not separator:
        raise ValueError("Data URL thiếu phần dữ liệu")

    parts = metadata.split(";")
    content_type = parts[0].lower()
    if not content_type.startswith(("image/", "video/")) or content_type not in CONTENT_TYPE_EXT:
        raise ValueError("Định dạng media data URL không được hỗ trợ")

    if any(part.lower() == "base64" for part in parts[1:]):
        max_encoded_length = 4 * ((MAX_DATA_URL_BYTES + 2) // 3)
        if len(payload) > max_encoded_length:
            raise ValueError("Media data URL vượt quá giới hạn 36 MB")
        try:
            data = base64.b64decode(payload, validate=True)
        except (ValueError, binascii.Error) as e:
            raise ValueError("Dữ liệu base64 không hợp lệ") from e
    else:
        if len(payload) > MAX_DATA_URL_BYTES * 3:
            raise ValueError("Media data URL vượt quá giới hạn 36 MB")
        data = unquote_to_bytes(payload)

    if not data or len(data) > MAX_DATA_URL_BYTES:
        raise ValueError("Media data URL vượt quá giới hạn 36 MB hoặc rỗng")

    stem = sanitize_filename(name, f"vel_{index}")
    dest = unique_dest_path(DOWNLOAD_DIR, stem, CONTENT_TYPE_EXT[content_type])
    dest.write_bytes(data)
    return dest


def is_home_url(url: str) -> bool:
    if not url:
        return False
    if url == "vel://home":
        return True
    if url.startswith("file://"):
        try:
            return urlparse(url).path.lower().endswith("/ui/home.html")
        except Exception:
            return url.lower().endswith("/ui/home.html")
    return False


def is_feed_home_url(url: str) -> bool:
    try:
        p = urlparse(url)
        host = p.netloc.lower().lstrip("www.")
        path = p.path.strip("/").lower()
        if host in FEED_HOSTS and path in ("", "home", "explore"):
            return True
    except Exception:
        pass
    return False


def clean_post_url(url: str) -> str:
    try:
        p = urlparse(url)
        if not p.query:
            return url
        kept = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if k.lower() not in TRACKING_PARAMS]
        return urlunparse((p.scheme, p.netloc, p.path, p.params, urlencode(kept), ""))
    except Exception:
        return url


def short_label_from_url(url: str) -> str:
    try:
        p = urlparse(url)
        host = p.netloc.replace("www.", "")
        tail = p.path.strip("/").split("/")[-1][:24] if p.path.strip("/") else ""
        return f"{host}/{tail}" if tail else (host or url[:30])
    except Exception:
        return url[:30]


def sanitize_filename(name: str, fallback: str = "vel_media") -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", (name or "").strip()).strip(" .")
    return (cleaned or fallback)[:64]


def guess_ext(url: str, content_type: str = "", default_ext: str = ".jpg") -> str:
    ct = (content_type or "").split(";", 1)[0].strip().lower()
    if ct in CONTENT_TYPE_EXT:
        return CONTENT_TYPE_EXT[ct]
    try:
        ext = Path(urlparse(url).path).suffix.lower()
        if ext and len(ext) <= 5 and ext[1:] in (VIDEO_EXTS | IMAGE_EXTS):
            return ext
    except Exception:
        pass
    return default_ext


def unique_dest_path(folder: Path, stem: str, ext: str) -> Path:
    ext = ext if ext.startswith(".") else f".{ext}"
    cand = folder / f"{stem}{ext}"
    idx = 1
    while cand.exists():
        cand = folder / f"{stem}_{idx}{ext}"
        idx += 1
    return cand


def parse_gallery_json(raw_text: str):
    """Doc JSON tu gallery-dl -j (ho tro ca mang JSON don lan nhieu block)."""
    text = (raw_text or "").strip()
    if not text:
        return []
    entries = []
    try:
        data = json.loads(text)
        if isinstance(data, list):
            entries = data
    except Exception:
        dec = json.JSONDecoder()
        pos = 0
        while pos < len(text):
            while pos < len(text) and text[pos].isspace():
                pos += 1
            if pos >= len(text):
                break
            try:
                obj, next_pos = dec.raw_decode(text, pos)
                if isinstance(obj, list):
                    entries.extend(obj) if (obj and isinstance(obj[0], list)) else entries.append(obj)
                pos = next_pos
            except Exception:
                nl = text.find("\n", pos)
                if nl == -1:
                    break
                pos = nl + 1

    items = []
    idx = 0
    for entry in entries:
        if not isinstance(entry, list) or len(entry) < 2 or entry[0] != 3:
            continue
        raw_url = str(entry[1] or "")
        meta = entry[2] if len(entry) >= 3 and isinstance(entry[2], dict) else {}
        if not raw_url:
            continue
        idx += 1
        ext = str(meta.get("extension") or "").lower().lstrip(".")
        if not ext:
            try:
                ext = Path(urlparse(raw_url.replace("ytdl:", "")).path).suffix.lower().lstrip(".")
            except Exception:
                ext = ""
        is_video = (
            ext in VIDEO_EXTS
            or raw_url.startswith("ytdl:")
            or bool(meta.get("is_video"))
            or str(meta.get("type") or "").lower() == "video"
        )
        kind = "video" if is_video else "image"
        clean_url = raw_url[5:] if raw_url.startswith("ytdl:") else raw_url
        if not ext:
            ext = "mp4" if is_video else "jpg"
        thumb = ""
        if not is_video and clean_url.startswith(("http://", "https://")):
            thumb = clean_url
        else:
            for k in ("display_url", "thumbnail_url", "thumbnail", "preview_url"):
                v = meta.get(k)
                if isinstance(v, str) and v.startswith(("http://", "https://")):
                    thumb = v
                    break
        name = str(meta.get("filename") or meta.get("title") or meta.get("post_id") or f"media_{idx}")
        try:
            w = int(meta.get("width") or 0)
        except Exception:
            w = 0
        try:
            h = int(meta.get("height") or 0)
        except Exception:
            h = 0
        items.append({
            "index": idx,
            "url": clean_url,
            "kind": kind,
            "ext": ext,
            "width": w,
            "height": h,
            "name": name[:60],
            "thumb": thumb,
            "mode": "range",
        })
    return items


def normalize_url(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    if text.lower() in ("vel://home", "home"):
        return "vel://home"
    if text.startswith(("http://", "https://", "file://")):
        return text
    if "." in text and " " not in text:
        return "https://" + text
    return f"https://www.google.com/search?q={quote(text)}"


def real_url_for_webview(vel_url: str) -> str:
    if vel_url == "vel://home":
        return HOME_URI
    return vel_url


def run_script_async(window, script: str, tag: str = "JS"):
    if window is None:
        return

    def _task():
        try:
            if hasattr(window, "run_js"):
                window.run_js(script)
            else:
                window.evaluate_js(script)
        except Exception as e:
            print(f"[VEL {tag} ERROR] {e}")

    threading.Thread(target=_task, daemon=True).start()


def pick_error_text(yt_tail, img_tail) -> str:
    for line in reversed(img_tail or []):
        if line and "Unsupported URL" not in line:
            return line[:110]
    for line in reversed(yt_tail or []):
        if line:
            return line[:110]
    if img_tail:
        return img_tail[-1][:110]
    return "Không tải được — kiểm tra link hoặc cookies.txt"


class VelAPI:
    def __init__(self):
        self._window = None
        self._token = secrets.token_hex(32)
        self._lock = threading.Lock()
        self._config = {**DEFAULT_CONFIG, **load_json(CONFIG_PATH, {})}
        self._history = load_json(HISTORY_PATH, [])
        if not isinstance(self._history, list):
            self._history = []
        self._tabs = [dict(t) for t in DEFAULT_TABS]
        self._active_tab_id = "home" if HOME_PATH.exists() else "tiktok"
        self._queue = []
        self._ffmpeg = find_ffmpeg()
        self._last_broadcast = 0.0
        self._system_stats_lock = threading.Lock()
        self._system_stats = None
        self._system_monitor_stop = threading.Event()
        self._system_monitor_thread = None

    def _attach_window(self, window):
        self._window = window

    def _start_system_monitor(self):
        if psutil is None or self._system_monitor_thread is not None:
            return
        self._system_monitor_stop.clear()
        self._system_monitor_thread = threading.Thread(
            target=self._monitor_system_stats,
            name="VELSystemMonitor",
            daemon=True,
        )
        self._system_monitor_thread.start()

    def _stop_system_monitor(self):
        self._system_monitor_stop.set()
        thread = self._system_monitor_thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2)
        self._system_monitor_thread = None

    def _monitor_system_stats(self):
        monitor = psutil
        if monitor is None:
            return
        try:
            initial_stats = {
                "cpu": round(monitor.cpu_percent(interval=0.25), 1),
                "ram": round(monitor.virtual_memory().percent, 1),
            }
            with self._system_stats_lock:
                self._system_stats = initial_stats
            while not self._system_monitor_stop.wait(1.5):
                stats = {
                    "cpu": round(monitor.cpu_percent(interval=None), 1),
                    "ram": round(monitor.virtual_memory().percent, 1),
                }
                with self._system_stats_lock:
                    self._system_stats = stats
                self._broadcast_state(force=True)
        except (monitor.Error, OSError, RuntimeError) as e:
            with self._system_stats_lock:
                self._system_stats = None
            print(f"[VEL SYSTEM STATS] psutil đọc lỗi, chuyển sang mô phỏng: {e}")
            self._broadcast_state(force=True)

    def _schedule_load(self, url: str):
        win = self._window
        if win is None or not url:
            return
        real = real_url_for_webview(url)

        def _do_load():
            try:
                win.load_url(real)
            except Exception as e:
                print(f"[VEL LOAD ERROR] {real}: {e}")

        threading.Timer(0.01, _do_load).start()

    def _snapshot(self):
        with self._system_stats_lock:
            system_stats = dict(self._system_stats) if self._system_stats is not None else None
        with self._lock:
            return {
                "config": dict(self._config),
                "tabs": [dict(t) for t in self._tabs],
                "active_tab_id": self._active_tab_id,
                "queue": [dict(j) for j in self._queue],
                "history": [dict(h) for h in self._history[:40]],
                "ffmpeg_ready": bool(self._ffmpeg),
                "system_stats": system_stats,
                "download_dir": str(DOWNLOAD_DIR),
                "home_uri": HOME_URI,
            }

    def _broadcast_state(self, force=True):
        now = time.monotonic()
        if not force and (now - self._last_broadcast) < 0.16:
            return
        self._last_broadcast = now
        payload = json.dumps(self._snapshot(), ensure_ascii=False)
        token = json.dumps(self._token)
        run_script_async(
            self._window,
            f"window.__VEL_SYNC && window.__VEL_SYNC({payload}, {token});"
            f"window.__VEL_HOME_SYNC && window.__VEL_HOME_SYNC({payload}, {token});",
            "SYNC",
        )

    def _toast(self, message: str, kind: str = "info"):
        payload = json.dumps({"message": message, "kind": kind}, ensure_ascii=False)
        token = json.dumps(self._token)
        run_script_async(self._window, f"window.__VEL_TOAST && window.__VEL_TOAST({payload}, {token});", "TOAST")

    def _record_history(self, job_id: str, url: str, engine: str, file_path: str):
        display_name = Path(file_path).name if file_path else short_label_from_url(url)
        size_mb = ""
        if file_path and os.path.isfile(file_path):
            size_kb = os.path.getsize(file_path) / 1024
            size_mb = f"{size_kb / 1024:.1f} MB" if size_kb >= 1024 else f"{size_kb:.0f} KB"
        entry = {
            "id": f"{job_id}_{int(time.time() * 1000)}",
            "name": display_name,
            "url": url,
            "path": file_path or str(DOWNLOAD_DIR),
            "engine": engine,
            "size": size_mb,
            "time": time.strftime("%H:%M · %d/%m"),
        }
        with self._lock:
            self._history.insert(0, entry)
            self._history = self._history[:50]
            save_json(HISTORY_PATH, self._history)
        return display_name

    # ---- Public JS API ----
    def _authorized(self, token: str, action: str) -> bool:
        if isinstance(token, str):
            try:
                if hmac.compare_digest(token, self._token):
                    return True
            except TypeError:
                pass
        print(f"[VEL SECURITY WARNING] Từ chối lời gọi {action}: token không hợp lệ")
        return False

    def _download_path(self, path: str = None):
        root = DOWNLOAD_DIR.resolve()
        target = Path(path).resolve() if path else root
        try:
            target.relative_to(root)
        except ValueError:
            print(f"[VEL SECURITY WARNING] Từ chối truy cập đường dẫn ngoài downloads: {target}")
            return None
        return target

    def log_error(self, token: str, message: str):
        if not self._authorized(token, "log_error"):
            return False
        print(f"[VEL UI ERROR] {message}")
        return True

    def get_state(self, token: str):
        if not self._authorized(token, "get_state"):
            return {}
        return self._snapshot()

    def update_config(self, token: str, patch):
        if not self._authorized(token, "update_config"):
            return self._snapshot()
        if not isinstance(patch, dict):
            return self._snapshot()
        allowed = ("theme", "quality", "cookie_browser", "sfx", "glow", "focus_mode", "overlay_btn", "overlay_pos", "performance_mode")
        with self._lock:
            for k in allowed:
                if k in patch:
                    if k == "performance_mode" and patch[k] not in ("full", "balanced", "eco"):
                        continue
                    self._config[k] = patch[k]
            save_json(CONFIG_PATH, self._config)
        print(f"[VEL] Config updated: {patch}")
        return self._snapshot()

    def navigate(self, token: str, raw_url: str, tab_id: str = None):
        if not self._authorized(token, "navigate"):
            return self._snapshot()
        target = normalize_url(raw_url)
        if not target:
            return self._snapshot()
        with self._lock:
            tid = tab_id or self._active_tab_id
            found = next((t for t in self._tabs if t["id"] == tid), None)
            if found:
                found["url"] = target
                found["title"] = "VEL DECK" if target == "vel://home" else short_label_from_url(target)
                self._active_tab_id = tid
        self._schedule_load(target)
        return self._snapshot()

    def switch_tab(self, token: str, tab_id: str):
        if not self._authorized(token, "switch_tab"):
            return self._snapshot()
        target_url = None
        with self._lock:
            found = next((t for t in self._tabs if t["id"] == tab_id), None)
            if not found:
                return self._snapshot()
            self._active_tab_id = tab_id
            target_url = found["url"]
        self._schedule_load(target_url)
        return self._snapshot()

    def new_tab(self, token: str, raw_url: str = "vel://home"):
        if not self._authorized(token, "new_tab"):
            return self._snapshot()
        target = normalize_url(raw_url) or "vel://home"
        new_id = f"t_{int(time.time() * 1000)}"
        with self._lock:
            self._tabs.append({
                "id": new_id,
                "title": "VEL DECK" if target == "vel://home" else short_label_from_url(target),
                "url": target,
                "pinned": False,
            })
            self._active_tab_id = new_id
        self._schedule_load(target)
        return self._snapshot()

    def close_tab(self, token: str, tab_id: str):
        if not self._authorized(token, "close_tab"):
            return self._snapshot()
        load_target = None
        with self._lock:
            if len(self._tabs) <= 1:
                self._tabs[0]["url"] = "vel://home"
                self._tabs[0]["title"] = "VEL DECK"
                self._active_tab_id = self._tabs[0]["id"]
                load_target = "vel://home"
            else:
                idx = next((i for i, t in enumerate(self._tabs) if t["id"] == tab_id), -1)
                if idx == -1 or self._tabs[idx].get("pinned"):
                    return self._snapshot()
                was_active = self._tabs[idx]["id"] == self._active_tab_id
                self._tabs.pop(idx)
                if was_active:
                    new_idx = max(0, idx - 1)
                    self._active_tab_id = self._tabs[new_idx]["id"]
                    load_target = self._tabs[new_idx]["url"]
        if load_target:
            self._schedule_load(load_target)
        return self._snapshot()

    def sync_tab_url(self, token: str, current_url: str, page_title: str = ""):
        if not self._authorized(token, "sync_tab_url"):
            return False
        if not current_url:
            return False
        vel_url = "vel://home" if is_home_url(current_url) else current_url
        changed = False
        with self._lock:
            found = next((t for t in self._tabs if t["id"] == self._active_tab_id), None)
            if found:
                if found["url"] != vel_url:
                    found["url"] = vel_url
                    changed = True
                clean_title = "VEL DECK" if vel_url == "vel://home" else (page_title or short_label_from_url(vel_url))
                clean_title = re.sub(r"\s+", " ", clean_title).strip()[:24]
                if clean_title and found["title"] != clean_title:
                    found["title"] = clean_title
                    changed = True
        return changed

    def open_folder(self, token: str, path: str = None):
        if not self._authorized(token, "open_folder"):
            return False
        try:
            target = self._download_path(path)
            if target is None:
                return False
            if target.is_file():
                target = target.parent
            if not target.exists():
                target = DOWNLOAD_DIR.resolve()
            os.startfile(str(target))
            return True
        except Exception as e:
            print(f"[VEL FOLDER ERROR] {e}")
            return False

    def open_file(self, token: str, path: str):
        if not self._authorized(token, "open_file"):
            return False
        try:
            target = self._download_path(path)
            if target is not None and target.is_file():
                os.startfile(str(target))
                return True
            self._toast("File không còn tồn tại trong thư mục downloads", "error")
            return False
        except Exception as e:
            print(f"[VEL FILE ERROR] {e}")
            return False

    def clear_history(self, token: str):
        if not self._authorized(token, "clear_history"):
            return self._snapshot()
        with self._lock:
            self._history = []
            self._queue = [j for j in self._queue if j["status"] in ("queued", "downloading")]
            save_json(HISTORY_PATH, self._history)
        return self._snapshot()

    def scan_post_media(self, token: str, raw_url: str):
        """Quet danh sach day du anh/video trong 1 bai viet (carousel/album/tweet)."""
        if not self._authorized(token, "scan_post_media"):
            return {"ok": False, "source": "", "post_url": "", "items": [], "error": "Token không hợp lệ"}
        target = clean_post_url((raw_url or "").strip())
        if not target.startswith(("http://", "https://")) or is_feed_home_url(target):
            return {"ok": False, "source": "", "post_url": target, "items": [], "error": "Link không phải bài viết cụ thể"}

        with self._lock:
            cookie_browser = self._config.get("cookie_browser", "none")

        base_cookies, cookie_err = build_cookie_args(cookie_browser)
        if cookie_err:
            return {"ok": False, "source": "", "post_url": target, "items": [], "error": cookie_err}

        print(f"[VEL] Scan post media: {target} (cookie={cookie_browser})")

        # 1) gallery-dl -j (lay du slide album/carousel IG, X, Reddit...)
        cmd_g = [sys.executable, "-m", "gallery_dl", "-j", "--no-input", "--range", "1-30"] + base_cookies + ["--", target]
        last_err = ""
        try:
            res = subprocess.run(
                cmd_g,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=25,
                creationflags=CREATE_NO_WINDOW,
            )
            items = parse_gallery_json(res.stdout)
            if items:
                print(f"[VEL] Scan gallery-dl OK: {len(items)} items")
                return {"ok": True, "source": "gallery-dl", "post_url": target, "items": items, "error": ""}
            if res.stderr:
                last_err = [ln.strip() for ln in res.stderr.splitlines() if ln.strip()][-1][:110]
        except subprocess.TimeoutExpired:
            last_err = "Quét bài gốc quá thời gian (25s)"
        except Exception as e:
            last_err = str(e)[:110]

        # 2) Fallback yt-dlp -J (TikTok, YouTube, Reels le...)
        cmd_y = [sys.executable, "-m", "yt_dlp", "-J", "--no-playlist", "--no-warnings"] + base_cookies + ["--", target]
        try:
            res_y = subprocess.run(
                cmd_y,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=25,
                creationflags=CREATE_NO_WINDOW,
            )
            if res_y.returncode == 0 and res_y.stdout.strip():
                info = json.loads(res_y.stdout)
                if isinstance(info, dict):
                    item = {
                        "index": 1,
                        "url": target,
                        "kind": "video",
                        "ext": str(info.get("ext") or "mp4"),
                        "width": int(info.get("width") or 0),
                        "height": int(info.get("height") or 0),
                        "name": str(info.get("title") or short_label_from_url(target))[:60],
                        "thumb": str(info.get("thumbnail") or ""),
                        "mode": "ytdlp",
                    }
                    print("[VEL] Scan yt-dlp OK: 1 video")
                    return {"ok": True, "source": "yt-dlp", "post_url": target, "items": [item], "error": ""}
            elif res_y.stderr:
                last_err = [ln.strip() for ln in res_y.stderr.splitlines() if ln.strip()][-1][:110]
        except subprocess.TimeoutExpired:
            last_err = "Quét video quá thời gian (25s)"
        except Exception as e:
            last_err = str(e)[:110]

        print(f"[VEL] Scan failed: {last_err}")
        return {"ok": False, "source": "", "post_url": target, "items": [], "error": last_err or "Không quét được bài gốc"}

    def download_post_range(self, token: str, raw_url: str, indices):
        """Tai dung cac muc anh/video da tick bang gallery-dl --range."""
        if not self._authorized(token, "download_post_range"):
            return self._snapshot()
        url = clean_post_url((raw_url or "").strip())
        if not url.startswith(("http://", "https://")) or is_feed_home_url(url):
            self._toast("Link bài viết không hợp lệ", "warn")
            return self._snapshot()

        clean_idx = []
        if isinstance(indices, list):
            for x in indices:
                try:
                    n = int(x)
                    if n >= 1:
                        clean_idx.append(n)
                except Exception:
                    pass
        clean_idx = sorted(set(clean_idx))
        if not clean_idx:
            self._toast("Chưa chọn file nào để tải", "warn")
            return self._snapshot()

        range_str = ",".join(str(n) for n in clean_idx)
        job_id = f"rng_{int(time.time() * 1000)}"
        with self._lock:
            cookie_browser = self._config.get("cookie_browser", "none")
            job = {
                "id": job_id,
                "url": url,
                "label": f"{short_label_from_url(url)} ({len(clean_idx)} mục)",
                "progress": 6,
                "status": "downloading",
                "stage": f"Đang tải mục {range_str[:24]}...",
                "engine": "gallery-dl",
                "quality": "original",
            }
            self._queue.insert(0, job)
            self._queue = self._queue[:20]

        print(f"[VEL] Range download: {url} --range {range_str} (cookie={cookie_browser})")
        self._toast("Đang gửi yêu cầu tải...", "info")
        threading.Thread(
            target=self._run_range_download,
            args=(job_id, url, range_str, len(clean_idx), cookie_browser),
            daemon=True,
        ).start()
        return self._snapshot()

    def download_direct_items(self, token: str, items, fallback_url: str = ""):
        """Tai truc tiep danh sach anh/video tu DOM (hoac chuyen yt-dlp voi video blob)."""
        if not self._authorized(token, "download_direct_items"):
            return self._snapshot()
        if not isinstance(items, list) or not items:
            self._toast("Chưa chọn file nào để tải", "warn")
            return self._snapshot()

        direct_items = []
        ytdlp_urls = []
        for it in items:
            if not isinstance(it, dict):
                continue
            mode = it.get("type") or it.get("mode") or "direct"
            u = str(it.get("url") or "").strip()
            if mode == "ytdlp":
                if u.startswith(("http://", "https://")) and u not in ytdlp_urls:
                    ytdlp_urls.append(u)
            else:
                if not u.startswith(("http://", "https://")) and not u.lower().startswith(("data:image/", "data:video/")):
                    continue
                direct_items.append({
                    "url": u,
                    "kind": "video" if it.get("kind") == "video" else "image",
                    "name": str(it.get("name") or ""),
                    "referer": str(it.get("referer") or ""),
                })

        for yu in ytdlp_urls:
            self.download_url(token, yu)

        if not direct_items:
            return self._snapshot()

        job_id = f"dir_{int(time.time() * 1000)}"
        total = len(direct_items)
        first_item = direct_items[0]
        first_is_data = first_item["url"].lower().startswith("data:")
        if total == 1:
            embedded_label = "Video nhúng" if first_item["kind"] == "video" else "Ảnh nhúng"
            label = (first_item["name"] or embedded_label) if first_is_data else short_label_from_url(first_item["url"])
        else:
            label = f"{total} file media đã chọn"
        display_url = (
            first_item["url"].partition(",")[0] + ",embedded"
            if first_is_data
            else first_item["url"]
        )
        with self._lock:
            cookie_browser = self._config.get("cookie_browser", "none")
            job = {
                "id": job_id,
                "url": display_url,
                "label": label,
                "progress": 5,
                "status": "downloading",
                "stage": f"Chuẩn bị tải 0/{total} file...",
                "engine": "direct",
                "quality": "original",
            }
            self._queue.insert(0, job)
            self._queue = self._queue[:20]

        print(f"[VEL] Direct download batch: {total} items")
        self._toast("Đang gửi yêu cầu tải...", "info")
        threading.Thread(
            target=self._run_direct_batch,
            args=(job_id, direct_items, str(fallback_url or ""), cookie_browser),
            daemon=True,
        ).start()
        return self._snapshot()

    def download_url(self, token: str, raw_url: str = ""):
        if not self._authorized(token, "download_url"):
            return self._snapshot()
        url = (raw_url or "").strip()
        if not url or url.startswith("file://") or is_home_url(url):
            self._toast("Hãy mở trang có video/ảnh hoặc dán link hợp lệ", "warn")
            return self._snapshot()
        if is_feed_home_url(url):
            self._toast("Đang ở trang chủ — hãy mở bài viết/Reels hoặc rê chuột vào ảnh/video bấm ⬇", "warn")
            return self._snapshot()

        job_id = f"dl_{int(time.time() * 1000)}"
        with self._lock:
            quality = self._config.get("quality", "best")
            cookie_browser = self._config.get("cookie_browser", "none")
            job = {
                "id": job_id,
                "url": url,
                "label": short_label_from_url(url),
                "progress": 4,
                "status": "downloading",
                "stage": "Đang phân tích link...",
                "engine": "yt-dlp",
                "quality": quality,
            }
            self._queue.insert(0, job)
            self._queue = self._queue[:20]

        print(f"[VEL] Start download: {url} (quality={quality}, cookie={cookie_browser})")
        self._toast("Đang gửi yêu cầu tải...", "info")

        threading.Thread(
            target=self._run_download,
            args=(job_id, url, quality, cookie_browser),
            daemon=True,
        ).start()
        return self._snapshot()

    def _update_job(self, job_id: str, force=False, **fields):
        with self._lock:
            for j in self._queue:
                if j["id"] == job_id:
                    j.update(fields)
                    break
        self._broadcast_state(force=force)

    def _finish_job(self, job_id: str, url: str, engine: str, file_path: str = "", label: str = ""):
        display_name = self._record_history(job_id, url, engine, file_path)
        if label:
            display_name = label
        with self._lock:
            for j in self._queue:
                if j["id"] == job_id:
                    j.update({
                        "status": "done",
                        "progress": 100,
                        "stage": "Hoàn tất",
                        "label": display_name,
                        "engine": engine,
                    })
                    break
        print(f"[VEL] Download OK ({engine}): {display_name}")
        self._broadcast_state(force=True)

    def _run_range_download(self, job_id: str, url: str, range_str: str, total_expected: int, cookie_browser: str):
        base_cookies, cookie_err = build_cookie_args(cookie_browser)
        if cookie_err:
            self._update_job(job_id, force=True, status="error", progress=0, stage=cookie_err)
            return

        cmd = [sys.executable, "-m", "gallery_dl", "-d", str(DOWNLOAD_DIR), "--range", range_str] + base_cookies + ["--", url]
        saved_files = []
        tail = []
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=CREATE_NO_WINDOW,
            )
            for line in proc.stdout:
                line = line.strip()
                if not line:
                    continue
                tail.append(line)
                if len(tail) > 6:
                    tail.pop(0)
                cand = line.lstrip("# ").strip()
                if os.path.isfile(cand):
                    saved_files.append(cand)
                    self._record_history(job_id, url, "gallery-dl", cand)
                    pct = min(96, int((len(saved_files) / max(1, total_expected)) * 90) + 6)
                    self._update_job(
                        job_id,
                        force=True,
                        progress=pct,
                        stage=f"Đã lưu {len(saved_files)}/{total_expected}: {Path(cand).name[:26]}",
                    )
            proc.wait()
            if proc.returncode == 0 or saved_files:
                summary = (
                    Path(saved_files[0]).name
                    if len(saved_files) == 1
                    else f"Đã tải {len(saved_files)}/{total_expected} file"
                )
                with self._lock:
                    for j in self._queue:
                        if j["id"] == job_id:
                            j.update({
                                "status": "done",
                                "progress": 100,
                                "stage": f"Hoàn tất ({len(saved_files)} file)",
                                "label": summary,
                            })
                            break
                print(f"[VEL] Range download OK: {len(saved_files)} files")
                self._broadcast_state(force=True)
                return
            err_msg = tail[-1][:110] if tail else "Không tải được các mục đã chọn"
            print(f"[VEL] gallery-dl range returncode={proc.returncode} | {err_msg}")
            self._update_job(job_id, force=True, status="error", progress=0, stage=err_msg)
        except Exception as e:
            err_msg = str(e)[:100]
            self._update_job(job_id, force=True, status="error", progress=0, stage=err_msg)

    def _run_direct_batch(self, job_id: str, items: list, fallback_url: str, cookie_browser: str):
        opener = build_urllib_opener(cookie_browser)
        total = len(items)
        saved = []
        last_err = ""
        for idx, it in enumerate(items, 1):
            url = it["url"]
            is_data_url = url.lower().startswith("data:")
            history_url = url.partition(",")[0] + ",embedded" if is_data_url else url
            headers = {"User-Agent": UA_HEADER, "Accept": "*/*"}
            if it["referer"].startswith(("http://", "https://")):
                headers["Referer"] = it["referer"]
            try:
                if is_data_url:
                    dest = save_data_url_to_disk(url, it["name"], idx)
                else:
                    dest = _fetch_direct_bytes(opener, url, headers, it["kind"], it["name"], idx)
                saved.append(str(dest))
                self._record_history(job_id, history_url, "direct", str(dest))
                pct = min(98, int((idx / total) * 94) + 4)
                self._update_job(
                    job_id,
                    force=True,
                    progress=pct,
                    stage=f"Đã lưu {idx}/{total}: {dest.name[:26]}",
                )
            except Exception as e:
                last_err = f"{type(e).__name__}: {str(e)[:80]}"
                source_label = "data URL" if is_data_url else url[:60]
                print(f"[VEL] Direct item failed ({source_label}): {last_err}")

        if saved:
            summary = Path(saved[0]).name if len(saved) == 1 else f"Đã tải {len(saved)}/{total} file"
            stage_txt = "Hoàn tất" if len(saved) == total else f"Xong {len(saved)}/{total} (lỗi {total - len(saved)})"
            with self._lock:
                for j in self._queue:
                    if j["id"] == job_id:
                        j.update({
                            "status": "done",
                            "progress": 100,
                            "stage": stage_txt,
                            "label": summary,
                        })
                        break
            self._broadcast_state(force=True)
            return

        # Fallback: neu anh don bi 403/chan nhung co link bai viet goc -> thu yt-dlp / gallery-dl
        if total == 1 and fallback_url.startswith(("http://", "https://")) and not is_feed_home_url(fallback_url):
            print(f"[VEL] Direct fail -> fallback post URL: {fallback_url}")
            with self._lock:
                quality = self._config.get("quality", "best")
            self._update_job(job_id, force=True, progress=12, stage="Link trực tiếp bị chặn — thử bài gốc...", engine="gallery-dl")
            self._run_download(job_id, fallback_url, quality, cookie_browser)
            return

        self._update_job(job_id, force=True, status="error", progress=0, stage=last_err or "Không tải được file trực tiếp")

    def _run_download(self, job_id: str, url: str, quality: str, cookie_browser: str):
        base_cookies, cookie_err = build_cookie_args(cookie_browser)
        if cookie_err:
            print(f"[VEL] Cookie error: {cookie_err}")
            self._update_job(job_id, force=True, status="error", progress=0, stage=cookie_err)
            return

        has_ffmpeg = bool(self._ffmpeg)

        cmd = [
            sys.executable, "-m", "yt_dlp",
            "--newline", "--progress", "--no-playlist", "--no-warnings",
            "-P", str(DOWNLOAD_DIR),
            "-o", "%(title).60s_%(id)s.%(ext)s",
        ]
        if self._ffmpeg and Path(self._ffmpeg).parent == BIN_DIR:
            cmd += ["--ffmpeg-location", str(BIN_DIR)]
        cmd += base_cookies

        if quality == "mp3":
            cmd += ["-x", "--audio-format", "mp3", "--audio-quality", "0"] if has_ffmpeg else ["-f", "ba/b"]
        elif quality == "1080p":
            cmd += (
                ["-f", "bv*[height<=1080]+ba/b[height<=1080]/b", "--merge-output-format", "mp4"]
                if has_ffmpeg
                else ["-f", "b[height<=1080][ext=mp4]/b[ext=mp4]/b"]
            )
        else:
            cmd += ["-f", "bv*+ba/b", "--merge-output-format", "mp4"] if has_ffmpeg else ["-f", "b[ext=mp4]/b"]
        cmd.extend(["--", url])

        captured_path = ""
        yt_tail = []
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=CREATE_NO_WINDOW,
            )
            pct_re = re.compile(r"(\d+(?:\.\d+)?)%")
            for line in proc.stdout:
                line = line.strip()
                if not line:
                    continue
                yt_tail.append(line)
                if len(yt_tail) > 5:
                    yt_tail.pop(0)
                if "Destination:" in line:
                    captured_path = line.split("Destination:", 1)[1].strip()
                elif "Merging formats into" in line:
                    m = re.search(r'"(.+?)"', line)
                    if m:
                        captured_path = m.group(1)
                elif "has already been downloaded" in line:
                    captured_path = line.replace("[download]", "").replace("has already been downloaded", "").strip()
                elif line.startswith("[ExtractAudio]") and "Destination:" in line:
                    captured_path = line.split("Destination:", 1)[1].strip()

                m_pct = pct_re.search(line)
                if m_pct:
                    pct = min(98, max(5, int(float(m_pct.group(1)))))
                    self._update_job(job_id, force=False, progress=pct, stage=f"Đang tải... {pct}%", engine="yt-dlp")
                elif "[Merger]" in line or "[ExtractAudio]" in line:
                    self._update_job(job_id, force=True, progress=96, stage="Đang ghép media...")

            proc.wait()
            if proc.returncode == 0:
                self._finish_job(job_id, url, "yt-dlp", captured_path)
                return
            print(f"[VEL] yt-dlp returncode={proc.returncode} | last log: {' / '.join(yt_tail[-2:])}")
        except Exception:
            traceback.print_exc()

        self._update_job(job_id, force=True, progress=20, stage="Chuyển sang tải ảnh/album...", engine="gallery-dl")
        cmd_img = [sys.executable, "-m", "gallery_dl", "-d", str(DOWNLOAD_DIR)] + base_cookies + ["--", url]
        saved_files = []
        img_tail = []
        try:
            proc_img = subprocess.Popen(
                cmd_img,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=CREATE_NO_WINDOW,
            )
            for line in proc_img.stdout:
                line = line.strip()
                if not line:
                    continue
                img_tail.append(line)
                if len(img_tail) > 5:
                    img_tail.pop(0)
                cand = line.lstrip("# ").strip()
                if os.path.isfile(cand):
                    saved_files.append(cand)
                    self._record_history(job_id, url, "gallery-dl", cand)
                    self._update_job(job_id, force=False, progress=80, stage=f"Đã lưu: {Path(cand).name[:26]}")
            proc_img.wait()
            if proc_img.returncode == 0 or saved_files:
                label = Path(saved_files[0]).name if len(saved_files) == 1 else f"Đã tải {len(saved_files)} file"
                with self._lock:
                    for j in self._queue:
                        if j["id"] == job_id:
                            j.update({
                                "status": "done",
                                "progress": 100,
                                "stage": "Hoàn tất",
                                "label": label,
                                "engine": "gallery-dl",
                            })
                            break
                if not saved_files:
                    self._record_history(job_id, url, "gallery-dl", "")
                print(f"[VEL] Download OK (gallery-dl): {label}")
                self._broadcast_state(force=True)
                return
            print(f"[VEL] gallery-dl returncode={proc_img.returncode} | last log: {' / '.join(img_tail[-2:])}")
        except Exception as e:
            print(f"[VEL] gallery-dl error: {e}")
            self._update_job(job_id, force=True, status="error", progress=0, stage=f"Lỗi: {str(e)[:80]}")
            return

        err_msg = pick_error_text(yt_tail, img_tail)
        self._update_job(job_id, force=True, status="error", progress=0, stage=err_msg)


def inject_chrome(window, token: str):
    if not CHROME_JS_PATH.exists():
        print(f"[VEL ERROR] KHONG TIM THAY FILE: {CHROME_JS_PATH}")
        return
    js = CHROME_JS_PATH.read_text(encoding="utf-8").replace("__VEL_AUTH_TOKEN__", token)

    def _inject():
        try:
            if hasattr(window, "run_js"):
                window.run_js(js)
            else:
                window.evaluate_js(js)
            print("[VEL] Da nap giao dien chrome.js")
        except Exception as e:
            print(f"[VEL INJECT ERROR] {e}")

    timer = threading.Timer(0.05, _inject)
    timer.daemon = True
    timer.start()


if __name__ == "__main__":
    print("=" * 48)
    print(f"[VEL] BASE_DIR   : {BASE_DIR}")
    print(f"[VEL] home.html  : {'OK' if HOME_PATH.exists() else 'THIEU -> ' + str(HOME_PATH)}")
    print(f"[VEL] chrome.js  : {'OK' if CHROME_JS_PATH.exists() else 'THIEU -> ' + str(CHROME_JS_PATH)}")
    print(f"[VEL] cookies.txt: {'OK' if COOKIES_FILE.exists() else 'CHUA CO'}")
    print(f"[VEL] ffmpeg     : {'OK' if find_ffmpeg() else 'CHUA CO (tai che do co ban)'}")
    print(f"[VEL] pywebview  : {getattr(webview, '__version__', 'installed')}")
    print("=" * 48)

    api = VelAPI()
    window = webview.create_window(
        "VEL // Gaming Social Browser",
        url=HOME_URI,
        js_api=api,
        width=1360,
        height=840,
        min_size=(900, 600),
        background_color="#07070c",
    )
    api._attach_window(window)
    window.events.loaded += lambda: inject_chrome(window, api._token)
    api._start_system_monitor()
    try:
        webview.start(private_mode=False, storage_path=str(PROFILE_DIR))
    finally:
        api._stop_system_monitor()