"""S2P-Extensions SDK: talk to S2P-XInput-Lite over its Extensions pipe.

Only the standard library is used.  Protocol: S2P-XInput-Lite
``docs/extensions-ipc.md`` (protocol v1).

``single_instance`` is a shared Windows helper for tools: one copy per
user, "Open" in S2P shows the window, and S2P can ask the tool to quit.
"""

from .client import (
    BUTTON_NAMES,
    DEFAULT_PIPE,
    HEARTBEAT_SECONDS,
    PROTOCOL_VERSION,
    STOP_WAIT_SECONDS,
    AutoConnection,
    ExtensionClient,
    ProcessExitWatcher,
    S2PError,
)

__all__ = [
    "BUTTON_NAMES",
    "DEFAULT_PIPE",
    "HEARTBEAT_SECONDS",
    "PROTOCOL_VERSION",
    "STOP_WAIT_SECONDS",
    "AutoConnection",
    "ExtensionClient",
    "ProcessExitWatcher",
    "S2PError",
]
