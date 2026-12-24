"""S2P-KBM-Macro: keyboard/mouse macros started by controller buttons."""

from __future__ import annotations

import os
import queue
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from tkinter import font as tkfont

from s2p_ext import AutoConnection, ExtensionClient, S2PError
from s2p_ext.help_tip import HelpTip
from s2p_ext.messages import UserMessageError, error_text
from s2p_ext.single_instance import SingleInstance
from s2p_ext.window import (
    answer_requests_during,
    bring_to_front,
    center_window,
    enable_dpi_awareness,
    own_window_at,
    place_fixed,
)

from . import __version__
from .engine import KeyboardMouseRecorder, MacroPlayer, TriggerMonitor
from .i18n import NOTICE, Translator
from .keys import MOUSE_ORDER, SWITCH_BUTTON_ORDER, format_keys, parse_keys
from .model import (
    MAX_FILE_STEM,
    MAX_KEYS,
    MAX_STEP_MS,
    MAX_STEPS,
    MIN_STEP_MS,
    Macro,
    MacroFormatError,
    MacroLibrary,
    Step,
    parse_int,
)
from .settings import GAME_INPUT_RATES, AppSettings, data_directory

APP_NAME = "S2P-KBM-Macro"  # product name; never translated
APP_TITLE = f"{APP_NAME} v{__version__}"
ASSETS = Path(__file__).resolve().parent / "assets"
INSTANCE_EVENT = "Local\\S2P-KBM-Macro.Show"
BACKGROUND_ENV = "S2P_EXTENSION_BACKGROUND"
CAPABILITIES = ("read", "desktop_input")
REJECT_REASON = {
    "unauthorized": "未授權（請先把此工具加入 S2P 的擴充工具清單）",
    # Also what S2P before 0.8.4 answers: it does not know desktop_input.
    "permission_denied": "請在 S2P 擴充工具視窗允許「送出鍵盤／滑鼠」與「讀取控制器狀態」",
    "user_disconnected": "已在 S2P 中手動中斷",
    "already_connected": "此工具已有另一份在執行",
    "unsupported_protocol": "協定版本不相容",
}
UNSAVED = "巨集「{name}」尚未存檔，結束工具前請先按「匯出...」保存。"
MOUSE_LABEL = {"LEFT": "左鍵", "RIGHT": "右鍵", "MIDDLE": "中鍵"}
# Steps shorter than the selected game input rate's GAME_INPUT_RATES value may
# be missed by some games; they are shown in this color (as in S2P-Joystick-Macro).
SHORT_STEP_COLOR = "#B45309"
GAME_INPUT_HELP = (
    "遊戲每秒讀取輸入幾次，不一定等於畫面 FPS。\n\n"
    "大多數遊戲以按鍵事件讀取鍵盤與滑鼠，很短的按鍵也收得到。但每幀讀取一次按鍵狀態的遊戲，"
    "或使用實體鍵鼠輸出（S2P-Sim-Hardware）時，短於一次讀取間隔的按鍵或停頓可能被漏掉。\n\n"
    "短於下列長度的步驟會以橘色標示：{limits}。\n\n"
    "不確定時選 60 Hz，或用巨集實測：\n"
    "1. 做一個 40 步的巨集：10 ms 按鍵與 100 ms 以上不按鍵交替 20 次；停頓要比該動作的冷卻時間長。\n"
    "2. 數遊戲做出反應的次數，例如角色跳了幾下、開了幾槍。\n"
    "3. 約 6 次有反應是 30 Hz，約 12 次是 60 Hz；20 次都有反應就選 144 Hz 以上。"
)
COLORS = {"connected": "#138A36", "connecting": "#D97A00", "rejected": "#C62828"}


def started_in_background():
    return os.environ.get(BACKGROUND_ENV) == "1" or "--background" in sys.argv[1:]


def make_icon(master, kind, size, color):
    """Record/play/stop glyph, the same as S2P-Joystick-Macro's buttons."""
    image = tk.PhotoImage(master=master, width=size, height=size)
    radius = (size - 1) / 2.0
    for row in range(size):
        if kind == "record":
            dy = row - radius
            span = (radius * radius - dy * dy) ** 0.5 if abs(dy) <= radius else -1
            left, right = round(radius - span), round(radius + span) + 1
        elif kind == "play":
            half = size / 2.0
            reach = (1 - abs(row + 0.5 - half) / half) * (size * 0.9)
            left, right = round(size * 0.1), round(size * 0.1 + reach)
        else:  # stop
            inset = round(size * 0.12)
            left, right = inset, size - inset
            if row < inset or row >= size - inset:
                continue
        if right > left:
            image.put(color, to=(left, row, right, row + 1))
    return image


class KbmApp:
    def __init__(self, root, data_dir=None, connection_factory=AutoConnection,
                 recorder_factory=KeyboardMouseRecorder,
                 show_requests=None, start_hidden=None):
        self.root = root
        self._show_requests = show_requests if show_requests is not None else queue.SimpleQueue()
        self._hidden = False
        self.data_dir = Path(data_dir) if data_dir else data_directory()
        self.settings_path = self.data_dir / "settings.json"
        self.settings = AppSettings.load(self.settings_path)
        self.library = MacroLibrary(self.data_dir / "kbm_macros")
        self.tr = Translator(self.settings.language)
        self.macro = None
        self._unsaved = {}  # name -> macro whose steps could not be saved
        self.recorder = None
        self._recorder_factory = recorder_factory
        self.player = MacroPlayer(self._send, self._release)
        self._finished = queue.SimpleQueue()
        self._trigger_events = queue.SimpleQueue()
        self._trigger_monitor = None
        self._trigger_held = frozenset()  # buttons the last monitor saw held
        self._triggers = {}
        self._hold_playing = None   # name of the macro a held trigger is repeating
        self._status = ("就緒", {})
        self._connection_state = ("connecting", "")
        self._drawn = None  # (rows, ms, short steps) of a recording already shown
        self.connection = connection_factory(
            self._make_client, self._on_connection,
            on_host_exit=lambda: self._show_requests.put("exit"),
        )
        self._tick_job = None
        self._closed = False
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
        root.title(APP_TITLE)
        self._set_window_icon()
        # X only closes the window: the tool keeps running (controller triggers
        # still work), and S2P's tray menu or Open shows it again.
        root.protocol("WM_DELETE_WINDOW", self.hide_window)
        root.bind("<Escape>", lambda _event: self.stop_all())
        self.body = None
        if start_hidden is None:
            start_hidden = started_in_background()
        start_hidden = start_hidden and self.settings.notice_accepted
        if start_hidden:
            root.withdraw()
        self.build()
        self._update_minsize()
        # The same size and layout as S2P-Joystick-Macro.
        place_fixed(root, self._px(729), self._px(649))
        if not self.settings.notice_accepted and not self.show_notice():
            self.root.after_idle(self.close)
            return
        if start_hidden:
            self._hidden = True  # S2P started it; S2P's tray menu or Open shows it
        self.connection.start()
        self._tick_job = self.root.after(100, self._tick)

    def _set_window_icon(self):
        try:
            self._icons = [tk.PhotoImage(master=self.root, file=str(ASSETS / f"icon{size}.png"))
                           for size in (64, 32, 16)]
            self.root.iconphoto(True, *self._icons)
        except tk.TclError:
            self._icons = []

    def _px(self, value):
        return int(value * self.scale)

    def _update_minsize(self):
        """Never narrower than the widest row of this language needs (every
        label and button readable), and 512 px plus the second line of the
        connection status, so the smallest window keeps its step rows."""
        root = self.root
        # Without the trigger text: a long one wraps instead (_wrap_trigger).
        trigger = self.trigger_label.cget("text")
        self.trigger_label.configure(text="")
        root.update_idletasks()
        line = tkfont.nametofont("TkDefaultFont").metrics("linespace")
        root.minsize(max(self._px(640), root.winfo_reqwidth()), self._px(512) + line)
        self.trigger_label.configure(text=trigger)
        root.update_idletasks()

    # -- connection -------------------------------------------------------------

    def _make_client(self):
        return ExtensionClient(APP_NAME, __version__, capabilities=CAPABILITIES)

    def _on_connection(self, state, detail):
        self._connection_state = (state, detail)  # background thread: store only

    @property
    def client(self):
        client = self.connection.client
        return client if client is not None and client.connected else None

    def _send(self, keys, mouse):
        client = self.client
        if client is None:
            raise ConnectionError(self.tr("尚未連接 S2P-XInput-Lite。"))
        client.send_desktop_state(keys, mouse)

    def _release(self):
        client = self.client
        if client is not None:
            client.send_desktop_state((), ())

    # -- UI ---------------------------------------------------------------------

    def build(self):
        """The same layout as S2P-Joystick-Macro: macros on the left; steps,
        record/play and status on the right."""
        tr = self.tr
        if self.body is not None:
            self.body.destroy()
        size = max(9, self._px(10)) | 1
        self._images = {
            "record": make_icon(self.root, "record", size, "#C62828"),
            "play": make_icon(self.root, "play", size, "#138A36"),
            "stop": make_icon(self.root, "stop", size, "#444444"),
        }
        body = ttk.Frame(self.root, padding=10)
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        self.body = body

        # -- left: one tall macro list ------------------------------------------
        left = ttk.LabelFrame(body, text=tr("巨集"), padding=8)
        left.grid(row=0, column=0, rowspan=3, sticky="nsew", padx=(0, 8))
        left.rowconfigure(0, weight=1)
        left.columnconfigure(0, weight=1, uniform="macro_buttons")
        left.columnconfigure(1, weight=1, uniform="macro_buttons")
        macro_box = ttk.Frame(left)
        macro_box.grid(row=0, column=0, columnspan=2, sticky="nsew")
        macro_box.columnconfigure(0, weight=1)
        macro_box.rowconfigure(0, weight=1)
        self.macro_list = tk.Listbox(macro_box, width=18, exportselection=False, activestyle="none")
        self.macro_list.grid(row=0, column=0, sticky="nsew")
        macro_scroll = ttk.Scrollbar(macro_box, orient="vertical", command=self.macro_list.yview)
        macro_scroll.grid(row=0, column=1, sticky="ns")
        self.macro_list.configure(yscrollcommand=macro_scroll.set)
        self.macro_list.bind("<<ListboxSelect>>", lambda _event: self.select_macro())
        ttk.Button(left, text=tr("新增"), command=self.new_macro).grid(
            row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        for row, pair in enumerate((
            (("重新命名", self.rename_macro), ("刪除", self.delete_macro)),
            (("匯入...", self.import_macro), ("匯出...", self.export_macro)),
        ), start=2):
            for column, (text, command) in enumerate(pair):
                ttk.Button(left, text=tr(text), command=command).grid(
                    row=row, column=column, sticky="ew", pady=(6, 0),
                    padx=(0, 3) if column == 0 else (3, 0),
                )

        # -- right top: steps ---------------------------------------------------
        steps = ttk.LabelFrame(body, text=tr("步驟"), padding=8)
        steps.grid(row=0, column=1, sticky="nsew")
        steps.columnconfigure(0, weight=1)
        steps.rowconfigure(0, weight=1)
        columns = ("index", "keys", "mouse", "hold")
        # 11 rows asked for: with the game input rate row the window keeps its
        # fixed size; the list still fills the space it gets.
        tree = ttk.Treeview(steps, columns=columns, show="headings", selectmode="extended", height=11)
        for column, title, width in zip(columns, ("#", "按鍵", "滑鼠", "持續 ms"), (30, 200, 90, 70)):
            tree.heading(column, text=tr(title))
            tree.column(column, width=self._px(width), stretch=column == "keys",
                        anchor="e" if column in ("index", "hold") else "w")
        tree.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(steps, orient="vertical", command=tree.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        tree.configure(yscrollcommand=scroll.set)
        tree.bind("<Double-1>", lambda _event: self.edit_step())
        tree.tag_configure("short", foreground=SHORT_STEP_COLOR)
        self.tree = tree
        row = ttk.Frame(steps)
        row.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        for label, command in (("新增", self.add_step), ("編輯", self.edit_step), ("刪除", self.delete_steps),
                               ("上移", lambda: self.move_step(-1)), ("下移", lambda: self.move_step(1))):
            ttk.Button(row, text=tr(label), command=command, width=6).pack(side="left", padx=(0, 4))
        self.total_label = ttk.Label(row, text="")
        self.total_label.pack(side="right")
        rate_row = ttk.Frame(steps)
        rate_row.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        ttk.Label(rate_row, text=tr("遊戲讀取頻率")).pack(side="left")
        self._rate_labels = {hz: self._rate_label(hz) for hz in GAME_INPUT_RATES}
        self.game_input_var = tk.StringVar(value=self._rate_labels[self.settings.game_input_hz])
        rate_box = ttk.Combobox(
            rate_row, width=10, state="readonly", textvariable=self.game_input_var,
            values=list(self._rate_labels.values()),
        )
        rate_box.pack(side="left", padx=(6, 4))
        rate_box.bind("<<ComboboxSelected>>", lambda _event: self.set_game_input_rate())
        self.rate_help = HelpTip(rate_row, tr(GAME_INPUT_HELP).format(limits=self._limits_text()))
        self.rate_help.label.pack(side="left", padx=(0, 12))
        self.short_label = ttk.Label(rate_row, text="", foreground=SHORT_STEP_COLOR)
        self.short_label.pack(side="left")

        # -- right middle: record / play -------------------------------------
        controls = ttk.LabelFrame(body, text=tr("錄製與播放"), padding=8)
        controls.grid(row=1, column=1, sticky="ew", pady=(8, 0))
        row = ttk.Frame(controls)
        row.pack(fill="x")
        self.record_button = ttk.Button(row, text=tr("錄製"), image=self._images["record"],
                                        compound="left", command=self.start_recording)
        self.record_button.pack(side="left")
        self.play_button = ttk.Button(row, text=tr("播放"), image=self._images["play"],
                                      compound="left", command=self.play_selected)
        self.play_button.pack(side="left", padx=(6, 0))
        self.stop_button = ttk.Button(row, text=tr("停止"), image=self._images["stop"],
                                      compound="left", command=self.stop_all)
        self.stop_button.pack(side="left", padx=(6, 0))

        row = ttk.Frame(controls)
        row.pack(fill="x", pady=(8, 0))
        self.gap_label = ttk.Label(row, text=tr("重複間隔 ms"))
        self.gap_label.pack(side="left")
        self.gap_var = tk.StringVar(value=str(self.settings.loop_gap_ms))
        gap = ttk.Spinbox(row, from_=0, to=5000, increment=10, width=5, textvariable=self.gap_var,
                          command=self._gap_changed)
        gap.pack(side="left", padx=(6, 0))
        gap.bind("<FocusOut>", lambda _event: self._gap_changed())
        # Typing a value updates the short-step note at once; it is saved when
        # it is used or the field loses the focus.
        self.gap_var.trace_add("write", lambda *_args: self._update_short_note())
        ttk.Label(row, text=tr("（按住重複時，兩次播放之間的停頓）"), foreground="#666666").pack(
            side="left", padx=(4, 0))

        row = ttk.Frame(controls)
        row.pack(fill="x", pady=(8, 0))
        self.triggers_var = tk.BooleanVar(value=self.settings.triggers_enabled)
        ttk.Checkbutton(row, text=tr("啟用手把觸發"), variable=self.triggers_var,
                        command=self._triggers_toggled).pack(side="left")
        ttk.Label(row, text=tr("觸發鍵")).pack(side="left", padx=(14, 0))
        self.trigger_label = ttk.Label(row, text="", justify="left")
        self.trigger_label.pack(side="left", padx=(6, 0))
        row.bind("<Configure>", lambda _event: self.root.after_idle(self._wrap_trigger))
        # Right after the current trigger, not pushed to the far edge.
        ttk.Button(row, text=tr("設定觸發鍵..."), command=self.edit_trigger).pack(side="left", padx=(12, 0))

        # -- right bottom: status ---------------------------------------------------
        status = ttk.LabelFrame(body, text=tr("狀態"), padding=8)
        status.grid(row=2, column=1, sticky="ew", pady=(8, 0))
        status.columnconfigure(1, weight=1)
        ttk.Label(status, text=tr("連線")).grid(row=0, column=0, sticky="nw")
        # Two lines: some refusals do not fit on one.
        self.connection_label = tk.Label(status, text="", anchor="nw", justify="left", height=2)
        self.connection_label.grid(row=0, column=1, sticky="nw", padx=(8, 0))
        self.language_button = ttk.Button(
            status, text="En" if self.settings.language == "zh" else "中", width=4,
            command=self.toggle_language)
        self.language_button.grid(row=0, column=2, sticky="ne")
        ttk.Label(status, text=tr("目前")).grid(row=1, column=0, sticky="nw", pady=(4, 0))
        # Two fixed lines: status changes never resize or re-flow the window.
        self.status_label = tk.Label(status, text="", anchor="nw", justify="left", height=2,
                                     wraplength=self._px(430))
        self.status_label.grid(row=1, column=1, columnspan=2, sticky="new", padx=(8, 0), pady=(4, 0))
        self.tip_label = ttk.Label(
            status, foreground="#666666", wraplength=self._px(480), justify="left",
            text=tr("提示：在此視窗按 Esc 可立即停止播放。使用前請確認遊戲與服務規範，使用後果由使用者自行負責。"),
        )
        self.tip_label.grid(row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))
        status.bind("<Configure>", lambda _event: self.root.after_idle(self._wrap_status))

        self.refresh_macro_list(self.macro.name if self.macro else self.settings.last_macro)

    def _wrap_status(self):
        """Wrap the status texts at the width they have in this window."""
        if not self.connection_label.winfo_exists():
            return
        inner = self.connection_label.master.winfo_width() - self._px(20)  # padding and border
        text = inner - self.connection_label.winfo_x() + self._px(8)
        self.connection_label.configure(
            wraplength=max(self._px(120), text - self.language_button.winfo_reqwidth() - self._px(8)))
        self.status_label.configure(wraplength=max(self._px(120), text))
        self.tip_label.configure(wraplength=max(self._px(120), inner))

    # -- macro list ---------------------------------------------------------------

    def refresh_macro_list(self, select=None):
        names = self.library.names()
        names += [name for name in self._unsaved if name not in names]
        self.macro_list.delete(0, "end")
        for name in names:
            self.macro_list.insert("end", name)
        if select in names:
            index = names.index(select)
            self.macro_list.selection_set(index)
            self.macro_list.see(index)
        self.select_macro()
        self._set_triggers(self.library.trigger_settings())

    def select_macro(self):
        if self.recorder is not None:
            # The recording goes into this macro: keep showing it as selected.
            names = self.macro_list.get(0, "end")
            self.macro_list.selection_clear(0, "end")
            if self.macro.name in names:
                self.macro_list.selection_set(names.index(self.macro.name))
            return
        selection = self.macro_list.curselection()
        self.macro = None
        if selection:
            name = self.macro_list.get(selection[0])
            try:
                self.macro = self._load(name)
            except (OSError, MacroFormatError) as exc:
                self._message(self.tr("無法讀取巨集：{error}").format(error=error_text(exc, self.tr)))
            else:
                self.settings.last_macro = name
                self._persist_settings()
                if name in self._unsaved and not self.player.running:
                    self._set_status(UNSAVED, name=name)
        self.refresh_steps()
        self._show_trigger()

    def _load(self, name):
        return self._unsaved.get(name) or self.library.load(name)

    def _show_trigger(self):
        trigger = self.macro.trigger if self.macro else ()
        text = " + ".join(trigger) if trigger else self.tr("未設定")
        if trigger:
            text += self.tr("（按住時重複）") if self.macro.trigger_mode == "hold" else self.tr("（按一下播放一次）")
        self.trigger_label.configure(text=text, foreground="" if trigger else "#888888")
        self._wrap_trigger()

    def _wrap_trigger(self):
        """Let a long trigger take a second line instead of being cut off."""
        label = self.trigger_label
        if not label.winfo_exists():
            return
        row = label.master
        if row.winfo_width() <= 1:
            return  # not laid out yet
        others = sum(child.winfo_reqwidth() for child in row.winfo_children() if child is not label)
        room = row.winfo_width() - others - self._px(6 + 14 + 12)  # the row's padding
        label.configure(wraplength=max(self._px(120), room))

    def refresh_steps(self, steps=None, select=()):
        if steps is None:
            steps = self.macro.steps if self.macro else []
        recording = self.recorder is not None
        # While recording, the last step is still growing: not short yet.
        settled = max(0, len(steps) - 1) if recording else len(steps)
        first, total, shorts = 0, 0, 0
        if recording and self._drawn is not None:
            # A recording only adds steps: drawing all of them again for every
            # update would stall the window.  Only the growing row is replaced.
            first, total, shorts = self._drawn
            if self.tree.exists(str(first)):
                self.tree.delete(str(first))
        else:
            self.tree.delete(*self.tree.get_children())
        self._drawn = (first, total, shorts) if recording else None
        for index in range(first, len(steps)):
            step = steps[index]
            short = index < settled and step.duration_ms < self.short_step_ms
            total += step.duration_ms
            shorts += short
            if recording and index < settled:
                self._drawn = (index + 1, total, shorts)
            self.tree.insert("", "end", iid=str(index), values=(
                index + 1, format_keys(step.keys) or "—",
                " + ".join(self.tr(MOUSE_LABEL[name]) for name in step.mouse) or "—",
                step.duration_ms,
            ), tags=("short",) if short else ())
        self._short_steps = shorts
        self._update_short_note()
        for index in select:
            if 0 <= index < len(steps):
                self.tree.selection_add(str(index))
        self.total_label.configure(text=self.tr("共 {count} 步，總長 {seconds:.2f} 秒").format(
            count=len(steps), seconds=total / 1000))

    def _save_macro(self):
        """True when saved; otherwise a message says why not."""
        try:
            self.library.save(self.macro)
        except (OSError, MacroFormatError) as exc:
            # Shown from its own event: a recording is saved inside _tick, and
            # waiting for the dialog there would stop the timer.
            text = self.tr("無法儲存巨集：{error}").format(error=error_text(exc, self.tr))
            self.root.after(0, lambda: self._message(text))
            return False
        self._forget_unsaved(self.macro.name)
        self._set_triggers(self.library.trigger_settings())
        return True

    def _ask_name(self, title, initial=""):
        dialog = self._new_dialog(title)
        frame = ttk.Frame(dialog, padding=14)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=self.tr("名稱")).grid(row=0, column=0, sticky="w")
        value = tk.StringVar(value=initial)
        entry = ttk.Entry(frame, textvariable=value, width=32)
        entry.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        result = []

        def accept():
            name = value.get().strip()
            if name:
                result.append(name)
                dialog.destroy()

        self._dialog_buttons(frame, 1, accept, dialog.destroy)
        dialog.bind("<Return>", lambda _event: accept())
        self._show_dialog(dialog, entry)
        return result[0] if result else None

    def _save_steps(self):
        """Save new or edited steps.  When that fails they are kept for as long
        as the tool runs, whatever is selected, so they can still be exported."""
        self._unsaved[self.macro.name] = self.macro
        saved = self._save_macro()
        if not saved:
            self._set_status(UNSAVED, name=self.macro.name)
        return saved

    def _forget_unsaved(self, name):
        if self._unsaved.pop(name, None) is not None and self._status[0].startswith(UNSAVED) and (
                self._status[1]["name"] == name):
            self._set_status("就緒")

    def _name_taken(self, name):
        return self.library.exists(name) or any(
            self.library.same_file(name, other) for other in self._unsaved)

    def _unique(self, name, current=None):
        same = current and self.library.same_file(name, current)  # for example only a -> A
        if not same and self._name_taken(name):
            self._message(self.tr("已有同名巨集。"))
            return False
        return True

    def new_macro(self):
        if self._busy():
            return
        name = self._ask_name(self.tr("新增巨集"))
        if name and self._unique(name):
            self.macro = Macro(name)
            self._save_macro()
            self.refresh_macro_list(name)

    def rename_macro(self):
        if self.macro is None or self._busy():
            return
        old = self.macro.name
        name = self._ask_name(self.tr("重新命名"), old)
        if name and name != old and self._unique(name, old):
            if old in self._unsaved and not self._save_macro():
                return  # its file does not hold these steps
            try:
                self.library.rename(old, name)
            except (OSError, MacroFormatError) as exc:
                self._message(self.tr("無法重新命名巨集：{error}").format(
                    error=error_text(exc, self.tr)))
                return
            self.refresh_macro_list(name)  # stops it when a held trigger plays it
            if self.player.name == old:
                # Playing it: its trigger must still stop it under the new name.
                self.player.name = name
                if self._status[0] == "播放中：{name}":
                    self._set_status("播放中：{name}", name=name)

    def _free_name(self, base):
        name, number = base, 2
        while self._name_taken(name):
            # Within the part of the name its file name keeps, or a long name
            # would lead to the same file with every number.
            suffix = f" ({number})"
            name = base[:MAX_FILE_STEM - len(suffix)].rstrip() + suffix
            number += 1
        return name

    def import_macro(self):
        if self._busy():
            return
        path = filedialog.askopenfilename(
            parent=self.root, title=self.tr("匯入..."),
            filetypes=((self.tr("巨集檔案"), "*.json"), (self.tr("所有檔案"), "*.*")),
        )
        if not path:
            return
        try:
            macro = MacroLibrary.load_file(path)
        except (OSError, MacroFormatError) as exc:
            self._message(self.tr("無法讀取巨集：{error}").format(error=error_text(exc, self.tr)))
            return
        macro.name = self._free_name(macro.name)
        twin = next((name for name, (buttons, _mode) in self._triggers.items()
                     if macro.trigger and set(buttons) == set(macro.trigger)), None)
        if twin is not None:
            # Only one of two macros with the same trigger would ever play.
            macro.trigger, macro.trigger_mode = (), "press"
        self.macro = macro
        self._save_macro()
        self.refresh_macro_list(macro.name)
        if twin is not None:
            self._message(self.tr("觸發鍵與「{name}」相同，已清除匯入巨集的觸發鍵。").format(name=twin))

    def export_macro(self):
        if self.macro is None:
            return
        path = filedialog.asksaveasfilename(
            parent=self.root, title=self.tr("匯出..."), defaultextension=".json",
            initialfile=self.library.path_for(self.macro.name).name,
            filetypes=((self.tr("巨集檔案"), "*.json"),),
        )
        if path:
            try:
                MacroLibrary.write_file(self.macro, path)
            except (OSError, MacroFormatError) as exc:
                self._message(self.tr("無法儲存巨集：{error}").format(error=error_text(exc, self.tr)))

    def delete_macro(self):
        if self.macro is None or self._busy():
            return
        if self._message(self.tr("刪除巨集「{name}」？").format(name=self.macro.name), ask=True):
            try:
                self.library.delete(self.macro.name)
            except OSError as exc:
                self._message(self.tr("無法刪除巨集：{error}").format(error=exc))
                return
            self._forget_unsaved(self.macro.name)
            self.macro = None
            self.refresh_macro_list()

    # -- steps --------------------------------------------------------------------

    def _selected_steps(self):
        return sorted(int(item) for item in self.tree.selection())

    def _need_macro(self):
        if self.macro is None:
            self._message(self.tr("請先選擇或新增一個巨集。"))
            return False
        return not self._busy()

    def add_step(self):
        if not self._need_macro():
            return
        if len(self.macro.steps) >= MAX_STEPS:
            self._message(self.tr("已達 {limit} 步上限，無法再新增步驟。").format(limit=MAX_STEPS))
            return
        step = self.edit_step_dialog(Step(100))
        if step is not None:
            selected = self._selected_steps()
            index = selected[-1] + 1 if selected else len(self.macro.steps)
            self.macro.steps.insert(index, step)
            self._save_steps()
            self.refresh_steps(select=(index,))

    def edit_step(self):
        selected = self._selected_steps()
        if not self._need_macro() or len(selected) != 1:
            return
        step = self.edit_step_dialog(self.macro.steps[selected[0]])
        if step is not None:
            self.macro.steps[selected[0]] = step
            self._save_steps()
            self.refresh_steps(select=selected)

    def delete_steps(self):
        selected = self._selected_steps()
        if not self._need_macro() or not selected:
            return
        for index in reversed(selected):
            del self.macro.steps[index]
        self._save_steps()
        self.refresh_steps()

    def move_step(self, offset):
        selected = self._selected_steps()
        if not self._need_macro() or len(selected) != 1:
            return
        index, target = selected[0], selected[0] + offset
        if 0 <= target < len(self.macro.steps):
            steps = self.macro.steps
            steps[index], steps[target] = steps[target], steps[index]
            self._save_steps()
            self.refresh_steps(select=(target,))

    def edit_step_dialog(self, step):
        tr = self.tr
        dialog = self._new_dialog(tr("編輯步驟"))
        frame = ttk.Frame(dialog, padding=14)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=tr("按鍵")).grid(row=0, column=0, sticky="w")
        keys = tk.StringVar(value=format_keys(step.keys))
        entry = ttk.Entry(frame, textvariable=keys, width=30)
        entry.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        ttk.Label(frame, foreground="#666666", wraplength=self._px(360), justify="left",
                  text=tr("以 + 連接，例如 CTRL+C、SHIFT+F1、SPACE；空白表示不按鍵盤。")).grid(
            row=1, column=1, sticky="w", padx=(8, 0), pady=(2, 0))
        ttk.Label(frame, text=tr("滑鼠")).grid(row=2, column=0, sticky="w", pady=(10, 0))
        mouse_row = ttk.Frame(frame)
        mouse_row.grid(row=2, column=1, sticky="w", padx=(8, 0), pady=(10, 0))
        mouse = {}
        for name in MOUSE_ORDER:
            mouse[name] = tk.BooleanVar(value=name in step.mouse)
            ttk.Checkbutton(mouse_row, text=tr(MOUSE_LABEL[name]), variable=mouse[name]).pack(
                side="left", padx=(0, 12))
        ttk.Label(frame, text=tr("持續 ms")).grid(row=3, column=0, sticky="w", pady=(10, 0))
        duration = tk.StringVar(value=str(step.duration_ms))
        ttk.Spinbox(frame, from_=MIN_STEP_MS, to=MAX_STEP_MS, increment=10, width=10,
                    textvariable=duration).grid(row=3, column=1, sticky="w", padx=(8, 0), pady=(10, 0))
        ttk.Label(frame, foreground="#666666", wraplength=self._px(360), justify="left",
                  text=tr("遊戲讀取頻率 {rate}：每個步驟建議至少 {ms} ms，太短時部分遊戲可能讀不到。").format(
                      rate=self._rate_labels[self.settings.game_input_hz], ms=self.short_step_ms)).grid(
            row=4, column=1, sticky="w", padx=(8, 0), pady=(2, 0))
        result = []

        def accept():
            try:
                parsed = parse_keys(keys.get())
                ms = parse_int(duration.get(), MIN_STEP_MS, MAX_STEP_MS, "持續時間")
                result.append(Step(ms, parsed, tuple(name for name, var in mouse.items() if var.get())))
            except UserMessageError as exc:
                self._message(tr("步驟無效：{error}").format(error=error_text(exc, tr)), parent=dialog)
                return
            dialog.destroy()

        self._dialog_buttons(frame, 5, accept, dialog.destroy)
        dialog.bind("<Return>", lambda _event: accept())
        self._show_dialog(dialog, entry)
        return result[0] if result else None

    # -- trigger ------------------------------------------------------------------

    def edit_trigger(self):
        if not self._need_macro():
            return
        tr = self.tr
        dialog = self._new_dialog(tr("設定觸發鍵"))
        frame = ttk.Frame(dialog, padding=14)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, wraplength=self._px(440), justify="left",
                  text=tr("同時按住這些手把按鍵即播放「{name}」。").format(name=self.macro.name)).grid(
            row=0, column=0, sticky="w")
        grid = ttk.Frame(frame)
        grid.grid(row=1, column=0, sticky="w", pady=(10, 0))
        pressed = {}
        for index, name in enumerate(SWITCH_BUTTON_ORDER):
            pressed[name] = tk.BooleanVar(value=name in self.macro.trigger)
            ttk.Checkbutton(grid, text=name, variable=pressed[name]).grid(
                row=index // 7, column=index % 7, sticky="w", padx=(0, 10), pady=1)
        mode = tk.StringVar(value=self.macro.trigger_mode)
        modes = ttk.Frame(frame)
        modes.grid(row=2, column=0, sticky="w", pady=(10, 0))
        for row, (value, label) in enumerate((
            ("press", "按一下：播放一次，播放中再按一次停止"),
            ("hold", "按住時重複：按住時不停重複播放，放開立即停止"),
        )):
            ttk.Radiobutton(modes, text=tr(label), value=value, variable=mode).grid(
                row=row, column=0, sticky="w", pady=1)
        ttk.Label(frame, foreground="#666666", justify="left", wraplength=self._px(440),
                  text=tr("這裡用的是手把本身的按鍵（映射前）。在 S2P 把觸發鍵設成「無」，遊戲就不會收到它。")).grid(
            row=3, column=0, sticky="w", pady=(10, 0))
        result = []

        def accept(clear=False):
            chosen = () if clear else tuple(name for name, var in pressed.items() if var.get())
            for other, (buttons, _mode) in self._triggers.items():
                if chosen and other != self.macro.name and set(buttons) == set(chosen):
                    self._message(tr("這組觸發鍵已用於「{name}」。").format(name=other), parent=dialog)
                    return
            result.append((chosen, "press" if clear else mode.get()))
            dialog.destroy()

        row = ttk.Frame(frame)
        row.grid(row=4, column=0, sticky="ew", pady=(14, 0))
        ttk.Button(row, text=tr("清除"), command=lambda: accept(clear=True)).pack(side="left")
        ttk.Button(row, text=tr("取消"), command=dialog.destroy).pack(side="right")
        ok = ttk.Button(row, text=tr("確定"), command=accept)
        ok.pack(side="right", padx=(0, 6))
        self._show_dialog(dialog, ok)
        if result:
            before = self.macro.trigger, self.macro.trigger_mode
            self.macro.trigger, self.macro.trigger_mode = result[0]
            if not self._save_macro():
                self.macro.trigger, self.macro.trigger_mode = before
            self._show_trigger()

    def _triggers_toggled(self):
        self.settings.triggers_enabled = bool(self.triggers_var.get())
        self._persist_settings()

    def _save_gap(self):
        """Use the gap as typed so far, without touching the field."""
        try:
            value = max(0, min(5000, int(self.gap_var.get())))
        except ValueError:
            return
        if value != self.settings.loop_gap_ms:
            self.settings.loop_gap_ms = value
            self._persist_settings()

    def _gap_changed(self):
        self._save_gap()
        self.gap_var.set(str(self.settings.loop_gap_ms))

    # -- game input rate ------------------------------------------------------------

    @property
    def short_step_ms(self):
        """Shortest step a game that polls at the selected rate always sees."""
        return GAME_INPUT_RATES[self.settings.game_input_hz]

    def _gap_plays_short(self):
        """The released gap between repeats is a step too (none when it is 0)."""
        try:
            gap = int(self.gap_var.get())
        except (ValueError, tk.TclError):
            gap = self.settings.loop_gap_ms
        return 0 < gap < self.short_step_ms

    def _rate_label(self, hz):
        return self.tr("{hz} Hz 以上").format(hz=hz) if hz == max(GAME_INPUT_RATES) else f"{hz} Hz"

    def _limits_text(self):
        """Each GAME_INPUT_RATES limit as text ("66 ms at 30 Hz, ...")."""
        separator = "、" if self.settings.language == "zh" else ", "
        return separator.join(
            self.tr("{rate} 為 {ms} ms").format(rate=self._rate_label(hz), ms=ms)
            for hz, ms in GAME_INPUT_RATES.items()
        )

    def _update_short_note(self):
        label = getattr(self, "short_label", None)
        if label is None or getattr(self, "gap_var", None) is None:
            return
        short = getattr(self, "_short_steps", 0)
        gap_short = self._gap_plays_short()
        if short and gap_short:
            text = self.tr("{short} 個橘色步驟與重複間隔：短於 {ms} ms")
        elif short:
            text = self.tr("{short} 個橘色步驟：短於 {ms} ms")
        elif gap_short:
            text = self.tr("重複間隔：短於 {ms} ms")
        else:
            text = ""
        label.configure(text=text.format(short=short, ms=self.short_step_ms))
        self.gap_label.configure(foreground=SHORT_STEP_COLOR if gap_short else "")

    def set_game_input_rate(self, hz=None):
        if hz is None:
            labels = {label: rate for rate, label in self._rate_labels.items()}
            hz = labels.get(self.game_input_var.get(), self.settings.game_input_hz)
        self.settings.game_input_hz = hz
        self.game_input_var.set(self._rate_labels[hz])
        self._persist_settings()
        if self.recorder is None:
            self.refresh_steps(select=self._selected_steps())
        else:
            self._drawn = None  # the next update redraws every row with the new limit
            self._update_short_note()

    def _update_trigger_monitor(self):
        # Read the client once: the connection or trigger thread may drop it
        # at any moment, and a None here would stop the Tk timer for good.
        client = self.client
        wanted = (self.settings.triggers_enabled and client is not None
                  and "read" in client.granted and bool(self._triggers))
        monitor = self._trigger_monitor
        if monitor is not None and (not wanted or not monitor.running
                                    or monitor.source != client.get_input):
            monitor.stop()
            self._trigger_held = monitor.held
            self._trigger_monitor = None
            # Nothing would report the release of a press still waiting here.
            self._trigger_events = queue.SimpleQueue()
            self._stop_hold()
        if wanted and self._trigger_monitor is None:
            events = self._trigger_events  # this monitor's own queue
            # After a reconnect, holding the buttons on is not a new press.
            monitor = TriggerMonitor(client.get_input,
                                     lambda event, name: events.put((event, name)),
                                     held=self._trigger_held)
            monitor.set_triggers({name: buttons for name, (buttons, _mode) in self._triggers.items()})
            monitor.start()
            self._trigger_monitor = monitor

    def _handle_triggers(self):
        while True:
            try:
                event, name = self._trigger_events.get_nowait()
            except queue.Empty:
                return
            settings = self._triggers.get(name)
            if settings is None or self.recorder is not None:
                continue
            mode = settings[1]
            if event == "release":
                if mode == "hold" and self._hold_playing == name:
                    self._stop_hold()
                continue
            if mode == "press" and self.player.running and self.player.name == name:
                self.player.stop()  # pressed again while playing: stop
                continue
            # Only a hold macro that really started is stopped by its release.
            if self._play(name, loops=0 if mode == "hold" else 1) and mode == "hold":
                self._hold_playing = name

    def _stop_hold(self):
        name, self._hold_playing = self._hold_playing, None
        # Only its own macro: another one may have replaced it since.
        if name is not None and self.player.running and self.player.name == name:
            self.player.stop()

    def _set_triggers(self, triggers):
        """Use new trigger settings; a held trigger whose macro was renamed,
        removed or given other buttons or mode stops now, because its
        release would no longer be recognized."""
        hold = self._hold_playing
        if hold is not None and triggers.get(hold) != self._triggers.get(hold):
            self._stop_hold()
        self._triggers = triggers
        if self._trigger_monitor is not None:
            self._trigger_monitor.set_triggers({name: buttons for name, (buttons, _mode)
                                                in triggers.items()})

    # -- playback -----------------------------------------------------------------

    def _busy(self):
        return self.recorder is not None

    def _play(self, name, loops=1):
        """Start ``name``; True when it is playing now."""
        try:
            macro = self.macro if self.macro and self.macro.name == name else self._load(name)
        except (OSError, MacroFormatError) as exc:
            self._set_status("無法讀取巨集：{error}", error=lambda exc=exc: error_text(exc, self.tr))
            return False
        if not macro.steps:
            self._set_status("「{name}」沒有任何步驟。", name=name)
            return False
        client = self.client  # read once: the connection thread may drop it
        if client is None or "desktop_input" not in client.granted:
            self._set_status("尚未連接 S2P，或未允許「送出鍵盤／滑鼠」。")
            return False
        # Whatever plays next replaces a held trigger's macro, so letting go
        # of that trigger must not stop the new one.
        self._hold_playing = None
        if self.player.running:
            self.player.stop()
        self._save_gap()
        try:
            self.player.play(macro.steps, loops=loops, loop_gap_ms=self.settings.loop_gap_ms,
                             name=name,
                             on_finished=lambda done, error: self._finished.put((name, done, error)))
        except RuntimeError:  # the previous playback did not stop in time
            self._set_status("播放中斷：{error}", error=lambda: self.tr("上一個巨集尚未停止。"))
            return False
        self._set_status("播放中：{name}", name=name)
        return True

    def play_selected(self):
        if self.macro is None:
            self._message(self.tr("請先選擇或新增一個巨集。"))
            return
        if not self._busy():
            self._play(self.macro.name)

    def stop_all(self):
        self._hold_playing = None
        if self.player.running:
            self.player.stop()
        if self.recorder is not None:
            self._finish_recording()

    # -- recording ----------------------------------------------------------------

    def start_recording(self):
        if not self._need_macro():
            return
        if self.player.running:
            self.player.stop()
        # Only clicks that really reach this tool's windows are left out, not
        # those on a game covering them.
        recorder = self._recorder_factory(ignore_point=own_window_at)
        try:
            recorder.start()
        except OSError as exc:
            self._set_status("無法開始錄製：{error}", error=exc)
            return
        self.recorder = recorder
        self._drawn = None
        self._set_status("錄製中：直接操作鍵盤與滑鼠，按 Esc 或「停止」結束。")

    def _finish_recording(self):
        recorder, self.recorder = self.recorder, None
        steps = recorder.finish()
        skipped = len(recorder.skipped)
        if steps:
            self.macro.steps = steps
            if self._save_steps():
                self._set_status("錄製完成：{count} 步，已達步數上限。" if recorder.limit_reached
                                 else "錄製完成：{count} 步。", count=len(steps))
        else:
            self._set_status("沒有錄到任何按鍵。")
        if skipped:
            self._status = (self._status[0] + "\n" + "有 {skipped} 個按鍵 S2P 無法送出，已略過。",
                            dict(self._status[1], skipped=skipped))
        if recorder.extra_keys:
            self._status = (self._status[0] + "\n" + "同時按住超過 {limit} 個按鍵，多出的已略過。",
                            dict(self._status[1], limit=MAX_KEYS))
        self.refresh_steps()

    # -- status, settings, language -------------------------------------------------

    def _set_status(self, text, **values):
        self._status = (text, values)

    def _link_error(self, exc):
        """Why playback lost S2P, in the selected language."""
        if isinstance(exc, S2PError):
            return self.tr(REJECT_REASON.get(exc.code, exc.code))
        if isinstance(exc, OSError):
            return self.tr("與 S2P 的連線已中斷")
        return error_text(exc, self.tr)

    def _render(self):
        tr = self.tr
        state, detail = self._connection_state
        if state == "connected":
            client = self.client
            missing = [label for capability, label in (("desktop_input", "送出鍵盤／滑鼠"),
                                                       ("read", "讀取控制器狀態"))
                       if client is not None and capability not in client.granted]
            text = tr("已連接 S2P")
            if missing:
                separator = "、" if tr.language == "zh" else ", "
                text += tr("（未允許：{names}）").format(names=separator.join(tr(name) for name in missing))
        elif state == "rejected":
            text = tr("S2P 拒絕連線：{reason}").format(reason=tr(REJECT_REASON.get(detail, detail)))
        else:
            text = tr("等待 S2P-XInput-Lite…")
        self.connection_label.configure(text=f"● {text}", fg=COLORS.get(state, COLORS["connecting"]))
        source, values = self._status
        lines = [tr(line) for line in source.split("\n")]
        shown = {key: value() if callable(value) else value for key, value in values.items()}
        self.status_label.configure(text="\n".join(lines).format(**shown))
        busy = self.recorder is not None
        self.record_button.state(["disabled"] if busy or self.player.running else ["!disabled"])
        self.play_button.state(["disabled"] if busy or self.player.running else ["!disabled"])
        self.stop_button.state(["!disabled"] if busy or self.player.running else ["disabled"])

    def _persist_settings(self):
        try:
            self.settings.save(self.settings_path)
        except OSError:
            pass

    def toggle_language(self):
        self._save_gap()  # build() shows the saved value: keep a typed one
        self.settings.language = "en" if self.settings.language == "zh" else "zh"
        self.tr.language = self.settings.language
        self._persist_settings()
        self._drawn = None
        self.build()
        root = self.root
        self._update_minsize()
        if root.winfo_reqwidth() > root.winfo_width() or root.winfo_reqheight() > root.winfo_height():
            # Grow only: never shrink or bounce.
            root.geometry(f"{max(root.winfo_width(), root.winfo_reqwidth())}x"
                          f"{max(root.winfo_height(), root.winfo_reqheight())}")

    # -- dialogs ------------------------------------------------------------------

    def _new_dialog(self, title, parent=None):
        parent = parent or self.root
        dialog = tk.Toplevel(parent)
        dialog.withdraw()
        dialog.title(title)
        if self.root.state() != "withdrawn":
            dialog.transient(parent)
        dialog.resizable(False, False)
        if self._icons:
            dialog.iconphoto(False, *self._icons)
        return dialog

    def _show_dialog(self, dialog, focus):
        # A message over another dialog takes its grab; Tk does not give it
        # back, so restore it, or the main window would accept clicks while
        # that dialog is still open.
        try:
            previous = dialog.grab_current()
        except KeyError:  # an open drop-down list: not a tkinter widget
            previous = None
        center_window(dialog, dialog.master)
        dialog.deiconify()
        dialog.lift()
        dialog.grab_set()
        focus.focus_set()
        dialog.wait_window(dialog)
        if previous is not None:
            try:
                if previous.winfo_exists():
                    previous.grab_set()
            except tk.TclError:
                pass

    def _dialog_buttons(self, frame, row, accept, cancel):
        buttons = ttk.Frame(frame)
        buttons.grid(row=row, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(buttons, text=self.tr("取消"), command=cancel).pack(side="right")
        ttk.Button(buttons, text=self.tr("確定"), command=accept).pack(side="right", padx=(0, 6))

    def _message(self, text, ask=False, parent=None):
        """Centered message; with ``ask`` it returns OK (True) or Cancel."""
        tr = self.tr
        dialog = self._new_dialog(APP_TITLE, parent)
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
        ttk.Label(frame, text=notice["heading"]).grid(row=row, column=0, columnspan=2, sticky="w", pady=(0, 4))
        row += 1
        for number, item in enumerate(notice["items"], start=1):
            ttk.Label(frame, text=f"{number}.").grid(row=row, column=0, sticky="ne", padx=(8, 6), pady=1)
            ttk.Label(frame, text=item, wraplength=wrap, justify="left").grid(row=row, column=1, sticky="w", pady=1)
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

    # -- window -------------------------------------------------------------------

    def hide_window(self):
        """Close only the window; quit when S2P could not show it again."""
        if not self._recallable():
            self.close()
            return
        if not self.settings.tray_hint_shown:
            self.settings.tray_hint_shown = True
            self._persist_settings()
            self._message(self.tr(
                "視窗已關閉，S2P-KBM-Macro 仍在背景執行，手把觸發仍然有效。\n"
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
            self._tick_once()
        finally:
            # Even after an unexpected error: without the timer S2P's Open and
            # quit requests would never be handled again.
            try:
                if not self._closed and self.root.winfo_exists():
                    self._tick_job = self.root.after(50, self._tick)
            except tk.TclError:
                pass

    def _tick_once(self):
        while True:
            try:
                _name, _done, error = self._finished.get_nowait()
            except queue.Empty:
                break
            if not self.player.running:
                if error is not None:
                    self._set_status("播放中斷：{error}", error=lambda error=error: self._link_error(error))
                elif self._status[0] == "播放中：{name}":
                    self._set_status("就緒")
        recorder = self.recorder
        if recorder is not None:
            if recorder.stop_requested.is_set():
                self._finish_recording()
            else:
                self.refresh_steps(steps=recorder.preview_steps())
                self._set_status("錄製中：{seconds:.1f} 秒，{count} 次變化。按 Esc 或「停止」結束。",
                                 seconds=recorder.elapsed, count=recorder.change_count)
        self._update_trigger_monitor()
        self._handle_triggers()
        self._render()

    def close(self):
        self._closed = True
        try:
            self.stop_all()
            self._save_gap()
            for macro in self._unsaved.values():
                try:
                    self.library.save(macro)  # the last chance to keep it
                except (OSError, MacroFormatError):
                    pass
        finally:
            self.connection.stop()  # first: it cancels a request S2P does not answer
            if self._trigger_monitor is not None:
                self._trigger_monitor.stop()
            if self._tick_job is not None:
                self.root.after_cancel(self._tick_job)
                self._tick_job = None
            self.root.destroy()


def main():
    requests = queue.SimpleQueue()
    # S2P disabling or removing the tool sets its quit event.
    instance = SingleInstance(
        lambda: requests.put("show"), INSTANCE_EVENT, on_quit=lambda: requests.put("exit"),
    )
    if not instance.acquire():
        return
    try:
        enable_dpi_awareness()
        root = tk.Tk()
        KbmApp(root, show_requests=requests)
        root.mainloop()
    finally:
        instance.release()


if __name__ == "__main__":
    main()
