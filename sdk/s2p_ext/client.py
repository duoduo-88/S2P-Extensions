"""Pipe client for S2P-XInput-Lite Extensions protocol v1."""

from __future__ import annotations

import json
import os
import sys
import threading
import time

PROTOCOL_VERSION = 1
DEFAULT_PIPE = r"\\.\pipe\S2P-XInput-Lite.Extensions"
# S2P clears a tool's held input after 1000 ms of silence; resend well inside it.
HEARTBEAT_SECONDS = 0.25
# How long stopping waits for a background thread.  It ends within milliseconds
# unless S2P does not answer, and the window must not freeze until it does.
STOP_WAIT_SECONDS = 0.3
BUTTON_NAMES = (
    "A", "B", "X", "Y", "LB", "RB", "BACK", "START", "GUIDE",
    "L_STK", "R_STK", "UP", "DOWN", "LEFT", "RIGHT",
)


class S2PError(Exception):
    """S2P refused a request; ``code`` is the protocol error code."""

    def __init__(self, code, detail=""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


class ExtensionClient:
    """One connection to S2P.  Thread-safe: senders and requests share a lock."""

    def __init__(
        self, name, version="", capabilities=("input",), sticks=(),
        pipe_name=None, token=None,
    ):
        self.name = name
        self.version = version
        self.capabilities = list(capabilities)
        self.sticks = list(sticks)
        self.pipe_name = pipe_name or os.environ.get("S2P_EXTENSION_PIPE") or DEFAULT_PIPE
        self.token = token if token is not None else os.environ.get("S2P_EXTENSION_TOKEN")
        self.welcome = None
        self._pipe = None
        self._lock = threading.Lock()

    # -- connection -----------------------------------------------------------

    @property
    def connected(self):
        return self._pipe is not None

    @property
    def granted(self):
        return set((self.welcome or {}).get("capabilities", ()))

    @property
    def granted_sticks(self):
        return set((self.welcome or {}).get("sticks", ()))

    def connect(self):
        """Open the pipe and handshake.  OSError: S2P not reachable."""
        pipe = open(self.pipe_name, "r+b", buffering=0)  # each write() = one message
        self._pipe = pipe
        hello = {
            "type": "hello", "protocol": PROTOCOL_VERSION, "name": self.name,
            "version": self.version, "capabilities": self.capabilities,
            "sticks": self.sticks,
        }
        if self.token:
            hello["token"] = self.token
        try:
            reply = self._exchange(hello)
        except Exception:
            self._drop()
            raise
        if reply.get("type") != "welcome":
            self._drop()
            raise S2PError(str(reply.get("code") or "rejected"), str(reply.get("detail") or ""))
        self.welcome = reply
        return reply

    def close(self):
        pipe, self._pipe = self._pipe, None  # no new request starts on it
        if pipe is None:
            return
        answering = self._lock.acquire(timeout=0.1)
        if not answering and not self._cancel_request(pipe):
            return  # still stuck in Windows: the pipe closes with that request
        try:
            if answering:
                # Not to a silent S2P: with the pipe full of unread messages
                # this would wait for S2P too.  Closing the pipe says the same.
                pipe.write(b'{"type":"bye"}\n')
        except (OSError, ValueError):
            pass
        finally:
            try:
                pipe.close()
            except OSError:
                pass
            self._lock.release()

    def _cancel_request(self, pipe):
        """Take the lock from a request S2P does not answer.  It would hold it
        for as long as S2P stays silent, and close() runs on the window thread."""
        for _attempt in range(9):
            self._cancel_io(pipe)
            if self._lock.acquire(timeout=0.1):
                return True
        return False

    @staticmethod
    def _cancel_io(pipe):
        if sys.platform != "win32":
            return
        import ctypes
        import msvcrt

        try:
            handle = msvcrt.get_osfhandle(pipe.fileno())
        except (OSError, ValueError):
            return  # closed meanwhile
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.CancelIoEx.argtypes = (ctypes.c_void_p, ctypes.c_void_p)
        kernel32.CancelIoEx(handle, None)  # its read() then raises OSError

    def _drop(self):
        pipe, self._pipe = self._pipe, None
        if pipe is not None:
            try:
                pipe.close()
            except OSError:
                pass

    # -- low level --------------------------------------------------------------

    def _send(self, message):
        pipe = self._pipe
        if pipe is None:
            raise ConnectionError("not connected to S2P")
        data = (json.dumps(message, separators=(",", ":")) + "\n").encode("utf-8")
        with self._lock:
            try:
                pipe.write(data)
            except OSError:
                self._drop()
                raise
            except ValueError as exc:  # another thread just closed this pipe
                self._drop()
                raise ConnectionError("not connected to S2P") from exc

    def _receive_locked(self, pipe):
        # The request's own pipe: close() on another thread clears self._pipe.
        raw = pipe.read(4096)
        if not raw:
            raise ConnectionError("S2P closed the connection")
        reply = json.loads(raw.decode("utf-8").partition("\n")[0])
        if not isinstance(reply, dict):
            raise ValueError("the reply is not an object")
        return reply

    def _exchange(self, message):
        """Send a request and read its reply as one atomic step."""
        pipe = self._pipe
        if pipe is None:
            raise ConnectionError("not connected to S2P")
        data = (json.dumps(message, separators=(",", ":")) + "\n").encode("utf-8")
        with self._lock:
            try:
                pipe.write(data)
                reply = self._receive_locked(pipe)
            except OSError:
                self._drop()
                raise
            except ValueError as exc:  # pipe closed by another thread, or a broken reply
                self._drop()
                raise ConnectionError("not connected to S2P") from exc
        if reply.get("type") == "error":
            self._drop()  # S2P closes the session after any error
            raise S2PError(str(reply.get("code")), str(reply.get("detail") or ""))
        return reply

    # -- protocol ---------------------------------------------------------------

    def send_state(self, buttons=(), lt=None, rt=None, left=None, right=None):
        message = {"type": "state", "buttons": list(buttons)}
        if lt is not None:
            message["lt"] = int(lt)
        if rt is not None:
            message["rt"] = int(rt)
        if left is not None:
            message["lx"], message["ly"] = int(left[0]), int(left[1])
        if right is not None:
            message["rx"], message["ry"] = int(right[0]), int(right[1])
        self._send(message)

    def release_all(self):
        self._send({"type": "release_all"})

    def ping(self, seq=0):
        return self._exchange({"type": "ping", "seq": seq})

    def get_input(self):
        """S2P's own output before any extension merge (needs "read")."""
        return self._exchange({"type": "get_input"})

    def get_controller(self):
        return self._exchange({"type": "get_controller"})

    # Hardware keyboard/mouse (S2P-XInput-Lite 0.8.4+, needs "hardware_output").
    # Refusals come back in the reply's "error" field; the session stays open.

    def get_hardware_output(self):
        return self._exchange({"type": "get_hardware_output"})

    def set_hardware_output(self, enable):
        """Route S2P's keyboard/mouse mappings through the ESP32 (or back)."""
        return self._exchange({"type": "set_hardware_output", "enable": bool(enable)})

    def set_bridge_hid(self, enable):
        """Store the ESP32 firmware switch; it applies after the ESP32 restarts."""
        return self._exchange({"type": "set_bridge_hid", "enable": bool(enable)})

    def send_desktop_state(self, keys=(), mouse=()):
        """Hold exactly these S2P keyboard keys and mouse buttons (needs
        "desktop_input", S2P-XInput-Lite 0.8.4+).  Full state: an empty call
        releases everything this tool holds."""
        self._send({"type": "desktop_state", "keys": list(keys), "mouse": list(mouse)})

    def get_desktop_mappings(self):
        """Buttons the active profile maps to the keyboard or mouse."""
        return self._exchange({"type": "get_desktop_mappings"}).get("buttons", [])


class ProcessExitWatcher:
    """Call ``callback`` once when the process ``pid`` exits (Windows only).

    Blocks on the process handle and a stop event, so it never polls.
    """

    def __init__(self, pid, callback):
        self.pid = int(pid)
        self._callback = callback
        self._thread = None
        self._stop_event = None
        self._kernel32 = None

    def start(self):
        if sys.platform != "win32" or self.pid <= 0:
            return False
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.OpenProcess.argtypes = (ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong)
        kernel32.CreateEventW.restype = ctypes.c_void_p
        kernel32.CreateEventW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p)
        kernel32.SetEvent.argtypes = (ctypes.c_void_p,)
        kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)
        kernel32.WaitForMultipleObjects.argtypes = (
            ctypes.c_ulong, ctypes.POINTER(ctypes.c_void_p), ctypes.c_int, ctypes.c_ulong,
        )
        kernel32.WaitForMultipleObjects.restype = ctypes.c_ulong
        self._kernel32 = kernel32
        process = kernel32.OpenProcess(0x00100000, False, self.pid)  # SYNCHRONIZE
        if not process:
            if ctypes.get_last_error() == 87:  # already gone
                self._callback()
            return False
        self._stop_event = kernel32.CreateEventW(None, True, False, None)
        handles = (ctypes.c_void_p * 2)(process, self._stop_event)

        def wait():
            try:
                if kernel32.WaitForMultipleObjects(2, handles, False, 0xFFFFFFFF) == 0:
                    self._callback()
            finally:
                kernel32.CloseHandle(process)

        self._thread = threading.Thread(target=wait, name="S2P-HostWatcher", daemon=True)
        self._thread.start()
        return True

    def stop(self):
        if self._stop_event:
            self._kernel32.SetEvent(self._stop_event)
            if self._thread is not None and self._thread is not threading.current_thread():
                self._thread.join(1.0)
            self._kernel32.CloseHandle(self._stop_event)
            self._stop_event = None


class AutoConnection:
    """Keep one client connected, retrying while S2P is not running.

    ``factory()`` builds a fresh ``ExtensionClient``.  ``on_change(state,
    detail)`` reports "connecting", "connected" or "rejected" from the
    background thread.  A rejection (S2PError) is retried more slowly so a
    misconfigured tool does not spam S2P.  Only a missing permission, which
    a click in S2P fixes, is retried quickly, and only for
    ``PERMISSION_FAST_SECONDS``: an S2P too old to know the permission
    refuses it the same way, for good.

    ``on_host_exit()`` (optional) runs once when the S2P window process named
    in the welcome (``host_pid``) exits, so a tool can close together with
    S2P.  A connector restart keeps that process, so it does not trigger.
    """

    KEEPALIVE_SECONDS = 1.0
    PERMISSION_FAST_SECONDS = 60.0

    def __init__(self, factory, on_change=None, retry_seconds=1.0, rejected_retry_seconds=5.0,
                 on_host_exit=None):
        self._factory = factory
        self._on_host_exit = on_host_exit
        self._host_watcher = None
        self._host_lock = threading.Lock()  # stop() vs. a connect finishing late
        self._on_change = on_change or (lambda state, detail: None)
        self._retry = retry_seconds
        self._rejected_retry = rejected_retry_seconds
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread = None
        self.client = None
        self._candidate = None  # a client still connecting
        self._client_lock = threading.Lock()
        self._session = 0  # a connect begun before this changed is outdated
        self.state = "connecting"
        self.detail = ""

    def start(self):
        self._thread = threading.Thread(target=self._run, name="S2P-AutoConnection", daemon=True)
        self._thread.start()

    def reconnect(self):
        """Drop the current session (e.g. after changing stick claims)."""
        with self._client_lock:
            client, self.client = self.client, None
            self._session += 1
        if client is not None:
            client.close()
        self._wake.set()

    def stop(self):
        self._stop.set()
        self.reconnect()  # _run ends instead of connecting again
        candidate = self._candidate
        if candidate is not None:
            candidate.close()  # S2P may not be answering its handshake
        with self._host_lock:
            watcher, self._host_watcher = self._host_watcher, None
        if watcher is not None:
            watcher.stop()
        if self._thread is not None:
            self._thread.join(2.0)

    def _watch_host(self, pid):
        if self._on_host_exit is None or not isinstance(pid, int) or pid <= 0:
            return
        with self._host_lock:
            if self._stop.is_set():
                return  # stop() already ran: never leave a watcher behind
            if self._host_watcher is not None and self._host_watcher.pid == pid:
                return
            if self._host_watcher is not None:
                self._host_watcher.stop()
            self._host_watcher = ProcessExitWatcher(pid, self._on_host_exit)
            self._host_watcher.start()

    def _report(self, state, detail=""):
        self.state, self.detail = state, detail
        self._on_change(state, detail)

    def _run(self):
        self._report("connecting")
        next_ping = 0.0
        denied_since = None  # first of the current run of permission refusals
        while not self._stop.is_set():
            client = self.client
            if client is not None and client.connected:
                # A cheap ping notices when S2P ended the session (for example
                # after its permissions changed) so we reconnect by ourselves.
                if time.monotonic() >= next_ping:
                    next_ping = time.monotonic() + self.KEEPALIVE_SECONDS
                    try:
                        client.ping()
                    except (OSError, ValueError, ConnectionError, S2PError):
                        continue  # the client dropped its pipe; reconnect now
                self._wake.wait(0.5)
                self._wake.clear()
                continue
            if client is not None:
                self.client = None
                self._report("connecting")
            session = self._session
            candidate = self._candidate = self._factory()
            delay = self._retry
            try:
                candidate.connect()
            except S2PError as exc:
                self._report("rejected", exc.code)
                # A missing permission is fixed by a click in S2P; notice it
                # quickly for a while. Other refusals retry slowly.
                delay = self._rejected_retry
                if exc.code == "permission_denied":
                    now = time.monotonic()
                    if denied_since is None:
                        denied_since = now
                    if now - denied_since < self.PERMISSION_FAST_SECONDS:
                        delay = self._retry
                else:
                    denied_since = None
            except (OSError, ValueError, ConnectionError):
                denied_since = None
                if self.state != "connecting":
                    self._report("connecting")
            else:
                denied_since = None
                with self._client_lock:
                    current = session == self._session and not self._stop.is_set()
                    if current:
                        self.client = candidate
                if not current:  # reconnect() or stop() came meanwhile
                    candidate.close()
                    continue
                self._watch_host((candidate.welcome or {}).get("host_pid"))
                self._report("connected")
                continue
            self._wake.wait(delay)
            self._wake.clear()
