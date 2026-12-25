"""NearFar Tk window. The controller is injected; this module never imports a backend."""
from __future__ import annotations

import ctypes
import json
import queue
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import font as tkfont
from typing import Any

import theme
from i18n import LanguagePreference, controller_text
from i18n_copy import text
from monitor_map import fit


MODES = ("home", "remote", "mixed", "unknown")
OFFICIAL_DRIVER_URL = "https://github.com/VirtualDrivers/Virtual-Display-Driver/releases/tag/26.12.3"
WINDOW, MINIMUM = (520, 600), (440, 560)
MESSAGE_SECONDS = 8
REFRESH_DROP_STATE = "주사율 변경 감지"  # Controller state that needs the user's decision.
XS, S, M, L, XL = theme.SPACE


class BorderedButton(tk.Frame):
    """tk.Button ignores its highlight color on Windows, so a frame draws the border."""
    def __init__(self, parent, colors, border, name, **options):
        super().__init__(parent, name=name, bg=colors["border"], bd=0)
        self._colors, self._ring, self._focused = colors, colors["border"], False
        self.button = tk.Button(self, **options)
        self.button.pack(fill="both", expand=True, padx=border, pady=border)
        self.button.bind("<Return>", lambda _event: self.invoke())
        self.button.bind("<FocusIn>", lambda _event: self._focus(True))
        self.button.bind("<FocusOut>", lambda _event: self._focus(False))

    def _focus(self, focused):
        self._focused = focused
        self._paint()

    def _paint(self):
        # Text color marks focus so it stays distinct from the accent of a selected mode.
        super().configure(bg=self._colors["text"] if self._focused else self._ring)

    def configure(self, **options):
        self._ring = options.pop("ring", self._ring)
        if "state" in options:
            options["bg"] = self._colors["bg" if options["state"] == "disabled" else "surface"]
        self.button.configure(**options)
        self._paint()

    def cget(self, key):
        return self._ring if key == "ring" else self.button.cget(key)

    def invoke(self):
        return self.button.invoke()

    def bind(self, *args, **kwargs):
        return self.button.bind(*args, **kwargs)


class Tooltip:
    """One shared hover and keyboard-focus hint."""
    def __init__(self, app):
        self.app, self.window = app, None

    def attach(self, widget, content):
        def show(_event):
            self.show(content(), widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height())
        for event in ("<Enter>", "<FocusIn>"):
            widget.bind(event, show, add=True)
        for event in ("<Leave>", "<FocusOut>", "<ButtonPress>"):
            widget.bind(event, lambda _event: self.hide(), add=True)

    def show(self, message, x, y):
        self.hide()
        if not message:
            return
        app = self.app
        self.window = tk.Toplevel(app.root, bg=app.colors["border"])
        self.window.wm_overrideredirect(True)
        tk.Label(self.window, text=message, bg=app.colors["surface"], fg=app.colors["text"], font=app.small,
                 justify="left", wraplength=app.px(360), padx=app.px(S), pady=app.px(XS)).pack(padx=1, pady=1)
        self.window.wm_geometry(f"+{x}+{y + app.px(XS)}")

    def hide(self):
        if self.window is not None:
            self.window.destroy()
            self.window = None


class DisplaySwitchUI:
    def __init__(self, root, controller, *, start_hidden=False, icon_path=None,
                 tray_factory=None):
        self.root, self.controller = root, controller
        self._destroyed = False
        self.working = False
        self._action = None
        self._events = queue.Queue()
        self._after_id = None
        self._last_view = {}
        self._local_error = None
        self._remote_feedback = False
        self._driver_page_failed = False
        self._quit_prompt = False
        self.tray = None
        self._controller_closed = False
        self._quit_after_rollback = False
        self._quit_wait = False
        self._tray_status = None
        self._seen_message = None
        self._message_until = 0.0
        self._ticks = 0
        self._announced = False
        self.preference = LanguagePreference(getattr(controller, "data_dir", None))
        self.colors = theme.system_colors()
        self.dpi = self._window_dpi()
        self.body, self.semibold, self.small, self.title = (tkfont.Font(root=root) for _ in range(4))
        self.tooltip = Tooltip(self)
        root.title("NearFar")
        root.geometry("x".join(str(v) for v in self._on_screen(WINDOW)))
        if icon_path:
            try:
                root.iconbitmap(str(icon_path))
            except tk.TclError:
                pass
        self._build()
        self._refresh()
        if tray_factory is None:
            from tray import NativeTray
            tray_factory = NativeTray
        try:
            self.tray = tray_factory(self._enqueue_tray, icon_path=icon_path)
            if not self.tray.start():
                self._local_error = ("tray_start", getattr(self.tray, "error", None))
        except Exception as exc:
            self._local_error = ("tray_start", str(exc))
        root.protocol("WM_DELETE_WINDOW", self.on_window_close)
        root.bind("<Destroy>", self._on_root_destroy, add=True)
        self._after_id = root.after(80, self._tick)
        if start_hidden and self._tray_healthy():
            root.withdraw()
        else:
            self.show_window()
        self.render(self._last_view)

    # Appearance -----------------------------------------------------------
    def t(self, key, **fields):
        return text(self.preference.language, key, **fields)

    def px(self, value):
        return round(value * self.dpi / 96)

    def _on_screen(self, size):
        """Scale a window size, leaving room for the title bar and taskbar."""
        room = self.root.winfo_screenwidth(), self.root.winfo_screenheight() - self.px(80)
        return tuple(min(self.px(v), limit) for v, limit in zip(size, room))

    def _check_images(self):
        """Tk's own check mark keeps its 100% size, so draw one that scales."""
        size, line, colors = self.px(16), self.px(1), self.colors
        def square(image, color, inset):
            image.put(color, to=(inset, inset, size - inset, size - inset))
        images = []
        for checked in (False, True):
            image = tk.PhotoImage(master=self.root, width=size + self.px(S), height=size)
            square(image, colors["accent" if checked else "muted"], 0)
            if checked:
                points = [(0.22, 0.50), (0.42, 0.70), (0.78, 0.30)]
                for (x1, y1), (x2, y2) in zip(points, points[1:]):
                    steps = size * 2
                    for i in range(steps + 1):
                        x = round((x1 + (x2 - x1) * i / steps) * size)
                        y = round((y1 + (y2 - y1) * i / steps) * size)
                        image.put(colors["bg"], to=(x, y, x + line, y + 2 * line))
            else:
                square(image, colors["surface"], line)
            images.append(image)
        return images

    def _window_dpi(self):
        try:
            return ctypes.windll.user32.GetDpiForWindow(ctypes.c_void_p(self.root.winfo_id())) or 96
        except (AttributeError, OSError):
            return 96

    def _set_fonts(self):
        regular, semibold, weight = theme.choose_fonts(self.preference.language, set(tkfont.families(self.root)))
        for item, family, size, style in ((self.body, regular, theme.FONT_BODY, "normal"),
                                          (self.semibold, semibold, theme.FONT_BODY, weight),
                                          (self.small, regular, theme.FONT_SMALL, "normal"),
                                          (self.title, regular, theme.FONT_TITLE, "normal")):
            item.configure(family=family, size=-self.px(size), weight=style)

    def _apply_title_bar(self):
        try:
            user, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
            user.GetParent.restype = ctypes.c_void_p
            handle = user.GetParent(ctypes.c_void_p(self.root.winfo_id()))
            dark = ctypes.c_int(self.colors["bg"] == theme.PALETTES["dark"]["bg"])
            dwm.DwmSetWindowAttribute(ctypes.c_void_p(handle), 20, ctypes.byref(dark), 4)
        except (AttributeError, OSError):
            pass

    def _check_appearance(self):
        """Follow Windows theme changes and moves between monitors with different scaling."""
        colors, dpi = theme.system_colors(), self._window_dpi()
        if colors == self.colors and dpi == self.dpi:
            return
        if dpi != self.dpi:
            ratio = dpi / self.dpi
            self.root.geometry(f"{round(self.root.winfo_width() * ratio)}x{round(self.root.winfo_height() * ratio)}")
        self.colors, self.dpi = colors, dpi
        self.tooltip.hide()
        self.outer.destroy()
        self._build()
        self.render(self._last_view)

    def _bind_copy(self, widget, key):
        if key:
            widget.configure(text=self.t(key))
            self._localized.append((widget, key))
        return widget

    def _set_language(self, choice):
        try:
            self.preference.set(choice)
        except OSError as exc:
            self._local_error = ("language_error", str(exc))
        self.language_choice.set(self.preference.choice)
        self._set_fonts()
        for widget, key in self._localized:
            widget.configure(text=self.t(key))
        self.language_menu.entryconfigure(0, label=self.t("system"))
        for index, key in enumerate(("settings", "logs", "language")):
            self.more_menu.entryconfigure(index, label=self.t(key))
        self._map_key = None
        self.render(self._last_view)  # No facade calls, even during a pending rollback.

    # Widgets --------------------------------------------------------------
    def _label(self, parent, text="", **kwargs):
        options: dict[str, Any] = dict(bg=self.colors["bg"], fg=self.colors["text"], font=self.body,
                                       anchor="w", justify="left", padx=0, pady=0)
        options.update(kwargs)
        return self._bind_copy(tk.Label(parent, **options), text)

    def _button_style(self, **kwargs):
        colors = self.colors
        options: dict[str, Any] = dict(bg=colors["surface"], fg=colors["text"], font=self.body,
                                       activebackground=colors["border"], activeforeground=colors["text"],
                                       disabledforeground=colors["muted"], relief="flat", bd=0,
                                       highlightthickness=self.px(2), highlightbackground=colors["border"],
                                       highlightcolor=colors["accent"], takefocus=True,
                                       padx=self.px(M), pady=self.px(XS))
        options.update(kwargs)
        return options

    def _button(self, parent, text, name, command, **kwargs):
        options = self._button_style(**kwargs)
        for key in ("highlightbackground", "highlightcolor"):
            options.pop(key)
        options["highlightthickness"] = 0
        return self._bind_copy(BorderedButton(parent, self.colors, self.px(2), name, command=command, **options), text)

    def _check(self, parent, text, name, variable, command):
        colors = self.colors
        check = tk.Checkbutton(parent, name=name, variable=variable, command=command, font=self.body,
                               bg=colors["bg"], fg=colors["text"], selectcolor=colors["bg"],
                               image=self.check_images[0], selectimage=self.check_images[1], compound="left",
                               indicatoron=False, offrelief="flat", overrelief="flat",
                               activebackground=colors["bg"], activeforeground=colors["text"],
                               disabledforeground=colors["muted"], relief="flat", bd=0, anchor="w", padx=0, pady=0,
                               highlightthickness=self.px(2), highlightbackground=colors["bg"],
                               highlightcolor=colors["accent"], takefocus=True)
        return self._bind_copy(check, text)

    def _build(self):
        px, colors = self.px, self.colors
        self._localized: list[Any] = []
        self._map_key = None
        self._menu_state = "normal"
        self._set_fonts()
        self._apply_title_bar()
        self.root.configure(bg=colors["bg"])
        self.root.minsize(*self._on_screen(MINIMUM))
        self.check_images = self._check_images()
        self.outer = outer = tk.Frame(self.root, bg=colors["bg"], padx=px(L), pady=px(L))
        outer.pack(fill="both", expand=True)

        top = tk.Frame(outer, bg=colors["bg"])
        top.pack(side="top", fill="x")
        top.columnconfigure((0, 1), weight=1, uniform="mode")
        self.home_button = self._button(top, "", "home_mode", lambda: self.switch("home"), font=self.semibold, pady=px(S))
        self.remote_button = self._button(top, "", "remote_mode", lambda: self.switch("remote"), font=self.semibold, pady=px(S))
        self.home_caption = self._label(top, fg=colors["muted"], font=self.small, anchor="center")
        self.remote_caption = self._label(top, fg=colors["muted"], font=self.small, anchor="center")
        for column, widgets in enumerate(((self.home_button, self.home_caption), (self.remote_button, self.remote_caption))):
            for row, widget in enumerate(widgets):
                widget.grid(row=row, column=column, sticky="ew", padx=(0, px(S)), pady=(px(XS) * row, 0))
        self.tooltip.attach(self.remote_button, lambda: self.t("remote_tip"))
        self.more_button = tk.Menubutton(top, name="more", text="⋯", **self._button_style(font=self.title, padx=px(S), pady=0))
        self.more_button.grid(row=0, column=2, sticky="ns")
        self.more_menu = tk.Menu(self.more_button, tearoff=False)
        self.more_menu.add_command(label=self.t("settings"), command=lambda: self._call("open_display_settings"))
        self.more_menu.add_command(label=self.t("logs"), command=lambda: self._call("open_logs"))
        self.language_choice = tk.StringVar(master=self.root, value=self.preference.choice)
        self.language_menu = tk.Menu(self.more_menu, tearoff=False)
        for value, label in (("system", self.t("system")), ("ko", "한국어"), ("en", "English")):
            self.language_menu.add_radiobutton(label=label, value=value, variable=self.language_choice,
                                               command=lambda v=value: self._set_language(v))
        self.more_menu.add_cascade(label=self.t("language"), menu=self.language_menu)
        self.more_button.configure(menu=self.more_menu)
        for key in ("<Return>", "<Down>"):
            self.more_button.bind(key, lambda _event: self.more_button.event_generate("<space>"))

        # Fixed rows are packed before the picture, so only the picture shrinks.
        self.notice = tk.Frame(outer, bg=colors["bg"])
        self.privacy_var = tk.StringVar(master=self.root)
        self.message_var = tk.StringVar(master=self.root)
        self.privacy_label = self._label(self.notice, textvariable=self.privacy_var)
        self.message_label = self._label(self.notice, textvariable=self.message_var)
        self.driver_button = self._button(self.notice, "get_driver", "get_driver", self._open_driver_page)
        self.tooltip.attach(self.driver_button, lambda: self.t("remote_device_missing"))

        self.pending_frame = tk.Frame(outer, bg=colors["bg"])
        self.countdown_var = tk.StringVar(master=self.root)
        self._label(self.pending_frame, textvariable=self.countdown_var, font=self.semibold).pack(fill="x")
        self.confirm_button = self._button(self.pending_frame, "confirm", "confirm_change",
                                           lambda: self._worker("confirm"), font=self.semibold)
        self.cancel_button = self._button(self.pending_frame, "cancel", "cancel_change", lambda: self._worker("cancel"))
        self.confirm_button.pack(side="left", pady=(px(S), 0))
        self.cancel_button.pack(side="left", padx=px(S), pady=(px(S), 0))

        self.quit_frame = tk.Frame(outer, bg=colors["bg"])
        self.quit_label = self._label(self.quit_frame, "quit_prompt")
        self.quit_label.pack(fill="x")
        self.quit_restore_button = self._button(self.quit_frame, "quit_restore", "rollback_and_quit", self._rollback_and_quit)
        self.quit_restore_button.pack(side="left", pady=(px(S), 0))
        self._button(self.quit_frame, "stay", "stay_open", self._stay_open).pack(side="left", padx=px(S), pady=(px(S), 0))

        tools = tk.Frame(outer, bg=colors["bg"])
        tools.pack(side="bottom", fill="x", pady=(px(L), 0))
        self.save_button = self._button(tools, "save", "save_current", lambda: self._worker("save_current"))
        self.recover_button = self._button(tools, "recover", "recover_physical", lambda: self._worker("recover_home"))
        self.save_button.pack(side="left")
        self.recover_button.pack(side="left", padx=px(S))
        self.tooltip.attach(self.recover_button, lambda: self.t("recover_tip"))

        options = tk.Frame(outer, bg=colors["bg"])
        options.pack(side="bottom", fill="x")
        self.guard_var = tk.BooleanVar(master=self.root, value=False)
        self.startup_var = tk.BooleanVar(master=self.root, value=False)
        self.guard_check = self._check(options, "guard", "selected_mode_guard", self.guard_var,
                                       lambda: self._worker("set_guard", self.guard_var.get()))
        self.guard_check.pack(anchor="w")
        self._label(options, "guard_caption", fg=colors["muted"], font=self.small).pack(anchor="w", padx=(px(16) + px(S) + px(2), 0))
        self.tooltip.attach(self.guard_check, lambda: self.t("guard_tip"))
        self.startup_check = self._check(options, "startup", "login_startup", self.startup_var,
                                         lambda: self._worker("set_startup", self.startup_var.get()))
        self.startup_check.pack(anchor="w", pady=(px(S), 0))

        self.map = tk.Canvas(outer, name="monitor_map", bg=colors["bg"], height=1, width=1, bd=0, takefocus=True,
                             highlightthickness=self.px(2), highlightbackground=colors["bg"],
                             highlightcolor=colors["accent"])
        self.map.pack(side="top", fill="both", expand=True, pady=px(M))
        self.map.bind("<Configure>", lambda _event: self._draw_map())
        self.map.bind("<Motion>", self._hover_map)
        self.map.bind("<Leave>", self._leave_map)
        self.map.bind("<FocusIn>", lambda _event: self.tooltip.show(
            "\n\n".join(self._monitor_tip(o) for o in self._outputs()), self.map.winfo_rootx(),
            self.map.winfo_rooty() + self.map.winfo_height()))
        self.map.bind("<FocusOut>", lambda _event: self.tooltip.hide())
        self._hovered = None
        outer.bind("<Configure>", self._wrap)

    def _wrap(self, event):
        width = max(1, event.width - 2 * self.px(L))
        for label in (self.privacy_label, self.message_label, self.quit_label):
            label.configure(wraplength=width)

    # Monitor picture ------------------------------------------------------
    def _outputs(self):
        return (self._last_view.get("actual") or {}).get("outputs", [])

    def _name(self, output):
        return output.get("name") or self.t("unnamed")

    def _monitor_tip(self, output):
        hz = output.get("hz")
        return self.t("monitor_tip", name=self._name(output), width=output.get("width", "?"),
                      height=output.get("height", "?"), hz=f"{hz:.3f}".rstrip("0").rstrip(".") if hz else "?",
                      x=output.get("x", "?"), y=output.get("y", "?"), rotation=output.get("rotation_degrees", "?"))

    def _shorten(self, value, width):
        if self.small.measure(value) <= width:
            return value
        while value and self.small.measure(value + "…") > width:
            value = value[:-1]
        return value + "…" if value else ""

    def _draw_map(self):
        outputs, canvas = self._outputs(), self.map
        size = canvas.winfo_width(), canvas.winfo_height()
        key = size, repr(outputs), bool(self._last_view.get("actual")), self.preference.language
        if key == self._map_key:
            return
        self._map_key = key
        canvas.delete("all")
        self._rects = fit(outputs, *size, self.px(S))
        if not any(self._rects):
            if outputs and min(size) <= 2 * self.px(S):
                return  # Hidden or not laid out yet; do not claim that no display is active.
            canvas.create_text(size[0] / 2, size[1] / 2, width=size[0], fill=self.colors["muted"], font=self.body,
                               text=self.t("empty" if self._last_view.get("actual") else "no_status"))
            return
        line = self.small.metrics("linespace")
        for output, rect in zip(outputs, self._rects):
            if rect is None:
                continue
            left, top, right, bottom = rect
            virtual = output.get("kind") != "physical"
            canvas.create_rectangle(*rect, fill=self.colors["surface"], outline=self.colors["muted"],
                                    width=self.px(1), dash=(4, 4) if virtual else ())
            hz = output.get("hz")
            rows = [(self._shorten(self._name(output), right - left - self.px(S)), "text")]
            details = [self.t("primary")] if output.get("primary") else []
            details += [f'{output["width"]} × {output["height"]}'] + ([f"{hz:.0f} Hz"] if hz else [])
            rows += [(d, "muted") for d in details if self.small.measure(d) <= right - left - self.px(S)]
            rows = rows[:max(0, int((bottom - top - self.px(XS)) // line))]
            y = (top + bottom - line * len(rows)) / 2
            for index, (value, color) in enumerate(rows):
                canvas.create_text((left + right) / 2, y + index * line, anchor="n", text=value,
                                   font=self.small, fill=self.colors[color])

    def _hover_map(self, event):
        found = next((i for i, r in enumerate(self._rects) if r and r[0] <= event.x <= r[2] and r[1] <= event.y <= r[3]), None)
        if found == self._hovered:
            return
        self._hovered = found
        self.tooltip.hide()
        outputs = self._outputs()
        if found is not None and found < len(outputs):
            self.tooltip.show(self._monitor_tip(outputs[found]), event.x_root + self.px(M), event.y_root + self.px(M))

    def _leave_map(self, _event):
        self._hovered = None
        self.tooltip.hide()

    # State ----------------------------------------------------------------
    def _status_notice(self, view, actual, actual_mode, selected):
        """Return (text, color) only when the display state needs attention."""
        if self.working or view.get("busy"):
            return self.t("transition" if self._action in (None, "switch", "recover_home", "cancel") else "working"), "muted"
        if not actual:
            return self.t("unverified"), "text"
        if view.get("pending") and actual_mode in ("home", "remote"):
            return "", "text"  # The selection only changes once the user keeps the layout.
        if selected == "remote" and any(o.get("kind") == "physical" for o in actual.get("outputs", [])):
            return self.t("monitors_still_on"), "error"
        if selected in ("home", "remote") and actual_mode != selected:
            return self.t("mode_mismatch"), "text"
        if actual_mode not in ("home", "remote"):
            return self.t("other_output"), "text"
        return "", "text"

    def _message(self, view, actual_mode, blocked, driver_missing):
        translate = lambda raw: controller_text(self.preference.language, raw)
        if self._driver_page_failed:
            return self.t("driver_page_failed", url=OFFICIAL_DRIVER_URL), "error"
        if self._local_error:
            key, detail = self._local_error
            fields = {"detail": translate(detail) or self.t("tray_unavailable")}
            if key == "switch_failed":
                fields["mode"] = self.t(actual_mode if actual_mode in MODES else "unknown")
            return self.t(key, **fields), "error"
        if view.get("error"):
            return translate(view["error"]), "error"
        if driver_missing:
            return self.t("driver_missing"), "text"
        if self._remote_feedback and not blocked:
            return self._remote_feedback_text(view), "text"
        if view.get("guard_state") == REFRESH_DROP_STATE or (not blocked and time.monotonic() < self._message_until):
            return translate(view.get("message", "")), "text"
        return "", "text"

    def _toggle(self, widget, visible, **options):
        if visible and not widget.winfo_manager():
            widget.pack(**options)
        elif not visible and widget.winfo_manager():
            widget.pack_forget()

    def render(self, view):
        self._last_view = view
        actual = view.get("actual") or {}
        actual_mode, selected = actual.get("mode"), view.get("selected_mode")
        busy = bool(self.working or view.get("busy"))
        blocked = busy or bool(view.get("pending"))
        driver_missing = actual.get("vdd_available") is False
        remote_ready = self._remote_ready(view)
        if not driver_missing:
            self._driver_page_failed = False
        if view.get("message") != self._seen_message:
            if self._seen_message is not None:
                self._message_until = time.monotonic() + MESSAGE_SECONDS
            self._seen_message = view.get("message")

        current = actual_mode if view.get("pending") and actual_mode in ("home", "remote") else selected or actual_mode
        for mode, button in (("home", self.home_button), ("remote", self.remote_button)):
            chosen = current == mode
            label = ("✓ " if chosen else "") + self.t(mode + "_action")
            button.configure(text=label, ring=self.colors["accent" if chosen else "border"],
                             state="disabled" if blocked or (mode == "remote" and driver_missing) else "normal")
        count = actual.get("connected_physical_count")
        self.home_caption.configure(text=self.t("not_saved") if view.get("home_saved") is False else
                                    self.t("home_caption", count=count) if count else self.t("home_caption_unknown"))
        self.remote_caption.configure(text=self.t("not_saved") if view.get("remote_saved") is False and not driver_missing
                                      else self.t("remote_caption"))

        notice, notice_color = self._status_notice(view, view.get("actual"), actual_mode, selected)
        message, message_color = self._message(view, actual_mode, blocked, driver_missing)
        self.privacy_var.set(notice)
        self.privacy_label.configure(fg=self.colors[notice_color])
        self.message_var.set(message)
        self.message_label.configure(fg=self.colors[message_color])
        gap = (self.px(M), 0)
        self._toggle(self.notice, bool(notice or message or driver_missing), side="top", fill="x", pady=gap, before=self.map)
        self._toggle(self.driver_button, driver_missing, side="bottom", anchor="w", pady=(self.px(S), 0))
        self._toggle(self.message_label, bool(message), side="bottom", fill="x")
        self._toggle(self.privacy_label, bool(notice), side="top", fill="x")
        self._toggle(self.pending_frame, bool(view.get("pending")), side="top", fill="x", pady=gap, before=self.map)
        if view.get("pending"):
            self.countdown_var.set(self.t("countdown", seconds=view.get("seconds_left", 0)))
        else:
            self._quit_prompt = False
        self._toggle(self.quit_frame, self._quit_prompt, side="top", fill="x", pady=gap, before=self.map)
        self._draw_map()

        self.guard_var.set(bool(view.get("guard_enabled")))
        self.startup_var.set(bool(view.get("startup_enabled")))
        def enable(widgets, enabled):
            for widget in widgets:
                widget.configure(state="normal" if enabled else "disabled")
        enable((self.confirm_button, self.cancel_button, self.startup_check, self.quit_restore_button), not busy)
        enable((self.save_button,), not blocked and actual_mode in ("home", "remote"))
        enable((self.recover_button,), not blocked and view.get("home_saved"))
        enable((self.guard_check,), not blocked)
        menu_state = "disabled" if busy else "normal"
        if menu_state != self._menu_state:  # Reconfiguring an open menu makes Windows redraw it.
            self._menu_state = menu_state
            for index in (0, 1):
                self.more_menu.entryconfigure(index, state=menu_state)
        if self.tray is not None:
            tray_status = (selected, blocked, bool(view.get("pending")),
                           bool(view.get("home_saved")), self.preference.language, remote_ready)
            if tray_status != self._tray_status:
                self._tray_status = tray_status
                self.tray.update(selected_mode=tray_status[0], busy=tray_status[1],
                                 pending=tray_status[2], home_saved=tray_status[3], language=tray_status[4],
                                 remote_ready=tray_status[5])

    @staticmethod
    def _remote_ready(view):
        return bool(view.get("remote_ready") and view.get("remote_saved")
                    and (view.get("actual") or {}).get("vdd_available"))

    def _remote_feedback_text(self, view):
        if self._remote_ready(view):
            return self.t("remote_ready_now")
        available = (view.get("actual") or {}).get("vdd_available")
        if available is None:
            return self.t("remote_status_unknown")
        if not available:
            return self.t("remote_device_missing")
        if view.get("remote_error"):
            detail = controller_text(self.preference.language, view["remote_error"])
            return self.t("remote_validation_failed", detail=detail)
        return self.t("remote_not_checked")

    def switch(self, mode):
        if self.working or self._last_view.get("busy") or self._last_view.get("pending") or self._destroyed:
            return
        if mode == "remote" and not self._remote_ready(self._last_view):
            self._show_remote_feedback()
            return
        self._worker("switch", mode)

    def _show_remote_feedback(self):
        self._remote_feedback = True
        self._driver_page_failed = False
        self.render(self._last_view)

    def _open_driver_page(self):
        try:
            opened = webbrowser.open(OFFICIAL_DRIVER_URL)
        except Exception:
            opened = False
        self._driver_page_failed = not opened
        self.render(self._last_view)

    def _worker(self, action, *args):
        if self.working or self._last_view.get("busy") or self._destroyed:
            return
        self.working = True
        self._action = action
        self._remote_feedback = False
        self._local_error = None
        self.render(self._last_view)

        def perform():
            try:
                getattr(self.controller, action)(*args)
                self._events.put(("complete", None))
            except Exception as exc:
                key = "switch_failed" if action in ("switch", "recover_home") else "request_error"
                self._events.put(("complete", (key, str(exc))))
        threading.Thread(target=perform, name=f"NearFar-{action}", daemon=True).start()

    def _call(self, action, *args):
        if self.working or self._destroyed or self._last_view.get("busy"):
            return
        self._remote_feedback = False
        self._local_error = None
        try:
            getattr(self.controller, action)(*args)
        except Exception as exc:
            self._local_error = ("request_error", str(exc))
        self._refresh()

    def _refresh(self):
        if self.working:
            # The facade may serialize native work under a lock. Polling it
            # here would block Tk behind the worker, defeating that worker.
            self.render(self._last_view)
            return
        try:
            self.render(self.controller.view())
        except Exception as exc:
            self._local_error = ("status_error", str(exc))
            self.render(dict(self._last_view, actual=None))

    def _tick(self):
        if self._destroyed:
            return
        try:
            while True:
                event, value = self._events.get_nowait()
                if event == "complete":
                    self.working = False
                    if value is None and self._action == "save_current":
                        self._message_until = time.monotonic() + MESSAGE_SECONDS
                    self._action = None
                    self._local_error = value
                    if self._quit_after_rollback:
                        self._quit_after_rollback = False
                        if value is None:
                            self._refresh()
                            if not self._last_view.get("pending"):
                                self._finish_quit()
                                return
                    if self._quit_wait:
                        self._quit_wait = False
                        self.request_quit()
                        if self._destroyed:
                            return
                elif event == "tray":
                    self._tray_action(value)
                    if self._destroyed:
                        return
        except queue.Empty:
            pass
        self._ticks += 1
        if self._ticks % 10 == 0:
            self._check_appearance()
        self._refresh()
        if self._quit_wait and not self.working and not self._last_view.get("busy"):
            self._quit_wait = False
            self.request_quit()
            if self._destroyed:
                return
        if self.root.state() == "withdrawn" and not self._tray_healthy():
            self._local_error = ("tray_lost", None)
            self.show_window()
        self._after_id = self.root.after(100, self._tick)

    def _enqueue_tray(self, action):
        # Win32 callbacks never access Tk, including root.after.
        self._events.put(("tray", action))

    def _tray_action(self, action):
        if action == "open":
            self.show_window()
        elif action == "remote_status":
            self.show_window()
            self._show_remote_feedback()
        elif action in ("home", "remote"):
            self.show_window()
            self.switch(action)
        elif action == "recover":
            self.show_window()
            if not self._last_view.get("pending"):
                self._worker("recover_home")
        elif action == "quit":
            self.request_quit()

    def _tray_healthy(self):
        return self.tray is not None and bool(self.tray.healthy)

    def show_window(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_set()  # Do not force focus away from another application.

    def on_window_close(self):
        if self._tray_healthy():
            self.tooltip.hide()
            self.root.withdraw()
            self._announce_tray_once()
        else:
            self.request_quit()

    def _announce_tray_once(self):
        folder = getattr(self.controller, "data_dir", None)
        marker = Path(folder) / "ui.json" if folder is not None else None
        if self._announced or (marker is not None and marker.exists()):
            return
        self._announced = True
        self.tray.show_info(self.t("close_notice"))
        if marker is not None:
            try:
                marker.write_text(json.dumps({"tray_notice_shown": True}), encoding="utf-8")
            except OSError:
                pass  # The hint may appear again; closing must still work.

    def request_quit(self):
        self._refresh()
        if self.working or self._last_view.get("busy"):
            self._quit_wait = True
            self._local_error = ("wait_quit", None)
            self.show_window()
            return
        if self._last_view.get("pending"):
            self.show_window()
            self._quit_prompt = True
            self.render(self._last_view)
            return
        self._finish_quit()

    def _stay_open(self):
        self._quit_prompt = False
        self.render(self._last_view)

    def _rollback_and_quit(self):
        self._quit_after_rollback = True
        self._worker("cancel")

    def _finish_quit(self):
        if not self._close_controller():
            self.show_window()
            self.render(self._last_view)
            return
        self.destroy()
        self.root.destroy()

    def _close_controller(self):
        if not self._controller_closed:
            try:
                self.controller.close()
                self._controller_closed = True
            except Exception as exc:
                self._local_error = ("close_error", str(exc))
                return False
        return True

    def _on_root_destroy(self, event):
        if event.widget is self.root:
            self.destroy()

    def destroy(self):
        if self._destroyed:
            return
        self._destroyed = True
        if self.tray is not None:
            self.tray.stop()
        if self._after_id:
            try:
                self.root.after_cancel(self._after_id)
            except tk.TclError:
                pass
        self._close_controller()


def run_ui(controller, *, start_hidden=False, icon_path=None, on_ready=None) -> int:
    root = tk.Tk()
    app = DisplaySwitchUI(root, controller, start_hidden=start_hidden, icon_path=icon_path)
    setattr(root, 'nearfar_app', app)
    if on_ready:
        root.after_idle(lambda: on_ready(root))
    try:
        root.mainloop()
    finally:
        app.destroy()
    return 0
