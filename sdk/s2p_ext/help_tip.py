"""S2P's "?" help for extension tools.

A framed "?" whose text shows while the mouse is over it, with the same look,
placement and Chinese-aware wrapping as S2P-XInput-Lite's ``create_help`` /
``ToolTip``.  Standard library only (tkinter).
"""

from __future__ import annotations

import ctypes
import functools
import tkinter as tk
from tkinter import font as tkfont

from .tooltip_layout import wrap_tooltip_text


@functools.lru_cache(maxsize=1)
def _monitor_api():
    """(user32, MonitorInfo) on a private WinDLL, prototypes set once."""
    from ctypes import wintypes

    class MonitorInfo(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    user32 = ctypes.WinDLL("user32")
    user32.MonitorFromWindow.argtypes = (ctypes.c_void_p, ctypes.c_uint)
    user32.MonitorFromWindow.restype = ctypes.c_void_p
    user32.GetMonitorInfoW.argtypes = (ctypes.c_void_p, ctypes.POINTER(MonitorInfo))
    return user32, MonitorInfo


def _work_area(widget):
    """Usable area (taskbar excluded) of the monitor showing ``widget``."""
    try:
        user32, MonitorInfo = _monitor_api()
        monitor = user32.MonitorFromWindow(widget.winfo_toplevel().winfo_id(), 2)  # NEAREST
        info = MonitorInfo()
        info.cbSize = ctypes.sizeof(MonitorInfo)
        if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            work = info.rcWork
            return work.left, work.top, work.right, work.bottom
    except (AttributeError, OSError):
        pass
    return 0, 0, widget.winfo_screenwidth(), widget.winfo_screenheight()


class HelpTip:
    """S2P's "?" help: a framed "?" whose text shows while it is hovered.

    Same look and placement as S2P-XInput-Lite's ``create_help``/``ToolTip``:
    a 320 px bubble to the lower right of the "?", moved to the other side
    when it would leave the monitor's work area.
    """

    WRAP = 320
    MARGIN = 5

    def __init__(self, parent, text):
        self.text = text
        self.label = tk.Label(parent, text="?", width=2, relief="solid", borderwidth=1,
                              cursor="question_arrow")
        self._window = None
        self.label.bind("<Enter>", lambda _event: self.show(), add="+")
        self.label.bind("<Leave>", lambda _event: self.hide(), add="+")
        self.label.bind("<Destroy>", lambda _event: self.hide(), add="+")

    @property
    def shown(self):
        return self._window is not None

    def show(self):
        if self._window is not None:
            return
        owner = self.label.winfo_toplevel()
        window = tk.Toplevel(owner)
        window.withdraw()
        window.wm_overrideredirect(True)
        window.transient(owner)
        left, top, right, bottom = _work_area(self.label)
        label = tk.Label(window, text="", justify="left", relief="solid", borderwidth=1,
                         padx=8, pady=6, wraplength=0)
        # Wrapped like S2P's help so numbers keep their units and punctuation
        # never starts a line (Tk's own wrapping breaks Chinese text badly).
        measure = tkfont.Font(font=label.cget("font")).measure
        label.configure(text=wrap_tooltip_text(
            self.text, min(self.WRAP, max(160, right - left - 32)), measure))
        label.pack()
        window.update_idletasks()
        width, height = window.winfo_reqwidth(), window.winfo_reqheight()
        anchor_x, anchor_y = self.label.winfo_rootx(), self.label.winfo_rooty()
        x = anchor_x + 25
        y = anchor_y + max(25, self.label.winfo_height() + 5)
        if x + width > right - self.MARGIN:
            x = anchor_x - width - self.MARGIN
        if y + height > bottom - self.MARGIN:
            y = anchor_y - height - self.MARGIN
        x = max(left + self.MARGIN, min(x, max(left + self.MARGIN, right - width - self.MARGIN)))
        y = max(top + self.MARGIN, min(y, max(top + self.MARGIN, bottom - height - self.MARGIN)))
        window.wm_geometry(f"+{x}+{y}")
        window.deiconify()
        self._window = window

    def hide(self):
        window, self._window = self._window, None
        if window is not None:
            try:
                window.destroy()
            except tk.TclError:
                pass
