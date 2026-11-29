"""S2P-Sim-Hardware end to end against S2P-XInput-Lite's real pipe server.

Uses S2P's real ExtensionManager and HardwareOutputController; only the ESP32
bridge is faked.  Needs the S2P-XInput-Lite source (0.8.4+) next to this repo.
"""

import sys
import time
import unittest
import uuid
from types import SimpleNamespace

import _paths

S2P_SRC = _paths.s2p_source()
if S2P_SRC is not None and str(S2P_SRC) not in sys.path:
    sys.path.insert(0, str(S2P_SRC))


def _s2p_has_hardware_output():
    if S2P_SRC is None:
        return False
    return (S2P_SRC / "hardware_desktop_output.py").is_file()


from s2p_ext import ExtensionClient, S2PError  # noqa: E402
from s2p_sim.sync import HardwareSync, output_route  # noqa: E402


class FakeUser32:
    def __init__(self):
        self.events = []

    def keybd_event(self, vk, scan, flags, extra):
        self.events.append((vk, flags))

    def mouse_event(self, flags, dx, dy, data, extra):
        self.events.append(("mouse", flags))


class FakeEsp32:
    def __init__(self):
        self.lines = []
        self.firmware = {"cmd": "bridge_hid", "ok": 1, "bridge_hid_enabled": 0,
                         "bridge_hid_active": 0, "restart_required": 0}

    def send_hid_line(self, line):
        self.lines.append(line)
        return True

    def bridge_hid_command(self, argument="status"):
        if argument in ("on", "off"):
            self.firmware["bridge_hid_enabled"] = int(argument == "on")
        self.firmware["restart_required"] = int(
            self.firmware["bridge_hid_enabled"] != self.firmware["bridge_hid_active"])
        return dict(self.firmware)

    def replug(self):
        self.firmware["bridge_hid_active"] = self.firmware["bridge_hid_enabled"]


@unittest.skipUnless(sys.platform == "win32" and _s2p_has_hardware_output(),
                     "needs S2P-XInput-Lite 0.8.4+ on Windows")
class SimIntegrationTests(unittest.TestCase):
    def setUp(self):
        import extension_bridge as bridge
        from hardware_desktop_output import (
            Esp32HidKeyboardMouse, HardwareOutputController, SwitchableDesktopBackend,
        )

        self.bridge = bridge
        self.hardware_type = Esp32HidKeyboardMouse
        self.software = FakeUser32()
        self.backend = SwitchableDesktopBackend(self.software)
        self.esp32 = FakeEsp32()
        self.hardware = HardwareOutputController(self.backend, self.esp32, start_threads=False)
        self.pipe = rf"\\.\pipe\S2P-Extensions-sim-{uuid.uuid4().hex}"
        xinput = SimpleNamespace(
            set_extension_input=lambda hub: None,
            desktop_mapping_snapshot=lambda: [
                {"button": "A", "kind": "keyboard", "target": "SPACE"}],
        )
        self.manager = bridge.ExtensionManager(
            xinput, pipe_name=self.pipe, hardware_output=self.hardware)
        self.manager.launch_tool = lambda tool_id, reopen=False, background=False: True
        self.manager._launch_tokens["sim-token"] = "sim"
        self.addCleanup(self.manager.close)

    def enable(self, **options):
        self.manager.apply(self.bridge.ExtensionSettings((
            self.bridge.ToolSettings("sim", r"C:\S2P-Sim-Hardware.exe", **options),
        )))

    def client(self):
        client = ExtensionClient("S2P-Sim-Hardware", "test", capabilities=("hardware_output",),
                                 pipe_name=self.pipe, token="sim-token")
        self.addCleanup(client.close)
        return client

    def test_firmware_switch_then_hardware_output_then_revert_on_close(self):
        self.enable(allow_input=False, allow_hardware=True)
        client = self.client()
        self.assertEqual(client.connect()["capabilities"], ["hardware_output"])
        sync = HardwareSync(lambda: client, wanted=True)

        sync.step()
        self.assertFalse(sync.snapshot().status["available"])
        self.assertEqual(sync.snapshot().mappings[0]["target"], "SPACE")
        sync.request_firmware(True)
        sync.step()
        self.assertEqual(sync.snapshot().notice, "restart_required")

        self.esp32.replug()
        sync.step()
        self.assertTrue(sync.snapshot().status["owned"])
        self.assertIsInstance(self.backend.target, self.hardware_type)
        self.backend.keybd_event(0x20, 0, 0, 0)  # S2P presses SPACE
        self.assertEqual(self.esp32.lines[-1], "hid kb 002c0000000000")

        client.close()  # the tool exits ("bye"): S2P hands the held key back
        deadline = time.monotonic() + 2
        while self.backend.target is not self.software and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertIs(self.backend.target, self.software)
        self.assertEqual(self.software.events, [(0x20, 0)])
        self.assertEqual(self.esp32.lines[-1], "hid release")

    def test_without_the_permission_the_tool_is_refused(self):
        self.enable(allow_input=True, allow_hardware=False)
        with self.assertRaises(S2PError) as caught:
            self.client().connect()
        self.assertEqual(caught.exception.code, "permission_denied")

    def test_routes_match_the_keys_s2p_sends_through_the_esp32(self):
        from desktop_output import VK_KEYS
        from hardware_desktop_output import hardware_supports_vk

        for name, vk in VK_KEYS.items():
            with self.subTest(key=name):
                expected = "hardware" if hardware_supports_vk(vk) else "injected"
                self.assertEqual(output_route("keyboard", name), expected)


if __name__ == "__main__":
    unittest.main()
