"""S2P-Sim-Hardware: sync logic, settings and a Tk smoke test."""

import gc
import queue
import re
import tempfile
import threading
import time
import tkinter as tk
import unittest
from unittest.mock import patch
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

    def test_never_writes_the_firmware_switch(self):
        # The ESP32 keyboard/mouse is on by default; the tool only switches output.
        client = FakeClient(state=status(available=False, firmware_enabled=False, firmware_active=False))
        sync = HardwareSync(lambda: client, wanted=True)
        sync.step()
        sync.step()
        self.assertFalse([call for call in client.calls if call[0] == "firmware"])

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

    def test_transport_failure_is_not_switched_straight_back_on(self):
        client = FakeClient()
        sync = HardwareSync(lambda: client, wanted=True)
        sync.step()
        self.assertTrue(sync.snapshot().status["owned"])
        # S2P could not send to the ESP32 and went back to injected output.
        client.state.update(active=False, owned=False, reason="transport_failed")
        sync.step()
        sync.step()
        self.assertEqual(client.calls.count(("set", True)), 1)
        self.assertTrue(sync.snapshot().paused)
        line, reason = app_module.output_text(sync.snapshot().status, True, sync.snapshot().paused)
        self.assertEqual(reason, app_module.PAUSED_REASON)
        sync.set_wanted(True)  # ticking the box again retries
        sync.step()
        self.assertEqual(client.calls.count(("set", True)), 2)
        self.assertFalse(sync.snapshot().paused)

    def test_a_keepalive_failure_pauses_too(self):
        client = FakeClient()
        sync = HardwareSync(lambda: client, wanted=True)
        sync.step()
        client.state.update(active=False, owned=False, reason="keepalive_failed")
        sync.step()
        self.assertTrue(sync.snapshot().paused)
        self.assertEqual(client.calls.count(("set", True)), 1)

    def test_a_new_s2p_session_switches_the_output_back_on(self):
        for gap in (True, False):  # with or without a pass while disconnected
            with self.subTest(gap=gap):
                clients = [FakeClient()]
                sync = HardwareSync(lambda: clients[0], wanted=True)
                sync.step()
                clients[0].state.update(active=False, owned=False, reason="transport_failed")
                sync.step()
                self.assertTrue(sync.snapshot().paused)
                if gap:
                    clients[0] = None
                    sync.step()
                clients[0] = FakeClient()  # ESP32 replugged, Restart clicked
                sync.step()
                self.assertFalse(sync.snapshot().paused)
                self.assertTrue(sync.snapshot().status["active"])

    def test_a_choice_made_during_the_status_request_is_not_lost(self):
        client = FakeClient()
        sync = HardwareSync(lambda: client, wanted=True)
        sync.step()
        client.state.update(active=False, owned=False, reason="transport_failed")
        ask = client.get_hardware_output

        def slow():
            reply = ask()
            sync.set_wanted(False)
            sync.set_wanted(True)  # the user ticks the box while S2P answers
            return reply

        client.get_hardware_output = slow
        sync.step()
        self.assertFalse(sync.snapshot().paused)
        self.assertEqual(client.calls.count(("set", True)), 2)

    def test_an_old_failure_reason_does_not_block_the_first_switch(self):
        client = FakeClient(state=status(reason="transport_failed"))
        sync = HardwareSync(lambda: client, wanted=True)
        sync.step()
        self.assertIn(("set", True), client.calls)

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

    def test_stop_does_not_wait_for_a_silent_s2p(self):
        answer = threading.Event()
        self.addCleanup(answer.set)
        for silent in ("get_hardware_output", "set_hardware_output"):
            with self.subTest(silent=silent):
                client = FakeClient()
                sync = HardwareSync(lambda client=client: client, interval=0.02)
                sync.step()  # the output is ours
                setattr(client, silent, lambda *_args: answer.wait(10) and {})
                sync.start()
                time.sleep(0.1)
                started = time.monotonic()
                sync.stop()
                self.assertLess(time.monotonic() - started, 2)
                self.assertNotIn(("set", False), client.calls)

    def test_the_running_thread_hands_the_output_back(self):
        client = FakeClient()
        sync = HardwareSync(lambda: client)
        sync.start()
        deadline = time.monotonic() + 2
        while not (sync.snapshot().status or {}).get("owned") and time.monotonic() < deadline:
            time.sleep(0.01)
        sync.stop()
        self.assertEqual(client.calls[-1], ("set", False))


class TextTests(unittest.TestCase):
    def test_output_lines_explain_the_next_step(self):
        self.assertEqual(app_module.output_text(status(active=True), True)[1], "")
        reason = lambda **values: app_module.output_text(status(available=False, **values), True)[1]
        self.assertEqual(reason(firmware_supported=False), app_module.REASON["firmware_unsupported"])
        self.assertIn("S2P 主視窗", reason(firmware_supported=False))
        self.assertEqual(reason(firmware_enabled=True, firmware_active=False),
                         "請重新插拔 ESP32 並在 S2P 重啟連線")
        self.assertEqual(reason(firmware_enabled=False, firmware_active=False),
                         app_module.REASON["firmware_disabled"])
        self.assertEqual(app_module.output_text({"reason": "no_esp32", "available": False}, True)[1],
                         "目前不是 ESP32 橋接連線")
        self.assertEqual(app_module.output_text(None, False)[0], "等待 S2P-XInput-Lite…")

    def test_the_retry_hint_does_not_hide_another_problem(self):
        text = lambda **values: app_module.output_text(status(**values), True, paused=True)[1]
        self.assertEqual(text(reason="transport_failed"), app_module.PAUSED_REASON)
        self.assertEqual(text(reason="transport_lost", available=False), app_module.PAUSED_REASON)
        self.assertEqual(text(reason="no_esp32", available=False), app_module.REASON["no_esp32"])
        self.assertEqual(text(available=False, firmware_active=False),
                         app_module.REASON["restart_required"])

    def test_every_shown_string_has_an_english_translation(self):
        texts = [*app_module.REJECT_REASON.values(), *app_module.REASON.values(),
                 *app_module.ROUTE_LABEL.values(), app_module.TIMEOUT_RELEASE_HELP,
                 app_module.PAUSED_REASON]
        source = Path(app_module.__file__).read_text(encoding="utf-8")
        texts += re.findall(r'tr\("([^"]+)"\)', source)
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
            {"button": "LS_UP", "kind": "keyboard", "target": "W",
             "stick": "LEFT", "direction": "UP"},
        ])
        self.stopped = False

    def start(self):
        self.on_change("connected", "")

    def stop(self):
        self.stopped = True



class ManualSync(HardwareSync):
    def start(self):
        pass  # the test drives step() itself


class NoticeTests(unittest.TestCase):
    def test_s2p_can_end_the_tool_while_the_notice_is_open(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk unavailable: {exc}")
        requests = queue.SimpleQueue()
        root.after(300, lambda: requests.put("exit"))
        guard = root.after(5000, root.destroy)
        started = time.monotonic()
        with tempfile.TemporaryDirectory() as folder:
            app_module.SimApp(root, data_dir=folder, connection_factory=FakeConnection,
                              sync_factory=ManualSync, show_requests=requests)
            self.assertLess(time.monotonic() - started, 3)
            root.after_cancel(guard)
            root.update()  # closes itself, as after "Exit"
        with self.assertRaises(tk.TclError):
            root.winfo_exists()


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
            sync_factory=ManualSync, start_hidden=False,
        )

    def tearDown(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        gc.collect()

    def test_the_retry_hint_fits_the_smallest_window(self):
        app = self.app
        app.root.deiconify()
        app.root.geometry("{}x{}".format(*app.root.minsize()))
        for _language in range(2):
            app.root.update()
            app.root.update()
            label = app.output_label
            probe = tk.Label(
                app.root, justify="left", font=label.cget("font"), wraplength=label.cget("wraplength"),
                text=app.tr("軟體模擬中：{reason}").format(reason=app.tr(app_module.PAUSED_REASON)))
            self.assertLessEqual(probe.winfo_reqheight(), label.winfo_height())
            app.toggle_language()

    def test_window_shows_output_state_and_mappings(self):
        app = self.app
        self.assertEqual(app.root.title(), "S2P-Sim-Hardware v0.1.3")
        app.sync.step()
        app._render()
        self.assertIn("已連接 S2P", app.connection_label.cget("text"))
        self.assertIn("實體輸出中", app.output_label.cget("text"))
        rows = [app.tree.item(item, "values") for item in app.tree.get_children()]
        self.assertEqual([row[3] for row in rows], ["實體", "軟體模擬", "實體"])
        self.assertEqual(rows[2][:3], ("左搖桿 ↑", "鍵盤", "W"))
        self.assertIn("媒體鍵", app.mapping_note.cget("text"))
        self.assertFalse(hasattr(app, "firmware_button"))  # no firmware switch to manage
        # The timeout count stays on one line; its meaning is in the "?" help.
        self.assertEqual(app.diagnostic_label.cget("text"), "ESP32 逾時自動放開按鍵：0 次")
        self.assertTrue(app.diagnostic_help.label.winfo_manager())
        self.assertIn("0.5 秒", app.diagnostic_help.text)

        app.use_var.set(False)
        app.toggle_output()
        app.sync.step()
        app._render()
        self.assertIn("軟體模擬中", app.output_label.cget("text"))
        self.assertFalse(AppSettings.load(Path(self.folder.name) / "settings.json").use_hardware)
        # With the output off every mapping is injected, whatever its key.
        rows = [app.tree.item(item, "values") for item in app.tree.get_children()]
        self.assertEqual([row[3] for row in rows], ["軟體模擬"] * 3)
        self.assertEqual(app.mapping_note.cget("text"), "實體輸出未啟用，所有映射都由 S2P 軟體模擬。")

        app.toggle_language()
        app._render()
        self.assertIn("Connected to S2P", app.connection_label.cget("text"))
        rows = [app.tree.item(item, "values") for item in app.tree.get_children()]
        self.assertEqual(rows[0][1:], ("Keyboard", "SPACE", "Injected"))
        self.assertEqual(rows[2][0], "Left stick ↑")

        # Turned on again: the list follows at once.
        app.use_var.set(True)
        app.toggle_output()
        app.sync.step()
        app._render()
        rows = [app.tree.item(item, "values") for item in app.tree.get_children()]
        self.assertEqual([row[3] for row in rows], ["Hardware", "Injected", "Hardware"])
        self.assertIn("Media and volume keys", app.mapping_note.cget("text"))

    def test_close_button_keeps_the_output_running(self):
        app = self.app
        app.sync.step()
        client = app.connection.client
        app.hide_window()
        self.assertEqual(app.root.state(), "withdrawn")
        self.assertFalse(app.connection.stopped)
        self.assertNotEqual(client.calls[-1], ("set", False))
        app._show_requests.put("show")  # S2P's tray menu or Open
        app._tick()
        self.assertNotEqual(app.root.state(), "withdrawn")

    def test_disabling_in_s2p_hands_back_the_output_and_quits(self):
        app = self.app
        app.sync.step()
        client = app.connection.client
        app.hide_window()
        app._show_requests.put("exit")  # S2P set the tool's quit event
        app._tick()
        self.assertEqual(client.calls[-1], ("set", False))
        self.assertTrue(app.connection.stopped)

    def test_timer_survives_an_unexpected_error(self):
        app = self.app
        with patch.object(app, "_render", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                app._tick()
        self.assertIsNotNone(app._tick_job)  # still answers S2P's Open and quit

    def test_close_button_quits_when_s2p_could_not_show_it_again(self):
        app = self.app
        app._connection_state = ("connecting", "")
        with patch.object(app_module, "started_in_background", return_value=False):
            app.hide_window()
        self.assertTrue(app.connection.stopped)


if __name__ == "__main__":
    unittest.main()
