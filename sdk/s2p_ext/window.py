"""Small Tk window helpers shared by S2P-Extensions tools."""

from __future__ import annotations

import os
import queue
import sys
import tkinter as tk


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


def place_fixed(window, width, height):
    """Center ``window`` on the screen at a fixed size (content never resizes it)."""
    window.update_idletasks()
    width = max(window.winfo_reqwidth(), width)
    height = max(window.winfo_reqheight(), height)
    x = (window.winfo_screenwidth() - width) // 2
    y = (window.winfo_screenheight() - height - title_bar_height()) // 2
    window.geometry(f"{width}x{height}+{max(0, x)}+{max(0, y)}")
    window.update_idletasks()


def bring_to_front(window):
    """Restore a minimized window and make it the foreground window."""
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


def answer_requests_during(dialog, requests, show_window, interval_ms=250):
    """Handle S2P's "show" and "exit" requests while the first-run notice is
    open: the tool's own timer starts only after it.  "exit" closes the notice
    unanswered, which ends the tool."""

    def check():
        while True:
            try:
                request = requests.get_nowait()
            except queue.Empty:
                break
            if request == "exit":
                dialog.destroy()
                return
            show_window()
            dialog.lift()
            dialog.focus_lastfor().focus_force()  # its button, not the window behind
        jobs[0] = dialog.after(interval_ms, check)

    jobs = [dialog.after(interval_ms, check)]
    dialog.bind("<Destroy>", lambda _event: dialog.after_cancel(jobs[0]), add="+")


_window_lookup = None


def _user32_lookup():
    """WindowFromPoint and GetWindowThreadProcessId, set up once."""
    global _window_lookup
    if _window_lookup is None:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32")  # an instance of its own for the argtypes
        user32.WindowFromPoint.argtypes = (wintypes.POINT,)
        user32.WindowFromPoint.restype = wintypes.HWND
        user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
        _window_lookup = (user32.WindowFromPoint, user32.GetWindowThreadProcessId)
    return _window_lookup


def own_window_at(x, y):
    """True when the window visible at this physical screen point is one of
    this process: not when it is hidden or another window covers it."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes

    window_from_point, window_process = _user32_lookup()
    process = wintypes.DWORD()
    window = window_from_point(wintypes.POINT(int(x), int(y)))
    if window:
        window_process(window, ctypes.byref(process))
    return process.value == os.getpid()


def enable_dpi_awareness():
    """Render crisply on high-DPI displays instead of being bitmap-scaled."""
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
