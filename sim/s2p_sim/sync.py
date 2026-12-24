"""Keep S2P's hardware keyboard/mouse output in the state the user chose.

A background thread talks to S2P once per second (and at once after a user
action): it reads the hardware status and the current keyboard/mouse
mappings and switches the output on or off to match ``wanted``.  The Tk
thread only reads ``snapshot()``.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass

from s2p_ext import STOP_WAIT_SECONDS, S2PError

# Mapping targets without a USB keyboard usage; S2P keeps injecting them.
SOFTWARE_KEY_PREFIXES = ("VOLUME_", "VK_VOLUME_", "MEDIA_", "VK_MEDIA_", "XF86AUDIO")
# S2P turned our output off because sending to the ESP32 failed.  Switching it
# straight back on would fail again and move held keys between the two paths
# every second, so the tool waits until the user asks again or S2P reconnects.
TRANSPORT_REASONS = ("transport_failed", "transport_lost", "keepalive_failed")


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
    notice: str = ""                 # last refusal code from S2P
    granted: bool = False            # S2P gave this tool "hardware_output"
    paused: bool = False             # not switched back on after a transport failure


class HardwareSync:
    def __init__(self, get_client, wanted=True, interval=1.0):
        self._get_client = get_client
        self._wanted = bool(wanted)
        self._interval = interval
        self._lock = threading.Lock()
        self._snapshot = Snapshot()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread = None
        self._paused = False   # see TRANSPORT_REASONS
        self._choice = 0       # counts set_wanted() calls
        self._owned = False    # the output was ours at the last pass
        self._client = None    # the session _paused and _owned belong to

    # -- Tk thread ------------------------------------------------------------

    def snapshot(self):
        with self._lock:
            return self._snapshot

    @property
    def wanted(self):
        return self._wanted

    def set_wanted(self, wanted):
        """The user's choice; choosing again also retries after a failure."""
        with self._lock:
            self._wanted = bool(wanted)
            self._paused = False
            self._choice += 1
        self._wake.set()

    def start(self):
        self._thread = threading.Thread(target=self._run, name="S2P-SimSync", daemon=True)
        self._thread.start()

    def stop(self):
        """Stop syncing and hand the output back to S2P's injected path."""
        self._stop.set()
        self._wake.set()
        if self._thread is None:
            self._hand_back()  # never started
        else:
            # The thread hands it back: S2P may not answer that either, and
            # then it reverts when this tool disconnects.
            self._thread.join(STOP_WAIT_SECONDS)

    def _hand_back(self):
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
        self._hand_back()

    def _store(self, **values):
        with self._lock:
            current = self._snapshot.__dict__.copy()
            current.update(values)
            self._snapshot = Snapshot(**current)

    def step(self):
        """One sync pass; safe to call directly in tests."""
        client = self._get_client()
        with self._lock:
            choice = self._choice
            if client is not self._client:
                # A new session, for example after the ESP32 was replugged and
                # S2P restarted the connection: the output may work again.
                self._client = client
                self._owned = False
                self._paused = False
        if client is None:
            self._store(connected=False, status=None, mappings=(), granted=False, paused=self._paused)
            return
        granted = "hardware_output" in client.granted
        if not granted:
            self._owned = False
            self._store(connected=True, status=None, mappings=(), granted=False, paused=self._paused)
            return
        try:
            status = client.get_hardware_output()
            if (self._owned and not status.get("active")
                    and status.get("reason") in TRANSPORT_REASONS):
                with self._lock:
                    # A choice made while S2P was answering is newer: retry.
                    if self._choice == choice:
                        self._paused = True  # S2P gave up on the ESP32 by itself
            if (self._wanted and not self._paused and status.get("available")
                    and not status.get("active")):
                status = client.set_hardware_output(True)
            elif not self._wanted and status.get("owned"):
                status = client.set_hardware_output(False)
            mappings = tuple(client.get_desktop_mappings())
        except (OSError, ValueError, ConnectionError, S2PError):
            self._owned = False
            self._store(connected=False, status=None, mappings=(), granted=False, paused=self._paused)
            return
        self._owned = bool(status.get("owned"))
        values = {"connected": True, "status": status, "mappings": mappings, "granted": True,
                  "paused": self._paused}
        if status.get("error"):
            values["notice"] = status["error"]
        self._store(**values)
