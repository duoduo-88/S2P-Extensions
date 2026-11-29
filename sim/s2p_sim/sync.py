"""Keep S2P's hardware keyboard/mouse output in the state the user chose.

A background thread talks to S2P once per second (and at once after a user
action): it reads the hardware status and the current keyboard/mouse
mappings, switches the output on or off to match ``wanted``, and runs a
queued firmware switch.  The Tk thread only reads ``snapshot()``.
"""

from __future__ import annotations

import queue
import threading
from dataclasses import dataclass

from s2p_ext import S2PError

# Mapping targets without a USB keyboard usage; S2P keeps injecting them.
SOFTWARE_KEY_PREFIXES = ("VOLUME_", "VK_VOLUME_", "MEDIA_", "VK_MEDIA_", "XF86AUDIO")


def output_route(kind, target):
    """"hardware", "injected" or "mixed" for one keyboard/mouse mapping."""
    if kind == "mouse":
        return "hardware"
    tokens = [token.strip().upper() for token in str(target or "").split("+") if token.strip()]
    software = [token.startswith(SOFTWARE_KEY_PREFIXES) for token in tokens]
    if software and all(software):
        return "injected"
    return "mixed" if any(software) else "hardware"


@dataclass(frozen=True)
class Snapshot:
    connected: bool = False
    status: dict | None = None       # S2P's hardware_output reply
    mappings: tuple = ()
    notice: str = ""                 # last refusal or firmware result code
    granted: bool = False            # S2P gave this tool "hardware_output"


class HardwareSync:
    def __init__(self, get_client, wanted=True, interval=1.0):
        self._get_client = get_client
        self._wanted = bool(wanted)
        self._interval = interval
        self._lock = threading.Lock()
        self._snapshot = Snapshot()
        self._commands = queue.SimpleQueue()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread = None

    # -- Tk thread ------------------------------------------------------------

    def snapshot(self):
        with self._lock:
            return self._snapshot

    @property
    def wanted(self):
        return self._wanted

    def set_wanted(self, wanted):
        self._wanted = bool(wanted)
        self._wake.set()

    def request_firmware(self, enable):
        self._commands.put(("firmware", bool(enable)))
        self._wake.set()

    def start(self):
        self._thread = threading.Thread(target=self._run, name="S2P-SimSync", daemon=True)
        self._thread.start()

    def stop(self):
        """Stop syncing and hand the output back to S2P's injected path."""
        self._stop.set()
        self._wake.set()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(2.0)
        client = self._get_client()
        status = self.snapshot().status or {}
        if client is not None and status.get("owned"):
            try:
                client.set_hardware_output(False)
            except (OSError, ValueError, ConnectionError, S2PError):
                pass  # S2P reverts on its own when this tool disconnects

    # -- background -------------------------------------------------------------

    def _run(self):
        while not self._stop.is_set():
            self.step()
            self._wake.wait(self._interval)
            self._wake.clear()

    def _store(self, **values):
        with self._lock:
            current = self._snapshot.__dict__.copy()
            current.update(values)
            self._snapshot = Snapshot(**current)

    def step(self):
        """One sync pass; safe to call directly in tests."""
        client = self._get_client()
        if client is None:
            self._store(connected=False, status=None, mappings=(), granted=False)
            return
        granted = "hardware_output" in client.granted
        if not granted:
            self._store(connected=True, status=None, mappings=(), granted=False)
            return
        notice = None
        try:
            while True:
                try:
                    command, enable = self._commands.get_nowait()
                except queue.Empty:
                    break
                if command == "firmware":
                    reply = client.set_bridge_hid(enable)
                    notice = reply.get("error") or (
                        "restart_required" if reply.get("restart_required") else "firmware_saved"
                    )
            status = client.get_hardware_output()
            if self._wanted and status.get("available") and not status.get("active"):
                status = client.set_hardware_output(True)
            elif not self._wanted and status.get("owned"):
                status = client.set_hardware_output(False)
            mappings = tuple(client.get_desktop_mappings())
        except (OSError, ValueError, ConnectionError, S2PError):
            self._store(connected=False, status=None, mappings=(), granted=False)
            return
        values = {"connected": True, "status": status, "mappings": mappings, "granted": True}
        if notice is not None:
            values["notice"] = notice
        elif status.get("error"):
            values["notice"] = status["error"]
        self._store(**values)
