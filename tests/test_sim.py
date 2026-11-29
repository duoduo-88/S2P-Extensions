"""S2P-Sim-Hardware: sync logic, settings and a Tk smoke test."""

import gc
import re
import tempfile
import tkinter as tk
import unittest
from pathlib import Path

import _paths  # noqa: F401

from s2p_ext import S2PError
from s2p_sim import app as app_module
from s2p_sim.i18n import EN, NOTICE
from s2p_sim.settings import AppSettings
from s2p_sim.sync import HardwareSync, output_route


def status(**values):
    base = {"type": "hardware_output", "available": True, "firmware_supported": True,
            "firmware_enabled": True, "firmware_active": True, "restart_required": False,
            "active": False, "owned": False, "reason": ""}
    base.update(values)
    return base


class FakeClient:
    connected = True

    def __init__(self, granted=("hardware_output",), state=None, mappings=()):
        self.granted = set(granted)
        self.state = state or status()
        self.mappings = list(mappings)
        self.calls = []
        self.fail = False

    def _check(self):
        if self.fail:
            raise ConnectionError("gone")

    def get_hardware_output(self):
        self._check()
        self.calls.append("get")
        return dict(self.state)

    def set_hardware_output(self, enable):
        self._check()
        self.calls.append(("set", enable))
        if enable and self.state["available"]:
            self.state.update(active=True, owned=True)
        elif not enable:
            self.state.update(active=False, owned=False)
        return dict(self.state)

    def set_bridge_hid(self, enable):
        self._check()
        self.calls.append(("firmware", enable))
        self.state.update(firmware_enabled=enable, restart_required=enable != self.state["firmware_active"])
        return dict(self.state)

    def get_desktop_mappings(self):
        self._check()
        return list(self.mappings)


class RouteTests(unittest.TestCase):
    def test_routes(self):
        self.assertEqual(output_route("mouse", "LEFT"), "hardware")
        self.assertEqual(output_route("keyboard", "CTRL+SHIFT+S"), "hardware")
        self.assertEqual(output_route("keyboard", "VOLUME_UP"), "injected")
        self.assertEqual(output_route("keyboard", "xf86audioplay"), "injected")
        self.assertEqual(output_route("keyboard", "CTRL+MEDIA_NEXT"), "mixed")


class SyncTests(unittest.TestCase):
    def test_turns_output_on_when_available_and_off_when_unwanted(self):
        client = FakeClient(mappings=[{"button": "A", "kind": "keyboard", "target": "SPACE"}])
        sync = HardwareSync(lambda: client, wanted=True)
        sync.step()
        snapshot = sync.snapshot()
        self.assertTrue(snapshot.status["active"] and snapshot.granted and snapshot.connected)
        self.assertEqual(snapshot.mappings[0]["target"], "SPACE")
        sync.step()
        self.assertEqual(client.calls.count(("set", True)), 1)  # not re-sent while active
        sync.set_wanted(False)
        sync.step()
        self.assertIn(("set", False), client.calls)
        self.assertFalse(sync.snapshot().status["active"])

    def test_does_not_take_over_another_tools_output(self):
        client = FakeClient(state=status(active=True, owned=False))
        sync = HardwareSync(lambda: client, wanted=False)
        sync.step()
        self.assertNotIn(("set", False), client.calls)

    def test_unavailable_output_is_not_requested(self):
        client = FakeClient(state=status(available=False, firmware_active=False, firmware_enabled=False))
        sync = HardwareSync(lambda: client, wanted=True)
        sync.step()
        self.assertEqual(client.calls, ["get"])

    def test_firmware_request_runs_once_and_reports_restart(self):
        client = FakeClient(state=status(available=False, firmware_enabled=False, firmware_active=False))
        sync = HardwareSync(lambda: client, wanted=True)
        sync.request_firmware(True)
        sync.step()
        self.assertEqual(sync.snapshot().notice, "restart_required")
        sync.step()
        self.assertEqual(client.calls.count(("firmware", True)), 1)

    def test_disconnects_and_missing_permission_clear_the_snapshot(self):
        sync = HardwareSync(lambda: None)
        sync.step()
        self.assertFalse(sync.snapshot().connected)
        client = FakeClient(granted=("input",))
        sync = HardwareSync(lambda: client)
        sync.step()
        self.assertEqual((sync.snapshot().connected, sync.snapshot().granted), (True, False))
        client = FakeClient()
        sync = HardwareSync(lambda: client)
        sync.step()
        client.fail = True
        sync.step()
        self.assertFalse(sync.snapshot().connected)

    def test_refusal_from_s2p_is_kept_as_notice(self):
        client = FakeClient()

        def refuse(enable):
            return dict(client.state, error="in_use")

        client.set_hardware_output = refuse
        sync = HardwareSync(lambda: client)
        sync.step()
        self.assertEqual(sync.snapshot().notice, "in_use")

    def test_stop_hands_the_output_back(self):
        client = FakeClient()
        sync = HardwareSync(lambda: client)
        sync.step()
        sync.stop()
        self.assertEqual(client.calls[-1], ("set", False))

        def broken(enable):
            raise S2PError("bad_message")

        client.set_hardware_output = broken
        client.state.update(active=True, owned=True)
        sync = HardwareSync(lambda: client)
        sync._store(status=dict(client.state))
        sync.stop()  # S2P reverts by itself; a failure here is ignored


class TextTests(unittest.TestCase):
    def test_firmware_and_output_lines(self):
        self.assertIsNone(app_module.firmware_text(None))
        self.assertEqual(app_module.firmware_text(status(firmware_enabled=False)),
                         ("未啟用", "在 ESP32 啟用", True))
        self.assertEqual(app_module.firmware_text(status(restart_required=True))[0],
                         "已設定開啟，請重新插拔 ESP32 並在 S2P 重啟連線")
        self.assertEqual(app_module.output_text(status(active=True), True)[1], "")
        self.assertEqual(app_module.output_text(status(available=False, firmware_enabled=False), True),
                         ("軟體模擬中：{reason}", "ESP32 尚未啟用鍵鼠介面"))
        self.assertEqual(app_module.output_text({"reason": "no_esp32", "available": False}, True)[1],
                         "目前不是 ESP32 橋接連線")
        self.assertEqual(app_module.output_text(None, False)[0], "等待 S2P-XInput-Lite…")

    def test_every_shown_string_has_an_english_translation(self):
        texts = [*app_module.REJECT_REASON.values(), *app_module.REASON.values(),
                 *app_module.ROUTE_LABEL.values()]
        source = Path(app_module.__file__).read_text(encoding="utf-8")
        texts += re.findall(r'tr\("([^"]+)"\)', source)
        texts += [app_module.ENABLE_FIRMWARE_PROMPT, app_module.DISABLE_FIRMWARE_PROMPT]
        for text in texts:
            self.assertIn(text, EN, text)
        self.assertEqual(len(NOTICE["zh"]["items"]), len(NOTICE["en"]["items"]))

    def test_settings_round_trip_and_bad_values(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            AppSettings(language="en", use_hardware=False).save(path)
            loaded = AppSettings.load(path)
            self.assertEqual((loaded.language, loaded.use_hardware), ("en", False))
            path.write_text('{"language": "xx", "use_hardware": "yes"}', encoding="utf-8")
            loaded = AppSettings.load(path)
            self.assertEqual((loaded.language, loaded.use_hardware), ("zh", True))


class FakeConnection:
    def __init__(self, factory, on_change, on_host_exit=None):
        self.factory = factory
        self.on_change = on_change
        self.on_host_exit = on_host_exit
        self.client = FakeClient(mappings=[
            {"button": "A", "kind": "keyboard", "target": "SPACE"},
            {"button": "B", "kind": "keyboard", "target": "VOLUME_UP"},
        ])
        self.stopped = False

    def start(self):
        self.on_change("connected", "")

    def stop(self):
        self.stopped = True


class FakeTray:
    def __init__(self, app):
        self.visible = False
        self.actions = []
        self.stopped = False

    def start(self):
        return True

    def show(self):
        self.visible = True
        return True

    def hide(self):
        self.visible = False

    def get_action(self):
        return self.actions.pop(0) if self.actions else None

    def update_labels(self, show_label, exit_label):
        self.labels = (show_label, exit_label)

    def stop(self):
        self.stopped = True


class ManualSync(HardwareSync):
    def start(self):
        pass  # the test drives step() itself


class AppTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk unavailable: {exc}")
        self.root.withdraw()
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        AppSettings(notice_accepted=True, tray_hint_shown=True).save(
            Path(self.folder.name) / "settings.json")
        self.app = app_module.SimApp(
            self.root, data_dir=self.folder.name, connection_factory=FakeConnection,
            sync_factory=ManualSync, tray_factory=FakeTray, start_hidden=False,
        )

    def tearDown(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        gc.collect()

    def test_window_shows_output_state_and_mappings(self):
        app = self.app
        self.assertEqual(app.root.title(), "S2P-Sim-Hardware v0.1.0")
        app.sync.step()
        app._render()
        self.assertIn("已連接 S2P", app.connection_label.cget("text"))
        self.assertIn("實體輸出中", app.output_label.cget("text"))
        rows = [app.tree.item(item, "values") for item in app.tree.get_children()]
        self.assertEqual([row[3] for row in rows], ["實體", "軟體模擬"])
        self.assertIn("媒體鍵", app.mapping_note.cget("text"))
        self.assertEqual(app.firmware_label.cget("text"), "已啟用")

        app.use_var.set(False)
        app.toggle_output()
        app.sync.step()
        app._render()
        self.assertIn("軟體模擬中", app.output_label.cget("text"))
        self.assertFalse(AppSettings.load(Path(self.folder.name) / "settings.json").use_hardware)

        app.toggle_language()
        app._render()
        self.assertIn("Connected to S2P", app.connection_label.cget("text"))
        rows = [app.tree.item(item, "values") for item in app.tree.get_children()]
        self.assertEqual(rows[0][1:], ("Keyboard", "SPACE", "Hardware"))

    def test_tray_exit_hands_back_the_output_and_quits(self):
        app = self.app
        app.sync.step()
        client = app.connection.client
        app.hide_to_tray()
        self.assertTrue(app.tray.visible)
        app.tray.actions.append("exit")
        app._tick()
        self.assertEqual(client.calls[-1], ("set", False))
        self.assertTrue(app.connection.stopped)


if __name__ == "__main__":
    unittest.main()
