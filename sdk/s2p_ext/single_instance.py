"""One copy of an S2P-Extensions tool per user session.

A second launch (double-clicking the EXE again, or "Open" in S2P) signals the
running copy to show its window and exits; the running copy may be hidden
while it keeps serving controller triggers.

The running copy can also wait on S2P's quit event for its own path: S2P sets
it when the user disables or removes the tool in its Extensions window.
"""

from __future__ import annotations

import ctypes
import hashlib
import mmap
import os
import struct
import sys
import threading

PID_SUFFIX = ".Pid"  # named memory holding the running copy's process id
ERROR_ALREADY_EXISTS = 183
WAIT_OBJECT_0 = 0
ASFW_ANY = 0xFFFFFFFF
_PID = struct.Struct("<I")
# Must match S2P-XInput-Lite's extension_bridge.tool_quit_event_name().
QUIT_EVENT_PREFIX = "Local\\S2P-XInput-Lite.Extension.Quit."


def tool_path():
    """This tool's path as S2P lists it: the EXE, or the script in development."""
    if getattr(sys, "frozen", False):
        return sys.executable
    return sys.argv[0] if sys.argv and sys.argv[0] else sys.executable


def quit_event_name(path=None):
    """The event S2P sets to ask the tool at ``path`` (default: this one) to quit."""
    path = tool_path() if path is None else path
    try:
        normalized = os.path.normcase(os.path.abspath(str(path)))
    except (OSError, ValueError):
        normalized = str(path)
    return QUIT_EVENT_PREFIX + hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def _pid_memory(name):
    """Named shared memory (one 32-bit process id) next to the event."""
    return mmap.mmap(-1, _PID.size, tagname=name + PID_SUFFIX)


def allow_foreground_handoff(pid):
    """Let the running copy (``pid``) take the foreground when it shows its window.

    Windows only lets the foreground process (or one it just started) bring a
    window to the front.  This second copy was started by S2P's Open button or
    a double-click, so it may; the running copy in the background may not.
    Passing the right on before signalling makes the shown window come to the
    front with focus instead of only flashing on the taskbar.  Only when the
    running copy's id is unknown is the right given to any process.
    """
    try:
        user32 = ctypes.WinDLL("user32")
        user32.AllowSetForegroundWindow.argtypes = (ctypes.c_ulong,)
        user32.AllowSetForegroundWindow(pid or ASFW_ANY)
    except (AttributeError, OSError):
        pass


class SingleInstance:
    def __init__(self, on_show, name, on_quit=None, quit_name=None):
        """``name``: a per-tool event name such as ``Local\\<Tool>.Show``.

        ``on_quit`` runs (on a background thread) when S2P asks the tool to
        quit; ``quit_name`` defaults to :func:`quit_event_name` for this tool."""
        self._on_show = on_show
        self._on_quit = on_quit
        self._quit_name = quit_name
        self._name = name
        self._event = None
        self._quit_event = None
        self._stop = None
        self._thread = None
        self._pid_memory = None
        self.primary = True

    def acquire(self):
        """True for the first copy; False after waking the existing one."""
        if sys.platform != "win32":
            return True
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateEventW.restype = ctypes.c_void_p
        kernel32.CreateEventW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p)
        kernel32.SetEvent.argtypes = (ctypes.c_void_p,)
        kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)
        kernel32.WaitForMultipleObjects.argtypes = (
            ctypes.c_ulong, ctypes.POINTER(ctypes.c_void_p), ctypes.c_int, ctypes.c_ulong,
        )
        kernel32.WaitForMultipleObjects.restype = ctypes.c_ulong
        self._kernel32 = kernel32
        event = kernel32.CreateEventW(None, False, False, self._name)
        if not event:
            return True  # cannot coordinate; just run
        if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
            allow_foreground_handoff(self._running_pid())
            kernel32.SetEvent(event)
            kernel32.CloseHandle(event)
            self.primary = False
            return False
        self._event = event
        self._publish_pid()
        if self._on_quit is not None:
            self._quit_event = kernel32.CreateEventW(
                None, False, False, self._quit_name or quit_event_name(),
            ) or None
        self._stop = kernel32.CreateEventW(None, True, False, None)
        self._thread = threading.Thread(target=self._watch, name="S2P-ExtensionInstance", daemon=True)
        self._thread.start()
        return True

    def _publish_pid(self):
        try:
            memory = _pid_memory(self._name)
            memory[:] = _PID.pack(os.getpid())
            self._pid_memory = memory  # kept open: the name lives while it is
        except (OSError, ValueError):
            self._pid_memory = None

    def _running_pid(self):
        """The running copy's process id, or 0 when it has not published it."""
        try:
            memory = _pid_memory(self._name)
        except (OSError, ValueError):
            return 0
        try:
            return _PID.unpack(memory[:])[0]
        finally:
            memory.close()

    def _watch(self):
        # The stop event comes last, so it never starves "show" or "quit".
        events = [self._event] + ([self._quit_event] if self._quit_event else []) + [self._stop]
        handles = (ctypes.c_void_p * len(events))(*events)
        while True:
            result = self._kernel32.WaitForMultipleObjects(len(events), handles, False, 0xFFFFFFFF)
            if result == WAIT_OBJECT_0:
                self._on_show()
            elif self._quit_event and result == WAIT_OBJECT_0 + 1:
                self._on_quit()
            else:
                return

    def release(self):
        if self._stop:
            self._kernel32.SetEvent(self._stop)
            if self._thread is not None:
                self._thread.join(1.0)
            self._kernel32.CloseHandle(self._stop)
            self._stop = None
        if self._event:
            self._kernel32.CloseHandle(self._event)
            self._event = None
        if self._quit_event:
            self._kernel32.CloseHandle(self._quit_event)
            self._quit_event = None
        if self._pid_memory is not None:
            self._pid_memory.close()
            self._pid_memory = None
