import base64
import binascii
import ctypes
import http.cookiejar
import hmac
import http.server
import io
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
import xml.etree.ElementTree as ET
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import parse_qsl, quote, unquote_to_bytes, urlencode, urlparse, urlunparse

import webview
from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

try:
    import psutil
except (ImportError, OSError) as e:
    psutil = None
    print(f"[VEL SYSTEM STATS] psutil không khả dụng, sẽ dùng mô phỏng: {e}")

try:
    from PIL import Image as PILImage
    from PIL import ImageOps as PILImageOps
    from PIL.Image import DecompressionBombError as PILDecompressionBombError
except (ImportError, OSError) as e:
    PILImage = None
    PILImageOps = None
    PILDecompressionBombError = OSError
    print(f"[VEL IMAGE] Pillow không khả dụng, chức năng ảnh raster sẽ bị tắt: {e}")

BASE_DIR = Path(__file__).resolve().parent
UI_DIR = BASE_DIR / "ui"
HOME_PATH = UI_DIR / "home.html"
CHROME_JS_PATH = UI_DIR / "chrome.js"
ASSETS_DIR = BASE_DIR / "assets"
CUSTOM_LOGO_DIR = ASSETS_DIR / "custom_logo"
CUSTOM_BACKGROUND_DIR = ASSETS_DIR / "background"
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
    "custom_logo_path": "",
    "custom_background_path": "",
    "custom_themes": [],
    "background_overlay_opacity": 42,
    "background_apply_nav": False,
    "background_fit_mode": "fill",
    "custom_background_video_path": "",
    "background_video_loop": True,
    "background_video_muted": True,
}

BACKGROUND_FIT_MODES = {"fill", "fit", "stretch", "tile", "center", "span"}
PRESET_THEME_NAMES = {
    "crimson": "GX RED",
    "cyan": "CYAN",
    "violet": "VIOLET",
    "lime": "LIME",
}
MAX_CUSTOM_THEMES = 10
MAX_LOGO_BYTES = 5 * 1024 * 1024
MAX_BACKGROUND_BYTES = 8 * 1024 * 1024
MAX_BACKGROUND_VIDEO_BYTES = 512 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
LOGO_MAX_EDGE = 512
BACKGROUND_MAX_EDGE = 6000
CUSTOM_ASSET_TYPES = {
    "logo": {
        "config_key": "custom_logo_path",
        "directory": CUSTOM_LOGO_DIR,
        "extensions": {".png", ".jpg", ".jpeg", ".svg", ".webp"},
        "max_bytes": MAX_LOGO_BYTES,
    },
    "background": {
        "config_key": "custom_background_path",
        "directory": CUSTOM_BACKGROUND_DIR,
        "extensions": {".png", ".jpg", ".jpeg", ".webp"},
        "max_bytes": MAX_BACKGROUND_BYTES,
    },
    "background_video": {
        "config_key": "custom_background_video_path",
        "directory": CUSTOM_BACKGROUND_DIR,
        "extensions": {".mp4", ".webm"},
        "max_bytes": MAX_BACKGROUND_VIDEO_BYTES,
    },
}

DEFAULT_TABS = [
    {"id": "home", "title": "VEL DECK", "url": "vel://home", "pinned": True},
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
        return True
    except Exception as e:
        print(f"[VEL] Khong ghi duoc {path.name}: {e}")
        return False


def _normalize_hex_color(value):
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        return None
    return value.lower()


def _normalize_theme_name(value):
    if not isinstance(value, str):
        return None
    name = value.strip()
    if not 1 <= len(name) <= 32 or not name[0].isalnum():
        return None
    if any(not (char.isalnum() or char in " _-") for char in name):
        return None
    reserved = set(PRESET_THEME_NAMES) | {name.casefold() for name in PRESET_THEME_NAMES.values()}
    if name.casefold() in reserved:
        return None
    return name


def _normalize_custom_themes(value):
    if not isinstance(value, list):
        return []
    themes = []
    names = {name.casefold() for name in PRESET_THEME_NAMES}
    names.update(name.casefold() for name in PRESET_THEME_NAMES.values())
    for item in value:
        if len(themes) >= MAX_CUSTOM_THEMES or not isinstance(item, dict):
            continue
        name = _normalize_theme_name(item.get("name"))
        color_a = _normalize_hex_color(item.get("a"))
        color_b = _normalize_hex_color(item.get("b"))
        if not name or not color_a or not color_b or name.casefold() in names:
            continue
        names.add(name.casefold())
        themes.append({"name": name, "a": color_a, "b": color_b})
    return themes


def _image_format_from_magic(data: bytes):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if data.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WEBP"
    return None


def _sanitize_svg(data: bytes):
    if b"\x00" in data:
        raise ValueError("SVG chứa byte null")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise ValueError("SVG phải được mã hóa UTF-8") from e
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", text, re.IGNORECASE):
        raise ValueError("SVG không được chứa DTD hoặc entity")
    try:
        root = SafeET.fromstring(
            text,
            forbid_dtd=True,
            forbid_entities=True,
            forbid_external=True,
        )
    except (ET.ParseError, DefusedXmlException) as e:
        raise ValueError("Nội dung SVG không hợp lệ") from e
    if root.tag.rsplit("}", 1)[-1].lower() != "svg":
        raise ValueError("Tệp không có phần tử gốc SVG")

    blocked_tags = {"script", "foreignobject", "iframe", "object", "embed", "audio", "video"}
    for element in root.iter():
        tag = element.tag.rsplit("}", 1)[-1].lower()
        if tag in blocked_tags:
            raise ValueError("SVG chứa phần tử không an toàn")
        for attr_name, attr_value in element.attrib.items():
            attr = attr_name.rsplit("}", 1)[-1].lower()
            value = attr_value.strip()
            if attr.startswith("on") or "javascript:" in value.lower():
                raise ValueError("SVG chứa thuộc tính không an toàn")
            if attr in ("href", "src") and value and not value.startswith("#"):
                raise ValueError("SVG không được tham chiếu tài nguyên bên ngoài")
            if "@import" in value.lower() or "expression(" in value.lower():
                raise ValueError("SVG chứa CSS không an toàn")
            if re.search(r"url\s*\(\s*(?!['\"]?#)", value, re.IGNORECASE):
                raise ValueError("SVG không được tải tài nguyên CSS bên ngoài")
        if element.text and re.search(r"@import|javascript:|url\s*\(\s*(?!['\"]?#)", element.text, re.IGNORECASE):
            raise ValueError("SVG chứa CSS không an toàn")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _decode_raster_image(data: bytes, extension: str):
    if PILImage is None or PILImageOps is None:
        raise RuntimeError("Cần cài Pillow để xử lý ảnh raster")
    expected_format = {
        ".png": "PNG",
        ".jpg": "JPEG",
        ".jpeg": "JPEG",
        ".webp": "WEBP",
    }.get(extension.lower())
    if not expected_format or _image_format_from_magic(data) != expected_format:
        raise ValueError("Đuôi tệp không khớp magic bytes của ảnh")
    try:
        with PILImage.open(io.BytesIO(data)) as image:
            if image.format != expected_format:
                raise ValueError("Định dạng ảnh giải mã không khớp")
            width, height = image.size
            if width <= 0 or height <= 0 or width * height > MAX_IMAGE_PIXELS:
                raise ValueError("Kích thước ảnh vượt giới hạn an toàn")
            image.verify()
        with PILImage.open(io.BytesIO(data)) as image:
            image.load()
            return PILImageOps.exif_transpose(image).copy()
    except (OSError, ValueError, PILDecompressionBombError) as e:
        if isinstance(e, ValueError):
            raise
        raise ValueError("Ảnh bị lỗi hoặc không thể giải mã an toàn") from e


def _encode_logo_image(data: bytes, extension: str):
    if extension.lower() == ".svg":
        return _sanitize_svg(data), ".svg"
    image = _decode_raster_image(data, extension)
    image.thumbnail((LOGO_MAX_EDGE, LOGO_MAX_EDGE), PILImage.Resampling.LANCZOS)
    output = io.BytesIO()
    image_format = _image_format_from_magic(data)
    save_options = {"optimize": True}
    if image_format == "JPEG":
        if image.mode not in ("RGB", "L"):
            image = image.convert("RGB")
        save_options.update(quality=92, progressive=True)
    elif image_format == "WEBP":
        save_options.update(quality=92, method=5)
    image.save(output, format=image_format, **save_options)
    return output.getvalue(), extension.lower()


def _encode_background_image(data: bytes, extension: str):
    image = _decode_raster_image(data, extension)
    if max(image.size) > BACKGROUND_MAX_EDGE:
        image.thumbnail((BACKGROUND_MAX_EDGE, BACKGROUND_MAX_EDGE), PILImage.Resampling.LANCZOS)
    if image.mode not in ("RGB", "RGBA"):
        has_alpha = "A" in image.getbands() or "transparency" in image.info
        image = image.convert("RGBA" if has_alpha else "RGB")
    for quality in (90, 84, 78, 72):
        output = io.BytesIO()
        image.save(output, format="WEBP", quality=quality, method=5)
        if output.tell() <= MAX_BACKGROUND_BYTES:
            return output.getvalue(), ".webp"
    raise ValueError("Ảnh nền sau nén vẫn vượt giới hạn 8 MB")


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
        # CẢNH BÁO: Lock này KHÔNG re-entrant. TUYỆT ĐỐI KHÔNG gọi self._snapshot()
        # hoặc bất kỳ hàm nào khác acquire self._lock ở bên trong khối `with self._lock:`.
        self._lock = threading.Lock()
        self._window_state_lock = threading.Lock()
        self._window_is_maximized = False
        loaded_config = load_json(CONFIG_PATH, {})
        if not isinstance(loaded_config, dict):
            loaded_config = {}
        self._config = {**DEFAULT_CONFIG, **loaded_config}
        self._config["custom_themes"] = _normalize_custom_themes(self._config.get("custom_themes"))
        if not isinstance(self._config.get("custom_logo_path"), str):
            self._config["custom_logo_path"] = ""
        if not isinstance(self._config.get("custom_background_path"), str):
            self._config["custom_background_path"] = ""
        opacity = self._config.get("background_overlay_opacity")
        if isinstance(opacity, bool) or not isinstance(opacity, int) or not 0 <= opacity <= 100:
            self._config["background_overlay_opacity"] = DEFAULT_CONFIG["background_overlay_opacity"]
        if not isinstance(self._config.get("background_apply_nav"), bool):
            self._config["background_apply_nav"] = False
        if not isinstance(self._config.get("background_fit_mode"), str) or (
            self._config["background_fit_mode"] not in BACKGROUND_FIT_MODES
        ):
            self._config["background_fit_mode"] = "fill"
        for key in ("custom_background_video_path",):
            if not isinstance(self._config.get(key), str):
                self._config[key] = ""
        for key in ("background_video_loop", "background_video_muted"):
            if not isinstance(self._config.get(key), bool):
                self._config[key] = DEFAULT_CONFIG[key]
        theme = self._config.get("theme")
        if not isinstance(theme, str) or (theme not in PRESET_THEME_NAMES and not any(
            theme == f"custom:{entry['name']}" for entry in self._config["custom_themes"]
        )):
            self._config["theme"] = "crimson"
        self._history = load_json(HISTORY_PATH, [])
        if not isinstance(self._history, list):
            self._history = []
        self._tabs = [
            {
                **t,
                "history": [t["url"]],
                "history_index": 0,
            }
            for t in DEFAULT_TABS
        ]
        self._active_tab_id = "home" if HOME_PATH.exists() else "tiktok"
        self._queue = []
        self._ffmpeg = find_ffmpeg()
        self._last_broadcast = 0.0
        self._system_stats_lock = threading.Lock()
        self._system_stats = None
        self._system_monitor_stop = threading.Event()
        self._system_monitor_thread = None
        self._background_http_server = None
        self._background_http_thread = None
        self._background_http_token = secrets.token_urlsafe(32)
        self._drag_fallback_lock = threading.Lock()
        self._drag_fallback_stop = threading.Event()
        self._drag_fallback_stop.set()
        self._drag_fallback_thread = None
        self._drag_location_update_pending = False
        self._pending_load_timer = None
        self._pending_load_lock = threading.Lock()

    def _attach_window(self, window):
        self._window = window

    def _on_window_maximized(self, *_args):
        with self._window_state_lock:
            self._window_is_maximized = True
        if self._window is not None:
            _set_win32_frameless_padding(self._window, enabled=False)

    def _on_window_restored(self, *_args):
        with self._window_state_lock:
            self._window_is_maximized = False
        if self._window is not None:
            _set_win32_frameless_padding(self._window, enabled=True)

    def minimize_window(self, token: str):
        if not self._authorized(token, "minimize_window"):
            return False
        if self._window is None:
            print("[VEL WINDOW WARNING] Không thể thu nhỏ trước khi cửa sổ được tạo")
            return False
        self._window.minimize()
        return True

    def toggle_window_state(self, token: str):
        if not self._authorized(token, "toggle_window_state"):
            return False
        if self._window is None:
            print("[VEL WINDOW WARNING] Không thể đổi trạng thái trước khi cửa sổ được tạo")
            return False
        with self._window_state_lock:
            maximize = not self._window_is_maximized
        if maximize:
            self._window.maximize()
        else:
            self._window.restore()
        with self._window_state_lock:
            self._window_is_maximized = maximize
        return True

    def close_window(self, token: str):
        if not self._authorized(token, "close_window"):
            return False
        if self._window is None:
            print("[VEL WINDOW WARNING] Không thể đóng trước khi cửa sổ được tạo")
            return False
        self._stop_window_drag_fallback()
        self._window.destroy()
        return True

    def begin_window_drag(self, token: str):
        if not self._authorized(token, "begin_window_drag"):
            return False
        if sys.platform != "win32" or self._window is None or not self._window.frameless:
            print("[VEL WINDOW WARNING] Không thể kéo cửa sổ ở trạng thái hiện tại")
            return False

        print("[VEL WINDOW] begin_window_drag được gọi")
        form = self._window.native
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        release_capture = user32.ReleaseCapture
        release_capture.argtypes = ()
        release_capture.restype = ctypes.c_int
        get_cursor_pos = user32.GetCursorPos
        get_cursor_pos.argtypes = (ctypes.POINTER(_Win32Point),)
        get_cursor_pos.restype = ctypes.c_int
        get_async_key_state = user32.GetAsyncKeyState
        get_async_key_state.argtypes = (ctypes.c_int,)
        get_async_key_state.restype = ctypes.c_short
        is_zoomed = user32.IsZoomed
        is_zoomed.argtypes = (ctypes.c_void_p,)
        is_zoomed.restype = ctypes.c_int
        send_message = user32.SendMessageW
        send_message.argtypes = (
            ctypes.c_void_p,
            ctypes.c_uint,
            ctypes.c_size_t,
            ctypes.c_ssize_t,
        )
        send_message.restype = ctypes.c_ssize_t

        def start_native_drag():
            try:
                hwnd = int(form.Handle.ToInt64())
                point = _Win32Point()
                if not get_cursor_pos(ctypes.byref(point)):
                    print("[VEL WINDOW WARNING] GetCursorPos thất bại khi bắt đầu kéo cửa sổ")
                    return

                button_state = get_async_key_state(0x01)
                if not button_state & 0x8000:
                    print(
                        "[VEL WINDOW] Bỏ qua kéo cửa sổ vì nút chuột trái đã được nhả; "
                        f"GetAsyncKeyState=0x{button_state & 0xFFFF:04X}"
                    )
                    return

                start_location = form.Location
                released = release_capture()
                packed_point = _win32_pack_screen_point(point.x, point.y)
                result = send_message(hwnd, 0x00A1, 2, packed_point)
                button_state_after = get_async_key_state(0x01)
                still_pressed = bool(button_state_after & 0x8000)
                print(
                    "[VEL WINDOW] begin_window_drag: "
                    f"ReleaseCapture={released}, "
                    f"GetAsyncKeyState(before)=0x{button_state & 0xFFFF:04X}, "
                    f"GetAsyncKeyState(after)=0x{button_state_after & 0xFFFF:04X}, "
                    f"SendMessageW={result}"
                )

                if still_pressed:
                    if is_zoomed(hwnd):
                        print("[VEL WINDOW] Bỏ qua fallback kéo vì cửa sổ vẫn đang maximize")
                        return
                    self._start_window_drag_fallback(
                        form,
                        user32,
                        (point.x, point.y),
                        (start_location.X, start_location.Y),
                    )
            except Exception as e:
                print(f"[VEL WINDOW WARNING] Không khởi chạy được kéo cửa sổ native: {e}")

        try:
            from System import Action

            form.BeginInvoke(Action(start_native_drag))
        except Exception as e:
            print(f"[VEL WINDOW WARNING] Không gửi được thao tác kéo tới UI thread: {e}")
            return False
        return True

    def _start_window_drag_fallback(self, form, user32, origin_cursor, origin_location):
        with self._drag_fallback_lock:
            if self._drag_fallback_thread is not None and self._drag_fallback_thread.is_alive():
                print("[VEL WINDOW] Bỏ qua fallback kéo trùng lặp")
                return
            stop_event = threading.Event()
            self._drag_fallback_stop = stop_event

            def move_window():
                try:
                    from System import Action
                    import System.Drawing as Drawing

                    get_cursor_pos = user32.GetCursorPos
                    get_async_key_state = user32.GetAsyncKeyState
                    while not stop_event.wait(1 / 60):
                        if not get_async_key_state(0x01) & 0x8000:
                            break
                        point = _Win32Point()
                        if not get_cursor_pos(ctypes.byref(point)):
                            print("[VEL WINDOW WARNING] GetCursorPos thất bại trong fallback kéo")
                            break

                        target_x = origin_location[0] + point.x - origin_cursor[0]
                        target_y = origin_location[1] + point.y - origin_cursor[1]
                        with self._drag_fallback_lock:
                            if self._drag_location_update_pending:
                                continue
                            self._drag_location_update_pending = True

                        def apply_location(x=target_x, y=target_y):
                            try:
                                if (
                                    not form.IsDisposed
                                    and get_async_key_state(0x01) & 0x8000
                                ):
                                    form.Location = Drawing.Point(x, y)
                            except Exception as e:
                                print(f"[VEL WINDOW WARNING] Không cập nhật được vị trí cửa sổ: {e}")
                                stop_event.set()
                            finally:
                                with self._drag_fallback_lock:
                                    self._drag_location_update_pending = False

                        try:
                            form.BeginInvoke(Action(apply_location))
                        except Exception as e:
                            with self._drag_fallback_lock:
                                self._drag_location_update_pending = False
                            print(f"[VEL WINDOW WARNING] Không gửi được vị trí kéo tới UI thread: {e}")
                            break
                finally:
                    stop_event.set()

            self._drag_fallback_thread = threading.Thread(
                target=move_window,
                name="VEL-window-drag-fallback",
                daemon=True,
            )
            self._drag_fallback_thread.start()
            print("[VEL WINDOW] Đã bật fallback kéo cửa sổ có throttle 60 Hz")

    def _stop_window_drag_fallback(self, *_args):
        self._drag_fallback_stop.set()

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

    def _start_background_http_server(self):
        if self._background_http_server is not None:
            return self._background_http_server
        api = self
        route = f"/background/{self._background_http_token}"

        class BackgroundAssetHandler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self._serve_background_video(send_body=True)

            def do_HEAD(self):
                self._serve_background_video(send_body=False)

            def _serve_background_video(self, send_body):
                if not hmac.compare_digest(self.path, route):
                    self.send_error(404)
                    return
                response_started = False
                with api._lock:
                    relative_path = api._config.get("custom_background_video_path", "")
                target = api._resolve_custom_asset("background_video", relative_path)
                if target is None or not target.is_file():
                    self.send_error(404)
                    return
                try:
                    file_size = target.stat().st_size
                    if file_size <= 0 or file_size > MAX_BACKGROUND_VIDEO_BYTES:
                        self.send_error(404)
                        return
                    start, end = 0, file_size - 1
                    status = 200
                    range_header = self.headers.get("Range")
                    if range_header:
                        match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
                        if not match:
                            self.send_error(416)
                            return
                        first, last = match.groups()
                        if len(first) > 20 or len(last) > 20:
                            self.send_error(416)
                            return
                        if not first:
                            suffix_length = int(last or 0)
                            if suffix_length <= 0:
                                self.send_error(416)
                                return
                            start = max(0, file_size - suffix_length)
                        else:
                            start = int(first)
                            end = min(file_size - 1, int(last)) if last else file_size - 1
                        if start >= file_size or end < start:
                            self.send_response(416)
                            self.send_header("Content-Range", f"bytes */{file_size}")
                            self.end_headers()
                            return
                        status = 206
                    length = end - start + 1
                    mime_type = "video/mp4" if target.suffix.lower() == ".mp4" else "video/webm"
                    self.send_response(status)
                    self.send_header("Content-Type", mime_type)
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Length", str(length))
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.send_header("Cache-Control", "no-store")
                    if status == 206:
                        self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
                    self.end_headers()
                    response_started = True
                    if send_body:
                        with target.open("rb") as file_obj:
                            file_obj.seek(start)
                            remaining = length
                            while remaining:
                                chunk = file_obj.read(min(64 * 1024, remaining))
                                if not chunk:
                                    break
                                self.wfile.write(chunk)
                                remaining -= len(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    return
                except (OSError, ValueError) as e:
                    print(f"[VEL VIDEO SERVER] Không thể phục vụ video nền: {e}")
                    if not response_started:
                        self.send_error(500)

            def log_message(self, _format, *_args):
                return

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), BackgroundAssetHandler)
        server.daemon_threads = True
        self._background_http_server = server
        self._background_http_thread = threading.Thread(
            target=server.serve_forever,
            name="VELBackgroundAssetServer",
            daemon=True,
        )
        self._background_http_thread.start()
        return server

    def _stop_background_http_server(self):
        server = self._background_http_server
        if server is None:
            return
        server.shutdown()
        server.server_close()
        thread = self._background_http_thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2)
        self._background_http_server = None
        self._background_http_thread = None

    def _stop_background_http_server_if_unused(self):
        with self._lock:
            has_video = bool(self._config.get("custom_background_video_path"))
        if not has_video:
            self._stop_background_http_server()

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

        with self._pending_load_lock:
            old_timer = self._pending_load_timer
            if old_timer is not None:
                old_timer.cancel()
            timer = threading.Timer(0.06, _do_load)
            timer.daemon = True
            self._pending_load_timer = timer
            timer.start()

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
    _HOME_ONLY_ACTIONS = frozenset({
        "open_file",
        "open_folder",
        "clear_history",
        "update_config",
        "set_custom_logo",
        "reset_logo",
        "set_background_image",
        "set_background_video",
        "reset_background",
        "set_background_fit_mode",
        "save_custom_theme",
        "delete_custom_theme",
    })

    def _is_home_origin(self) -> bool:
        window = getattr(self, "_window", None)
        if window is not None and hasattr(window, "get_current_url"):
            try:
                current_url = str(window.get_current_url() or "").strip()
            except Exception as e:
                print(f"[VEL SECURITY WARNING] Không thể kiểm tra URL hiện tại: {e}")
                return False
            if current_url:
                base_url = current_url.split("#", 1)[0].split("?", 1)[0]
                return base_url == "vel://home" or base_url == HOME_URI
            return False
        with self._lock:
            active_tab = next(
                (t for t in self._tabs if t.get("id") == self._active_tab_id),
                None,
            )
            tab_url = str((active_tab or {}).get("url") or "").strip()
        return tab_url == "vel://home" or tab_url == HOME_URI

    def _authorized(self, token: str, action: str) -> bool:
        token_ok = False
        if isinstance(token, str):
            try:
                token_ok = hmac.compare_digest(token, self._token)
            except TypeError:
                token_ok = False
        if not token_ok:
            print(f"[VEL SECURITY WARNING] Từ chối lời gọi {action}: token không hợp lệ")
            return False
        if action in self._HOME_ONLY_ACTIONS and not self._is_home_origin():
            print(f"[VEL SECURITY WARNING] Từ chối lời gọi {action}: chỉ cho phép tại trang chủ VEL DECK")
            self._toast("Chức năng này chỉ dùng được tại trang chủ VEL DECK", "warning")
            return False
        return True

    def _download_path(self, path: str = None):
        root = DOWNLOAD_DIR.resolve()
        target = Path(path).resolve() if path else root
        try:
            target.relative_to(root)
        except ValueError:
            print(f"[VEL SECURITY WARNING] Từ chối truy cập đường dẫn ngoài downloads: {target}")
            return None
        return target

    def _resolve_custom_asset(self, kind: str, relative_path=None):
        spec = CUSTOM_ASSET_TYPES.get(kind)
        if not spec:
            return None
        if relative_path is None:
            relative_path = self._config.get(spec["config_key"])
        if not isinstance(relative_path, str) or not relative_path:
            return None
        try:
            relative = Path(relative_path)
            if relative.is_absolute() or ".." in relative.parts:
                return None
            target = (BASE_DIR / relative).resolve()
            target.relative_to(spec["directory"].resolve())
        except (OSError, RuntimeError, ValueError):
            print(f"[VEL SECURITY WARNING] Từ chối asset nằm ngoài thư mục {kind}")
            return None
        if target.suffix.lower() not in spec["extensions"]:
            return None
        return target

    def _read_selected_image(self, kind: str, source_path: Path):
        spec = CUSTOM_ASSET_TYPES[kind]
        source = source_path.resolve(strict=True)
        if not source.is_file():
            raise ValueError("Đường dẫn chọn không phải tệp")
        extension = source.suffix.lower()
        if extension not in spec["extensions"]:
            raise ValueError("Định dạng tệp không được hỗ trợ")
        size = source.stat().st_size
        if size <= 0 or size > spec["max_bytes"]:
            limit_mb = spec["max_bytes"] // (1024 * 1024)
            raise ValueError(f"Tệp phải có dung lượng từ 1 byte đến {limit_mb} MB")
        content = source.read_bytes()
        if len(content) != size or len(content) > spec["max_bytes"]:
            raise ValueError("Không thể đọc an toàn toàn bộ tệp đã chọn")
        if kind == "logo":
            return _encode_logo_image(content, extension)
        return _encode_background_image(content, extension)

    def _install_custom_asset(self, kind: str, content: bytes, extension: str):
        spec = CUSTOM_ASSET_TYPES[kind]
        if not content or len(content) > spec["max_bytes"]:
            raise ValueError("Ảnh sau xử lý vượt giới hạn dung lượng")
        spec["directory"].mkdir(parents=True, exist_ok=True)
        filename = f"{kind}_{secrets.token_hex(8)}{extension}"
        destination = spec["directory"] / filename
        temporary = destination.with_name(destination.name + ".tmp")
        try:
            temporary.write_bytes(content)
            os.replace(temporary, destination)
        except OSError:
            if temporary.exists():
                temporary.unlink()
            raise

        old_video_reference = ""
        with self._lock:
            previous_reference = self._config.get(spec["config_key"], "")
            self._config[spec["config_key"]] = destination.relative_to(BASE_DIR).as_posix()
            if kind == "background":
                old_video_reference = self._config.get("custom_background_video_path", "")
                self._config["custom_background_video_path"] = ""
            if not save_json(CONFIG_PATH, self._config):
                self._config[spec["config_key"]] = previous_reference
                if kind == "background":
                    self._config["custom_background_video_path"] = old_video_reference
                if destination.exists():
                    destination.unlink()
                raise OSError("Không lưu được cấu hình ảnh tùy chỉnh")

        previous_path = self._resolve_custom_asset(kind, previous_reference)
        if previous_path and previous_path != destination and previous_path.exists():
            try:
                previous_path.unlink()
            except OSError as e:
                print(f"[VEL IMAGE WARNING] Không xóa được asset cũ {previous_path.name}: {e}")
        old_video_path = self._resolve_custom_asset("background_video", old_video_reference)
        if old_video_path and old_video_path.exists():
            try:
                old_video_path.unlink()
            except OSError as e:
                print(f"[VEL VIDEO WARNING] Không xóa được video nền cũ: {e}")
        if kind == "background":
            self._stop_background_http_server_if_unused()
        return destination

    def _clear_custom_asset_reference(self, kind: str, stale_reference: str):
        spec = CUSTOM_ASSET_TYPES[kind]
        changed = False
        with self._lock:
            if self._config.get(spec["config_key"]) == stale_reference:
                old_reference = self._config[spec["config_key"]]
                self._config[spec["config_key"]] = ""
                if save_json(CONFIG_PATH, self._config):
                    changed = True
                else:
                    self._config[spec["config_key"]] = old_reference
        if changed:
            self._broadcast_state(force=True)

    def _select_image_file(self, kind: str):
        if self._window is None:
            raise RuntimeError("Cửa sổ VEL chưa sẵn sàng để mở hộp thoại")
        if kind == "logo":
            file_types = (
                "PNG images (*.png)",
                "JPEG images (*.jpg;*.jpeg)",
                "SVG images (*.svg)",
                "WebP images (*.webp)",
            )
        else:
            file_types = (
                "PNG images (*.png)",
                "JPEG images (*.jpg;*.jpeg)",
                "WebP images (*.webp)",
            )
        selected = self._window.create_file_dialog(
            webview.FileDialog.OPEN,
            directory=str(BASE_DIR),
            allow_multiple=False,
            file_types=file_types,
        )
        if not selected:
            return None
        return Path(selected[0])

    def _select_video_file(self):
        if self._window is None:
            raise RuntimeError("Cửa sổ VEL chưa sẵn sàng để mở hộp thoại")
        selected = self._window.create_file_dialog(
            webview.FileDialog.OPEN,
            directory=str(BASE_DIR),
            allow_multiple=False,
            file_types=("MP4 videos (*.mp4)", "WebM videos (*.webm)"),
        )
        if not selected:
            return None
        return Path(selected[0])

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
        allowed = (
            "theme", "quality", "cookie_browser", "sfx", "glow", "focus_mode",
            "overlay_btn", "overlay_pos", "performance_mode",
            "background_overlay_opacity", "background_apply_nav",
            "background_video_loop", "background_video_muted",
        )
        with self._lock:
            for k in allowed:
                if k in patch:
                    if k == "performance_mode" and patch[k] not in ("full", "balanced", "eco"):
                        continue
                    if k == "theme":
                        theme = patch[k]
                        if not isinstance(theme, str):
                            continue
                        custom_names = {entry["name"] for entry in self._config["custom_themes"]}
                        if theme not in PRESET_THEME_NAMES and theme not in {
                            f"custom:{name}" for name in custom_names
                        }:
                            print("[VEL SECURITY WARNING] Bỏ qua theme không hợp lệ")
                            continue
                    if k == "background_overlay_opacity" and (
                        isinstance(patch[k], bool)
                        or not isinstance(patch[k], int)
                        or not 0 <= patch[k] <= 100
                    ):
                        continue
                    if k == "background_apply_nav" and not isinstance(patch[k], bool):
                        continue
                    if k in ("background_video_loop", "background_video_muted") and not isinstance(patch[k], bool):
                        continue
                    self._config[k] = patch[k]
            save_json(CONFIG_PATH, self._config)
        print(f"[VEL] Config updated: {patch}")
        if "theme" in patch and self._window is not None:
            _apply_win32_frameless_theme(self._window)
        return self._snapshot()

    def set_background_fit_mode(self, token: str, mode: str):
        if not self._authorized(token, "set_background_fit_mode"):
            return self._snapshot()
        if not isinstance(mode, str) or mode not in BACKGROUND_FIT_MODES:
            print("[VEL SECURITY WARNING] Từ chối background_fit_mode không hợp lệ")
            return self._snapshot()
        persisted = True
        with self._lock:
            previous = self._config["background_fit_mode"]
            self._config["background_fit_mode"] = mode
            if not save_json(CONFIG_PATH, self._config):
                self._config["background_fit_mode"] = previous
                persisted = False
        if not persisted:
            self._toast("Không thể lưu chế độ hiển thị nền", "error")
            return self._snapshot()
        self._broadcast_state(force=True)
        return self._snapshot()

    def set_custom_logo(self, token: str):
        if not self._authorized(token, "set_custom_logo"):
            return self._snapshot()
        try:
            source = self._select_image_file("logo")
            if source is None:
                return self._snapshot()
            content, extension = self._read_selected_image("logo", source)
            self._install_custom_asset("logo", content, extension)
        except (OSError, RuntimeError, ValueError) as e:
            print(f"[VEL IMAGE ERROR] Không thể đặt logo tùy chỉnh: {e}")
            self._toast(f"Không thể đổi logo: {e}", "error")
            return self._snapshot()
        self._toast("Đã cập nhật logo tùy chỉnh", "success")
        self._broadcast_state(force=True)
        return self._snapshot()

    def reset_logo(self, token: str):
        if not self._authorized(token, "reset_logo"):
            return self._snapshot()
        spec = CUSTOM_ASSET_TYPES["logo"]
        persisted = True
        with self._lock:
            old_reference = self._config.get(spec["config_key"], "")
            self._config[spec["config_key"]] = ""
            if not save_json(CONFIG_PATH, self._config):
                self._config[spec["config_key"]] = old_reference
                persisted = False
        if not persisted:
            self._toast("Không thể lưu cấu hình logo mặc định", "error")
            return self._snapshot()
        old_path = self._resolve_custom_asset("logo", old_reference)
        if old_path and old_path.exists():
            try:
                old_path.unlink()
            except OSError as e:
                print(f"[VEL IMAGE WARNING] Không xóa được logo cũ: {e}")
        self._toast("Đã khôi phục logo mặc định", "success")
        self._broadcast_state(force=True)
        return self._snapshot()

    def set_background_image(self, token: str):
        if not self._authorized(token, "set_background_image"):
            return self._snapshot()
        try:
            source = self._select_image_file("background")
            if source is None:
                return self._snapshot()
            content, extension = self._read_selected_image("background", source)
            self._install_custom_asset("background", content, extension)
        except (OSError, RuntimeError, ValueError) as e:
            print(f"[VEL IMAGE ERROR] Không thể đặt ảnh nền: {e}")
            self._toast(f"Không thể đổi ảnh nền: {e}", "error")
            return self._snapshot()
        self._toast("Đã cập nhật ảnh nền tùy chỉnh", "success")
        self._broadcast_state(force=True)
        return self._snapshot()

    def set_background_video(self, token: str):
        if not self._authorized(token, "set_background_video"):
            return self._snapshot()
        try:
            source = self._select_video_file()
            if source is None:
                return self._snapshot()
            source = source.resolve(strict=True)
            extension = source.suffix.lower()
            if extension not in CUSTOM_ASSET_TYPES["background_video"]["extensions"]:
                raise ValueError("Chỉ chấp nhận video MP4 hoặc WebM")
            file_size = source.stat().st_size
            if file_size <= 0 or file_size > MAX_BACKGROUND_VIDEO_BYTES:
                raise ValueError("Video nền phải có dung lượng từ 1 byte đến 512 MB")
            with source.open("rb") as file_obj:
                magic = file_obj.read(16)
            is_mp4 = extension == ".mp4" and len(magic) >= 8 and magic[4:8] == b"ftyp"
            is_webm = extension == ".webm" and magic.startswith(b"\x1a\x45\xdf\xa3")
            if not (is_mp4 or is_webm):
                raise ValueError("Đuôi tệp không khớp magic bytes của video")

            spec = CUSTOM_ASSET_TYPES["background_video"]
            spec["directory"].mkdir(parents=True, exist_ok=True)
            destination = spec["directory"] / f"background_video_{secrets.token_hex(8)}{extension}"
            temporary = destination.with_name(destination.name + ".tmp")
            try:
                with source.open("rb") as source_file, temporary.open("wb") as target_file:
                    shutil.copyfileobj(source_file, target_file, length=1024 * 1024)
                if temporary.stat().st_size != file_size:
                    raise OSError("Video bị thay đổi trong lúc sao chép")
                os.replace(temporary, destination)
            except OSError:
                if temporary.exists():
                    temporary.unlink()
                raise

            with self._lock:
                old_video_reference = self._config.get("custom_background_video_path", "")
                old_image_reference = self._config.get("custom_background_path", "")
                self._config["custom_background_video_path"] = destination.relative_to(BASE_DIR).as_posix()
                self._config["custom_background_path"] = ""
                if not save_json(CONFIG_PATH, self._config):
                    self._config["custom_background_video_path"] = old_video_reference
                    self._config["custom_background_path"] = old_image_reference
                    destination.unlink(missing_ok=True)
                    raise OSError("Không lưu được cấu hình video nền")
        except (OSError, RuntimeError, ValueError) as e:
            print(f"[VEL VIDEO ERROR] Không thể đặt video nền: {e}")
            self._toast(f"Không thể đổi video nền: {e}", "error")
            return self._snapshot()

        old_video_path = self._resolve_custom_asset("background_video", old_video_reference)
        old_image_path = self._resolve_custom_asset("background", old_image_reference)
        for old_path in (old_video_path, old_image_path):
            if old_path and old_path != destination and old_path.exists():
                try:
                    old_path.unlink()
                except OSError as e:
                    print(f"[VEL VIDEO WARNING] Không xóa được asset nền cũ {old_path.name}: {e}")
        self._toast("Đã cập nhật video nền", "success")
        self._broadcast_state(force=True)
        return self._snapshot()

    def reset_background(self, token: str):
        if not self._authorized(token, "reset_background"):
            return self._snapshot()
        persisted = True
        with self._lock:
            old_image_reference = self._config.get("custom_background_path", "")
            old_video_reference = self._config.get("custom_background_video_path", "")
            self._config["custom_background_path"] = ""
            self._config["custom_background_video_path"] = ""
            if not save_json(CONFIG_PATH, self._config):
                self._config["custom_background_path"] = old_image_reference
                self._config["custom_background_video_path"] = old_video_reference
                persisted = False
        if not persisted:
            self._toast("Không thể lưu cấu hình nền mặc định", "error")
            return self._snapshot()
        old_paths = (
            self._resolve_custom_asset("background", old_image_reference),
            self._resolve_custom_asset("background_video", old_video_reference),
        )
        for old_path in old_paths:
            if old_path and old_path.exists():
                try:
                    old_path.unlink()
                except OSError as e:
                    print(f"[VEL IMAGE WARNING] Không xóa được asset nền cũ {old_path.name}: {e}")
        self._stop_background_http_server_if_unused()
        self._toast("Đã khôi phục ảnh nền mặc định", "success")
        self._broadcast_state(force=True)
        return self._snapshot()

    def get_background_video_url(self, token: str):
        if not self._authorized(token, "get_background_video_url"):
            return ""
        with self._lock:
            relative_path = self._config.get("custom_background_video_path", "")
        if not relative_path:
            return ""
        target = self._resolve_custom_asset("background_video", relative_path)
        try:
            is_valid = target is not None and target.is_file() and 0 < target.stat().st_size <= MAX_BACKGROUND_VIDEO_BYTES
        except OSError:
            is_valid = False
        if not is_valid:
            print("[VEL VIDEO WARNING] Video nền không tồn tại hoặc không hợp lệ")
            self._clear_custom_asset_reference("background_video", relative_path)
            return ""
        server = self._start_background_http_server()
        return f"http://127.0.0.1:{server.server_port}/background/{self._background_http_token}"

    def get_custom_asset(self, token: str, kind: str):
        if not self._authorized(token, "get_custom_asset"):
            return ""
        if not isinstance(kind, str) or kind not in ("logo", "background"):
            print("[VEL SECURITY WARNING] Từ chối loại asset không hợp lệ")
            return ""
        spec = CUSTOM_ASSET_TYPES[kind]
        with self._lock:
            relative_path = self._config.get(spec["config_key"], "")
        if not relative_path:
            return ""
        target = self._resolve_custom_asset(kind, relative_path)
        if target is None or not target.is_file():
            print(f"[VEL IMAGE WARNING] Asset {kind} không tồn tại hoặc đường dẫn không hợp lệ")
            self._clear_custom_asset_reference(kind, relative_path)
            return ""
        try:
            content = target.read_bytes()
            if not content or len(content) > spec["max_bytes"]:
                raise ValueError("Dung lượng asset không hợp lệ")
            extension = target.suffix.lower()
            if extension == ".svg":
                content = _sanitize_svg(content)
                mime = "image/svg+xml"
            else:
                _decode_raster_image(content, extension)
                mime = {
                    ".png": "image/png",
                    ".jpg": "image/jpeg",
                    ".jpeg": "image/jpeg",
                    ".webp": "image/webp",
                }[extension]
        except RuntimeError as e:
            print(f"[VEL IMAGE WARNING] Không thể đọc asset {kind}: {e}")
            return ""
        except (OSError, ValueError) as e:
            print(f"[VEL IMAGE WARNING] Asset {kind} bị lỗi, dùng mặc định: {e}")
            self._clear_custom_asset_reference(kind, relative_path)
            return ""
        return f"data:{mime};base64,{base64.b64encode(content).decode('ascii')}"

    def save_custom_theme(self, token: str, name: str, colors):
        if not self._authorized(token, "save_custom_theme"):
            return self._snapshot()
        theme_name = _normalize_theme_name(name)
        if not theme_name or not isinstance(colors, dict):
            self._toast("Tên theme không hợp lệ", "error")
            return self._snapshot()
        color_a = _normalize_hex_color(colors.get("a"))
        color_b = _normalize_hex_color(colors.get("b"))
        if not color_a or not color_b:
            self._toast("Màu theme phải có định dạng #RRGGBB", "error")
            return self._snapshot()

        failure_message = None
        with self._lock:
            themes = list(self._config["custom_themes"])
            used_names = {theme["name"].casefold() for theme in themes}
            reserved_names = {key.casefold() for key in PRESET_THEME_NAMES}
            reserved_names.update(value.casefold() for value in PRESET_THEME_NAMES.values())
            if theme_name.casefold() in used_names | reserved_names:
                failure_message = "Tên theme đã được sử dụng"
            elif len(themes) >= MAX_CUSTOM_THEMES:
                failure_message = "Chỉ có thể lưu tối đa 10 theme tùy chỉnh"
            else:
                old_theme = self._config.get("theme")
                self._config["custom_themes"] = themes + [{"name": theme_name, "a": color_a, "b": color_b}]
                self._config["theme"] = f"custom:{theme_name}"
                if not save_json(CONFIG_PATH, self._config):
                    self._config["custom_themes"] = themes
                    self._config["theme"] = old_theme
                    failure_message = "Không thể lưu theme tùy chỉnh"
        if failure_message:
            self._toast(failure_message, "error")
            return self._snapshot()
        if self._window is not None:
            _apply_win32_frameless_theme(self._window)
        self._toast(f"Đã lưu theme {theme_name}", "success")
        self._broadcast_state(force=True)
        return self._snapshot()

    def delete_custom_theme(self, token: str, name: str):
        if not self._authorized(token, "delete_custom_theme"):
            return self._snapshot()
        if not isinstance(name, str):
            self._toast("Tên theme không hợp lệ", "error")
            return self._snapshot()
        failure_message = None
        with self._lock:
            themes = list(self._config["custom_themes"])
            target = next((item for item in themes if item["name"].casefold() == name.casefold()), None)
            if target is None:
                failure_message = "Không tìm thấy theme tùy chỉnh"
            else:
                old_theme = self._config.get("theme")
                self._config["custom_themes"] = [item for item in themes if item is not target]
                if old_theme == f"custom:{target['name']}":
                    self._config["theme"] = "crimson"
                if not save_json(CONFIG_PATH, self._config):
                    self._config["custom_themes"] = themes
                    self._config["theme"] = old_theme
                    failure_message = "Không thể xóa theme tùy chỉnh"
        if failure_message:
            self._toast(failure_message, "error")
            return self._snapshot()
        if self._window is not None:
            _apply_win32_frameless_theme(self._window)
        self._toast(f"Đã xóa theme {target['name']}", "success")
        self._broadcast_state(force=True)
        return self._snapshot()

    MAX_TAB_HISTORY = 50

    def _push_tab_history(self, tab: dict, url: str):
        history = tab.get("history")
        if not isinstance(history, list) or not history:
            history = [tab["url"]] if tab.get("url") else []
            index = max(0, len(history) - 1)
        else:
            index = tab.get("history_index", len(history) - 1)
            index = max(0, min(index, len(history) - 1))
        if history and history[index] == url:
            tab["history"] = history
            tab["history_index"] = index
            return
        history = history[:index + 1]
        history.append(url)
        index = len(history) - 1
        if len(history) > self.MAX_TAB_HISTORY:
            overflow = len(history) - self.MAX_TAB_HISTORY
            history = history[overflow:]
            index = max(0, index - overflow)
        tab["history"] = history
        tab["history_index"] = index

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
                self._push_tab_history(found, target)
                found["url"] = target
                found["title"] = "VEL DECK" if target == "vel://home" else short_label_from_url(target)
                self._active_tab_id = tid
        self._schedule_load(target)
        return self._snapshot()

    def go_back(self, token: str, tab_id: str = None):
        if not self._authorized(token, "go_back"):
            return self._snapshot()
        target_url = None
        with self._lock:
            tid = tab_id or self._active_tab_id
            found = next((t for t in self._tabs if t["id"] == tid), None)
            if found:
                history = found.get("history") if isinstance(found.get("history"), list) else []
                index = found.get("history_index", 0)
                if history and index > 0:
                    index -= 1
                    found["history_index"] = index
                    target_url = history[index]
                    found["url"] = target_url
                    found["title"] = "VEL DECK" if target_url == "vel://home" else short_label_from_url(target_url)
                    self._active_tab_id = tid
        if target_url:
            self._schedule_load(target_url)
        return self._snapshot()

    def go_forward(self, token: str, tab_id: str = None):
        if not self._authorized(token, "go_forward"):
            return self._snapshot()
        target_url = None
        with self._lock:
            tid = tab_id or self._active_tab_id
            found = next((t for t in self._tabs if t["id"] == tid), None)
            if found:
                history = found.get("history") if isinstance(found.get("history"), list) else []
                index = found.get("history_index", 0)
                if history and index < len(history) - 1:
                    index += 1
                    found["history_index"] = index
                    target_url = history[index]
                    found["url"] = target_url
                    found["title"] = "VEL DECK" if target_url == "vel://home" else short_label_from_url(target_url)
                    self._active_tab_id = tid
        if target_url:
            self._schedule_load(target_url)
        return self._snapshot()

    def switch_tab(self, token: str, tab_id: str):
        if not self._authorized(token, "switch_tab"):
            return self._snapshot()
        target_url = None
        with self._lock:
            found = next((t for t in self._tabs if t["id"] == tab_id), None)
            if found:
                self._active_tab_id = tab_id
                history = found.get("history") if isinstance(found.get("history"), list) else []
                index = found.get("history_index", 0)
                if history and 0 <= index < len(history):
                    target_url = history[index]
                else:
                    target_url = found["url"]
        if target_url:
            self._schedule_load(target_url)
        return self._snapshot()

    @staticmethod
    def _strip_host_prefix(netloc: str) -> str:
        host = (netloc or "").strip().lower()
        for prefix in ("www.", "m.", "mobile."):
            if host.startswith(prefix):
                host = host[len(prefix):]
        return host

    def open_or_focus_site(self, token: str, raw_url: str):
        if not self._authorized(token, "open_or_focus_site"):
            return self._snapshot()
        target = normalize_url(raw_url)
        if not target:
            return self._snapshot()
        target_host = self._strip_host_prefix(urlparse(target).netloc)
        load_target = None
        with self._lock:
            existing = None
            if target_host:
                for tab in self._tabs:
                    tab_host = self._strip_host_prefix(urlparse(tab.get("url") or "").netloc)
                    if tab_host == target_host:
                        existing = tab
                        break
            if existing is not None:
                self._active_tab_id = existing["id"]
                history = existing.get("history") if isinstance(existing.get("history"), list) else []
                index = existing.get("history_index", 0)
                if history and 0 <= index < len(history):
                    load_target = history[index]
                else:
                    load_target = existing["url"]
            else:
                new_id = f"t_{int(time.time() * 1000)}"
                self._tabs.append({
                    "id": new_id,
                    "title": "VEL DECK" if target == "vel://home" else short_label_from_url(target),
                    "url": target,
                    "pinned": False,
                    "history": [target],
                    "history_index": 0,
                })
                self._active_tab_id = new_id
                load_target = target
        self._broadcast_state(force=True)
        if load_target and not (load_target == "vel://home" and self._is_home_origin()):
            self._schedule_load(load_target)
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
                "history": [target],
                "history_index": 0,
            })
            self._active_tab_id = new_id
        already_on_home = target == "vel://home" and self._is_home_origin()
        self._broadcast_state(force=True)
        if not already_on_home:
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
                if idx != -1 and not (
                    self._tabs[idx].get("id") == "home" and self._tabs[idx].get("pinned") is True
                ):
                    was_active = self._tabs[idx]["id"] == self._active_tab_id
                    self._tabs.pop(idx)
                    if was_active:
                        new_idx = max(0, idx - 1)
                        self._active_tab_id = self._tabs[new_idx]["id"]
                        load_target = self._tabs[new_idx]["url"]
        self._broadcast_state(force=True)
        if load_target and not (load_target == "vel://home" and self._is_home_origin()):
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
                    self._push_tab_history(found, vel_url)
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


def _frameless_enabled_from_env() -> bool:
    value = os.environ.get("VEL_FRAMELESS", "1").strip().lower()
    return value not in ("0", "false", "no", "off")


_FRAMELESS_SUBCLASS_ID = 0x56454C
_FRAMELESS_WINDOW_SUBCLASSES = {}


class _Win32Rect(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class _Win32Point(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class _Win32NccalcSizeParams(ctypes.Structure):
    _fields_ = [
        ("rgrc", _Win32Rect * 3),
        ("lppos", ctypes.c_void_p),
    ]


class _Win32MonitorInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("rcMonitor", _Win32Rect),
        ("rcWork", _Win32Rect),
        ("dwFlags", ctypes.c_ulong),
    ]


def _win32_top_hit_test(x, y, rect, border_x, top_resize_px, maximized):
    if maximized or y < rect.top or y >= rect.top + top_resize_px:
        return None
    if x < rect.left + border_x:
        return 13  # HTTOPLEFT
    if x >= rect.right - border_x:
        return 14  # HTTOPRIGHT
    return 12  # HTTOP


def _win32_screen_point_from_lparam(lparam):
    x = ctypes.c_short(lparam & 0xFFFF).value
    y = ctypes.c_short((lparam >> 16) & 0xFFFF).value
    return x, y


def _win32_pack_screen_point(x, y):
    return ((int(y) & 0xFFFF) << 16) | (int(x) & 0xFFFF)


def _win32_adjust_nccalc_rect(rect, frame_x, frame_y, maximized, work_rect=None):
    if maximized:
        left = rect.left + frame_x
        top = rect.top + frame_y
        right = rect.right - frame_x
        bottom = rect.bottom - frame_y
        if work_rect is not None:
            left = max(left, work_rect.left)
            top = max(top, work_rect.top)
            right = min(right, work_rect.right)
            bottom = min(bottom, work_rect.bottom)
        return left, top, right, bottom
    return (
        rect.left + frame_x,
        rect.top,
        rect.right - frame_x,
        rect.bottom - frame_y,
    )


def _win32_frameless_padding_values(top_resize_px, maximized):
    return (0, 0 if maximized else max(4, int(top_resize_px)), 0, 0)


def _win32_resize_border_metrics(user32, hwnd):
    get_dpi = getattr(user32, "GetDpiForWindow", None)
    if get_dpi is not None:
        get_dpi.argtypes = (ctypes.c_void_p,)
        get_dpi.restype = ctypes.c_uint
        dpi = get_dpi(hwnd)
    else:
        dpi = 96
    if not dpi:
        dpi = 96

    get_metrics_for_dpi = getattr(user32, "GetSystemMetricsForDpi", None)
    if get_metrics_for_dpi is not None:
        get_metrics_for_dpi.argtypes = (ctypes.c_int, ctypes.c_uint)
        get_metrics_for_dpi.restype = ctypes.c_int
        frame_x = get_metrics_for_dpi(32, dpi)
        frame_y = get_metrics_for_dpi(33, dpi)
        padded = get_metrics_for_dpi(92, dpi)
    else:
        get_metrics = user32.GetSystemMetrics
        get_metrics.argtypes = (ctypes.c_int,)
        get_metrics.restype = ctypes.c_int
        scale = dpi / 96
        frame_x = round(get_metrics(32) * scale)
        frame_y = round(get_metrics(33) * scale)
        padded = round(get_metrics(92) * scale)
    return frame_x + padded, frame_y + padded


def _dispatch_form_action(form, action, label):
    try:
        from System import Action

        if form.InvokeRequired:
            form.BeginInvoke(Action(action))
        else:
            action()
        return True
    except Exception as e:
        print(f"[VEL WINDOW WARNING] Không thể {label} trên WinForms UI thread: {e}")
        return False


def _set_win32_frameless_padding(window, enabled):
    if sys.platform != "win32" or not getattr(window, "frameless", False):
        return
    import System.Windows.Forms as WinForms

    top_resize_px = getattr(window, "_vel_top_resize_px", 4)
    values = _win32_frameless_padding_values(
        top_resize_px,
        maximized=not enabled,
    )

    def apply_padding():
        window.native.Padding = WinForms.Padding(*values)

    _dispatch_form_action(window.native, apply_padding, "cập nhật padding")


def _win32_monitor_work_area(user32, hwnd):
    monitor_from_window = user32.MonitorFromWindow
    monitor_from_window.argtypes = (ctypes.c_void_p, ctypes.c_uint)
    monitor_from_window.restype = ctypes.c_void_p
    monitor = monitor_from_window(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
    if not monitor:
        return None

    get_monitor_info = user32.GetMonitorInfoW
    get_monitor_info.argtypes = (ctypes.c_void_p, ctypes.POINTER(_Win32MonitorInfo))
    get_monitor_info.restype = ctypes.c_int
    info = _Win32MonitorInfo()
    info.cbSize = ctypes.sizeof(info)
    if not get_monitor_info(monitor, ctypes.byref(info)):
        return None
    return info.rcWork


def _enable_webview_app_region(settings):
    if not hasattr(settings, "IsNonClientRegionSupportEnabled"):
        print("[VEL WEBVIEW] app-region không được hỗ trợ bởi WebView2 Settings")
        return False
    try:
        settings.IsNonClientRegionSupportEnabled = True
        enabled = bool(settings.IsNonClientRegionSupportEnabled)
    except Exception as e:
        print(f"[VEL WEBVIEW WARNING] Không bật được app-region WebView2: {e}")
        return False
    if not enabled:
        print("[VEL WEBVIEW WARNING] WebView2 không xác nhận đã bật app-region")
        return False
    print("[VEL WEBVIEW] app-region được bật trước navigation đầu tiên")
    return True


def _webview_app_region_disabled_by_env():
    value = os.environ.get("VEL_WEBVIEW_APP_REGION", "1").strip().lower()
    return value in ("0", "false", "no", "off")


def _configure_webview_app_region(window):
    if _webview_app_region_disabled_by_env():
        window._vel_app_region_enabled = False
        print("[VEL WEBVIEW] app-region tắt qua VEL_WEBVIEW_APP_REGION; dùng fallback kéo cửa sổ")
        return

    native = getattr(window, "native", None)
    browser = getattr(native, "browser", None)
    control = getattr(browser, "webview", None)
    original_handler = getattr(browser, "on_webview_ready", None)
    if control is None or original_handler is None:
        window._vel_app_region_enabled = False
        print("[VEL WEBVIEW] Không tìm thấy Edge WebView2; dùng fallback kéo cửa sổ")
        return

    try:
        event = control.CoreWebView2InitializationCompleted

        def on_webview_ready(sender, args):
            enabled = False
            if args.IsSuccess:
                try:
                    enabled = _enable_webview_app_region(sender.CoreWebView2.Settings)
                except Exception as e:
                    print(f"[VEL WEBVIEW WARNING] Không đọc được WebView2 Settings: {e}")
            else:
                print("[VEL WEBVIEW] WebView2 khởi tạo thất bại; dùng fallback kéo cửa sổ")
            window._vel_app_region_enabled = enabled
            print(
                "[VEL WEBVIEW] Trạng thái app-region: "
                f"supported={enabled}, enabled={enabled}; cấu hình trước navigation đầu tiên"
            )
            original_handler(sender, args)

        event -= original_handler
        event += on_webview_ready
        window._vel_webview_init_handler = on_webview_ready
        window._vel_app_region_enabled = False
    except Exception as e:
        window._vel_app_region_enabled = False
        print(f"[VEL WEBVIEW WARNING] Không thể gắn handler app-region: {e}; dùng fallback kéo cửa sổ")


def _apply_win32_frameless_theme(window):
    if sys.platform != "win32" or not getattr(window, "frameless", False):
        return

    def apply_theme():
        try:
            import System.Drawing as Drawing

            window.native.BackColor = Drawing.Color.FromArgb(9, 10, 16)
        except Exception as e:
            print(f"[VEL WINDOW WARNING] Không thể đồng bộ màu nền cửa sổ: {e}")

        try:
            hwnd = int(window.native.Handle.ToInt64())
            dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
            set_attribute = dwmapi.DwmSetWindowAttribute
            set_attribute.argtypes = (
                ctypes.c_void_p,
                ctypes.c_uint,
                ctypes.c_void_p,
                ctypes.c_uint,
            )
            set_attribute.restype = ctypes.c_long

            attributes = (
                (20, ctypes.c_int(1), "immersive dark mode"),
                (33, ctypes.c_int(2), "rounded window corners"),
                (34, ctypes.c_uint32(0x00100A09), "dark border color"),
            )
            for attribute, value, label in attributes:
                try:
                    result = set_attribute(
                        hwnd,
                        attribute,
                        ctypes.byref(value),
                        ctypes.sizeof(value),
                    )
                    if result != 0:
                        print(
                            f"[VEL WINDOW WARNING] DWM {label} không được hỗ trợ/áp dụng: "
                            f"HRESULT=0x{result & 0xFFFFFFFF:08X}"
                        )
                except Exception as e:
                    print(f"[VEL WINDOW WARNING] Không thể đặt DWM {label}: {e}")

            class Margins(ctypes.Structure):
                _fields_ = [
                    ("left", ctypes.c_int),
                    ("right", ctypes.c_int),
                    ("top", ctypes.c_int),
                    ("bottom", ctypes.c_int),
                ]

            extend_frame = dwmapi.DwmExtendFrameIntoClientArea
            extend_frame.argtypes = (ctypes.c_void_p, ctypes.POINTER(Margins))
            extend_frame.restype = ctypes.c_long
            result = extend_frame(hwnd, ctypes.byref(Margins(0, 0, 1, 0)))
            if result != 0:
                print(
                    "[VEL WINDOW WARNING] DwmExtendFrameIntoClientArea thất bại: "
                    f"HRESULT=0x{result & 0xFFFFFFFF:08X}"
                )
        except Exception as e:
            print(f"[VEL WINDOW WARNING] DWM không khả dụng cho khung frameless: {e}")

    _dispatch_form_action(window.native, apply_theme, "đồng bộ theme cửa sổ")


def _install_win32_frameless_subclass(window, hwnd, user32):
    if hwnd in _FRAMELESS_WINDOW_SUBCLASSES:
        return

    comctl32 = ctypes.WinDLL("comctl32", use_last_error=True)
    subclass_proc_type = ctypes.WINFUNCTYPE(
        ctypes.c_ssize_t,
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.c_size_t,
        ctypes.c_ssize_t,
        ctypes.c_size_t,
        ctypes.c_size_t,
    )
    set_subclass = comctl32.SetWindowSubclass
    set_subclass.argtypes = (
        ctypes.c_void_p,
        subclass_proc_type,
        ctypes.c_size_t,
        ctypes.c_size_t,
    )
    set_subclass.restype = ctypes.c_int
    def_subclass_proc = comctl32.DefSubclassProc
    def_subclass_proc.argtypes = (
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.c_size_t,
        ctypes.c_ssize_t,
    )
    def_subclass_proc.restype = ctypes.c_ssize_t

    get_window_rect = user32.GetWindowRect
    get_window_rect.argtypes = (ctypes.c_void_p, ctypes.POINTER(_Win32Rect))
    get_window_rect.restype = ctypes.c_int
    is_zoomed = user32.IsZoomed
    is_zoomed.argtypes = (ctypes.c_void_p,)
    is_zoomed.restype = ctypes.c_int
    is_iconic = user32.IsIconic
    is_iconic.argtypes = (ctypes.c_void_p,)
    is_iconic.restype = ctypes.c_int

    hit_test_logged = False
    def handle_message(hwnd_value, message, wparam, lparam, _subclass_id, _ref_data):
        nonlocal hit_test_logged
        try:
            if message == 0x0083 and wparam:  # WM_NCCALCSIZE
                params = ctypes.cast(
                    ctypes.c_void_p(lparam),
                    ctypes.POINTER(_Win32NccalcSizeParams),
                ).contents
                rect = params.rgrc[0]
                frame_x, frame_y = _win32_resize_border_metrics(user32, hwnd_value)
                maximized = bool(is_zoomed(hwnd_value))
                work_area = _win32_monitor_work_area(user32, hwnd_value) if maximized else None
                if maximized and work_area is None:
                    print(
                        "[VEL WINDOW WARNING] Không đọc được rcWork khi maximize; "
                        "chuyển WM_NCCALCSIZE cho Windows để giữ taskbar"
                    )
                    return def_subclass_proc(hwnd_value, message, wparam, lparam)
                adjusted = _win32_adjust_nccalc_rect(
                    rect,
                    frame_x,
                    frame_y,
                    maximized,
                    work_area,
                )
                rect.left, rect.top, rect.right, rect.bottom = adjusted
                return 0
            if message == 0x0086 and not is_iconic(hwnd_value):  # WM_NCACTIVATE
                return def_subclass_proc(hwnd_value, message, wparam, -1)
            if message == 0x0084:  # WM_NCHITTEST
                if not hit_test_logged:
                    print("[VEL WINDOW] Win32 WM_NCHITTEST subclass is active")
                    hit_test_logged = True
                if is_zoomed(hwnd_value):
                    return def_subclass_proc(hwnd_value, message, wparam, lparam)
                rect = _Win32Rect()
                if get_window_rect(hwnd_value, ctypes.byref(rect)):
                    x, y = _win32_screen_point_from_lparam(lparam)
                    border_x, border_y = _win32_resize_border_metrics(user32, hwnd_value)
                    hit = _win32_top_hit_test(
                        x,
                        y,
                        rect,
                        border_x,
                        max(4, border_y),
                        False,
                    )
                    if hit is not None:
                        return hit
        except Exception as e:
            print(f"[VEL WINDOW WARNING] Win32 frameless hit-test failed: {e}")
        return def_subclass_proc(hwnd_value, message, wparam, lparam)

    callback = subclass_proc_type(handle_message)
    ctypes.set_last_error(0)
    if not set_subclass(hwnd, callback, _FRAMELESS_SUBCLASS_ID, 0):
        error = ctypes.get_last_error()
        if error:
            raise ctypes.WinError(error)
        raise RuntimeError("Không thể cài Win32 subclass cho khung cửa sổ frameless")

    _FRAMELESS_WINDOW_SUBCLASSES[hwnd] = (callback, comctl32)
    window.events.closed += lambda *_args: _FRAMELESS_WINDOW_SUBCLASSES.pop(hwnd, None)


def _hide_win32_frameless_border(window):
    _apply_win32_frameless_theme(window)


def _ensure_win32_frameless_resize(window):
    if sys.platform != "win32" or not window.frameless:
        return
    if not window.resizable:
        _apply_win32_frameless_theme(window)
        _configure_webview_app_region(window)
        return

    hwnd = int(window.native.Handle.ToInt64())
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    get_style = user32.GetWindowLongW
    get_style.argtypes = (ctypes.c_void_p, ctypes.c_int)
    get_style.restype = ctypes.c_long
    set_style = user32.SetWindowLongW
    set_style.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_long)
    set_style.restype = ctypes.c_long
    set_window_pos = user32.SetWindowPos
    set_window_pos.argtypes = (
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint,
    )
    set_window_pos.restype = ctypes.c_int

    style_index = -16
    window_style = get_style(hwnd, style_index)
    caption = 0x00C00000
    thick_frame = 0x00040000
    system_menu = 0x00080000
    minimize_box = 0x00020000
    maximize_box = 0x00010000
    required_style = caption | thick_frame | system_menu | minimize_box | maximize_box
    updated_style = window_style | required_style

    if updated_style != window_style:
        ctypes.set_last_error(0)
        set_style(hwnd, style_index, updated_style)
        if get_style(hwnd, style_index) != updated_style:
            error = ctypes.get_last_error()
            if error:
                raise ctypes.WinError(error)
            raise RuntimeError("Không thể bật style caption/resize cho cửa sổ frameless")
    if (get_style(hwnd, style_index) & required_style) != required_style:
        raise RuntimeError("Cửa sổ frameless thiếu style caption/resize cần thiết")

    if window.resizable:
        _, border_y = _win32_resize_border_metrics(user32, hwnd)
        window._vel_top_resize_px = max(4, border_y)
        is_zoomed = user32.IsZoomed
        is_zoomed.argtypes = (ctypes.c_void_p,)
        is_zoomed.restype = ctypes.c_int
        _set_win32_frameless_padding(window, enabled=not bool(is_zoomed(hwnd)))
        _install_win32_frameless_subclass(window, hwnd, user32)
        frame_changed = 0x0020 | 0x0010 | 0x0004 | 0x0002 | 0x0001
        if not set_window_pos(hwnd, None, 0, 0, 0, 0, frame_changed):
            raise ctypes.WinError(ctypes.get_last_error())

    _apply_win32_frameless_theme(window)
    _configure_webview_app_region(window)


def inject_chrome(window, token: str, frameless: bool):
    if not CHROME_JS_PATH.exists():
        print(f"[VEL ERROR] KHONG TIM THAY FILE: {CHROME_JS_PATH}")
        return
    js = (
        CHROME_JS_PATH.read_text(encoding="utf-8")
        .replace("__VEL_AUTH_TOKEN__", token)
        .replace("__VEL_FRAMELESS__", "true" if frameless else "false")
        .replace(
            "__VEL_APP_REGION_ENABLED__",
            "true" if getattr(window, "_vel_app_region_enabled", False) else "false",
        )
    )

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

    # Fallback retry for SPAs (TikTok/X) that replace DOM or redirect right after loaded.
    retry_timer = threading.Timer(0.8, _inject)
    retry_timer.daemon = True
    retry_timer.start()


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
    frameless = _frameless_enabled_from_env()
    if not frameless:
        print("[VEL WINDOW] Frameless đã tắt qua VEL_FRAMELESS")
    window = webview.create_window(
        "VEL // Gaming Social Browser",
        url=HOME_URI,
        js_api=api,
        width=1360,
        height=840,
        min_size=(900, 600),
        background_color="#07070c",
        frameless=frameless,
        easy_drag=False,
        resizable=True,
        shadow=not frameless,
    )
    api._attach_window(window)
    window.events.closed += api._stop_window_drag_fallback
    window.events.maximized += api._on_window_maximized
    window.events.restored += api._on_window_restored
    if frameless:
        window.events.before_show += lambda: _ensure_win32_frameless_resize(window)
        window.events.shown += lambda: _hide_win32_frameless_border(window)
    window.events.loaded += lambda: inject_chrome(window, api._token, frameless)
    api._start_system_monitor()
    try:
        webview.start(private_mode=False, storage_path=str(PROFILE_DIR))
    finally:
        api._stop_window_drag_fallback()
        api._stop_system_monitor()
        api._stop_background_http_server()