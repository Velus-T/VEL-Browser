import base64
import ctypes
import os
import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

from PIL import Image

import main


class FakeWindow:
    def __init__(self, selected_files):
        self.selected_files = list(selected_files)
        self.dialog_calls = []
        self.window_actions = []

    def create_file_dialog(self, *args, **kwargs):
        self.dialog_calls.append((args, kwargs))
        if not self.selected_files:
            return None
        return [str(self.selected_files.pop(0))]

    def run_js(self, script):
        return script

    def minimize(self):
        self.window_actions.append("minimize")

    def maximize(self):
        self.window_actions.append("maximize")

    def restore(self):
        self.window_actions.append("restore")

    def destroy(self):
        self.window_actions.append("destroy")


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

    def test_window_controls_require_token_and_toggle_maximize_restore(self):
        api = self.make_api()
        window = api._window

        self.assertFalse(api.minimize_window("invalid-token"))
        self.assertFalse(api.toggle_window_state("invalid-token"))
        self.assertFalse(api.close_window("invalid-token"))
        self.assertEqual(window.window_actions, [])

        self.assertTrue(api.minimize_window(api._token))
        self.assertTrue(api.toggle_window_state(api._token))
        self.assertTrue(api.toggle_window_state(api._token))
        self.assertTrue(api.close_window(api._token))
        self.assertEqual(window.window_actions, ["minimize", "maximize", "restore", "destroy"])

    def test_native_window_drag_requires_token_and_runs_on_form_dispatcher(self):
        api = self.make_api()
        window = api._window
        window.frameless = True
        form = SimpleNamespace(
            Handle=SimpleNamespace(ToInt64=lambda: 123),
            Location=SimpleNamespace(X=30, Y=40),
            BeginInvoke=lambda action: action(),
        )
        window.native = form
        user32 = Mock()
        user32.ReleaseCapture.return_value = 1
        user32.SendMessageW.return_value = 1
        user32.GetAsyncKeyState.side_effect = (0x8000, 0)

        def fill_cursor_pos(point_pointer):
            point = ctypes.cast(
                point_pointer, ctypes.POINTER(main._Win32Point)
            ).contents
            point.x, point.y = 100, 200
            return 1

        user32.GetCursorPos.side_effect = fill_cursor_pos
        system_module = ModuleType("System")
        system_module.Action = lambda callback: callback

        with patch.object(main.sys, "platform", "win32"), patch.dict(
            sys.modules, {"System": system_module}
        ), patch.object(main.ctypes, "WinDLL", return_value=user32):
            self.assertFalse(api.begin_window_drag("invalid-token"))
            self.assertTrue(api.begin_window_drag(api._token))

        user32.ReleaseCapture.assert_called_once_with()
        user32.SendMessageW.assert_called_once_with(
            123,
            0x00A1,
            2,
            main._win32_pack_screen_point(100, 200),
        )

    def test_non_home_tabs_remain_closable_even_if_pinned_flag_is_malformed(self):
        api = self.make_api()
        api._tabs.append({
            "id": "new-tab",
            "title": "New tab",
            "url": "vel://home",
            "pinned": "true",
        })
        api._schedule_load = Mock()

        snapshot = api.close_tab(api._token, "new-tab")

        self.assertNotIn("new-tab", [tab["id"] for tab in snapshot["tabs"]])

    def test_frameless_environment_switch(self):
        with patch.dict(os.environ, {"VEL_FRAMELESS": "0"}):
            self.assertFalse(main._frameless_enabled_from_env())
        with patch.dict(os.environ, {"VEL_FRAMELESS": "false"}):
            self.assertFalse(main._frameless_enabled_from_env())
        with patch.dict(os.environ, {}, clear=True):
            self.assertTrue(main._frameless_enabled_from_env())

    def test_frameless_dwm_uses_dark_frame_attributes_and_one_pixel_extension(self):
        dwmapi = Mock()
        dwmapi.DwmSetWindowAttribute.return_value = 0
        dwmapi.DwmExtendFrameIntoClientArea.return_value = 0
        native = SimpleNamespace(
            Handle=SimpleNamespace(ToInt64=lambda: 123),
            InvokeRequired=False,
            BackColor=None,
        )
        window = SimpleNamespace(frameless=True, native=native)
        system_module = ModuleType("System")
        system_module.Action = lambda callback: callback
        drawing_module = ModuleType("System.Drawing")
        drawing_module.Color = SimpleNamespace(FromArgb=lambda *values: values)
        system_module.Drawing = drawing_module

        with patch.object(main.sys, "platform", "win32"), patch.dict(
            sys.modules,
            {"System": system_module, "System.Drawing": drawing_module},
        ), patch.object(main.ctypes, "WinDLL", return_value=dwmapi):
            main._apply_win32_frameless_theme(window)

        calls = dwmapi.DwmSetWindowAttribute.call_args_list
        self.assertEqual([call.args[1] for call in calls], [20, 33, 34])
        self.assertEqual(native.BackColor, (9, 10, 16))
        self.assertEqual(
            ctypes.cast(calls[0].args[2], ctypes.POINTER(ctypes.c_int)).contents.value,
            1,
        )
        self.assertEqual(
            ctypes.cast(calls[1].args[2], ctypes.POINTER(ctypes.c_int)).contents.value,
            2,
        )
        self.assertEqual(
            ctypes.cast(calls[2].args[2], ctypes.POINTER(ctypes.c_uint32)).contents.value,
            0x00100A09,
        )
        margins = ctypes.cast(
            dwmapi.DwmExtendFrameIntoClientArea.call_args.args[1],
            ctypes.POINTER(ctypes.c_int * 4),
        ).contents
        self.assertEqual(tuple(margins), (0, 0, 1, 0))

    def test_frameless_top_hit_test_handles_only_top_edge_and_corners(self):
        rect = SimpleNamespace(left=0, top=0, right=500, bottom=400)
        points_and_hits = (
            ((2, 2), 13),
            ((498, 2), 14),
            ((250, 2), 12),
        )
        for point, expected in points_and_hits:
            with self.subTest(point=point):
                self.assertEqual(
                    main._win32_top_hit_test(
                        point[0], point[1], rect, 8, 8, False
                    ),
                    expected,
                )
        self.assertIsNone(main._win32_top_hit_test(2, 200, rect, 8, 8, False))
        self.assertIsNone(main._win32_top_hit_test(250, 398, rect, 8, 8, False))
        self.assertIsNone(main._win32_top_hit_test(250, 2, rect, 8, 8, True))

    def test_frameless_hit_test_decodes_signed_multi_monitor_coordinates(self):
        self.assertEqual(
            main._win32_screen_point_from_lparam(
                main._win32_pack_screen_point(-16, -20)
            ),
            (-16, -20),
        )
        self.assertEqual(
            main._win32_screen_point_from_lparam(
                main._win32_pack_screen_point(1120, 240)
            ),
            (1120, 240),
        )

    def test_frameless_nccalc_rect_preserves_resize_frame_and_clamps_work_area(self):
        normal = SimpleNamespace(left=10, top=20, right=1010, bottom=820)
        self.assertEqual(
            main._win32_adjust_nccalc_rect(normal, 6, 8, False),
            (16, 20, 1004, 812),
        )
        maximized = SimpleNamespace(left=-8, top=-8, right=1928, bottom=1080)
        work_area = SimpleNamespace(left=0, top=0, right=1920, bottom=1040)
        self.assertEqual(
            main._win32_adjust_nccalc_rect(maximized, 6, 8, True, work_area),
            (0, 0, 1920, 1040),
        )

    def test_frameless_padding_is_top_only_and_zero_when_maximized(self):
        self.assertEqual(
            main._win32_frameless_padding_values(7, maximized=False),
            (0, 7, 0, 0),
        )
        self.assertEqual(
            main._win32_frameless_padding_values(7, maximized=True),
            (0, 0, 0, 0),
        )

    def test_frameless_padding_updates_form_on_ui_thread(self):
        forms_module = ModuleType("System.Windows.Forms")
        forms_module.Padding = lambda *values: values
        windows_module = ModuleType("System.Windows")
        windows_module.__path__ = []
        windows_module.Forms = forms_module
        system_module = ModuleType("System")
        system_module.__path__ = []
        system_module.Action = lambda callback: callback
        system_module.Windows = windows_module
        dispatches = []
        form = SimpleNamespace(InvokeRequired=True, Padding=None)
        form.BeginInvoke = lambda action: (dispatches.append(action), action())[1]
        window = SimpleNamespace(
            frameless=True,
            native=form,
            _vel_top_resize_px=7,
        )

        with patch.object(main.sys, "platform", "win32"), patch.dict(
            sys.modules,
            {
                "System": system_module,
                "System.Windows": windows_module,
                "System.Windows.Forms": forms_module,
            },
        ):
            main._set_win32_frameless_padding(window, enabled=True)
            self.assertEqual(form.Padding, (0, 7, 0, 0))
            main._set_win32_frameless_padding(window, enabled=False)
            self.assertEqual(form.Padding, (0, 0, 0, 0))
        self.assertEqual(len(dispatches), 2)

    def test_webview_app_region_guard_and_supported_setting(self):
        self.assertFalse(main._enable_webview_app_region(SimpleNamespace()))
        settings = SimpleNamespace(IsNonClientRegionSupportEnabled=False)
        self.assertTrue(main._enable_webview_app_region(settings))
        self.assertTrue(settings.IsNonClientRegionSupportEnabled)
        with patch.dict(os.environ, {"VEL_WEBVIEW_APP_REGION": "0"}):
            self.assertTrue(main._webview_app_region_disabled_by_env())

    def test_webview_app_region_is_enabled_before_pywebview_initial_navigation(self):
        class FakeEvent:
            def __init__(self, handler):
                self.handlers = [handler]

            def __iadd__(self, handler):
                self.handlers.append(handler)
                return self

            def __isub__(self, handler):
                self.handlers.remove(handler)
                return self

        settings = SimpleNamespace(IsNonClientRegionSupportEnabled=False)
        original_observed = []

        def original_handler(_sender, _args):
            original_observed.append(settings.IsNonClientRegionSupportEnabled)

        control = SimpleNamespace()
        control.CoreWebView2InitializationCompleted = FakeEvent(original_handler)
        browser = SimpleNamespace(webview=control, on_webview_ready=original_handler)
        window = SimpleNamespace(native=SimpleNamespace(browser=browser))
        sender = SimpleNamespace(CoreWebView2=SimpleNamespace(Settings=settings))
        args = SimpleNamespace(IsSuccess=True)

        with patch.dict(os.environ, {"VEL_WEBVIEW_APP_REGION": "1"}):
            main._configure_webview_app_region(window)

        self.assertEqual(len(control.CoreWebView2InitializationCompleted.handlers), 1)
        control.CoreWebView2InitializationCompleted.handlers[0](sender, args)
        self.assertEqual(original_observed, [True])
        self.assertTrue(window._vel_app_region_enabled)

    def test_win32_frameless_subclass_handles_nccalcsize_and_resize_hits(self):
        class FakeEvent:
            def __init__(self):
                self.handlers = []

            def __iadd__(self, handler):
                self.handlers.append(handler)
                return self

        comctl32 = Mock()
        comctl32.SetWindowSubclass.return_value = 1
        comctl32.DefSubclassProc.return_value = 777
        user32 = Mock()
        user32.IsZoomed.return_value = 0
        user32.IsIconic.return_value = 0
        user32.GetDpiForWindow.return_value = 96
        user32.GetSystemMetricsForDpi.side_effect = lambda index, _dpi: {
            32: 4,
            33: 6,
            92: 2,
        }[index]

        def fill_window_rect(_hwnd, rect_pointer):
            rect = ctypes.cast(
                rect_pointer, ctypes.POINTER(main._Win32Rect)
            ).contents
            rect.left, rect.top, rect.right, rect.bottom = (0, 0, 500, 400)
            return 1

        user32.GetWindowRect.side_effect = fill_window_rect

        def fill_monitor_info(_monitor, info_pointer):
            info = ctypes.cast(
                info_pointer, ctypes.POINTER(main._Win32MonitorInfo)
            ).contents
            info.rcWork.left, info.rcWork.top = 0, 0
            info.rcWork.right, info.rcWork.bottom = 1920, 1040
            return 1

        user32.MonitorFromWindow.return_value = 1234
        user32.GetMonitorInfoW.side_effect = fill_monitor_info
        closed = FakeEvent()
        window = SimpleNamespace(events=SimpleNamespace(closed=closed))
        hwnd = 876543
        with patch.object(main.ctypes, "WinDLL", return_value=comctl32):
            main._install_win32_frameless_subclass(window, hwnd, user32)
        self.addCleanup(main._FRAMELESS_WINDOW_SUBCLASSES.pop, hwnd, None)

        callback = main._FRAMELESS_WINDOW_SUBCLASSES[hwnd][0]
        params = main._Win32NccalcSizeParams()
        params.rgrc[0].left, params.rgrc[0].top = 10, 20
        params.rgrc[0].right, params.rgrc[0].bottom = 1010, 820
        self.assertEqual(
            callback(
                hwnd,
                0x0083,
                1,
                ctypes.addressof(params),
                main._FRAMELESS_SUBCLASS_ID,
                0,
            ),
            0,
        )
        self.assertEqual(
            (
                params.rgrc[0].left,
                params.rgrc[0].top,
                params.rgrc[0].right,
                params.rgrc[0].bottom,
            ),
            (16, 20, 1004, 812),
        )

        user32.IsZoomed.return_value = 1
        params.rgrc[0].left, params.rgrc[0].top = -8, -8
        params.rgrc[0].right, params.rgrc[0].bottom = 1928, 1080
        self.assertEqual(
            callback(
                hwnd,
                0x0083,
                1,
                ctypes.addressof(params),
                main._FRAMELESS_SUBCLASS_ID,
                0,
            ),
            0,
        )
        self.assertEqual(
            (
                params.rgrc[0].left,
                params.rgrc[0].top,
                params.rgrc[0].right,
                params.rgrc[0].bottom,
            ),
            (0, 0, 1920, 1040),
        )

        user32.IsZoomed.return_value = 0
        top = main._win32_pack_screen_point(250, 2)
        self.assertEqual(
            callback(hwnd, 0x0084, 0, top, main._FRAMELESS_SUBCLASS_ID, 0),
            12,
        )
        left_edge = main._win32_pack_screen_point(1, 200)
        self.assertEqual(
            callback(hwnd, 0x0084, 0, left_edge, main._FRAMELESS_SUBCLASS_ID, 0),
            777,
        )
        user32.IsIconic.return_value = 0
        self.assertEqual(
            callback(hwnd, 0x0086, 1, 123, main._FRAMELESS_SUBCLASS_ID, 0),
            777,
        )
        comctl32.DefSubclassProc.assert_any_call(hwnd, 0x0086, 1, -1)
        user32.IsIconic.return_value = 1
        self.assertEqual(
            callback(hwnd, 0x0086, 0, 456, main._FRAMELESS_SUBCLASS_ID, 0),
            777,
        )
        comctl32.DefSubclassProc.assert_any_call(hwnd, 0x0086, 0, 456)
        self.assertEqual(len(closed.handlers), 1)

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

    def test_sensitive_actions_require_home_origin(self):
        api = self.make_api()
        sensitive_actions = (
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
        )
        # When window reports an external origin, every sensitive action must be denied with toast.
        api._window.get_current_url = Mock(return_value="https://www.tiktok.com/@vel")
        with patch.object(api, "_toast") as mock_toast:
            for action in sensitive_actions:
                self.assertFalse(api._authorized(api._token, action), f"{action} should be denied off home")
            self.assertEqual(mock_toast.call_count, len(sensitive_actions))
            mock_toast.assert_called_with("Chức năng này chỉ dùng được tại trang chủ VEL DECK", "warning")

        # When window reports HOME_URI or vel://home, sensitive actions are allowed.
        api._window.get_current_url = Mock(return_value=main.HOME_URI)
        with patch.object(api, "_toast") as mock_toast:
            for action in sensitive_actions:
                self.assertTrue(api._authorized(api._token, action), f"{action} should be allowed at HOME_URI")
            mock_toast.assert_not_called()

        api._window.get_current_url = Mock(return_value="vel://home")
        self.assertTrue(api._authorized(api._token, "update_config"))

        # Navigation/media and read-only shared UI asset actions remain allowed off home.
        api._window.get_current_url = Mock(return_value="https://www.tiktok.com/@vel")
        for action in ("navigate", "new_tab", "close_tab", "switch_tab", "download_url", "scan_post_media", "sync_tab_url", "get_custom_asset"):
            self.assertTrue(api._authorized(api._token, action), f"{action} should remain allowed off home")

    def test_chrome_uses_closed_shadow_dom(self):
        chrome_js = Path(main.CHROME_JS_PATH).read_text(encoding="utf-8")
        self.assertIn("attachShadow({ mode: 'closed' })", chrome_js)
        self.assertNotIn("attachShadow({ mode: 'open' })", chrome_js)
        self.assertNotIn(".shadowRoot", chrome_js)

    def test_per_tab_history_back_forward_and_isolation(self):
        api = self.make_api()
        with patch.object(api, "_schedule_load") as mock_load:
            tab_a = api._active_tab_id
            api.navigate(api._token, "https://example.com/a1", tab_a)
            api.navigate(api._token, "https://example.com/a2", tab_a)
            api.navigate(api._token, "https://example.com/a3", tab_a)

            # Open second tab and navigate independently.
            snap_b = api.new_tab(api._token, "https://example.org/b1")
            tab_b = snap_b["active_tab_id"]
            api.navigate(api._token, "https://example.org/b2", tab_b)

            # Back on tab B only affects tab B.
            snap = api.go_back(api._token, tab_b)
            tb = next(t for t in snap["tabs"] if t["id"] == tab_b)
            ta = next(t for t in snap["tabs"] if t["id"] == tab_a)
            self.assertEqual(tb["url"], "https://example.org/b1")
            self.assertEqual(tb["history_index"], 0)
            self.assertEqual(ta["url"], "https://example.com/a3")
            self.assertEqual(ta["history_index"], 3)

            # Switch back to tab A: history untouched, loads tab A's current URL.
            mock_load.reset_mock()
            api.switch_tab(api._token, tab_a)
            mock_load.assert_called_once_with("https://example.com/a3")

            # Back and forward on tab A.
            api.go_back(api._token, tab_a)
            self.assertEqual(mock_load.call_args[0][0], "https://example.com/a2")
            api.go_forward(api._token, tab_a)
            self.assertEqual(mock_load.call_args[0][0], "https://example.com/a3")

    def test_per_tab_history_truncates_forward_and_caps_at_50(self):
        api = self.make_api()
        with patch.object(api, "_schedule_load") as mock_load:
            tid = api._active_tab_id
            api.navigate(api._token, "https://example.com/a", tid)
            api.navigate(api._token, "https://example.com/b", tid)
            api.navigate(api._token, "https://example.com/c", tid)

            api.go_back(api._token, tid)  # back to b
            snap = api.navigate(api._token, "https://example.com/d", tid)
            tab = next(t for t in snap["tabs"] if t["id"] == tid)
            self.assertEqual(
                tab["history"][-3:],
                [
                    "https://example.com/a",
                    "https://example.com/b",
                    "https://example.com/d",
                ],
            )
            self.assertNotIn("https://example.com/c", tab["history"])

            # Navigate 60 times -> cap at 50 URLs.
            for i in range(60):
                snap = api.navigate(api._token, f"https://example.com/page-{i}", tid)
            tab = next(t for t in snap["tabs"] if t["id"] == tid)
            self.assertEqual(len(tab["history"]), 50)
            self.assertEqual(tab["history_index"], 49)
            self.assertEqual(tab["history"][0], "https://example.com/page-10")
            self.assertEqual(tab["history"][-1], "https://example.com/page-59")

            # Boundary go_forward does nothing.
            mock_load.reset_mock()
            snap_fwd = api.go_forward(api._token, tid)
            tab = next(t for t in snap_fwd["tabs"] if t["id"] == tid)
            self.assertEqual(tab["history_index"], 49)
            mock_load.assert_not_called()

            # Boundary go_back on a fresh tab does nothing.
            snap_new = api.new_tab(api._token, "vel://home")
            new_tid = snap_new["active_tab_id"]
            mock_load.reset_mock()
            snap_back = api.go_back(api._token, new_tid)
            new_tab = next(t for t in snap_back["tabs"] if t["id"] == new_tid)
            self.assertEqual(new_tab["history_index"], 0)
            mock_load.assert_not_called()

    def test_chrome_uses_per_tab_back_forward_api(self):
        chrome_js = Path(main.CHROME_JS_PATH).read_text(encoding="utf-8")
        self.assertIn("api.go_back(state.active_tab_id)", chrome_js)
        self.assertIn("api.go_forward(state.active_tab_id)", chrome_js)
        self.assertNotIn("window.history.back()", chrome_js)
        self.assertNotIn("window.history.forward()", chrome_js)

    def test_default_tabs_only_home_and_open_or_focus_site(self):
        self.assertEqual(len(main.DEFAULT_TABS), 1)
        self.assertEqual(main.DEFAULT_TABS[0]["id"], "home")
        self.assertEqual(main.DEFAULT_TABS[0]["url"], "vel://home")

        api = self.make_api()
        with patch.object(api, "_schedule_load") as mock_load:
            self.assertEqual(len(api._tabs), 1)
            snap = api.open_or_focus_site(api._token, "https://www.tiktok.com")
            self.assertEqual(len(snap["tabs"]), 2)
            tiktok_tab_id = snap["active_tab_id"]

            # Navigate to a subpage on TikTok, then go back to home tab.
            api.navigate(api._token, "https://www.tiktok.com/@vel/video/123", tiktok_tab_id)
            api.switch_tab(api._token, "home")

            # Clicking TikTok again must focus the existing tab and keep the subpage.
            mock_load.reset_mock()
            snap2 = api.open_or_focus_site(api._token, "https://m.tiktok.com")
            self.assertEqual(len(snap2["tabs"]), 2)
            self.assertEqual(snap2["active_tab_id"], tiktok_tab_id)
            mock_load.assert_called_once_with("https://www.tiktok.com/@vel/video/123")

    def test_tab_bar_flex_css_and_sidebar_handlers(self):
        chrome_js = Path(main.CHROME_JS_PATH).read_text(encoding="utf-8")
        self.assertIn("flex:1 1 auto; min-width:0; overflow-x:auto;", chrome_js)
        self.assertNotIn("max-width:360px;", chrome_js)
        self.assertIn("flex:1 1 auto; min-width:90px; max-width:200px;", chrome_js)
        self.assertNotIn("max-width:120px;", chrome_js)
        self.assertIn(".tab-title { flex:1; min-width:0; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }", chrome_js)
        self.assertNotIn("max-width:76px;", chrome_js)
        self.assertIn(".tab-x { flex-shrink:0;", chrome_js)
        self.assertIn("api.open_or_focus_site('https://www.tiktok.com')", chrome_js)
        self.assertIn("api.open_or_focus_site('https://www.instagram.com')", chrome_js)
        self.assertIn("api.open_or_focus_site('https://x.com')", chrome_js)
        self.assertIn("api.open_or_focus_site('https://www.youtube.com')", chrome_js)


if __name__ == "__main__":
    unittest.main()
