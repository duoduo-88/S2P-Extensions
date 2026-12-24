"""S2P-Sim-Hardware: send S2P's keyboard/mouse mappings through the ESP32."""

from __future__ import annotations

import os
import queue
import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from s2p_ext import AutoConnection, ExtensionClient
from s2p_ext.help_tip import HelpTip
from s2p_ext.single_instance import SingleInstance
from s2p_ext.window import answer_requests_during

from . import __version__
from .i18n import NOTICE, Translator
from .settings import AppSettings, data_directory
from .sync import TRANSPORT_REASONS, HardwareSync, output_route

STICK_NAMES = {"LEFT": "左搖桿", "RIGHT": "右搖桿"}
DIRECTION_ARROWS = {
    "UP": "↑", "UP_RIGHT": "↗", "RIGHT": "→", "DOWN_RIGHT": "↘",
    "DOWN": "↓", "DOWN_LEFT": "↙", "LEFT": "←", "UP_LEFT": "↖",
}


def mapping_source(item, tr):
    """"A" for a button, "左搖桿 ↑" for a stick direction S2P maps."""
    stick = STICK_NAMES.get(item.get("stick"))
    arrow = DIRECTION_ARROWS.get(item.get("direction"))
    if stick and arrow:
        return f"{tr(stick)} {arrow}"
    return item.get("button", "")

APP_NAME = "S2P-Sim-Hardware"  # product name; never translated
APP_TITLE = f"{APP_NAME} v{__version__}"
ASSETS = Path(__file__).resolve().parent / "assets"
INSTANCE_EVENT = "Local\\S2P-Sim-Hardware.Show"
TIMEOUT_RELEASE_HELP = (
    "S2P 會在按住映射按鍵時持續通知 ESP32；超過 0.5 秒沒收到時，ESP32 會自己放開按住的按鍵，避免卡鍵。"
    "這裡是 ESP32 插上後發生的次數。\n\n"
    "電腦短暫卡頓、切換設定或重啟連線都可能造成，偶爾幾次無妨。"
    "如果玩遊戲時它一直增加，表示按住的鍵會提早鬆開，請回報。"
)
BACKGROUND_ENV = "S2P_EXTENSION_BACKGROUND"  # set by S2P when it starts us itself
REJECT_REASON = {
    "unauthorized": "未授權（請先把此工具加入 S2P 的擴充工具清單）",
    # Also what S2P before 0.8.4 answers: it does not know the permission.
    "permission_denied": "未允許「實體鍵鼠輸出」權限，請在 S2P 擴充工具視窗勾選",
    "user_disconnected": "已在 S2P 中手動中斷",
    "already_connected": "此工具已有另一份在執行",
    "unsupported_protocol": "協定版本不相容",
}
# The ESP32 keyboard/mouse is on by default in S2P-FW 1.0.10+, so the only
# step a user ever needs is the firmware update S2P already offers.
REASON = {
    "no_esp32": "目前不是 ESP32 橋接連線",
    "firmware_unsupported": "ESP32 韌體需要更新：請在 S2P 主視窗更新到 S2P-FW 1.0.10 以上",
    "firmware_disabled": "ESP32 的鍵鼠介面已被關閉（bridge_hid off）",
    "restart_required": "請重新插拔 ESP32 並在 S2P 重啟連線",
    "in_use": "另一個擴充工具正在使用實體輸出",
    "transport_failed": "傳送到 ESP32 失敗，已改回軟體模擬",
    "transport_lost": "ESP32 連線中斷，已改回軟體模擬",
    "keepalive_failed": "傳送到 ESP32 失敗，已改回軟體模擬",
}
# Shown instead of the reason while the tool waits after a transport failure.
PAUSED_REASON = "傳送到 ESP32 失敗，已改回軟體模擬；重新勾選「使用實體鍵鼠輸出」即可再試"
ROUTE_LABEL = {"hardware": "實體", "injected": "軟體模擬", "mixed": "部分軟體模擬"}
COLORS = {"connected": "#138A36", "connecting": "#D97A00", "rejected": "#C62828"}


def started_in_background():
    """S2P starts enabled tools with the connection; then stay hidden."""
    return os.environ.get(BACKGROUND_ENV) == "1" or "--background" in sys.argv[1:]


def title_bar_height():
    """Height Windows adds above the client area (caption and frame)."""
    try:
        import ctypes

        metrics = ctypes.windll.user32.GetSystemMetrics
        return metrics(4) + metrics(33) + metrics(92)  # caption, size frame, padding
    except (AttributeError, OSError):
        return 30


def center_window(window, parent=None):
    """Center on ``parent`` when it is shown, else on the screen.

    winfo_x/winfo_y are the outer frame's corner, which is also what the
    "+x+y" geometry sets, so both windows' title bars line up.
    """
    window.update_idletasks()
    width, height = window.winfo_reqwidth(), window.winfo_reqheight()
    if parent is not None and parent.winfo_viewable():
        x = parent.winfo_x() + (parent.winfo_width() - width) // 2
        y = parent.winfo_y() + (parent.winfo_height() - height) // 2
    else:
        x = (window.winfo_screenwidth() - width) // 2
        y = (window.winfo_screenheight() - height - title_bar_height()) // 2
    window.geometry(f"+{max(0, x)}+{max(0, y)}")


def bring_to_front(window):
    if sys.platform != "win32":
        return
    try:
        import ctypes

        user32 = ctypes.windll.user32
        hwnd = int(window.wm_frame(), 16)
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
    except (AttributeError, OSError, ValueError, tk.TclError):
        pass


def output_text(status, connected, paused=False):
    """(source text, reason source text or "") for the output state line."""
    if not connected:
        return "等待 S2P-XInput-Lite…", ""
    if status and status.get("active"):
        return "實體輸出中：映射的按鍵從 ESP32 的 USB 鍵盤與滑鼠送出", ""
    reason = (status or {}).get("error") or (status or {}).get("reason") or ""
    # Ticking the box again helps only while nothing else blocks the output.
    if paused and (reason in TRANSPORT_REASONS or (status or {}).get("available")):
        return "軟體模擬中：{reason}", PAUSED_REASON
    if not reason and status and not status.get("available"):
        if not status.get("firmware_supported"):
            reason = "firmware_unsupported"
        elif status.get("firmware_enabled"):
            reason = "restart_required"
        else:
            reason = "firmware_disabled"
    if reason in REASON:
        return "軟體模擬中：{reason}", REASON[reason]
    return "軟體模擬中", ""


class SimApp:
    def __init__(self, root, data_dir=None, connection_factory=AutoConnection,
                 sync_factory=HardwareSync,
                 show_requests=None, start_hidden=None):
        self.root = root
        self._show_requests = show_requests if show_requests is not None else queue.SimpleQueue()
        self._hidden = False
        self.data_dir = Path(data_dir) if data_dir else data_directory()
        self.settings_path = self.data_dir / "settings.json"
        self.settings = AppSettings.load(self.settings_path)
        self.tr = Translator(self.settings.language)
        self._connection_state = ("connecting", "")
        self.connection = connection_factory(
            self._make_client, self._on_connection,
            on_host_exit=lambda: self._show_requests.put("exit"),
        )
        self.sync = sync_factory(self._client, wanted=self.settings.use_hardware)
        self._tick_job = None
        self._shown = None
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
        root.title(APP_TITLE)
        self._set_window_icon()
        root.minsize(self._px(560), self._px(400))
        # X only closes the window: the tool (and the hardware output) keeps
        # running, and S2P's tray menu or Open shows it again.
        root.protocol("WM_DELETE_WINDOW", self.hide_window)
        self.body = None
        if start_hidden is None:
            start_hidden = started_in_background()
        start_hidden = start_hidden and self.settings.notice_accepted
        if start_hidden:
            root.withdraw()
        self.build()
        self._place_window()
        if not self.settings.notice_accepted and not self.show_notice():
            self.root.after_idle(self.close)
            return
        if start_hidden:
            self._hidden = True  # S2P started it; S2P's tray menu or Open shows it
        self.connection.start()
        self.sync.start()
        self._tick_job = self.root.after(100, self._tick)

    def _set_window_icon(self):
        try:
            self._icons = [
                tk.PhotoImage(master=self.root, file=str(ASSETS / f"icon{size}.png"))
                for size in (64, 32, 16)
            ]
            self.root.iconphoto(True, *self._icons)
        except tk.TclError:
            self._icons = []

    # -- connection -------------------------------------------------------------

    def _make_client(self):
        return ExtensionClient(APP_NAME, __version__, capabilities=("hardware_output",))

    def _on_connection(self, state, detail):
        self._connection_state = (state, detail)  # background thread: store only

    def _client(self):
        client = self.connection.client
        return client if client is not None and client.connected else None

    # -- UI -------------------------------------------------------------------------

    def _px(self, value):
        return int(value * self.scale)

    def build(self):
        tr = self.tr
        if self.body is not None:
            self.body.destroy()
        self._shown = None
        body = ttk.Frame(self.root, padding=(14, 12))
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(5, weight=1)
        self.body = body

        def line(row, column, columnspan=1, lines=2, **options):
            # Fixed height and wrapping: changing text never resizes the window.
            label = tk.Label(body, text="", anchor="nw", justify="left", height=lines, **options)
            label.grid(row=row, column=column, columnspan=columnspan, sticky="new")
            return label

        ttk.Label(body, text=tr("連線")).grid(row=0, column=0, sticky="nw", padx=(0, 10))
        self.connection_label = line(0, 1)
        self.language_button = ttk.Button(
            body, text="En" if self.settings.language == "zh" else "中", width=4,
            command=self.toggle_language,
        )
        self.language_button.grid(row=0, column=2, sticky="ne", padx=(8, 0))

        ttk.Label(body, text=tr("實體輸出")).grid(
            row=1, column=0, sticky="nw", padx=(0, 10), pady=(6, 0))
        self.use_var = tk.BooleanVar(value=self.settings.use_hardware)
        ttk.Checkbutton(
            body, text=tr("使用實體鍵鼠輸出"), variable=self.use_var, command=self.toggle_output,
        ).grid(row=1, column=1, columnspan=2, sticky="w", pady=(6, 0))
        self.output_label = line(2, 1, columnspan=2)
        # The count stays on one line; what it means is in the "?" help.
        diagnostic = ttk.Frame(body)
        diagnostic.grid(row=3, column=1, columnspan=2, sticky="nw")
        self.diagnostic_label = tk.Label(diagnostic, text="", anchor="w", fg="#666666")
        self.diagnostic_label.pack(side="left")
        self.diagnostic_help = HelpTip(diagnostic, tr(TIMEOUT_RELEASE_HELP))

        ttk.Label(body, text=tr("按鍵映射")).grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(10, 4))
        columns = ("button", "type", "target", "output")
        listing = ttk.Frame(body)
        listing.grid(row=5, column=0, columnspan=3, sticky="nsew")
        listing.columnconfigure(0, weight=1)
        listing.rowconfigure(0, weight=1)
        tree = ttk.Treeview(listing, columns=columns, show="headings", height=8, selectmode="none")
        for column, title, width in zip(columns, ("來源", "類型", "目標", "輸出"), (110, 80, 160, 110)):
            tree.heading(column, text=tr(title))
            tree.column(column, width=self._px(width), stretch=column == "target")
        tree.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(listing, orient="vertical", command=tree.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        tree.configure(yscrollcommand=scroll.set)
        self.tree = tree
        self.mapping_note = line(6, 0, columnspan=3)
        self.mapping_note.grid_configure(pady=(6, 0))
        body.bind("<Configure>", lambda _event: self.root.after_idle(self._wrap_labels))
        self._render()

    def _wrap_labels(self, _event=None):
        """Wrap each status line at the width its grid cell actually has."""
        body = self.body
        if body is None or not body.winfo_exists():
            return
        cells = (
            (self.connection_label, (1, 0)),
            (self.output_label, (1, 2, 2, 2)),
            (self.mapping_note, (0, 6, 2, 6)),
        )
        for label, cell in cells:
            width = body.grid_bbox(*cell)[2]
            if width > 1:
                label.configure(wraplength=max(self._px(120), width - self._px(6)))

    def _place_window(self):
        """Center the window once at a fixed size; content changes never resize it."""
        root = self.root
        root.update_idletasks()
        width = max(root.winfo_reqwidth(), self._px(600))
        height = max(root.winfo_reqheight(), self._px(460))
        x = (root.winfo_screenwidth() - width) // 2
        y = (root.winfo_screenheight() - height - title_bar_height()) // 2
        root.geometry(f"{width}x{height}+{max(0, x)}+{max(0, y)}")
        root.update_idletasks()
        self._wrap_labels()

    def _render(self):
        tr = self.tr
        snapshot = self.sync.snapshot()
        state, detail = self._connection_state
        if state == "connected":
            text = tr("已連接 S2P")
        elif state == "rejected":
            text = tr("S2P 拒絕連線：{reason}").format(reason=tr(REJECT_REASON.get(detail, detail)))
        else:
            text = tr("等待 S2P-XInput-Lite…")
        self.connection_label.configure(text=f"● {text}", fg=COLORS.get(state, COLORS["connecting"]))

        status = snapshot.status
        line, reason = output_text(status, snapshot.connected and snapshot.granted, snapshot.paused)
        self.output_label.configure(text=tr(line).format(reason=tr(reason)) if reason else tr(line))
        diagnostic = ""
        if status and status.get("firmware_supported"):
            diagnostic = tr("ESP32 逾時自動放開按鍵：{count} 次").format(
                count=int(status.get("timeout_releases", 0)))
        self.diagnostic_label.configure(text=diagnostic)
        # The "?" belongs to the count: shown only together with it.
        help_label = self.diagnostic_help.label
        if diagnostic and not help_label.winfo_manager():
            help_label.pack(side="left", padx=(6, 0))
        elif not diagnostic and help_label.winfo_manager():
            self.diagnostic_help.hide()
            help_label.pack_forget()

        rows = tuple(snapshot.mappings)
        # Only while S2P's output really goes through the ESP32 can a mapping
        # leave it; otherwise S2P injects every one of them.
        active = bool(snapshot.connected and snapshot.granted and status and status.get("active"))
        if (rows, active) != self._shown:
            self._shown = (rows, active)
            self.tree.delete(*self.tree.get_children())
            routes = set()
            for item in rows:
                kind = item.get("kind", "")
                route = output_route(kind, item.get("target")) if active else "injected"
                routes.add(route)
                self.tree.insert("", "end", values=(
                    mapping_source(item, tr),
                    tr({"keyboard": "鍵盤", "mouse": "滑鼠"}.get(kind, kind)),
                    item.get("target", ""),
                    tr(ROUTE_LABEL[route]),
                ))
            notes = []
            if not rows and snapshot.granted:
                notes.append(tr("目前方案沒有映射到鍵盤或滑鼠的按鍵或搖桿方向。"))
            if rows and not active:
                notes.append(tr("實體輸出未啟用，所有映射都由 S2P 軟體模擬。"))
            elif routes & {"injected", "mixed"}:
                notes.append(tr("媒體鍵與音量鍵沒有 USB 鍵盤代碼，仍由 S2P 軟體模擬。"))
            self.mapping_note.configure(text="\n".join(notes))

    # -- actions ----------------------------------------------------------------

    def toggle_output(self):
        self.settings.use_hardware = bool(self.use_var.get())
        self._persist_settings()
        self.sync.set_wanted(self.settings.use_hardware)

    def toggle_language(self):
        self.settings.language = "en" if self.settings.language == "zh" else "zh"
        self.tr.language = self.settings.language
        self._persist_settings()
        self.build()

    def _new_dialog(self, title):
        dialog = tk.Toplevel(self.root)
        dialog.withdraw()
        dialog.title(title)
        if self.root.state() != "withdrawn":
            dialog.transient(self.root)
        dialog.resizable(False, False)
        if self._icons:
            dialog.iconphoto(False, *self._icons)
        return dialog

    def _show_dialog(self, dialog, focus):
        center_window(dialog, self.root)  # over the window, or mid-screen
        dialog.deiconify()
        dialog.lift()
        dialog.grab_set()
        focus.focus_set()
        self.root.wait_window(dialog)

    def _message(self, title, text, ask=False):
        """Centered message box; with ``ask`` it returns OK (True) or Cancel."""
        tr = self.tr
        dialog = self._new_dialog(title)
        frame = ttk.Frame(dialog, padding=(18, 16))
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=text, wraplength=self._px(420), justify="left").pack(anchor="w")
        result = tk.BooleanVar(value=False)
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="e", pady=(16, 0))

        def choose(value):
            result.set(value)
            dialog.destroy()

        if ask:
            ttk.Button(buttons, text=tr("取消"), command=lambda: choose(False)).pack(side="right")
        ok = ttk.Button(buttons, text=tr("確定"), command=lambda: choose(True))
        ok.pack(side="right", padx=(0, 6) if ask else 0)
        dialog.protocol("WM_DELETE_WINDOW", lambda: choose(False))
        dialog.bind("<Escape>", lambda _event: choose(False))
        dialog.bind("<Return>", lambda _event: ok.invoke())
        self._show_dialog(dialog, ok)
        return result.get()

    def show_notice(self):
        tr = self.tr
        notice = NOTICE[self.settings.language]
        dialog = self._new_dialog(tr("使用聲明"))
        frame = ttk.Frame(dialog, padding=(18, 16))
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        wrap = self._px(440)
        row = 0
        for line in notice["intro"]:
            ttk.Label(frame, text=line, wraplength=wrap, justify="left").grid(
                row=row, column=0, columnspan=2, sticky="w")
            row += 1
        ttk.Separator(frame).grid(row=row, column=0, columnspan=2, sticky="ew", pady=10)
        row += 1
        ttk.Label(frame, text=notice["heading"]).grid(
            row=row, column=0, columnspan=2, sticky="w", pady=(0, 4))
        row += 1
        for number, item in enumerate(notice["items"], start=1):
            ttk.Label(frame, text=f"{number}.").grid(row=row, column=0, sticky="ne", padx=(8, 6), pady=1)
            ttk.Label(frame, text=item, wraplength=wrap, justify="left").grid(
                row=row, column=1, sticky="w", pady=1)
            row += 1
        accepted = tk.BooleanVar(value=False)
        buttons = ttk.Frame(frame)
        buttons.grid(row=row, column=0, columnspan=2, sticky="e", pady=(16, 0))

        def accept():
            accepted.set(True)
            dialog.destroy()

        ttk.Button(buttons, text=tr("結束"), command=dialog.destroy).pack(side="right")
        ok = ttk.Button(buttons, text=tr("我已了解"), command=accept)
        ok.pack(side="right", padx=(0, 6))
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        answer_requests_during(dialog, self._show_requests, self.show_window)
        self._show_dialog(dialog, ok)
        if accepted.get():
            self.settings.notice_accepted = True
            self._persist_settings()
        return accepted.get()

    def _persist_settings(self):
        try:
            self.settings.save(self.settings_path)
        except OSError:
            pass

    # -- window -------------------------------------------------------------------

    def hide_window(self):
        """Close only the window; quit when S2P could not show it again."""
        if not self._recallable():
            self.close()
            return
        if not self.settings.tray_hint_shown:
            # Shown over the window before it hides, so it is centered on it.
            self.settings.tray_hint_shown = True
            self._persist_settings()
            self._message(APP_TITLE, self.tr(
                "視窗已關閉，S2P-Sim-Hardware 仍在背景執行，實體輸出維持有效。\n"
                "要再開啟，請在 S2P 系統匣選單點工具名稱，或在擴充工具視窗按「開啟」；在擴充工具停用它就會結束。"
            ))
        try:
            self.root.withdraw()
        except tk.TclError:
            return  # S2P asked the tool to quit while the hint was open
        self._hidden = True

    def _recallable(self):
        """S2P can show the window again: it started this tool or is connected."""
        return started_in_background() or self._connection_state[0] == "connected"

    def show_window(self):
        self._hidden = False
        self.root.deiconify()
        self.root.lift()
        bring_to_front(self.root)
        try:
            self.root.focus_force()
        except tk.TclError:
            pass

    def _handle_window_requests(self):
        while True:
            try:
                request = self._show_requests.get_nowait()
            except queue.Empty:
                break
            if request == "exit":
                self.close()
                return False
            self.show_window()
        return True

    def _tick(self):
        self._tick_job = None
        try:
            if not self.root.winfo_exists():
                return
        except tk.TclError:
            return
        if not self._handle_window_requests():
            return
        try:
            self._render()
        finally:
            # Even after an unexpected error: without the timer S2P's Open and
            # quit requests would never be handled again.
            try:
                if self.root.winfo_exists():
                    self._tick_job = self.root.after(250, self._tick)
            except tk.TclError:
                pass  # closed meanwhile

    def close(self):
        try:
            self.sync.stop()  # hand the output back before disconnecting
        finally:
            self.connection.stop()
            if self._tick_job is not None:
                self.root.after_cancel(self._tick_job)
                self._tick_job = None
            self.root.destroy()


def enable_dpi_awareness():
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass


def main():
    requests = queue.SimpleQueue()
    # S2P disabling or removing the tool sets its quit event.
    instance = SingleInstance(
        lambda: requests.put("show"), INSTANCE_EVENT, on_quit=lambda: requests.put("exit"),
    )
    if not instance.acquire():
        return  # the running copy shows its window instead
    try:
        enable_dpi_awareness()
        root = tk.Tk()
        SimApp(root, show_requests=requests)
        root.mainloop()
    finally:
        instance.release()


if __name__ == "__main__":
    main()
