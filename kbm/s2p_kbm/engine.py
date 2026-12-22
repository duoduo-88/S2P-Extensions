"""Playback (via S2P "desktop_input"), controller triggers (via S2P "read")
and recording of the real keyboard and mouse (Windows low-level hooks)."""

from __future__ import annotations

import ctypes
import sys
import threading
import time
from contextlib import contextmanager

from s2p_ext import STOP_WAIT_SECONDS
from s2p_ext.live_steps import LiveSteps

from .keys import KEY_ORDER, MOUSE_ORDER, VK_TO_KEY
from .model import MAX_KEYS, MAX_STEP_MS, MAX_STEPS, Step, events_to_steps

HEARTBEAT_SECONDS = 0.25   # S2P releases a silent tool's keys after 1 s
# When playback falls further behind than this (the PC slept, S2P stalled), it
# goes on from now instead of rushing through everything it missed.
MAX_LAG_SECONDS = 0.1
DEFAULT_LOOP_GAP_MS = 50   # keys come up between repeats, so each is a new press
TRIGGER_POLL_SECONDS = 0.01


@contextmanager
def fine_timer():
    """1 ms Windows timer resolution, only while playing."""
    winmm = None
    if sys.platform == "win32":
        try:
            winmm = ctypes.WinDLL("winmm")
            winmm.timeBeginPeriod(1)
        except OSError:
            winmm = None
    try:
        yield
    finally:
        if winmm is not None:
            winmm.timeEndPeriod(1)


class MacroPlayer:
    """Hold each step's keys for its duration on an absolute schedule.

    ``send(keys, mouse)`` and ``release()`` talk to S2P.  The held state is
    resent every HEARTBEAT_SECONDS so S2P never times it out, and everything
    is released when playback ends, is stopped, or fails.  ``loops <= 0``
    repeats until stopped (a held trigger).
    """

    def __init__(self, send, release, clock=time.perf_counter):
        self._send = send
        self._release = release
        self._clock = clock
        self._stop = threading.Event()
        self._thread = None
        self.error = None
        self.name = None

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def play(self, steps, loops=1, loop_gap_ms=DEFAULT_LOOP_GAP_MS, name=None,
             on_finished=None):
        if self.running:
            raise RuntimeError("already playing")
        if not steps:
            raise ValueError("the macro has no steps")
        self._stop.clear()
        self.error = None
        self.name = name
        self._thread = threading.Thread(
            target=self._run, args=(list(steps), int(loops), max(0, int(loop_gap_ms)), on_finished),
            name="S2P-KbmPlayer", daemon=True,
        )
        self._thread.start()

    def stop(self, wait=True):
        self._stop.set()
        if wait and self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(STOP_WAIT_SECONDS)

    def _advance(self, deadline, seconds):
        """The end of the next ``seconds``, on schedule unless far behind."""
        now = self._clock()
        if now - deadline > MAX_LAG_SECONDS:
            deadline = now
        return deadline + seconds

    def _hold(self, step, until):
        """Keep ``step`` held until ``until``; False when stopped."""
        if self._stop.is_set():
            return False  # also when every step is late and nothing below waits
        self._send(step.keys, step.mouse)
        next_beat = self._clock() + HEARTBEAT_SECONDS
        while True:
            now = self._clock()
            if now >= until:
                return True
            if now >= next_beat:
                self._send(step.keys, step.mouse)
                next_beat = now + HEARTBEAT_SECONDS
            if self._stop.wait(min(until, next_beat) - now):
                return False

    def _run(self, steps, loops, loop_gap_ms, on_finished):
        completed = 0
        try:
            with fine_timer():
                deadline = self._clock()
                loop = 0
                while loops <= 0 or loop < loops:
                    loop += 1
                    for step in steps:
                        deadline = self._advance(
                            deadline, min(MAX_STEP_MS, step.duration_ms) / 1000.0)
                        if not self._hold(step, deadline):
                            return
                    completed = loop
                    if (loops <= 0 or loop < loops) and loop_gap_ms:
                        deadline = self._advance(deadline, loop_gap_ms / 1000.0)
                        if not self._hold(Step(1), deadline):
                            return
        except Exception as exc:  # S2P went away mid-playback
            self.error = exc
        finally:
            try:
                self._release()
            except Exception:
                pass
            if on_finished is not None:
                on_finished(completed, self.error)


class TriggerMonitor:
    """Watch the controller's own buttons (``switch_buttons``) for triggers.

    ``on_trigger(event, name)`` is called with ``"press"`` on the rising edge
    of a combination and ``"release"`` when a held combination is let go.
    When several combinations match, the largest one wins.

    ``held`` continues from an earlier monitor's ``held``: after a reconnect,
    buttons held all along are no new press.
    """

    def __init__(self, get_input, on_trigger, poll_seconds=TRIGGER_POLL_SECONDS,
                 held=frozenset()):
        self._get_input = get_input
        self._on_trigger = on_trigger
        self._poll = poll_seconds
        self._triggers = {}
        self._stop = threading.Event()
        self._thread = None
        self.error = None
        self.source = get_input
        self._held_before = frozenset(held)
        self._last_frame = None

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    @property
    def held(self):
        """The buttons held in the last frame."""
        return self._held_before

    def set_triggers(self, triggers):
        self._triggers = {name: frozenset(buttons) for name, buttons in triggers.items() if buttons}

    def start(self):
        self._thread = threading.Thread(target=self._run, name="S2P-KbmTrigger", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(STOP_WAIT_SECONDS)

    def process(self, reply):
        """Handle one ``get_input`` reply; return its ``[(event, name), ...]``."""
        frame = reply.get("frame", 0)
        if not frame or frame == self._last_frame:
            return []
        self._last_frame = frame
        held = frozenset(reply.get("switch_buttons", ()))
        held_before, self._held_before = self._held_before, held
        events = [
            ("release", name) for name, buttons in sorted(self._triggers.items())
            if buttons <= held_before and not buttons <= held
        ]
        matches = [
            (len(buttons), name) for name, buttons in self._triggers.items()
            if buttons <= held and not buttons <= held_before
        ]
        if matches:
            events.append(("press", max(matches)[1]))
        return events

    def _run(self):
        while not self._stop.is_set():
            try:
                reply = self._get_input()
            except Exception as exc:  # S2P went away; the app restarts us
                self.error = exc
                return
            if self._stop.is_set():
                return  # answered after stop(): another monitor may have taken over
            for event, name in self.process(reply):
                self._on_trigger(event, name)
            self._stop.wait(self._poll)


# -- recording -------------------------------------------------------------------

WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0100, 0x0101, 0x0104, 0x0105
MOUSE_MESSAGES = {
    0x0201: ("LEFT", True), 0x0202: ("LEFT", False),
    0x0204: ("RIGHT", True), 0x0205: ("RIGHT", False),
    0x0207: ("MIDDLE", True), 0x0208: ("MIDDLE", False),
}
VK_ESCAPE = 0x1B
LLKHF_INJECTED = 0x10
LLMHF_INJECTED = 0x01


class KeyboardMouseRecorder:
    """Record the real keyboard and mouse as held-state changes.

    Feed it events with ``key(vk, down, injected)`` and ``mouse(button, down,
    x, y, injected)``; on Windows ``start()`` installs low-level hooks that
    do this (observing only, never blocking input).  Injected events (from
    software, including S2P's own injected keys) are not recorded.  Escape
    ends the recording and is not recorded.  Mouse clicks for which
    ``ignore_point(x, y)`` is true (the tool's own window) are skipped.
    """

    def __init__(self, ignore_point=None, clock=time.perf_counter):
        self._ignore_point = ignore_point or (lambda x, y: False)
        self._clock = clock
        self._lock = threading.Lock()
        self._keys = set()
        self._mouse = set()
        self._ignored_mouse = set()
        self.events = []          # (seconds, keys tuple, mouse tuple)
        self.skipped = set()      # virtual keys S2P cannot press
        self.extra_keys = set()   # keys pressed while MAX_KEYS were already held
        self.stop_requested = threading.Event()
        self._thread = None
        self._thread_id = 0
        self._end_time = None
        self._live = LiveSteps(events_to_steps)
        self.limit_reached = False  # ended by itself at MAX_STEPS

    # -- event input (hook thread, or tests) --------------------------------

    def _changed(self):
        keys = tuple(name for name in KEY_ORDER if name in self._keys)
        mouse = tuple(name for name in MOUSE_ORDER if name in self._mouse)
        if self.events and self.events[-1][1:] == (keys, mouse):
            return
        if not self.events and not keys and not mouse:
            return  # a release before anything was pressed
        if len(self.events) >= MAX_STEPS:  # a longer macro could not be opened
            self.limit_reached = True
            self.stop_requested.set()
            return
        self.events.append((self._clock(), keys, mouse))

    def key(self, vk, down, injected=False):
        if injected:
            return
        if vk == VK_ESCAPE:
            if down:
                self.stop_requested.set()
            return
        name = VK_TO_KEY.get(vk)
        if name is None:
            if down:
                self.skipped.add(vk)
            return
        with self._lock:
            if down and name not in self._keys and len(self._keys) >= MAX_KEYS:
                self.extra_keys.add(name)  # a step cannot hold more keys than S2P allows
                return
            if down:
                self._keys.add(name)
            else:
                self._keys.discard(name)
            self._changed()

    def mouse(self, button, down, x=0, y=0, injected=False):
        if injected:
            return
        # Looked up before taking the lock: the hook must return quickly and
        # the window thread waits on this lock for every preview.
        ignored = down and self._ignore_point(x, y)
        with self._lock:
            if ignored:
                self._ignored_mouse.add(button)
                return
            if not down and button in self._ignored_mouse:
                self._ignored_mouse.discard(button)
                return
            if down:
                self._mouse.add(button)
            else:
                self._mouse.discard(button)
            self._changed()

    # -- results ---------------------------------------------------------------

    @property
    def change_count(self):
        return len(self.events)

    @property
    def elapsed(self):
        with self._lock:
            if not self.events:
                return 0.0
            end = self._end_time if self._end_time is not None else self._clock()
            return end - self.events[0][0]

    def preview_steps(self):
        with self._lock:
            return self._live.update(self.events, self._clock())

    def finish(self):
        """Stop and return the recorded steps (keys still held are released)."""
        self.stop()
        with self._lock:
            self._end_time = self._clock()
            return events_to_steps(list(self.events), self._end_time)

    # -- Windows hooks -------------------------------------------------------

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        if sys.platform != "win32":
            raise OSError("recording needs Windows")
        ready = threading.Event()
        failure = []
        self._thread = threading.Thread(
            target=self._hook_thread, args=(ready, failure), name="S2P-KbmRecorder", daemon=True,
        )
        self._thread.start()
        ready.wait(2.0)
        if failure:
            raise OSError(failure[0])

    def stop(self):
        thread = self._thread
        if thread is None:
            return
        if thread.is_alive() and self._thread_id:
            ctypes.windll.user32.PostThreadMessageW(self._thread_id, 0x0012, 0, 0)  # WM_QUIT
            if thread is not threading.current_thread():
                thread.join(1.0)
        self._thread = None

    def _hook_thread(self, ready, failure):
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        class KBDLLHOOKSTRUCT(ctypes.Structure):
            _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD),
                        ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                        ("dwExtraInfo", ctypes.c_size_t)]

        class MSLLHOOKSTRUCT(ctypes.Structure):
            _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD),
                        ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                        ("dwExtraInfo", ctypes.c_size_t)]

        hookproc = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        user32.SetWindowsHookExW.argtypes = (ctypes.c_int, hookproc, wintypes.HINSTANCE, wintypes.DWORD)
        user32.SetWindowsHookExW.restype = wintypes.HHOOK
        user32.CallNextHookEx.argtypes = (wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        user32.CallNextHookEx.restype = ctypes.c_ssize_t
        user32.UnhookWindowsHookEx.argtypes = (wintypes.HHOOK,)
        user32.GetMessageW.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                                       wintypes.UINT, wintypes.UINT)

        @hookproc
        def keyboard(code, wparam, lparam):
            if code == 0:
                info = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                if wparam in (WM_KEYDOWN, WM_SYSKEYDOWN, WM_KEYUP, WM_SYSKEYUP):
                    try:
                        self.key(info.vkCode, wparam in (WM_KEYDOWN, WM_SYSKEYDOWN),
                                 bool(info.flags & LLKHF_INJECTED))
                    except Exception:
                        pass
            return user32.CallNextHookEx(None, code, wparam, lparam)

        @hookproc
        def mouse(code, wparam, lparam):
            if code == 0 and wparam in MOUSE_MESSAGES:
                info = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                button, down = MOUSE_MESSAGES[wparam]
                try:
                    self.mouse(button, down, info.pt.x, info.pt.y, bool(info.flags & LLMHF_INJECTED))
                except Exception:
                    pass
            return user32.CallNextHookEx(None, code, wparam, lparam)

        try:
            # Hooks report physical pixels; ignore_point looks up the window
            # there, so this thread must use the same unit on every screen.
            user32.SetThreadDpiAwarenessContext.argtypes = (ctypes.c_void_p,)
            user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
            user32.SetThreadDpiAwarenessContext(-4)  # per monitor, version 2
        except AttributeError:
            pass  # before Windows 10 1607
        self._thread_id = kernel32.GetCurrentThreadId()
        hooks = [user32.SetWindowsHookExW(13, keyboard, None, 0),  # WH_KEYBOARD_LL
                 user32.SetWindowsHookExW(14, mouse, None, 0)]     # WH_MOUSE_LL
        if not all(hooks):
            failure.append(f"SetWindowsHookEx failed ({ctypes.get_last_error()})")
            for hook in hooks:
                if hook:
                    user32.UnhookWindowsHookEx(hook)
            ready.set()
            return
        ready.set()
        message = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                pass
        finally:
            for hook in hooks:
                user32.UnhookWindowsHookEx(hook)
