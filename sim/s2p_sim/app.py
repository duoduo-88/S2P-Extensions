"""S2P-Sim-Hardware: send S2P's keyboard/mouse mappings through the ESP32."""

from __future__ import annotations

import os
import queue
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from s2p_ext import AutoConnection, ExtensionClient
from s2p_ext.single_instance import SingleInstance
from s2p_ext.tray import SystemTrayIcon

from . import __version__
from .i18n import DISABLE_FIRMWARE_PROMPT, ENABLE_FIRMWARE_PROMPT, NOTICE, Translator
from .settings import AppSettings, data_directory
from .sync import HardwareSync, output_route

APP_NAME = "S2P-Sim-Hardware"  # product name; never translated
APP_TITLE = f"{APP_NAME} v{__version__}"
ASSETS = Path(__file__).resolve().parent / "assets"
INSTANCE_EVENT = "Local\\S2P-Sim-Hardware.Show"
BACKGROUND_ENV = "S2P_EXTENSION_BACKGROUND"  # set by S2P when it starts us itself
REJECT_REASON = {
    "unauthorized": "未授權（請先把此工具加入 S2P 的擴充工具清單）",
    # Also what S2P before 0.8.4 answers: it does not know the permission.
    "permission_denied": "S2P 未允許「實體鍵鼠輸出」權限（請在 S2P 擴充工具視窗勾選；需要 S2P-XInput-Lite 0.8.4 以上）",
    "user_disconnected": "已在 S2P 中手動中斷",
    "already_connected": "此工具已有另一份在執行",
    "unsupported_protocol": "協定版本不相容",
}
REASON = {
    "no_esp32": "目前不是 ESP32 橋接連線",
    "firmware_unsupported": "ESP32 韌體不支援（需要 S2P-FW 1.0.10 以上）",
    "firmware_disabled": "ESP32 尚未啟用鍵鼠介面",
    "restart_required": "請重新插拔 ESP32 並在 S2P 重啟連線，讓設定生效",
    "in_use": "另一個擴充工具正在使用實體輸出",
    "firmware_write_failed": "寫入 ESP32 設定失敗",
    "transport_failed": "傳送到 ESP32 失敗，已改回軟體模擬",
    "transport_lost": "ESP32 連線中斷，已改回軟體模擬",
    "firmware_saved": "已寫入 ESP32 設定",
}
ROUTE_LABEL = {"hardware": "實體", "injected": "軟體模擬", "mixed": "部分軟體模擬"}
COLORS = {"connected": "#138A36", "connecting": "#D97A00", "rejected": "#C62828"}


def started_in_background():
    """S2P starts enabled tools with the connection; then stay in the tray."""
    return os.environ.get(BACKGROUND_ENV) == "1" or "--background" in sys.argv[1:]


def center_window(window, parent=None):
    window.update_idletasks()
    width, height = window.winfo_reqwidth(), window.winfo_reqheight()
    if parent is not None and parent.winfo_viewable():
        x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
    else:
        x = (window.winfo_screenwidth() - width) // 2
        y = (window.winfo_screenheight() - height) // 3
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


def default_tray(app):
    return SystemTrayIcon(
        APP_TITLE, show_label=app.tr("顯示"), exit_label=app.tr("結束"),
        icon_path=ASSETS / "icon.ico",
    )


def firmware_text(status):
    """(text, button text or None, enable value) for the firmware row."""
    if not status or not status.get("firmware_supported"):
        return None
    enabled = bool(status.get("firmware_enabled"))
    if status.get("restart_required"):
        text = ("已設定開啟，請重新插拔 ESP32 並在 S2P 重啟連線" if enabled
                else "已設定關閉，請重新插拔 ESP32 並在 S2P 重啟連線")
    else:
        text = "已啟用" if enabled else "未啟用"
    button = "在 ESP32 停用" if enabled else "在 ESP32 啟用"
    return text, button, not enabled


def output_text(status, connected):
    """(source text, reason source text or "") for the output state line."""
    if not connected:
        return "等待 S2P-XInput-Lite…", ""
    if status and status.get("active"):
        return "實體輸出中：映射的按鍵從 ESP32 的 USB 鍵盤與滑鼠送出", ""
    reason = (status or {}).get("error") or (status or {}).get("reason") or ""
    if not reason and status and not status.get("available"):
        reason = "firmware_disabled" if status.get("firmware_supported") else "firmware_unsupported"
    if reason in REASON:
        return "軟體模擬中：{reason}", REASON[reason]
    return "軟體模擬中", ""


class SimApp:
    def __init__(self, root, data_dir=None, connection_factory=AutoConnection,
                 sync_factory=HardwareSync, tray_factory=default_tray,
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
        root.minsize(int(520 * self.scale), int(380 * self.scale))
        # X keeps the tool (and the hardware output) running in the tray.
        root.protocol("WM_DELETE_WINDOW", self.hide_to_tray)
        self.body = None
        if start_hidden is None:
            start_hidden = started_in_background()
        start_hidden = start_hidden and self.settings.notice_accepted
        if start_hidden:
            root.withdraw()
        self.build()
        center_window(root)
        if not self.settings.notice_accepted and not self.show_notice():
            self.root.after_idle(self.close)
            return
        self.tray = tray_factory(self) if tray_factory else None
        if self.tray is not None and not self.tray.start():
            self.tray = None
        if start_hidden:
            if self.tray is not None and self.tray.show():
                self._hidden = True
            else:
                root.deiconify()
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

        ttk.Label(body, text=tr("連線")).grid(row=0, column=0, sticky="w", padx=(0, 10))
        self.connection_label = tk.Label(body, text="", anchor="w", justify="left")
        self.connection_label.grid(row=0, column=1, sticky="ew")
        ttk.Button(
            body, text="En" if self.settings.language == "zh" else "中", width=4,
            command=self.toggle_language,
        ).grid(row=0, column=2, sticky="e")

        ttk.Label(body, text=tr("ESP32 鍵鼠介面")).grid(
            row=1, column=0, sticky="w", padx=(0, 10), pady=(10, 0))
        self.firmware_label = ttk.Label(body, text="—")
        self.firmware_label.grid(row=1, column=1, sticky="w", pady=(10, 0))
        self.firmware_button = ttk.Button(body, text=tr("在 ESP32 啟用"), command=self.toggle_firmware)
        self.firmware_button.grid(row=1, column=2, sticky="e", pady=(10, 0))

        ttk.Label(body, text=tr("實體輸出")).grid(
            row=2, column=0, sticky="nw", padx=(0, 10), pady=(10, 0))
        self.use_var = tk.BooleanVar(value=self.settings.use_hardware)
        ttk.Checkbutton(
            body, text=tr("使用實體鍵鼠輸出"), variable=self.use_var, command=self.toggle_output,
        ).grid(row=2, column=1, columnspan=2, sticky="w", pady=(10, 0))
        self.output_label = ttk.Label(body, text="", wraplength=self._px(460), justify="left")
        self.output_label.grid(row=3, column=1, columnspan=2, sticky="w", pady=(2, 0))

        ttk.Label(body, text=tr("按鍵映射")).grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(14, 4))
        columns = ("button", "type", "target", "output")
        tree = ttk.Treeview(body, columns=columns, show="headings", height=8, selectmode="none")
        for column, title, width in zip(columns, ("按鍵", "類型", "目標", "輸出"), (90, 80, 180, 110)):
            tree.heading(column, text=tr(title))
            tree.column(column, width=self._px(width), stretch=column == "target")
        tree.grid(row=5, column=0, columnspan=3, sticky="nsew")
        self.tree = tree
        self.mapping_note = ttk.Label(body, text="", wraplength=self._px(500), justify="left")
        self.mapping_note.grid(row=6, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self._render()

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
        firmware = firmware_text(status)
        if firmware is None:
            reason = (status or {}).get("reason") if status else ""
            self.firmware_label.configure(
                text=tr(REASON[reason]) if reason in REASON else "—")
            self.firmware_button.state(["disabled"])
            self._firmware_enable = None
        else:
            label, button, enable = firmware
            self.firmware_label.configure(text=tr(label))
            self.firmware_button.configure(text=tr(button))
            self.firmware_button.state(["!disabled"])
            self._firmware_enable = enable

        line, reason = output_text(status, snapshot.connected and snapshot.granted)
        self.output_label.configure(text=tr(line).format(reason=tr(reason)) if reason else tr(line))

        rows = tuple(snapshot.mappings)
        if rows != self._shown:
            self._shown = rows
            self.tree.delete(*self.tree.get_children())
            routes = set()
            for item in rows:
                kind = item.get("kind", "")
                route = output_route(kind, item.get("target"))
                routes.add(route)
                self.tree.insert("", "end", values=(
                    item.get("button", ""),
                    tr({"keyboard": "鍵盤", "mouse": "滑鼠"}.get(kind, kind)),
                    item.get("target", ""),
                    tr(ROUTE_LABEL[route]),
                ))
            notes = []
            if not rows and snapshot.granted:
                notes.append(tr("目前方案沒有映射到鍵盤或滑鼠的按鍵。"))
            if routes & {"injected", "mixed"}:
                notes.append(tr("媒體鍵與音量鍵沒有 USB 鍵盤代碼，仍由 S2P 軟體模擬。"))
            self.mapping_note.configure(text="\n".join(notes))

    # -- actions ----------------------------------------------------------------

    def toggle_output(self):
        self.settings.use_hardware = bool(self.use_var.get())
        self._persist_settings()
        self.sync.set_wanted(self.settings.use_hardware)

    def toggle_firmware(self):
        enable = getattr(self, "_firmware_enable", None)
        if enable is None:
            return
        tr = self.tr
        title, text = (
            ("在 ESP32 啟用鍵鼠介面", ENABLE_FIRMWARE_PROMPT) if enable
            else ("在 ESP32 停用鍵鼠介面", DISABLE_FIRMWARE_PROMPT)
        )
        if messagebox.askyesno(tr(title), tr(text), parent=self.root):
            self.sync.request_firmware(enable)

    def toggle_language(self):
        self.settings.language = "en" if self.settings.language == "zh" else "zh"
        self.tr.language = self.settings.language
        self._persist_settings()
        if getattr(self, "tray", None) is not None:
            self.tray.update_labels(self.tr("顯示"), self.tr("結束"))
        self.build()

    def show_notice(self):
        tr = self.tr
        notice = NOTICE[self.settings.language]
        dialog = tk.Toplevel(self.root)
        dialog.withdraw()
        dialog.title(tr("使用聲明"))
        dialog.transient(self.root)
        dialog.resizable(False, False)
        if self._icons:
            dialog.iconphoto(False, *self._icons)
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
        center_window(dialog, self.root)
        dialog.deiconify()
        dialog.grab_set()
        ok.focus_set()
        self.root.wait_window(dialog)
        if accepted.get():
            self.settings.notice_accepted = True
            self._persist_settings()
        return accepted.get()

    def _persist_settings(self):
        try:
            self.settings.save(self.settings_path)
        except OSError:
            pass

    # -- window / tray ------------------------------------------------------------

    def hide_to_tray(self):
        if self.tray is None or not self.tray.show():
            self.close()
            return
        self.root.withdraw()
        self._hidden = True
        if not self.settings.tray_hint_shown:
            self.settings.tray_hint_shown = True
            self._persist_settings()
            messagebox.showinfo(APP_TITLE, self.tr(
                "S2P-Sim-Hardware 會在系統匣繼續執行，實體輸出維持有效。\n"
                "在系統匣圖示按右鍵選「結束」才會完全關閉，S2P 隨即改回軟體模擬。"
            ))

    def show_window(self):
        if self.tray is not None:
            self.tray.hide()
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
        if self.tray is None:
            return True
        while True:
            action = self.tray.get_action()
            if action is None:
                return True
            if action == "show":
                self.show_window()
            elif action == "exit":
                self.close()
                return False

    def _tick(self):
        self._tick_job = None
        try:
            if not self.root.winfo_exists():
                return
        except tk.TclError:
            return
        if not self._handle_window_requests():
            return
        self._render()
        self._tick_job = self.root.after(250, self._tick)

    def close(self):
        try:
            self.sync.stop()  # hand the output back before disconnecting
        finally:
            if getattr(self, "tray", None) is not None:
                self.tray.stop()
                self.tray = None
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
    instance = SingleInstance(lambda: requests.put("show"), INSTANCE_EVENT)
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
