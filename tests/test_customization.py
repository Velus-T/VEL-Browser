import base64
import urllib.request
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import main


class FakeWindow:
    def __init__(self, selected_files):
        self.selected_files = list(selected_files)
        self.dialog_calls = []

    def create_file_dialog(self, *args, **kwargs):
        self.dialog_calls.append((args, kwargs))
        if not self.selected_files:
            return None
        return [str(self.selected_files.pop(0))]

    def run_js(self, script):
        return script


class CustomizationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.logo_dir = self.root / "assets" / "custom_logo"
        self.background_dir = self.root / "assets" / "background"
        self.video_dir = self.background_dir
        self.config_path = self.root / "vel_config.json"
        self.patches = [
            patch.object(main, "BASE_DIR", self.root),
            patch.object(main, "CONFIG_PATH", self.config_path),
            patch.dict(main.CUSTOM_ASSET_TYPES, {
                "logo": {
                    **main.CUSTOM_ASSET_TYPES["logo"],
                    "directory": self.logo_dir,
                },
                "background": {
                    **main.CUSTOM_ASSET_TYPES["background"],
                    "directory": self.background_dir,
                },
                "background_video": {
                    **main.CUSTOM_ASSET_TYPES["background_video"],
                    "directory": self.video_dir,
                },
            }),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def make_png(self, path, size=(1024, 256)):
        Image.new("RGBA", size, (50, 90, 160, 255)).save(path, format="PNG")
        return path

    def make_mp4(self, path):
        path.write_bytes(bytes.fromhex("000000186674797069736f6d00000000") + b"test-video-data")
        return path

    def make_webm(self, path):
        path.write_bytes(bytes.fromhex("1a45dfa3") + b"test-webm-data")
        return path

    def make_api(self, files=()):
        api = main.VelAPI()
        api._attach_window(FakeWindow(files))
        return api

    def test_logo_uses_native_picker_and_stores_resized_relative_asset(self):
        source = self.make_png(self.root / "chosen.png")
        api = self.make_api([source])

        rejected = api.set_custom_logo("invalid-token")
        self.assertEqual(api._window.dialog_calls, [])
        self.assertFalse(rejected["config"]["custom_logo_path"])

        state = api.set_custom_logo(api._token)
        relative = state["config"]["custom_logo_path"]
        self.assertTrue(relative.startswith("assets/custom_logo/"))
        self.assertFalse(Path(relative).is_absolute())
        self.assertEqual(api._window.dialog_calls[0][0][0], main.webview.FileDialog.OPEN)
        saved_path = self.root / relative
        with Image.open(saved_path) as image:
            self.assertEqual(image.size, (512, 128))

        data_url = api.get_custom_asset(api._token, "logo")
        content = base64.b64decode(data_url.split(",", 1)[1])
        self.assertTrue(content.startswith(b"\x89PNG\r\n\x1a\n"))

        reset_state = api.reset_logo(api._token)
        self.assertEqual(reset_state["config"]["custom_logo_path"], "")
        self.assertFalse(saved_path.exists())

    def test_logo_rejects_mismatched_magic_bytes(self):
        source = self.root / "not-an-image.png"
        source.write_bytes(b"not a png")
        api = self.make_api([source])

        state = api.set_custom_logo(api._token)

        self.assertEqual(state["config"]["custom_logo_path"], "")
        self.assertEqual(list(self.logo_dir.glob("*")), [])

    def test_missing_or_traversal_asset_falls_back_and_clears_reference(self):
        source = self.make_png(self.root / "chosen.png")
        api = self.make_api([source])
        state = api.set_custom_logo(api._token)
        saved_path = self.root / state["config"]["custom_logo_path"]
        saved_path.unlink()

        self.assertEqual(api.get_custom_asset(api._token, "logo"), "")
        self.assertEqual(api._snapshot()["config"]["custom_logo_path"], "")

        api._config["custom_logo_path"] = "../../vel_history.json"
        self.assertEqual(api.get_custom_asset(api._token, "logo"), "")
        self.assertEqual(api._snapshot()["config"]["custom_logo_path"], "")

    def test_background_is_validated_compressed_and_relative(self):
        source = self.make_png(self.root / "wallpaper.png", size=(6400, 200))
        api = self.make_api([source])

        state = api.set_background_image(api._token)
        relative = state["config"]["custom_background_path"]
        self.assertTrue(relative.startswith("assets/background/"))
        self.assertTrue(relative.endswith(".webp"))
        self.assertFalse(Path(relative).is_absolute())
        saved_path = self.root / relative
        with Image.open(saved_path) as image:
            self.assertEqual(image.format, "WEBP")
            self.assertEqual(image.size, (6000, 188))

        data_url = api.get_custom_asset(api._token, "background")
        self.assertTrue(data_url.startswith("data:image/webp;base64,"))
        reset_state = api.reset_background(api._token)
        self.assertEqual(reset_state["config"]["custom_background_path"], "")
        self.assertFalse(saved_path.exists())

    def test_selecting_static_background_stops_unused_video_server(self):
        video = self.make_mp4(self.root / "wallpaper.mp4")
        image = self.make_png(self.root / "wallpaper.png")
        api = self.make_api([video, image])

        api.set_background_video(api._token)
        api.get_background_video_url(api._token)
        self.assertIsNotNone(api._background_http_server)

        state = api.set_background_image(api._token)

        self.assertEqual(state["config"]["custom_background_video_path"], "")
        self.assertIsNone(api._background_http_server)

    def test_custom_theme_validates_colors_names_and_deletion(self):
        api = self.make_api()

        saved = api.save_custom_theme(api._token, "Night Shift", {
            "a": "#123ABC",
            "b": "#ff00AA",
        })
        self.assertEqual(saved["config"]["theme"], "custom:Night Shift")
        self.assertEqual(saved["config"]["custom_themes"], [{
            "name": "Night Shift",
            "a": "#123abc",
            "b": "#ff00aa",
        }])

        invalid = api.save_custom_theme(api._token, "Injected", {
            "a": "red;--accent:url(javascript:alert(1))",
            "b": "#ffffff",
        })
        self.assertEqual(len(invalid["config"]["custom_themes"]), 1)

        duplicate = api.save_custom_theme(api._token, "night shift", {
            "a": "#000000",
            "b": "#ffffff",
        })
        self.assertEqual(len(duplicate["config"]["custom_themes"]), 1)

        for index in range(9):
            api.save_custom_theme(api._token, f"Extra {index}", {
                "a": "#111111",
                "b": "#eeeeee",
            })
        full = api.save_custom_theme(api._token, "One Too Many", {
            "a": "#000000",
            "b": "#ffffff",
        })
        self.assertEqual(len(full["config"]["custom_themes"]), 10)

        deleted = api.delete_custom_theme(api._token, "Extra 8")
        self.assertEqual(len(deleted["config"]["custom_themes"]), 9)
        self.assertEqual(deleted["config"]["theme"], "crimson")

    def test_background_preferences_are_range_checked_and_persisted(self):
        api = self.make_api()

        updated = api.update_config(api._token, {
            "background_overlay_opacity": 73,
            "background_apply_nav": True,
        })
        self.assertEqual(updated["config"]["background_overlay_opacity"], 73)
        self.assertTrue(updated["config"]["background_apply_nav"])

        rejected = api.update_config(api._token, {
            "background_overlay_opacity": 101,
            "background_apply_nav": "yes",
        })
        self.assertEqual(rejected["config"]["background_overlay_opacity"], 73)
        self.assertTrue(rejected["config"]["background_apply_nav"])
        self.assertTrue(rejected["config"]["background_video_loop"])
        self.assertTrue(rejected["config"]["background_video_muted"])

        updated_video_settings = api.update_config(api._token, {
            "background_video_loop": False,
            "background_video_muted": False,
        })
        self.assertFalse(updated_video_settings["config"]["background_video_loop"])
        self.assertFalse(updated_video_settings["config"]["background_video_muted"])

    def test_background_fit_mode_uses_server_whitelist(self):
        api = self.make_api()
        for mode in ("fill", "fit", "stretch", "tile", "center", "span"):
            state = api.set_background_fit_mode(api._token, mode)
            self.assertEqual(state["config"]["background_fit_mode"], mode)

        rejected = api.set_background_fit_mode(api._token, "url(javascript:alert(1))")
        self.assertEqual(rejected["config"]["background_fit_mode"], "span")
        unauthorized = api.set_background_fit_mode("invalid-token", "fill")
        self.assertEqual(unauthorized["config"]["background_fit_mode"], "span")
        patched = api.update_config(api._token, {"background_fit_mode": "url(javascript:alert(1))"})
        self.assertEqual(patched["config"]["background_fit_mode"], "span")

        with patch.object(main, "save_json", return_value=False):
            unsaved = api.set_background_fit_mode(api._token, "fit")
        self.assertEqual(unsaved["config"]["background_fit_mode"], "span")

    def test_video_background_upload_and_range_server(self):
        source = self.make_mp4(self.root / "wallpaper.mp4")
        webm_source = self.make_webm(self.root / "wallpaper.webm")
        api = self.make_api([source, webm_source])
        self.addCleanup(api._stop_background_http_server)

        rejected = api.get_background_video_url("invalid-token")
        self.assertEqual(rejected, "")
        self.assertEqual(api._window.dialog_calls, [])

        state = api.set_background_video(api._token)
        relative = state["config"]["custom_background_video_path"]
        self.assertTrue(relative.startswith("assets/background/"))
        self.assertTrue(relative.endswith(".mp4"))
        self.assertEqual(state["config"]["custom_background_path"], "")
        self.assertEqual(api._window.dialog_calls[0][1]["file_types"], ("MP4 videos (*.mp4)", "WebM videos (*.webm)"))

        video_url = api.get_background_video_url(api._token)
        request = urllib.request.Request(video_url, headers={"Range": "bytes=0-7"})
        with urllib.request.urlopen(request) as response:
            self.assertEqual(response.status, 206)
            self.assertEqual(response.headers["Content-Range"], "bytes 0-7/31")
            self.assertIsNone(response.headers.get("Access-Control-Allow-Origin"))
            self.assertIsNone(response.headers.get("Cross-Origin-Resource-Policy"))
            self.assertEqual(response.read(), source.read_bytes()[:8])

        state = api.set_background_video(api._token)
        webm_relative = state["config"]["custom_background_video_path"]
        self.assertTrue(webm_relative.endswith(".webm"))
        self.assertFalse((self.root / relative).exists())
        webm_url = api.get_background_video_url(api._token)
        with urllib.request.urlopen(webm_url) as response:
            self.assertEqual(response.headers["Content-Type"], "video/webm")
            self.assertIsNone(response.headers.get("Access-Control-Allow-Origin"))
            self.assertIsNone(response.headers.get("Cross-Origin-Resource-Policy"))
            self.assertEqual(response.read(), webm_source.read_bytes())

        background_reset = api.reset_background(api._token)
        self.assertEqual(background_reset["config"]["custom_background_video_path"], "")
        self.assertFalse((self.root / webm_relative).exists())
        self.assertIsNone(api._background_http_server)

    def test_video_background_rejects_bad_magic_bytes(self):
        source = self.root / "not-a-video.mp4"
        source.write_bytes(b"not an mp4")
        api = self.make_api([source])

        state = api.set_background_video(api._token)

        self.assertEqual(state["config"]["custom_background_video_path"], "")
        self.assertEqual(list(self.video_dir.glob("*")), [])

    def test_svg_rejects_active_or_external_content(self):
        clean = b'<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0"/></svg>'
        self.assertIn(b"svg", main._sanitize_svg(clean))
        with self.assertRaises(ValueError):
            main._sanitize_svg(b'<svg onload="alert(1)"></svg>')
        with self.assertRaises(ValueError):
            main._sanitize_svg(b'<svg><image href="https://example.com/a.png"/></svg>')
        with self.assertRaises(ValueError):
            main._sanitize_svg(
                b'<!DOCTYPE svg [<!ENTITY xxe SYSTEM "file:///C:/Windows/win.ini">]>'
                b'<svg xmlns="http://www.w3.org/2000/svg">&xxe;</svg>'
            )


if __name__ == "__main__":
    unittest.main()
