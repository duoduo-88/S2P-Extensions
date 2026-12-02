"""S2P-KBM-Macro end to end against S2P-XInput-Lite's real pipe server.

Needs the S2P-XInput-Lite source (0.8.4+, with "desktop_input") next to this repo.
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


def _s2p_has_desktop_input():
    if S2P_SRC is None:
        return False
    return "desktop_input" in (S2P_SRC / "extension_bridge.py").read_text(encoding="utf-8")


from s2p_ext import ExtensionClient, S2PError  # noqa: E402
from s2p_kbm.engine import MacroPlayer, TriggerMonitor  # noqa: E402
from s2p_kbm.model import Step  # noqa: E402


@unittest.skipUnless(sys.platform == "win32" and _s2p_has_desktop_input(),
                     "needs S2P-XInput-Lite 0.8.4+ on Windows")
class KbmIntegrationTests(unittest.TestCase):
    def setUp(self):
        import extension_bridge as bridge

        self.bridge = bridge
        self.applied = []
        self.pipe = rf"\\.\pipe\S2P-Extensions-kbm-{uuid.uuid4().hex}"
        xinput = SimpleNamespace(
            set_extension_input=lambda hub: None,
            apply_extension_desktop=lambda source, old, new: self.applied.append(new),
        )
        self.manager = bridge.ExtensionManager(xinput, pipe_name=self.pipe)
        self.manager.launch_tool = lambda tool_id, reopen=False, background=False: True
        self.manager._launch_tokens["kbm-token"] = "kbm"
        self.addCleanup(self.manager.close)

    def enable(self, **options):
        self.manager.apply(self.bridge.ExtensionSettings((
            self.bridge.ToolSettings("kbm", r"C:\S2P-KBM-Macro.exe", allow_input=False, **options),
        )))

    def client(self):
        client = ExtensionClient("S2P-KBM-Macro", "test", capabilities=("read", "desktop_input"),
                                 pipe_name=self.pipe, token="kbm-token")
        self.addCleanup(client.close)
        return client

    def wait_for(self, condition, seconds=2.0):
        deadline = time.monotonic() + seconds
        while not condition() and time.monotonic() < deadline:
            time.sleep(0.01)
        return condition()

    def held(self):
        return self.applied[-1] if self.applied else (frozenset(), frozenset())

    def test_macro_plays_through_s2p_and_ends_released(self):
        self.enable(allow_read=True, allow_desktop=True)
        client = self.client()
        self.assertEqual(sorted(client.connect()["capabilities"]), ["desktop_input", "read"])
        player = MacroPlayer(client.send_desktop_state, lambda: client.send_desktop_state())
        player.play([Step(120, ("CTRL", "C")), Step(60, (), ("LEFT",))])
        self.assertTrue(self.wait_for(lambda: self.held() == (frozenset({"CTRL", "C"}), frozenset())))
        self.assertTrue(self.wait_for(lambda: self.held() == (frozenset(), frozenset({"LEFT"}))))
        self.assertTrue(self.wait_for(lambda: not player.running and self.held() == (frozenset(), frozenset())))

    def test_a_silent_tool_has_its_keys_released(self):
        self.enable(allow_read=True, allow_desktop=True)
        client = self.client()
        client.connect()
        client.send_desktop_state(["SHIFT"])
        self.assertTrue(self.wait_for(lambda: self.held()[0] == {"SHIFT"}))
        # No heartbeat: S2P releases after its 1 s input timeout.
        self.assertTrue(self.wait_for(lambda: self.held() == (frozenset(), frozenset()), seconds=3.0))

    def test_triggers_read_the_controller_buttons_before_mapping(self):
        self.enable(allow_read=True, allow_desktop=True)
        client = self.client()
        client.connect()
        report = SimpleNamespace(wButtons=0, bLeftTrigger=0, bRightTrigger=0,
                                 sThumbLX=0, sThumbLY=0, sThumbRX=0, sThumbRY=0)
        from switch2_input import SWITCH_BUTTONS

        self.manager._hub.merge_into(report, SWITCH_BUTTONS["ZR"])
        monitor = TriggerMonitor(client.get_input, lambda *args: None)
        monitor.set_triggers({"fire": ("ZR",)})
        self.assertEqual(monitor.process(client.get_input()), [("press", "fire")])

    def test_without_the_permission_it_is_refused(self):
        self.enable(allow_read=False, allow_desktop=False)
        with self.assertRaises(S2PError) as caught:
            self.client().connect()
        self.assertEqual(caught.exception.code, "permission_denied")


if __name__ == "__main__":
    unittest.main()
