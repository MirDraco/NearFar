"""Native Windows notification icon with its own message-pump thread.

The callback receives action strings on the tray thread. Consumers MUST marshal
those actions to their UI thread (the Tk UI uses a Queue drained by root.after).
No Tk objects or display APIs are accessed here.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes as w
import os
import threading
import uuid
from typing import Any

from i18n import system_language
from i18n_copy import text


WM_APP = 0x8000
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_COMMAND = 0x0111
WM_NULL = 0x0000
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_CONTEXTMENU = 0x007B
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 1, 2, 4


class GUID(ctypes.Structure):
    _fields_ = [("Data1", w.DWORD), ("Data2", w.WORD), ("Data3", w.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", w.DWORD), ("hWnd", w.HWND), ("uID", w.UINT),
                ("uFlags", w.UINT), ("uCallbackMessage", w.UINT),
                ("hIcon", w.HICON), ("szTip", w.WCHAR * 128),
                ("dwState", w.DWORD), ("dwStateMask", w.DWORD),
                ("szInfo", w.WCHAR * 256), ("uVersion", w.UINT),
                ("szInfoTitle", w.WCHAR * 64), ("dwInfoFlags", w.DWORD),
                ("guidItem", GUID), ("hBalloonIcon", w.HICON)]


class NativeTray:
    callback_message = WM_APP + 41
    update_message = WM_APP + 42
    info_message = WM_APP + 43
    _commands = {101: "open", 102: "home", 103: "remote", 104: "recover", 105: "quit"}

    def __init__(self, callback, icon_path=None):
        self.callback = callback
        self.icon_path = str(icon_path) if icon_path else None
        self.error = None
        self.hwnd = None
        self._healthy = False
        self._thread = None
        self._ready = threading.Event()
        self._stop_requested = threading.Event()
        self._lock = threading.Lock()
        self._status: dict[str, Any] = {"selected_mode": None, "busy": False,
                                       "pending": False, "home_saved": False, "remote_ready": False,
                                       "language": system_language()}
        self._class_name = "NearFarTray_" + uuid.uuid4().hex
        self._wndproc_ref = None  # Retained until after DestroyWindow/UnregisterClass.
        self._icon = None
        self._owns_icon = False
        self._added = False
        self._info = ""

    @property
    def healthy(self):
        return bool(self._healthy and self.thread_alive and self.hwnd)

    @property
    def thread_alive(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        if self.thread_alive:
            return self.healthy
        if os.name != "nt":
            self.error = "Windows 트레이는 Windows에서만 사용할 수 있습니다."
            return False
        self._ready.clear()
        self._stop_requested.clear()
        self._thread = threading.Thread(target=self._run, name="NearFar-Tray", daemon=True)
        self._thread.start()
        if not self._ready.wait(3):
            self.error = "트레이 초기화 시간이 초과되었습니다."
            self.stop()
        return self.healthy

    def update(self, *, selected_mode=None, busy=False, pending=False, home_saved=False, language=None, remote_ready=False):
        with self._lock:
            self._status = dict(selected_mode=selected_mode, busy=bool(busy),
                                pending=bool(pending), home_saved=bool(home_saved), remote_ready=bool(remote_ready),
                                language=language or self._status["language"])
        if self.hwnd:
            self._user32.PostMessageW(self.hwnd, self.update_message, 0, 0)

    def show_info(self, message):
        self._info = message
        if self.hwnd:
            self._user32.PostMessageW(self.hwnd, self.info_message, 0, 0)

    def stop(self):
        self._stop_requested.set()
        if self.hwnd:
            self._user32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
        thread = self._thread
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(3)
        self._healthy = False

    def _load_api(self):
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._wndproc_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

        class WNDCLASSW(ctypes.Structure):
            _fields_ = [("style", w.UINT), ("lpfnWndProc", self._wndproc_type),
                        ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                        ("hInstance", w.HINSTANCE), ("hIcon", w.HICON),
                        ("hCursor", w.HANDLE), ("hbrBackground", w.HBRUSH),
                        ("lpszMenuName", w.LPCWSTR), ("lpszClassName", w.LPCWSTR)]
        self._wndclass_type = WNDCLASSW
        signatures = {
            "RegisterClassW": ([ctypes.POINTER(WNDCLASSW)], w.WORD),
            "UnregisterClassW": ([w.LPCWSTR, w.HINSTANCE], w.BOOL),
            "CreateWindowExW": ([w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD,
                                  ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                  w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID], w.HWND),
            "DefWindowProcW": ([w.HWND, w.UINT, w.WPARAM, w.LPARAM], ctypes.c_ssize_t),
            "DestroyWindow": ([w.HWND], w.BOOL),
            "IsWindow": ([w.HWND], w.BOOL),
            "PostMessageW": ([w.HWND, w.UINT, w.WPARAM, w.LPARAM], w.BOOL),
            "PostQuitMessage": ([ctypes.c_int], None),
            "GetMessageW": ([ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT], ctypes.c_int),
            "TranslateMessage": ([ctypes.POINTER(w.MSG)], w.BOOL),
            "DispatchMessageW": ([ctypes.POINTER(w.MSG)], ctypes.c_ssize_t),
            "RegisterWindowMessageW": ([w.LPCWSTR], w.UINT),
            "LoadImageW": ([w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT], w.HANDLE),
            "LoadIconW": ([w.HINSTANCE, ctypes.c_void_p], w.HICON),
            "CreateIcon": ([w.HINSTANCE, ctypes.c_int, ctypes.c_int, ctypes.c_ubyte,
                            ctypes.c_ubyte, ctypes.c_void_p, ctypes.c_void_p], w.HICON),
            "DestroyIcon": ([w.HICON], w.BOOL),
            "CreatePopupMenu": ([], w.HMENU),
            "AppendMenuW": ([w.HMENU, w.UINT, ctypes.c_size_t, w.LPCWSTR], w.BOOL),
            "DestroyMenu": ([w.HMENU], w.BOOL),
            "GetCursorPos": ([ctypes.POINTER(w.POINT)], w.BOOL),
            "SetForegroundWindow": ([w.HWND], w.BOOL),
            "TrackPopupMenu": ([w.HMENU, w.UINT, ctypes.c_int, ctypes.c_int,
                                 ctypes.c_int, w.HWND, ctypes.c_void_p], w.UINT),
        }
        for name, (args, result) in signatures.items():
            fn = getattr(self._user32, name)
            fn.argtypes, fn.restype = args, result
        self._shell32.Shell_NotifyIconW.argtypes = [w.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
        self._shell32.Shell_NotifyIconW.restype = w.BOOL
        self._kernel32.GetModuleHandleW.argtypes = [w.LPCWSTR]
        self._kernel32.GetModuleHandleW.restype = w.HMODULE

    def _make_icon(self):
        if self.icon_path:
            self._icon = self._user32.LoadImageW(None, self.icon_path, 1, 32, 32, 0x10)
            self._owns_icon = bool(self._icon)
        if not self._icon:
            # A mint monitor glyph on navy, generated entirely with stdlib.
            pixels = bytearray()
            for y in range(32):
                for x in range(32):
                    mint = ((4 <= x <= 27 and y in (6, 7, 21, 22)) or
                            (6 <= y <= 22 and x in (4, 5, 26, 27)) or
                            (14 <= x <= 17 and 23 <= y <= 26) or
                            (10 <= x <= 21 and y in (27, 28)))
                    r, g, b = (116, 227, 194) if mint else (14, 23, 38)
                    pixels.extend((b, g, r, 255))
            mask = ctypes.create_string_buffer(bytes(128))
            image = ctypes.create_string_buffer(bytes(pixels))
            self._icon = self._user32.CreateIcon(self._instance, 32, 32, 1, 32, mask, image)
            self._owns_icon = bool(self._icon)
        if not self._icon:
            self._icon = self._user32.LoadIconW(None, ctypes.c_void_p(32512))
        if not self._icon:
            raise ctypes.WinError(ctypes.get_last_error())

    def _notify(self, operation, info=""):
        data = NOTIFYICONDATAW()
        data.cbSize = ctypes.sizeof(data)
        data.hWnd = self.hwnd
        data.uID = 1
        data.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        data.uCallbackMessage = self.callback_message
        data.hIcon = self._icon
        with self._lock:
            status = dict(self._status)
        lang = status["language"]
        mode = status["selected_mode"]
        suffix = "pending_suffix" if status["pending"] else "busy_suffix" if status["busy"] else None
        data.szTip = text(lang, "tray_tip", mode=text(lang, mode if mode in ("home", "remote") else "none"),
                          suffix=text(lang, suffix) if suffix else "")[:127]
        if info:
            data.uFlags |= 0x10  # NIF_INFO
            data.szInfoTitle, data.szInfo = "NearFar", info[:255]
        result = bool(self._shell32.Shell_NotifyIconW(operation, ctypes.byref(data)))
        if operation == NIM_ADD:
            self._added = result
        elif operation == NIM_DELETE:
            self._added = False
        return result

    def _emit(self, action):
        try:
            self.callback(action)
        except Exception as exc:
            self.error = "트레이 동작 전달 실패: " + str(exc)

    def _menu(self):
        menu = self._user32.CreatePopupMenu()
        if not menu:
            self.error = "트레이 메뉴를 만들지 못했습니다."
            return
        try:
            with self._lock:
                status = dict(self._status)
            blocked = status["busy"] or status["pending"]
            remote_check = not blocked and not status["remote_ready"]
            remote_label = "tray_remote_check" if remote_check else "tray_remote"
            entries = [(101, "open", False), (0, None, False),
                       (102, "tray_home", blocked), (103, remote_label, blocked),
                       (104, "recover", blocked or not status["home_saved"]),
                       (0, None, False), (105, "quit", False)]
            for command, key, disabled in entries:
                flags = 0x800 if command == 0 else 0x3 if disabled else 0
                if (command == 102 and status["selected_mode"] == "home") or (
                        command == 103 and status["selected_mode"] == "remote"):
                    flags |= 0x8
                self._user32.AppendMenuW(menu, flags, command, text(status["language"], key) if key else "")
            point = w.POINT()
            self._user32.GetCursorPos(ctypes.byref(point))
            self._user32.SetForegroundWindow(self.hwnd)
            selected = self._user32.TrackPopupMenu(menu, 0x100 | 0x2,
                                                   point.x, point.y, 0, self.hwnd, None)
            self._user32.PostMessageW(self.hwnd, WM_NULL, 0, 0)
            if selected in self._commands:
                # Bind intent to the menu the user saw, not a newer readiness value.
                self._emit("remote_status" if selected == 103 and remote_check else self._commands[selected])
        finally:
            self._user32.DestroyMenu(menu)

    def _window_proc(self, hwnd, message, wparam, lparam):
        try:
            if message == self.callback_message:
                event = lparam & 0xFFFF
                if event in (WM_LBUTTONUP, WM_LBUTTONDBLCLK, 0x400, 0x401):
                    self._emit("open")
                elif event in (WM_RBUTTONUP, WM_CONTEXTMENU):
                    self._menu()
                return 0
            if message == self.update_message:
                self._healthy = self._notify(NIM_MODIFY)
                return 0
            if message == self.info_message:
                self._notify(NIM_MODIFY, self._info)
                return 0
            if message == self._taskbar_created:
                # ADD can report failure when an icon already exists (for
                # example a duplicated broadcast). MODIFY verifies it then.
                self._healthy = self._notify(NIM_ADD) or self._notify(NIM_MODIFY)
                self._added = self._healthy
                return 0
            if message == WM_COMMAND:
                action = self._commands.get(wparam & 0xFFFF)
                if action:
                    self._emit(action)
                return 0
            if message == WM_CLOSE:
                if self._added:
                    self._notify(NIM_DELETE)
                self._healthy = False
                self._user32.DestroyWindow(hwnd)
                return 0
            if message == WM_DESTROY:
                self._user32.PostQuitMessage(0)
                return 0
        except Exception as exc:
            self.error = "트레이 오류: " + str(exc)
            self._healthy = False
        return self._user32.DefWindowProcW(hwnd, message, wparam, lparam)

    def _run(self):
        registered = False
        try:
            self._load_api()
            self._instance = self._kernel32.GetModuleHandleW(None)
            self._taskbar_created = self._user32.RegisterWindowMessageW("TaskbarCreated")
            self._wndproc_ref = self._wndproc_type(self._window_proc)
            window_class = self._wndclass_type()
            window_class.lpfnWndProc = self._wndproc_ref
            window_class.hInstance = self._instance
            window_class.lpszClassName = self._class_name
            if not self._user32.RegisterClassW(ctypes.byref(window_class)):
                raise ctypes.WinError(ctypes.get_last_error())
            registered = True
            # A hidden top-level window receives Explorer restart broadcasts.
            self.hwnd = self._user32.CreateWindowExW(0, self._class_name, "NearFar Tray",
                                                     0, 0, 0, 0, 0, None, None, self._instance, None)
            if not self.hwnd:
                raise ctypes.WinError(ctypes.get_last_error())
            self._make_icon()
            if not self._notify(NIM_ADD):
                raise OSError("Windows 알림 영역에 아이콘을 등록하지 못했습니다.")
            self._healthy = True
            self._ready.set()
            if self._stop_requested.is_set():
                self._user32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
            msg = w.MSG()
            while True:
                result = self._user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if result == -1:
                    raise ctypes.WinError(ctypes.get_last_error())
                if result == 0:
                    break
                self._user32.TranslateMessage(ctypes.byref(msg))
                self._user32.DispatchMessageW(ctypes.byref(msg))
        except Exception as exc:
            self.error = str(exc)
        finally:
            self._healthy = False
            if self.hwnd:
                if self._added:
                    self._notify(NIM_DELETE)
                if self._user32.IsWindow(self.hwnd):
                    self._user32.DestroyWindow(self.hwnd)
                self.hwnd = None
            if self._owns_icon and self._icon:
                self._user32.DestroyIcon(self._icon)
            self._icon = None
            if registered:
                self._user32.UnregisterClassW(self._class_name, self._instance)
            self._wndproc_ref = None
            self._ready.set()
