"""UI tests use only a local fake facade; never touch display APIs/configuration."""
from __future__ import annotations

import gc
import os
import threading
import time
import tkinter as tk
import unittest
from unittest.mock import patch
from typing import Any


class FakeController:
    def __init__(self):
        self.calls = []
        self.state = {
            "selected_mode": "home", "actual": {
                "mode": "home", "outputs": [
                    {"name": "LG", "kind": "physical", "primary": True,
                     "width": 1920, "height": 1080, "x": 0, "y": 0,
                     "rotation_degrees": 0, "hz": 144},
                    {"name": "HG", "kind": "physical", "primary": False,
                     "width": 1080, "height": 1920, "x": -1080, "y": -1289,
                     "rotation_degrees": 90, "hz": 60},
                ], "connected_physical_count": 2, "vdd_available": True},
            "busy": False, "pending": False, "seconds_left": 0,
            "guard_enabled": False, "guard_state": "disabled", "error": None,
            "message": "현재 OS 출력 상태를 읽었습니다.",
            "home_saved": True, "remote_saved": True, "startup_enabled": False,
            "remote_ready": True, "remote_error": None,
        }

    def view(self):
        return dict(self.state)

    def _record(self, action, *args):
        self.calls.append((action, args, threading.get_ident()))
        return self.view()

    def switch(self, mode):
        self._record("switch", mode)
        self.state.update(pending=True, seconds_left=30, message="화면을 확인하고 확정하세요.")
        return self.view()

    def confirm(self):
        self._record("confirm")
        self.state.update(pending=False, seconds_left=0)
        return self.view()

    def cancel(self):
        self._record("cancel")
        self.state.update(pending=False, seconds_left=0)
        return self.view()

    def save_current(self):
        return self._record("save_current")

    def recover_home(self):
        self._record("recover_home")
        self.state.update(pending=True, seconds_left=30)
        return self.view()

    def set_guard(self, value):
        self.state["guard_enabled"] = value
        return self._record("set_guard", value)

    def set_startup(self, value):
        self.state["startup_enabled"] = value
        return self._record("set_startup", value)

    def open_logs(self):
        return self._record("open_logs")

    def open_display_settings(self):
        return self._record("open_display_settings")

    def close(self):
        return self._record("close")


class FakeTray:
    def __init__(self, callback, icon_path=None):
        self.callback = callback
        self.healthy = True
        self.stopped = False
        self.status = None
        self.info = []

    def start(self) -> bool:
        return True

    def update(self, **status):
        self.status = status

    def show_info(self, message):
        self.info.append(message)

    def stop(self):
        self.stopped = True
        self.healthy = False


class UITests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch('i18n.system_language', return_value='ko'))
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.attributes('-alpha', 0)
        self.enterContext(patch.object(self.root, 'lift'))
        self.enterContext(patch.object(self.root, 'focus_force'))
        self.open_browser = self.enterContext(patch('webbrowser.open', return_value=True))
        self.controller: Any = FakeController()
        self.app: Any = None

    def tearDown(self):
        if self.app is not None:
            self.app.destroy()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        # Collect dead Tk variables here; a later test's worker thread would block on them.
        self.app = self.root = None
        gc.collect()

    def make_app(self, **kwargs):
        from ui import DisplaySwitchUI
        self.app = DisplaySwitchUI(self.root, self.controller,
                                   tray_factory=FakeTray, **kwargs)
        self.root.update()
        return self.app

    def pump_until(self, predicate, timeout=2):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.root.update()
            if predicate():
                return
            time.sleep(.01)
        self.fail("UI worker did not finish in time")

    def test_language_menu_updates_visible_copy_and_persists_without_switching_displays(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from i18n import LanguagePreference
        with TemporaryDirectory() as temp:
            self.controller.data_dir = Path(temp)
            app = self.make_app()
            self.assertEqual(self.root.title(), 'NearFar')
            menu = app.language_menu
            menu.invoke('English')
            self.assertEqual(app.home_button.cget('text'), '✓ Local')
            self.assertEqual(app.home_caption.cget('text'), 'Monitors: 2')
            self.assertEqual(app.remote_caption.cget('text'), 'Virtual display only')
            self.assertEqual(app.more_menu.entrycget(0, 'label'), 'Display settings')
            self.assertEqual(app.privacy_var.get(), '')
            self.assertIn('Primary', self.map_text())
            self.assertEqual(app.tray.status['language'], 'en')
            self.assertEqual(LanguagePreference(Path(temp)).choice, 'en')
            self.controller.state.update(pending=True, seconds_left=17, guard_state='선택한 모드 유지 중',
                                         message='화면이 보이면 유지해 주세요. 확인하지 않으면 자동 복구돼요.')
            app.render(self.controller.view())
            self.assertIn('17', app.countdown_var.get())
            self.assertNotRegex(app.countdown_var.get() + app.message_var.get(), '[가-힣]')
            menu.invoke('한국어')
            self.assertIn('17초', app.countdown_var.get())
            self.assertIn('로컬', app.home_button.cget('text'))
            self.assertEqual(app.tray.status['language'], 'ko')
            self.assertEqual(self.controller.calls, [])
            self.assertTrue(self.controller.state['pending'])

    def test_immediate_quit_does_not_leave_orphaned_tcl_callbacks(self):
        app = self.make_app(start_hidden=True)
        app.show_window()
        app.show_window()
        app.destroy()
        self.assertFalse(self.root.tk.call('after', 'info'))

    def test_missing_layouts_and_driver_are_shown_under_each_mode(self):
        app = self.make_app(start_hidden=True)
        self.controller.state.update(home_saved=False, remote_saved=False)
        app.render(self.controller.view())
        self.assertEqual(app.home_caption.cget('text'), '저장된 배치가 없습니다')
        self.assertEqual(app.remote_caption.cget('text'), '저장된 배치가 없습니다')
        self.controller.state['actual']['vdd_available'] = False
        app.render(self.controller.view())
        self.assertEqual(app.message_var.get(), '가상 디스플레이 드라이버를 찾을 수 없습니다')
        self.assertEqual(app.remote_button.cget('state'), 'disabled')
        self.assertFalse(app.tray.status['remote_ready'])
        app._tray_action('remote')
        self.assertEqual(self.controller.calls, [])

    def test_unready_remote_click_explains_reason_without_switching(self):
        self.controller.state.update(remote_ready=False, remote_error=None)
        app = self.make_app()
        app.language_menu.invoke('English')
        app.remote_button.invoke()
        self.assertIn('check again automatically', app.message_var.get())
        self.assertIn('No displays changed', app.message_var.get())
        self.assertFalse(app.working)
        self.assertEqual(self.controller.calls, [])

    def map_text(self):
        canvas = self.app.map
        return "\n".join(canvas.itemcget(i, "text") for i in canvas.find_all() if canvas.type(i) == "text")

    def assert_fits(self, *widgets):
        """Every widget is mapped, unclipped and inside the window."""
        root = self.root
        for widget in widgets:
            with self.subTest(widget=str(widget)):
                self.assertTrue(widget.winfo_ismapped())
                self.assertGreaterEqual(widget.winfo_height(), widget.winfo_reqheight())
                self.assertGreaterEqual(widget.winfo_width(), widget.winfo_reqwidth())
                self.assertLessEqual(widget.winfo_rooty() + widget.winfo_height(), root.winfo_rooty() + root.winfo_height())
                self.assertLessEqual(widget.winfo_rootx() + widget.winfo_width(), root.winfo_rootx() + root.winfo_width())

    def controls(self):
        app = self.app
        return (app.home_button, app.remote_button, app.more_button, app.home_caption, app.remote_caption,
                app.guard_check, app.startup_check, app.save_button, app.recover_button)

    def driver_button(self):
        found: list[Any] = []
        stack: list[Any] = [self.root]
        while stack:
            widget = stack.pop()
            stack.extend(widget.winfo_children())
            if widget.winfo_name() == 'get_driver':
                found.append(widget)
        self.assertEqual(len(found), 1, 'official driver button missing')
        return found[0]

    def test_missing_driver_button_opens_only_official_page_on_click(self):
        self.controller.state['actual']['vdd_available'] = False
        app = self.make_app()
        button = self.driver_button()
        self.assertTrue(button.winfo_ismapped())
        self.assertEqual(button.cget('text'), '드라이버 받기')
        self.open_browser.assert_not_called()
        button.invoke()
        self.open_browser.assert_called_once_with(
            'https://github.com/VirtualDrivers/Virtual-Display-Driver/releases/tag/26.12.3')
        self.assertFalse(app.working)
        self.assertEqual(self.controller.calls, [])

    def test_browser_failure_shows_localized_address_without_switching(self):
        from ui import OFFICIAL_DRIVER_URL
        self.controller.state['actual']['vdd_available'] = False
        app = self.make_app()
        for outcome in (False, OSError('no browser')):
            for language, expected in (('한국어', '브라우저'), ('English', 'browser')):
                with self.subTest(outcome=outcome, language=language):
                    app.language_menu.invoke(language)
                    app.remote_button.invoke()
                    with patch('webbrowser.open', side_effect=[outcome]):
                        self.driver_button().invoke()
                    app._refresh()  # The message must survive the 100 ms status poll.
                    self.assertIn(OFFICIAL_DRIVER_URL, app.message_var.get())
                    self.assertIn(expected, app.message_var.get())
                    self.assertEqual(app.message_label.cget('fg'), app.colors['error'])
                    self.assertTrue(self.driver_button().winfo_manager())
        self.driver_button().invoke()
        self.assertNotIn(OFFICIAL_DRIVER_URL, app.message_var.get())
        self.assertEqual(self.controller.calls, [])

    def test_every_state_fits_minimum_window_at_all_scales_and_languages(self):
        import ui
        long_error = '3초 내에 Windows 출력이 요청한 배치와 일치하는지 확인하지 못했습니다.'
        for dpi in (96, 120, 144, 192):
            for language in ('한국어', 'English'):
                for state in ('normal', 'driver', 'pending', 'quit', 'failed'):
                    with self.subTest(dpi=dpi, language=language, state=state), \
                         patch.object(ui.DisplaySwitchUI, '_window_dpi', return_value=dpi):
                        self.controller = FakeController()
                        root, self.root = self.root, tk.Tk()
                        self.root.attributes('-alpha', 0)
                        self.root.maxsize(4000, 4000)  # Simulated scaling must not depend on this PC's screen.
                        try:
                            app = self.make_app()
                            app.language_menu.invoke(language)
                            self.root.geometry('x'.join(str(app.px(v)) for v in ui.MINIMUM))
                            extra = ()
                            if state == 'driver':
                                self.controller.state['actual']['vdd_available'] = False
                                extra = (app.message_label, app.driver_button)
                            if state in ('pending', 'quit'):
                                self.controller.state.update(pending=True, seconds_left=29)
                                extra = (app.confirm_button, app.cancel_button)
                            if state == 'failed':
                                app._local_error = ('switch_failed', long_error)
                                extra = (app.message_label,)
                            app._refresh()
                            if state == 'quit':
                                app.request_quit()
                                extra += (app.quit_label, app.quit_restore_button)
                            for _ in range(3):
                                self.root.update()
                            self.assert_fits(*self.controls(), *extra)
                            self.assertGreaterEqual(app.map.winfo_height(), app.px(80))
                        finally:
                            self.app.destroy()
                            self.root.destroy()
                            self.app, self.root = None, root

    def test_driver_button_only_appears_while_driver_is_missing(self):
        app = self.make_app()
        button = self.driver_button()
        self.assertFalse(button.winfo_manager())
        for available in (True, None):
            with self.subTest(available=available):
                self.controller.state['actual']['vdd_available'] = False
                app._refresh()
                self.assertTrue(button.winfo_manager())
                self.controller.state['actual']['vdd_available'] = available
                app._refresh()
                self.assertFalse(button.winfo_manager())

    def test_tray_status_offers_driver_until_it_appears_without_switching(self):
        self.controller.state['actual']['vdd_available'] = False
        self.controller.state['remote_ready'] = False
        app = self.make_app(start_hidden=True)
        app.tray.callback('remote_status')
        self.pump_until(lambda: self.root.state() == 'normal')
        self.root.update()
        button = self.driver_button()
        self.assertTrue(button.winfo_ismapped())
        app.language_menu.invoke('English')
        self.assertEqual(button.cget('text'), 'Get the driver')
        self.assertTrue(button.winfo_manager())
        self.open_browser.return_value = False
        button.invoke()  # A stale browser error must also clear on recovery.
        self.controller.state['actual']['vdd_available'] = True
        self.controller.state['remote_ready'] = True
        self.pump_until(lambda: not button.winfo_manager())
        self.assertIn('The remote layout is ready', app.message_var.get())
        self.assertEqual(self.controller.calls, [])

    def test_unready_tray_remote_opens_window_with_localized_validation_reason(self):
        self.controller.state.update(remote_ready=False, remote_error='route temporarily unavailable')
        app = self.make_app(start_hidden=True)
        self.assertEqual(self.root.state(), 'withdrawn')
        app.tray.callback('remote_status')
        self.pump_until(lambda: self.root.state() == 'normal')
        self.assertIn('원격 배치', app.message_var.get())
        self.assertIn('route temporarily unavailable', app.message_var.get())
        self.assertIn('다시 확인', app.message_var.get())
        self.assertFalse(app.working)
        self.assertEqual(self.controller.calls, [])

    def test_open_tray_readiness_item_never_switches_if_vdd_recovers_before_click(self):
        app = self.make_app(start_hidden=True)
        app.tray.callback('remote_status')
        self.pump_until(lambda: self.root.state() == 'normal')
        self.assertIn('원격 배치가 준비되었습니다', app.message_var.get())
        self.assertFalse(app.working)
        self.assertEqual(self.controller.calls, [])

    def test_hidden_window_and_tray_update_when_background_readiness_recovers(self):
        from controller import Controller
        from test_controller import Clock, ReadinessBackend
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            backend, clock = ReadinessBackend(), Clock()
            self.controller = Controller(backend, folder, monotonic=clock)
            app = self.make_app(start_hidden=True)
            try:
                self.assertFalse(app.tray.status['remote_ready'])
                app.tray.callback('remote_status')
                self.pump_until(lambda: app._remote_feedback)
                app.on_window_close()
                self.assertIn('드라이버를 찾을 수 없습니다', app.message_var.get())

                backend.available = True
                clock.now += 10
                self.pump_until(lambda: app.tray.status['remote_ready'])
                self.assertIn('원격 배치가 준비되었습니다', app.message_var.get())
                self.assertEqual(app.remote_button.cget('state'), 'normal')
                self.assertEqual(self.root.state(), 'withdrawn')
                self.assertEqual(backend.applied, [])
            finally:
                app.destroy()

    def test_normal_local_mode_shows_outputs_without_a_warning(self):
        app = self.make_app()
        self.assertEqual(app.home_button.cget("text"), "✓ 로컬")
        self.assertEqual(app.home_button.cget("ring"), app.colors["accent"])
        self.assertEqual(app.remote_button.cget("ring"), app.colors["border"])
        for value in ("LG", "144", "HG", "주 화면"):
            self.assertIn(value, self.map_text())
        self.assertIn("(-1080, -1289)", app._monitor_tip(app._outputs()[1]))
        self.assertEqual((app.privacy_var.get(), app.message_var.get()), ("", ""))
        self.assertFalse(app.notice.winfo_manager())
        self.assertEqual(self.controller.calls, [])

    def test_output_warning_only_appears_for_a_real_mismatch(self):
        app = self.make_app()
        lg, hg = self.controller.state["actual"]["outputs"]
        vdd = {"name": "VDD", "kind": "mttvdd", "primary": True, "width": 1920, "height": 1080,
               "x": 0, "y": 0, "rotation_degrees": 0, "hz": 60}
        cases = (
            ("home", "home", [lg, hg], False, ""),
            (None, "home", [lg, hg], False, ""),
            ("remote", "remote", [vdd], False, ""),
            ("home", "remote", [vdd], True, ""),  # Waiting for Keep: selection changes afterwards.
            ("remote", "home", [lg, hg], False, "모니터 화면이 아직 켜져 있습니다"),
            ("remote", "mixed", [lg, vdd], False, "모니터 화면이 아직 켜져 있습니다"),
            ("home", "remote", [vdd], False, "선택한 모드와 실제 화면 구성이 다릅니다"),
            ("home", "mixed", [lg, vdd], False, "선택한 모드와 실제 화면 구성이 다릅니다"),
        )
        for selected, mode, outputs, pending, expected in cases:
            with self.subTest(selected=selected, mode=mode, pending=pending):
                self.controller.state.update(selected_mode=selected, pending=pending)
                self.controller.state["actual"].update(mode=mode, outputs=outputs)
                app.render(self.controller.view())
                self.assertEqual(app.privacy_var.get(), expected)
                if "아직 켜져" in expected:
                    self.assertEqual(app.privacy_label.cget("fg"), app.colors["error"])

    def test_remote_click_runs_worker_and_shows_confirmation(self):
        app = self.make_app()
        main_thread = threading.get_ident()
        app.remote_button.invoke()
        self.pump_until(lambda: bool(self.controller.calls))
        self.pump_until(lambda: app.pending_frame.winfo_manager() != "")
        self.assertEqual(self.controller.calls[0][:2], ("switch", ("remote",)))
        self.assertNotEqual(self.controller.calls[0][2], main_thread)
        self.assertIn("30", app.countdown_var.get())
        app.confirm_button.invoke()
        self.pump_until(lambda: not app.working)
        self.assertEqual(self.controller.calls[-1][0], "confirm")
        self.assertFalse(self.controller.state["pending"])
        app.home_button.invoke()
        self.pump_until(lambda: self.controller.state["pending"])
        self.pump_until(lambda: not app.working)
        app.cancel_button.invoke()
        self.pump_until(lambda: not self.controller.state["pending"])
        self.assertEqual(self.controller.calls[-1][0], "cancel")
        self.assertNotEqual(self.controller.calls[-1][2], main_thread)


    def test_utilities_guard_and_startup_are_explicit(self):
        app = self.make_app()
        self.assertFalse(app.startup_var.get())
        self.assertFalse(any(call[0] == "set_startup" for call in self.controller.calls))
        app.guard_check.invoke()
        self.pump_until(lambda: not app.working)
        self.assertEqual(self.controller.calls[-1][:2], ("set_guard", (True,)))
        app.startup_check.invoke()
        self.pump_until(lambda: not app.working)
        self.assertEqual(self.controller.calls[-1][:2], ("set_startup", (True,)))
        app.more_menu.invoke(1)
        app.more_menu.invoke(0)
        app.save_button.invoke()
        self.pump_until(lambda: not app.working)
        app.recover_button.invoke()
        self.pump_until(lambda: not app.working)
        names = [call[0] for call in self.controller.calls]
        self.assertIn("open_logs", names)
        self.assertIn("open_display_settings", names)
        self.assertIn("save_current", names)
        self.assertIn("recover_home", names)
        for call in self.controller.calls:
            if call[0] in ("save_current", "recover_home"):
                self.assertNotEqual(call[2], threading.get_ident())


    def test_tray_callback_is_queued_and_close_only_hides_with_healthy_tray(self):
        app = self.make_app()
        callback_thread = threading.Thread(target=lambda: app.tray.callback("open"))
        callback_thread.start()
        callback_thread.join()
        self.pump_until(lambda: self.root.state() == "normal")
        app.on_window_close()
        self.assertEqual(self.root.state(), "withdrawn")
        self.assertFalse(self.controller.calls)
        app.tray.healthy = False
        app.on_window_close()
        self.assertEqual(self.controller.calls[-1][0], "close")
        self.assertTrue(app.tray.stopped)

    def test_pending_quit_warns_then_rolls_back_before_controller_close(self):
        app = self.make_app()
        self.controller.state.update(pending=True, seconds_left=20)
        app.render(self.controller.view())
        app.request_quit()
        self.assertTrue(app.quit_frame.winfo_manager())
        self.assertFalse(self.controller.calls)
        app.quit_restore_button.invoke()
        self.pump_until(lambda: any(c[0] == "close" for c in self.controller.calls))
        self.assertEqual([c[0] for c in self.controller.calls], ["cancel", "close"])
        self.assertTrue(app.tray.stopped)


    def test_unknown_status_never_claims_physical_privacy(self):
        app = self.make_app()
        self.controller.state.update(actual=None, selected_mode="remote", error="조회 실패")
        app.render(self.controller.view())
        self.assertIn("확인할 수 없습니다", app.privacy_var.get())
        self.assertIn("조회 실패", app.message_var.get())
        self.assertEqual(app.save_button.cget("state"), "disabled")

    def test_failed_switch_keeps_ui_responsive_and_shows_error(self):
        app = self.make_app()
        def fail(mode):
            raise RuntimeError("VDD unavailable")
        self.controller.switch = fail
        app.remote_button.invoke()
        self.pump_until(lambda: not app.working)
        self.assertIn("VDD unavailable", app.message_var.get())
        self.assertEqual(app.remote_button.cget("state"), "normal")
        self.assertFalse(app.pending_frame.winfo_manager())

    def test_limitations_stay_available_in_tooltips_for_mouse_and_keyboard(self):
        app = self.make_app()
        for widget, phrases in ((app.guard_check, ("실행 중", "부팅", "저장된 선택")),
                                (app.remote_button, ("원격 앱", "모니터 전원")), (app.recover_button, ("30초",))):
            for event in ("<Enter>", "<FocusIn>"):
                with self.subTest(widget=str(widget), event=event):
                    target = getattr(widget, "button", widget)
                    target.event_generate(event)
                    shown = app.tooltip.window.winfo_children()[0].cget("text")
                    for phrase in phrases:
                        self.assertIn(phrase, shown)
                    app.tooltip.hide()

    def test_close_notice_is_shown_once_even_after_restart(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            self.controller.data_dir = Path(temp)
            app = self.make_app()
            app.on_window_close()
            app.show_window()
            app.on_window_close()
            self.assertEqual(app.tray.info, ["트레이에서 계속 실행됩니다"])
            app.destroy()
            self.root.destroy()
            self.root = tk.Tk()
            self.root.attributes("-alpha", 0)
            app = self.make_app()
            app.on_window_close()
            self.assertEqual(app.tray.info, [])

    def test_theme_and_scaling_changes_rebuild_without_losing_state(self):
        import theme
        app = self.make_app()
        self.controller.state.update(pending=True, seconds_left=12)
        app._refresh()
        for name, dpi in (("light", 144), ("dark", 96)):
            with patch("theme.system_colors", return_value=dict(theme.PALETTES[name])), \
                 patch.object(app, "_window_dpi", return_value=dpi):
                app._check_appearance()
                self.root.update()
                self.assertEqual(app.home_button.cget("bg"), theme.PALETTES[name]["bg"])  # Disabled while pending.
                self.assertIn("12", app.countdown_var.get())
                self.assertTrue(app.confirm_button.winfo_ismapped())
        self.assertEqual(self.controller.calls, [])

    def test_checkbox_mark_scales_with_the_window(self):
        import ui
        sizes = {}
        for dpi in (96, 192):
            with patch.object(ui.DisplaySwitchUI, '_window_dpi', return_value=dpi):
                app = self.make_app()
                sizes[dpi] = app.check_images[0].height()
                app.destroy()
                app.outer.destroy()
        self.assertEqual(sizes[192], 2 * sizes[96])

    def test_window_and_controls_fit_a_1080p_screen_at_200_percent(self):
        import ui
        with patch.object(ui.DisplaySwitchUI, '_window_dpi', return_value=192), \
             patch.object(self.root, 'winfo_screenheight', return_value=1080), \
             patch.object(self.root, 'winfo_screenwidth', return_value=1920):
            self.root.maxsize(1920, 1080)
            app = self.make_app()
            for language in ('한국어', 'English'):
                app.language_menu.invoke(language)
                for state in ('normal', 'driver', 'pending', 'quit'):
                    self.controller.state.update(pending=state in ('pending', 'quit'), seconds_left=29)
                    self.controller.state['actual']['vdd_available'] = state != 'driver'
                    app._refresh()
                    if state == 'quit':
                        app.request_quit()
                    for _ in range(3):
                        self.root.update()
                    with self.subTest(language=language, state=state):
                        self.assertLessEqual(self.root.winfo_height(), 1080 - app.px(80))
                        extra = (app.confirm_button, app.cancel_button) if state in ('pending', 'quit') else ()
                        self.assert_fits(*self.controls(), *extra)

    def test_status_polling_never_touches_an_unchanged_menu(self):
        # Windows rebuilds an open menu on every entryconfigure, which flickers and drops clicks.
        app = self.make_app()
        app._refresh()
        with patch.object(app.more_menu, 'entryconfigure', wraps=app.more_menu.entryconfigure) as more, \
             patch.object(app.language_menu, 'entryconfigure', wraps=app.language_menu.entryconfigure) as language:
            for _ in range(20):
                app._refresh()
            self.assertEqual((more.call_count, language.call_count), (0, 0))
            for busy, state in ((True, 'disabled'), (False, 'normal')):
                self.controller.state['busy'] = busy
                app._refresh()
                app._refresh()
                self.assertEqual([app.more_menu.entrycget(i, 'state') for i in (0, 1)], [state] * 2)
            self.assertEqual(more.call_count, 4)

    def test_more_button_has_no_tooltip_where_its_menu_opens(self):
        app = self.make_app()
        app.more_button.event_generate('<Enter>')
        self.assertIsNone(app.tooltip.window)

    def test_hidden_window_never_claims_that_no_display_is_active(self):
        self.make_app(start_hidden=True)
        self.assertNotIn("활성 화면", self.map_text())

    def test_color_and_font_values_only_live_in_theme(self):
        import re
        from pathlib import Path
        source = (Path(__file__).parents[1] / "ui.py").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{6}|Segoe|Malgun|맑은|Consolas", source), [])

    def test_worker_never_polls_blocking_controller_while_action_active(self):
        app = self.make_app()
        gate = threading.Event()
        original_view = self.controller.view
        main_thread = threading.get_ident()
        poll_threads = []
        def view():
            if not gate.is_set() and app.working:
                poll_threads.append(threading.get_ident())
            return original_view()
        def slow_switch(mode):
            gate.wait(1)
        self.controller.view = view
        self.controller.switch = slow_switch
        app.remote_button.invoke()
        try:
            for _ in range(15):
                self.root.update()
                time.sleep(.015)
            self.assertNotIn(main_thread, poll_threads)
        finally:
            gate.set()
            self.pump_until(lambda: not app.working)

    def test_guard_update_does_not_wait_on_controller_in_tk_thread(self):
        app = self.make_app()
        caller = threading.get_ident()
        threads = []
        original = self.controller.set_guard
        def set_guard(enabled):
            threads.append(threading.get_ident())
            return original(enabled)
        self.controller.set_guard = set_guard
        app.guard_check.invoke()
        self.pump_until(lambda: not app.working)
        self.assertTrue(threads)
        self.assertNotIn(caller, threads)

    def test_tray_failure_never_leaves_start_hidden_invisible(self):
        class BrokenTray(FakeTray):
            def start(self):
                self.healthy = False
                return False
        from ui import DisplaySwitchUI
        self.app = DisplaySwitchUI(self.root, self.controller, tray_factory=BrokenTray, start_hidden=True)
        self.root.update()
        self.assertEqual(self.root.state(), "normal")
        self.assertIn("트레이", self.app.message_var.get())

    def test_initial_status_failure_still_opens_recovery_ui(self):
        def fail_view():
            raise RuntimeError("desktop unavailable")
        self.controller.view = fail_view
        app = self.make_app()
        self.assertIn("desktop unavailable", app.message_var.get())
        self.assertIn("확인할 수 없습니다", app.privacy_var.get())

    def test_status_buttons_and_toggles_do_not_call_facade_during_worker(self):
        app = self.make_app()
        gate = threading.Event()
        def slow_switch(mode):
            gate.wait(1)
            return self.controller.view()
        self.controller.switch = slow_switch
        app.remote_button.invoke()
        try:
            app.startup_check.invoke()
            app.more_menu.invoke(0)
            app.more_menu.invoke(1)
            self.assertFalse(self.controller.calls)
        finally:
            gate.set()
            self.pump_until(lambda: not app.working)


    def test_transition_does_not_present_last_remote_snapshot_as_live_privacy(self):
        app = self.make_app()
        self.controller.state["actual"] = {"mode": "remote", "outputs": [
            {"name": "MttVDD", "kind": "mttvdd", "primary": True,
             "width": 1920, "height": 1080, "hz": 60}]}
        app.render(self.controller.view())
        app.working = True
        app.render(app._last_view)
        self.assertIn("직전", app.privacy_var.get())
        self.assertIn("전환 중", app.privacy_var.get())
        app.working = False

    def test_close_error_keeps_window_usable(self):
        app = self.make_app()
        def close_fails():
            raise RuntimeError("close failed")
        self.controller.close = close_fails
        app.request_quit()
        self.root.update()
        self.assertFalse(app._destroyed)
        self.assertIn("close failed", app.message_var.get())
        self.assertEqual(self.root.state(), "normal")

    def test_rollback_failure_does_not_close_or_lose_confirmation(self):
        app = self.make_app()
        self.controller.state.update(pending=True, seconds_left=15)
        app.render(self.controller.view())
        def cancel_fails():
            raise RuntimeError("rollback failed")
        self.controller.cancel = cancel_fails
        app.request_quit()
        app.quit_restore_button.invoke()
        self.pump_until(lambda: not app.working)
        self.assertFalse(app._destroyed)
        self.assertIn("rollback failed", app.message_var.get())
        self.assertTrue(app.pending_frame.winfo_manager())
        self.assertFalse(any(c[0] == "close" for c in self.controller.calls))

class UIEntrypointTests(unittest.TestCase):
    def test_run_ui_native_tray_on_ready_and_explicit_quit(self):
        from ui import run_ui
        controller = FakeController()
        ready = []
        errors = []
        def on_ready(root):
            try:
                ready.append(root.nearfar_app)
                self.assertTrue(root.nearfar_app.tray.healthy)
                path = os.environ.get("NEARFAR_UI_SCREENSHOT")
                if path:
                    root.geometry("820x760+80+80")
                    root.deiconify()
                    root.update_idletasks()
                    from PIL import ImageGrab
                    ImageGrab.grab(window=root.winfo_id()).save(path)
            except Exception as exc:
                errors.append(exc)
            finally:
                root.after(80, root.nearfar_app.request_quit)
        self.assertEqual(run_ui(controller, start_hidden=True, on_ready=on_ready), 0)
        self.assertEqual(len(ready), 1)
        self.assertEqual(errors, [])
        self.assertEqual([call[0] for call in controller.calls], ["close"])
        self.assertFalse(ready[0].tray.thread_alive)


class NativeTrayTests(unittest.TestCase):
    def test_native_remote_menu_can_open_readiness_feedback_when_idle(self):
        from tray import NativeTray
        from unittest.mock import Mock
        events = []
        tray = NativeTray(events.append)
        tray._user32 = Mock()
        tray._user32.TrackPopupMenu.return_value = 103
        tray.update(language='en', remote_ready=False)
        tray._menu()
        remote_flags, label = next((c.args[1], c.args[3]) for c in tray._user32.AppendMenuW.call_args_list
                                   if c.args[2] == 103)
        self.assertEqual(remote_flags & 0x3, 0)
        self.assertEqual(label, 'Use remotely (check readiness)')
        self.assertEqual(events, ['remote_status'])

    def test_native_tray_info_is_sent_only_for_the_requested_message(self):
        from tray import NativeTray
        from unittest.mock import Mock
        tray = NativeTray(lambda action: None)
        tray._user32, tray._shell32, tray.hwnd = Mock(), Mock(), 1
        tray._taskbar_created = 0xC000
        sent = []
        tray._shell32.Shell_NotifyIconW.side_effect = lambda op, p: sent.append(
            (op, bool(p._obj.uFlags & 0x10), p._obj.szInfo)) or True
        tray.show_info('hello')
        tray._user32.PostMessageW.assert_called_once_with(1, tray.info_message, 0, 0)
        tray._window_proc(1, tray.info_message, 0, 0)
        tray._window_proc(1, tray.update_message, 0, 0)
        self.assertEqual(sent, [(1, True, 'hello'), (1, False, '')])

    def test_native_tray_tip_and_menu_use_current_language(self):
        from tray import NativeTray
        from unittest.mock import Mock
        tray = NativeTray(lambda action: None)
        tray._user32 = Mock()
        tray._shell32 = Mock()
        tips = []
        tray._shell32.Shell_NotifyIconW.side_effect = lambda op, pointer: tips.append(pointer._obj.szTip) or True
        self.assertIn('language', tray._status, 'tray missing language setting')
        for language, expected, pending in [('ko', '원격으로 사용', '확인 대기'), ('en', 'Use remotely', 'Awaiting confirmation')]:
            tray.update(selected_mode='remote', pending=True, language=language)
            tray._notify(1)
            tray._menu()
            self.assertIn('NearFar', tips[-1])
            self.assertIn(pending, tips[-1])
            labels = [c.args[-1] for c in tray._user32.AppendMenuW.call_args_list]
            self.assertIn(expected, labels)
            tray._user32.reset_mock()

    @unittest.skipUnless(os.name == "nt", "Windows notification area")
    def test_native_icon_hidden_window_messages_and_cleanup(self):
        import ctypes
        from ctypes import wintypes
        from tray import NativeTray
        events = []
        tray = NativeTray(events.append)
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT,
                                       wintypes.WPARAM, wintypes.LPARAM]
        user32.PostMessageW.restype = wintypes.BOOL
        try:
            self.assertTrue(tray.start(), tray.error)
            self.assertTrue(tray.healthy)
            self.assertTrue(tray.hwnd)
            tray.update(selected_mode="remote", pending=True, busy=False, home_saved=True)
            user32.PostMessageW(tray.hwnd, tray.callback_message, 0, 0x0202)
            deadline = time.monotonic() + 2
            while not events and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertEqual(events, ["open"])
            user32.PostMessageW(tray.hwnd, WM_COMMAND := 0x0111, 102, 0)
            user32.PostMessageW(tray.hwnd, WM_COMMAND, 103, 0)
            user32.PostMessageW(tray.hwnd, WM_COMMAND, 104, 0)
            user32.PostMessageW(tray.hwnd, WM_COMMAND, 105, 0)
            deadline = time.monotonic() + 2
            while len(events) < 5 and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertEqual(events, ["open", "home", "remote", "recover", "quit"])
            user32.PostMessageW(tray.hwnd, tray._taskbar_created, 0, 0)
            time.sleep(.08)
            self.assertTrue(tray.healthy)
        finally:
            tray.stop()
        self.assertFalse(tray.healthy)
        self.assertFalse(tray.thread_alive)
        self.assertFalse(tray.hwnd)


if __name__ == "__main__":
    unittest.main()
