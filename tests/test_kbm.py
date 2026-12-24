"""S2P-KBM-Macro: model, recorder, player, triggers and a Tk smoke test."""

import gc
import json
import queue
import re
import tempfile
import threading
import time
import tkinter as tk
import unittest
from tkinter import ttk
from pathlib import Path
from unittest.mock import patch

import _paths  # noqa: F401
from s2p_ext.messages import error_text
from s2p_ext.window import own_window_at

from s2p_kbm import app as app_module
from s2p_kbm import engine, model
from s2p_kbm.engine import KeyboardMouseRecorder, MacroPlayer, TriggerMonitor
from s2p_kbm.i18n import EN, NOTICE, Translator
from s2p_kbm.keys import KEY_ORDER, VK_TO_KEY, parse_keys
from s2p_kbm.model import Macro, MacroFormatError, MacroLibrary, Step, events_to_steps
from s2p_kbm.settings import AppSettings


class Clock:
    def __init__(self):
        self.now = 10.0

    def __call__(self):
        return self.now


class KeyAndModelTests(unittest.TestCase):
    def test_keys_parse_in_display_order(self):
        self.assertEqual(parse_keys("c+ctrl"), ("CTRL", "C"))
        self.assertEqual(parse_keys(""), ())
        with self.assertRaises(ValueError):
            parse_keys("CTRL+SEMICOLON")

    def test_recordable_keys_are_all_sendable(self):
        self.assertTrue(set(VK_TO_KEY.values()) <= set(KEY_ORDER))

    def test_step_validation_and_round_trip(self):
        step = Step(50, ("c", "ctrl"), ("right", "left"))
        self.assertEqual((step.keys, step.mouse), (("CTRL", "C"), ("LEFT", "RIGHT")))
        self.assertEqual(Step.from_dict(step.to_dict()), step)
        for bad in ({"duration_ms": 0}, {"duration_ms": 10, "keys": ["NOPE"]},
                    {"duration_ms": 10, "mouse": ["WHEEL"]}, {"duration_ms": 10, "keys": "A"}):
            with self.subTest(bad=bad), self.assertRaises(MacroFormatError):
                Step.from_dict(bad)

    def test_macro_files(self):
        with tempfile.TemporaryDirectory() as folder:
            library = MacroLibrary(folder)
            macro = Macro("Copy", [Step(30, ("CTRL", "C"))], trigger=("ZR", "C"), trigger_mode="hold")
            library.save(macro)
            self.assertEqual(library.load("Copy"), macro)
            self.assertEqual(library.trigger_settings(), {"Copy": (("ZR", "C"), "hold")})
            library.rename("Copy", "Copy 2")
            self.assertEqual(library.names(), ["Copy 2"])
            Path(folder, "bad.json").write_text("{", encoding="utf-8")
            self.assertEqual(library.names(), ["Copy 2"])  # a broken file is skipped
            with self.assertRaises(MacroFormatError):
                Macro.from_dict({"format": "s2p-macro", "version": 1, "name": "x", "steps": []})

    def test_events_to_steps_merges_and_drops_trailing_release(self):
        events = [(0.0, ("A",), ()), (0.1, ("A",), ()), (0.2, (), ()), (0.25, (), ("LEFT",)),
                  (0.3, (), ())]
        steps = events_to_steps(events, 0.4)
        self.assertEqual([(s.duration_ms, s.keys, s.mouse) for s in steps],
                         [(200, ("A",), ()), (50, (), ()), (50, (), ("LEFT",))])

    def test_files_copied_or_renamed_by_hand_open_by_their_file_name(self):
        with tempfile.TemporaryDirectory() as folder:
            library = MacroLibrary(folder)
            library.save(Macro("One", [Step(10)]))
            text = Path(folder, "One.json").read_text(encoding="utf-8")
            long_name = "x" * 90  # longer than the names this tool gives files
            for stem in ("Copy", long_name):
                Path(folder, f"{stem}.json").write_text(text, encoding="utf-8")
            self.assertEqual(library.names(), ["Copy", "One", long_name])
            for name in library.names():
                self.assertEqual(library.load(name).name, name)
            library.delete(long_name)
            self.assertEqual(library.names(), ["Copy", "One"])

    def test_files_with_a_byte_order_mark_are_read(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "notepad.json")
            path.write_text(json.dumps(Macro("N", [Step(10)]).to_dict()), encoding="utf-8-sig")
            self.assertEqual(MacroLibrary.load_file(path).name, "N")
            path.write_text('{"language": "en"}', encoding="utf-8-sig")
            self.assertEqual(AppSettings.load(path).language, "en")

    def test_a_macro_too_long_to_open_is_not_saved(self):
        with tempfile.TemporaryDirectory() as folder:
            library = MacroLibrary(folder)
            with patch.object(model, "MAX_STEPS", 2):
                library.save(Macro("Full", [Step(10)] * 2))
                self.assertEqual(library.names(), ["Full"])
                with self.assertRaises(MacroFormatError):
                    library.save(Macro("Full", [Step(10)] * 3))
                self.assertEqual(len(library.load("Full").steps), 2)

    def test_rename_by_case_and_a_locked_old_file(self):
        with tempfile.TemporaryDirectory() as folder:
            library = MacroLibrary(folder)
            library.save(Macro("one", [Step(10)]))
            self.assertTrue(library.same_file("one", "ONE"))
            library.rename("one", "ONE")
            self.assertEqual(library.names(), ["ONE"])
            with patch.object(Path, "unlink", autospec=True, side_effect=self._locked("ONE")):
                with self.assertRaises(PermissionError):
                    library.rename("ONE", "Two")
            self.assertEqual(library.names(), ["ONE"])  # not a second copy

    @staticmethod
    def _locked(stem):
        unlink = Path.unlink

        def call(path, *args, **kwargs):
            if path.stem.upper() == stem:
                raise PermissionError("in use")
            return unlink(path, *args, **kwargs)
        return call

    def test_unknown_keys_are_named_in_the_selected_language(self):
        with self.assertRaises(ValueError) as caught:
            parse_keys("CTRL+ESCAPE")
        self.assertEqual(error_text(caught.exception, Translator("zh")), "未知的按鍵：ESCAPE")
        self.assertEqual(error_text(caught.exception, Translator("en")), "unknown key(s): ESCAPE")


class RecorderTests(unittest.TestCase):
    def test_ends_by_itself_at_the_step_limit(self):
        recorder = KeyboardMouseRecorder()
        with patch.object(engine, "MAX_STEPS", 3):
            for down in (True, False, True, False, True):
                recorder.key(0x41, down)
        self.assertTrue(recorder.limit_reached and recorder.stop_requested.is_set())
        self.assertEqual(recorder.change_count, 3)

    def test_keys_beyond_the_step_limit_are_skipped(self):
        recorder = KeyboardMouseRecorder()
        letters = [0x41 + number for number in range(model.MAX_KEYS + 1)]  # A..Q
        for vk in letters:
            recorder.key(vk, True)
        self.assertEqual(len(recorder.preview_steps()[-1].keys), model.MAX_KEYS)
        self.assertEqual(recorder.extra_keys, {"Q"})
        self.assertEqual(recorder.skipped, set())
        recorder.key(letters[-1], False)  # releasing the skipped key changes nothing
        self.assertEqual(len(recorder.finish()[-1].keys), model.MAX_KEYS)

    def test_the_live_preview_equals_a_full_conversion(self):
        clock = Clock()
        recorder = KeyboardMouseRecorder(clock=clock)
        for number in range(12):
            clock.now += 0.013
            recorder.key(0x41 + number % 5, number % 3 != 2)
            clock.now += 0.004
            self.assertEqual(recorder.preview_steps(), events_to_steps(
                recorder.events, clock.now, keep_trailing_neutral=True))

    def test_records_real_input_only(self):
        clock = Clock()
        recorder = KeyboardMouseRecorder(ignore_point=lambda x, y: x < 0, clock=clock)
        recorder.key(0x41, True, injected=True)       # software: ignored
        recorder.key(0xA2, True)                        # left Ctrl
        clock.now += 0.05
        recorder.key(0x43, True)                        # C
        recorder.key(0x43, True)                        # Windows key repeat: no change
        clock.now += 0.1
        recorder.key(0x43, False)
        clock.now += 0.01
        recorder.key(0xA2, False)
        recorder.mouse("LEFT", True, -5, 0)             # on the tool's own window
        recorder.mouse("LEFT", False, 50, 50)           # its release is skipped too
        recorder.key(0xBA, True)                        # ';' cannot be sent by S2P
        clock.now += 0.02
        recorder.mouse("RIGHT", True, 10, 10)
        clock.now += 0.03
        recorder.mouse("RIGHT", False, 10, 10)
        recorder.key(0x1B, True)                        # Esc ends, not recorded
        self.assertTrue(recorder.stop_requested.is_set())
        steps = recorder.finish()
        self.assertEqual([(s.duration_ms, s.keys, s.mouse) for s in steps], [
            (50, ("CTRL",), ()), (100, ("CTRL", "C"), ()), (10, ("CTRL",), ()), (20, (), ()),
            (30, (), ("RIGHT",)),
        ])
        self.assertEqual(recorder.skipped, {0xBA})

    def test_release_before_any_press_is_not_a_step(self):
        recorder = KeyboardMouseRecorder()
        recorder.key(0x41, False)
        self.assertEqual(recorder.change_count, 0)


class PlayerTests(unittest.TestCase):
    def test_plays_steps_and_always_releases(self):
        sent, released, done = [], [], threading.Event()
        player = MacroPlayer(lambda keys, mouse: sent.append((keys, mouse)), lambda: released.append(1))
        player.play([Step(20, ("CTRL", "C")), Step(10, (), ("LEFT",))], loops=2, loop_gap_ms=5,
                    on_finished=lambda completed, error: done.set())
        self.assertTrue(done.wait(2))
        self.assertEqual(sent[0], (("CTRL", "C"), ()))
        self.assertIn(((), ()), sent)                       # the gap between repeats
        self.assertEqual(sent.count((("CTRL", "C"), ())), 2)
        self.assertEqual(released, [1])

    def test_playback_goes_on_from_now_after_falling_far_behind(self):
        sent, jump = [], [0.0]
        player = MacroPlayer(lambda keys, mouse: sent.append(keys), lambda: None,
                             clock=lambda: time.perf_counter() + jump[0])
        player.play([Step(20, ("A",)), Step(20)], loops=0)
        time.sleep(0.1)
        before = len(sent)
        jump[0] = 3600.0  # the PC slept for an hour
        time.sleep(0.2)
        self.assertLess(len(sent) - before, 20)  # used to send thousands
        player.stop()
        self.assertFalse(player.running)

    def test_stop_does_not_wait_for_a_silent_s2p(self):
        sending, answer, released = threading.Event(), threading.Event(), threading.Event()
        self.addCleanup(answer.set)

        def send(*_state):
            sending.set()
            answer.wait(10)

        player = MacroPlayer(send, released.set)
        player.play([Step(20, ("F7",))], loops=0)
        self.assertTrue(sending.wait(2))
        started = time.monotonic()
        player.stop()
        self.assertLess(time.monotonic() - started, 1.0)
        with self.assertRaises(RuntimeError):  # never two playbacks at once
            player.play([Step(20, ("F7",))])
        answer.set()  # S2P goes on: everything is released
        self.assertTrue(released.wait(2))
        player.stop()
        self.assertFalse(player.running)

    def test_hold_mode_repeats_until_stopped(self):
        sent = []
        player = MacroPlayer(lambda keys, mouse: sent.append(keys), lambda: None)
        player.play([Step(5, ("A",))], loops=0, loop_gap_ms=5)
        time.sleep(0.2)
        player.stop()
        self.assertFalse(player.running)
        self.assertGreater(sent.count(("A",)), 3)

    def test_failure_is_reported_and_released(self):
        released, result = [], []

        def broken(keys, mouse):
            raise ConnectionError("gone")

        player = MacroPlayer(broken, lambda: released.append(1))
        done = threading.Event()
        player.play([Step(5, ("A",))], on_finished=lambda c, e: (result.append(e), done.set()))
        self.assertTrue(done.wait(2))
        self.assertIsInstance(result[0], ConnectionError)
        self.assertEqual(released, [1])


class TriggerTests(unittest.TestCase):
    def test_uses_switch_buttons_and_largest_combination(self):
        monitor = TriggerMonitor(dict, lambda *args: None)
        monitor.set_triggers({"one": ("ZR",), "two": ("ZR", "C")})
        self.assertEqual(monitor.process({"frame": 1, "buttons": ["A"], "switch_buttons": []}), [])
        self.assertEqual(monitor.process({"frame": 2, "switch_buttons": ["ZR", "C"]}),
                         [("press", "two")])
        self.assertEqual(monitor.process({"frame": 2, "switch_buttons": []}), [])  # same frame
        self.assertEqual(monitor.process({"frame": 3, "switch_buttons": []}),
                         [("release", "one"), ("release", "two")])


    def test_an_answer_after_stop_starts_nothing(self):
        asked, answer = threading.Event(), threading.Event()
        self.addCleanup(answer.set)
        events = []

        def get_input():
            asked.set()
            answer.wait(10)
            return {"frame": 1, "buttons": ["LB"], "switch_buttons": ["L"]}

        monitor = TriggerMonitor(get_input, lambda *event: events.append(event))
        monitor.set_triggers({"m": ("L",)})
        monitor.start()
        self.assertTrue(asked.wait(2))
        started = time.monotonic()
        monitor.stop()
        self.assertLess(time.monotonic() - started, 0.9)
        answer.set()
        monitor.stop()
        self.assertFalse(monitor.running)
        self.assertEqual(events, [])
        self.assertEqual(monitor.held, frozenset())


class TextTests(unittest.TestCase):
    def test_every_shown_string_has_an_english_translation(self):
        source = Path(app_module.__file__).read_text(encoding="utf-8")
        texts = set(re.findall(r'tr\("([^"]+)"\)', source))
        texts |= set(re.findall(r'_set_status\(\s*"([^"]+)"', source))
        texts |= set(app_module.REJECT_REASON.values()) | set(app_module.MOUSE_LABEL.values())
        texts.add(app_module.GAME_INPUT_HELP)
        texts |= {"有 {skipped} 個按鍵 S2P 無法送出，已略過。",
                  "按一下：播放一次，播放中再按一次停止", "按住時重複：按住時不停重複播放，放開立即停止"}
        missing = sorted(text for text in texts if text not in EN and text != "#")
        self.assertEqual(missing, [])
        self.assertEqual(len(NOTICE["zh"]["items"]), len(NOTICE["en"]["items"]))

    def test_settings_bad_values(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            path.write_text('{"language": "xx", "loop_gap_ms": 99999, "triggers_enabled": "no"}',
                            encoding="utf-8")
            settings = AppSettings.load(path)
            self.assertEqual((settings.language, settings.loop_gap_ms, settings.triggers_enabled),
                             ("zh", 5000, True))


class FakeClient:
    connected = True

    def __init__(self):
        self.granted = {"read", "desktop_input"}
        self.states = []
        self.frames = []

    def send_desktop_state(self, keys=(), mouse=()):
        self.states.append((tuple(keys), tuple(mouse)))

    def get_input(self):
        return self.frames.pop(0) if self.frames else {"frame": 0}


class FakeConnection:
    def __init__(self, factory, on_change, on_host_exit=None):
        self.on_change = on_change
        self.client = FakeClient()
        self.stopped = False

    def start(self):
        self.on_change("connected", "")

    def stop(self):
        self.stopped = True



class FakeRecorder(KeyboardMouseRecorder):
    def start(self):
        pass  # the test feeds events directly

    def stop(self):
        pass


class AppTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk unavailable: {exc}")
        self.root.withdraw()
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        AppSettings(notice_accepted=True, tray_hint_shown=True).save(Path(self.folder.name) / "settings.json")
        MacroLibrary(Path(self.folder.name) / "kbm_macros").save(
            Macro("Copy", [Step(20, ("CTRL", "C"))], trigger=("ZR",), trigger_mode="press"))
        self.app = app_module.KbmApp(
            self.root, data_dir=self.folder.name, connection_factory=FakeConnection,
            recorder_factory=FakeRecorder, start_hidden=False,
        )

    def tearDown(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        gc.collect()

    def wait_until(self, condition, seconds=2.0):
        deadline = time.monotonic() + seconds
        while not condition() and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.01)
        return condition()

    def test_the_smallest_window_cuts_no_label(self):
        app, root = self.app, self.root
        root.deiconify()
        app.library.save(Macro("Long", [Step(20, ("A",))],
                               trigger=("L", "R", "ZL", "ZR", "MINUS", "PLUS"), trigger_mode="hold"))
        app.refresh_macro_list("Long")
        self.assertIn("MINUS", app.trigger_label.cget("text"))
        for language in ("en", "zh"):
            if app.settings.language != language:
                app.toggle_language()
            width, height = root.minsize()
            root.geometry(f"{width}x{height}")
            for _ in range(3):
                root.update()  # the trigger text wraps after the row is laid out
            pending = [root]
            while pending:
                widget = pending.pop()
                pending.extend(widget.winfo_children())
                if isinstance(widget, (ttk.Label, ttk.Button, ttk.Checkbutton)) and widget.winfo_ismapped():
                    self.assertGreaterEqual(widget.winfo_width() + 1, widget.winfo_reqwidth(),
                                            (language, widget.cget("text")))

    def test_controller_trigger_plays_through_s2p(self):
        app = self.app
        self.assertEqual(app.root.title(), "S2P-KBM-Macro v0.1.3")
        client = app.connection.client
        client.frames = [{"frame": 1, "switch_buttons": []}, {"frame": 2, "switch_buttons": ["ZR"]}]
        app._tick()
        self.assertTrue(self.wait_until(lambda: (("CTRL", "C"), ()) in client.states))
        self.assertTrue(self.wait_until(lambda: client.states[-1] == ((), ())))  # released at the end

    @property
    def folder_path(self):
        return Path(self.folder.name)

    def use_trigger(self):
        self.app.macro_list.selection_set(0)
        self.app.select_macro()

    def test_an_imported_trigger_already_in_use_is_cleared(self):
        self.use_trigger()
        source = self.folder_path / "in.json"
        MacroLibrary.write_file(self.app.macro, source)
        with patch.object(app_module.filedialog, "askopenfilename", return_value=str(source)), \
                patch.object(self.app, "_message") as message:
            self.app.import_macro()
        message.assert_called_once()
        self.assertEqual(self.app.macro.trigger, ())
        self.assertEqual(len(self.app._triggers), 1)

    def test_only_clicks_that_reach_the_window_are_ignored(self):
        root = self.root
        root.deiconify()
        root.attributes("-topmost", True)  # over whatever else is open here
        root.update()
        point = (root.winfo_rootx() + root.winfo_width() // 2,
                 root.winfo_rooty() + root.winfo_height() // 2)
        self.assertTrue(own_window_at(*point))
        root.withdraw()  # hidden: the same click goes to what is behind it
        root.update()
        self.assertFalse(own_window_at(*point))

    def test_a_playback_error_stays_shown_after_another_one_ended(self):
        app = self.app
        app._finished.put(("Copy", 0, OSError(22, "Invalid argument")))
        app._finished.put(("Copy", 1, None))
        app._tick()
        self.assertIn("播放中斷：與 S2P 的連線已中斷", app.status_label.cget("text"))

    def test_the_recording_macro_stays_selected(self):
        app = self.app
        app.library.save(Macro("Other", [Step(20, ("B",))]))
        app.refresh_macro_list("Copy")
        app.start_recording()
        app.macro_list.selection_clear(0, "end")
        app.macro_list.selection_set(1)
        app.select_macro()
        self.assertEqual(app.macro_list.get(app.macro_list.curselection()[0]), "Copy")
        self.assertEqual(app.macro.name, "Copy")

    def test_a_recording_adds_rows_without_redrawing_the_others(self):
        app = self.app
        self.use_trigger()
        app.start_recording()
        clock = Clock()
        app.recorder._clock = clock
        inserted = []
        insert = app.tree.insert
        with patch.object(app.tree, "insert", side_effect=lambda *args, **options: (
                inserted.append(options["iid"]), insert(*args, **options))[1]):
            for number in range(6):
                app.recorder.key(0x41, number % 2 == 0)
                clock.now += 0.02
                app._tick()
        self.assertEqual(inserted, ["0", "0", "1", "1", "2", "2", "3", "3", "4", "4", "5"])
        self.assertEqual([app.tree.set(row, "hold") for row in app.tree.get_children()], ["20"] * 6)
        self.assertEqual(app.short_label.cget("text"), "5 個橘色步驟：短於 33 ms")
        app.set_game_input_rate(144)  # 16 ms: none is short any more
        app._tick()
        self.assertEqual(app.short_label.cget("text"), "")
        self.assertFalse(any(app.tree.item(row, "tags") for row in app.tree.get_children()))

    def test_a_locked_macro_is_not_removed_from_the_list(self):
        self.use_trigger()
        with patch.object(MacroLibrary, "delete", side_effect=PermissionError("in use")), \
                patch.object(self.app, "_message", return_value=True) as message:
            self.app.delete_macro()
        self.assertIn("in use", message.call_args.args[0])
        self.assertEqual(self.app.macro_list.get(0, "end"), ("Copy",))

    def test_every_refusal_fits_its_label(self):
        app = self.app
        app.root.deiconify()
        for _language in range(2):
            app.root.update()
            for code in app_module.REJECT_REASON:
                app._connection_state = ("rejected", code)
                app._render()
                app.root.update_idletasks()
                label = app.connection_label
                fits = tk.Label(app.root, text=label.cget("text"), justify="left",
                                wraplength=label.cget("wraplength"))
                self.assertLessEqual(fits.winfo_reqheight(), label.winfo_reqheight(), code)
                self.assertLessEqual(fits.winfo_reqwidth(), label.winfo_width() + 1, code)
                fits.destroy()
            app._connection_state = ("connected", "")
            app.toggle_language()

    def test_recording_replaces_the_steps(self):
        app = self.app
        app.macro_list.selection_set(0)
        app.select_macro()
        app.start_recording()
        recorder = app.recorder
        recorder.key(0x41, True)
        time.sleep(0.02)
        recorder.key(0x41, False)
        recorder.key(0x1B, True)  # Esc
        app._tick()
        self.assertIsNone(app.recorder)
        self.assertEqual([step.keys for step in app.library.load("Copy").steps], [("A",)])
        self.assertIn("錄製完成", app.status_label.cget("text"))

    def test_steps_shorter_than_the_game_input_rate_are_marked(self):
        app = self.app
        app.macro_list.selection_set(0)
        app.select_macro()
        self.assertEqual(app.settings.game_input_hz, 60)
        self.assertEqual(app.tree.item("0", "tags"), ("short",))  # 20 ms < 33 ms
        self.assertEqual(app.short_label.cget("text"), "1 個橘色步驟：短於 33 ms")
        self.assertIn("{limits}", app_module.GAME_INPUT_HELP)
        self.assertIn("30 Hz 為 66 ms", app.rate_help.text)
        app.set_game_input_rate(144)
        self.assertEqual(app.tree.item("0", "tags"), "")
        self.assertEqual(app.short_label.cget("text"), "")
        self.assertEqual(AppSettings.load(Path(self.folder.name) / "settings.json").game_input_hz, 144)
        app.gap_var.set("10")  # typing updates the note before it is saved
        self.assertEqual(app.short_label.cget("text"), "重複間隔：短於 16 ms")
        app.gap_var.set("0")  # no gap at all is not a short gap
        self.assertEqual(app.short_label.cget("text"), "")

    def save_hold_macro(self, name="Fire", steps=None):
        self.app.library.save(Macro(name, [Step(2000, ("SPACE",))] if steps is None else steps,
                                    trigger=("ZL",), trigger_mode="hold"))
        self.app.library.save(Macro("Copy", [Step(2000, ("CTRL", "C"))], trigger=("ZR",)))
        self.app.refresh_macro_list()
        self.addCleanup(self.app.player.stop)

    def trigger(self, *events):
        for event in events:
            self.app._trigger_events.put(event)
        self.app._handle_triggers()

    def test_releasing_a_hold_trigger_keeps_the_macro_that_replaced_it(self):
        self.save_hold_macro()
        self.trigger(("press", "Fire"))
        self.assertEqual((self.app.player.name, self.app._hold_playing), ("Fire", "Fire"))
        self.trigger(("press", "Copy"))  # a press trigger takes over
        self.assertIsNone(self.app._hold_playing)
        self.trigger(("release", "Fire"))
        self.assertTrue(self.app.player.running)
        self.assertEqual(self.app.player.name, "Copy")

    def test_a_hold_macro_that_could_not_start_stops_nothing_on_release(self):
        self.save_hold_macro(steps=[])
        self.app._play("Copy")
        self.trigger(("press", "Fire"))  # no steps: does not start
        self.assertIsNone(self.app._hold_playing)
        self.trigger(("release", "Fire"))
        self.assertTrue(self.app.player.running)
        self.assertEqual(self.app.player.name, "Copy")

    def test_renaming_or_changing_a_held_trigger_stops_its_macro(self):
        self.save_hold_macro()
        self.trigger(("press", "Fire"))
        self.app.library.rename("Fire", "Fire 2")
        self.app.refresh_macro_list("Fire 2")  # its release would never match now
        self.assertIsNone(self.app._hold_playing)
        self.assertTrue(self.wait_until(lambda: not self.app.player.running))
        self.trigger(("press", "Fire 2"))
        macro = self.app.library.load("Fire 2")
        macro.trigger_mode = "press"
        self.app.macro = macro
        self.app._save_macro()
        self.assertTrue(self.wait_until(lambda: not self.app.player.running))

    def test_a_message_over_a_dialog_gives_the_grab_back(self):
        outer = self.app._new_dialog("outer")
        outer.deiconify()
        outer.update()
        outer.grab_set()
        self.root.after(100, lambda: self.root.grab_current().destroy())
        self.app._message("invalid", parent=outer)
        self.assertEqual(self.root.grab_current(), outer)
        outer.destroy()

    def test_a_message_opens_over_an_open_drop_down_list(self):
        app = self.app
        app.root.deiconify()
        box = ttk.Combobox(app.root, values=("a", "b"), state="readonly")
        box.pack()
        app.root.update()
        app.root.tk.call("ttk::combobox::Post", str(box))
        app.root.update()
        shown = []

        def answer():
            dialog = next(child for child in app.root.winfo_children()
                          if isinstance(child, tk.Toplevel))
            shown.append(dialog.winfo_viewable())
            dialog.destroy()

        app.root.after(100, answer)
        app._message("text")  # used to fail with KeyError: 'popdown'
        self.assertEqual(shown, [1])

    def test_a_failed_save_does_not_stop_the_timer(self):
        app = self.app
        app.macro_list.selection_set(0)
        app.select_macro()
        app.start_recording()
        app.recorder.key(0x41, True)
        time.sleep(0.02)
        app.recorder.key(0x41, False)
        app.recorder.key(0x1B, True)  # Esc
        open_with_timer = []

        def message(_text):
            open_with_timer.append(app._tick_job is not None)

        with patch.object(app.library, "save", side_effect=OSError("read-only")), \
                patch.object(app, "_message", side_effect=message):
            app._tick()
            self.assertTrue(self.wait_until(lambda: open_with_timer))
        self.assertEqual(open_with_timer, [True])

    def test_a_recording_that_could_not_be_saved_is_kept(self):
        app = self.app
        self.use_trigger()
        app.library.save(Macro("Other", [Step(20, ("B",))]))
        app.refresh_macro_list("Copy")
        app.start_recording()
        app.recorder.key(0x41, True)
        time.sleep(0.02)
        app.recorder.key(0x41, False)
        with patch.object(app.library, "save", side_effect=OSError("disk full")), \
                patch.object(app, "_message"):
            app.stop_all()
            app.root.update()
        self.assertIn("尚未存檔", app._status[0])
        app.toggle_language()  # rebuilds the window
        self.assertEqual((app.macro.name, app.macro.steps[0].keys), ("Copy", ("A",)))
        app.refresh_macro_list("Other")
        self.assertEqual(app.macro.name, "Other")
        self.assertEqual(app._load("Copy").steps[0].keys, ("A",))  # also what its trigger plays
        app.refresh_macro_list("Copy")
        with patch.object(app, "_ask_name", return_value="Paste"):
            app.rename_macro()
        self.assertEqual(app.library.load("Paste").steps[0].keys, ("A",))
        self.assertEqual(app.macro_list.get(0, "end"), ("Other", "Paste"))
        self.assertNotIn("尚未存檔", app._status[0])

    def test_step_edits_that_could_not_be_saved_are_kept(self):
        app, new = self.app, Step(77, ("Z",))
        app.library.save(Macro("Other", [Step(20, ("B",))]))
        edits = (
            ("add", app.add_step, lambda steps: steps[:1] + [new] + steps[1:]),
            ("edit", app.edit_step, lambda steps: [new] + steps[1:]),
            ("move", lambda: app.move_step(1), lambda steps: [steps[1], steps[0]] + steps[2:]),
            ("delete", app.delete_steps, lambda steps: steps[1:]),
        )
        for label, action, expected in edits:
            with self.subTest(label):
                app.library.save(Macro("Copy", [Step(50, ("A",)), Step(60, ("B",))]))
                app.refresh_macro_list("Copy")
                wanted = expected(list(app.macro.steps))
                app.tree.selection_set("0")
                with patch.object(app.library, "save", side_effect=OSError("disk full")), \
                        patch.object(app, "_message"), \
                        patch.object(app, "edit_step_dialog", return_value=new):
                    action()
                    app.root.update()
                self.assertIn("尚未存檔", app._status[0])
                app.toggle_language()  # rebuilds the window
                app.refresh_macro_list("Other")
                app.refresh_macro_list("Copy")
                self.assertEqual(app.macro.steps, wanted)
                app._save_steps()  # the next change that can be saved
                self.assertEqual(app.library.load("Copy").steps, wanted)
                self.assertEqual((app._unsaved, app._status[0]), ({}, "就緒"))

    def test_saving_another_macro_keeps_the_unsaved_message(self):
        app = self.app
        for name in ("Copy", "Other"):
            app.library.save(Macro(name, [Step(50, ("A",)), Step(60, ("B",))]))
        app.refresh_macro_list("Copy")
        app.tree.selection_set("0")
        with patch.object(app.library, "save", side_effect=OSError("disk full")), \
                patch.object(app, "_message"):
            app.move_step(1)
            app.root.update()
        app.refresh_macro_list("Other")
        app.tree.selection_set("0")
        app.move_step(1)  # this one can be saved
        self.assertIn("尚未存檔", app._status[0])
        self.assertEqual((app._status[1], list(app._unsaved)), ({"name": "Copy"}, ["Copy"]))

    def test_s2p_can_end_the_tool_while_the_notice_is_open(self):
        root, requests = tk.Tk(), queue.SimpleQueue()
        root.after(300, lambda: requests.put("exit"))
        guard = root.after(5000, root.destroy)
        started = time.monotonic()
        app_module.KbmApp(root, data_dir=Path(self.folder.name) / "fresh",
                          connection_factory=FakeConnection, show_requests=requests)
        self.assertLess(time.monotonic() - started, 3)
        root.after_cancel(guard)
        root.update()  # closes itself, as after "Exit"
        with self.assertRaises(tk.TclError):
            root.winfo_exists()

    def test_closing_tries_to_save_an_unsaved_recording_again(self):
        self.app._unsaved["Copy"] = Macro("Copy", [Step(30, ("A",))])
        self.app.close()
        self.assertEqual(self.app.library.load("Copy").steps, [Step(30, ("A",))])

    def test_a_typed_gap_is_used_at_once_and_kept_by_a_language_switch(self):
        app = self.app
        self.save_hold_macro()
        app.gap_var.set("400")
        with patch.object(app.player, "play") as play:
            self.trigger(("press", "Fire"))
        self.assertEqual(play.call_args.kwargs["loop_gap_ms"], 400)
        app.gap_var.set("250")
        app.toggle_language()
        self.assertEqual((app.gap_var.get(), app.settings.loop_gap_ms), ("250", 250))
        app.gap_var.set("")  # still being typed
        app._play("Copy")
        self.assertEqual((app.gap_var.get(), app.settings.loop_gap_ms), ("", 250))

    def test_a_trigger_that_could_not_be_saved_is_not_shown(self):
        app = self.app
        self.use_trigger()
        shown = app.trigger_label.cget("text")

        def clear(dialog, _focus):
            button = next(widget for frame in dialog.winfo_children()
                          for row in frame.winfo_children() for widget in row.winfo_children()
                          if widget.winfo_class() == "TButton" and widget.cget("text") == "清除")
            button.invoke()

        with patch.object(app, "_show_dialog", clear), patch.object(app, "_message"), \
                patch.object(app.library, "save", side_effect=OSError("read-only")):
            app.edit_trigger()
            app.root.update()
        self.assertEqual(app.trigger_label.cget("text"), shown)
        self.assertEqual(app.macro.trigger, app._triggers["Copy"][0])
        with patch.object(app, "_show_dialog", clear):
            app.edit_trigger()
        self.assertEqual((app.macro.trigger, app._triggers), ((), {}))

    def test_a_macro_renamed_while_playing_still_stops_on_its_trigger(self):
        app = self.app
        self.save_hold_macro()
        self.trigger(("press", "Copy"))
        app.refresh_macro_list("Copy")
        with patch.object(app, "_ask_name", return_value="Paste"):
            app.rename_macro()
        self.assertTrue(app.player.running)
        self.assertEqual(app._status[1], {"name": "Paste"})
        self.trigger(("press", "Paste"))
        self.assertTrue(self.wait_until(lambda: not app.player.running))

    def test_a_held_macro_renamed_in_the_window_stops(self):
        app = self.app
        self.save_hold_macro()
        self.trigger(("press", "Fire"))
        app.refresh_macro_list("Fire")
        with patch.object(app, "_ask_name", return_value="Fire 2"):
            app.rename_macro()  # letting go would report nothing for it now
        self.assertIsNone(app._hold_playing)
        self.assertTrue(self.wait_until(lambda: not app.player.running))

    def test_a_press_waiting_when_triggers_are_turned_off_is_dropped(self):
        self.save_hold_macro()
        app = self.app
        app._update_trigger_monitor()
        old_events = app._trigger_events
        old_events.put(("press", "Fire"))
        app.settings.triggers_enabled = False
        app._tick()
        self.assertFalse(app.player.running)  # nothing would ever release it
        app.settings.triggers_enabled = True
        app._tick()
        old_events.put(("press", "Fire"))  # a late event of the old monitor
        app._tick()
        self.assertFalse(app.player.running)

    def test_timer_survives_a_dropped_client_and_errors(self):
        app = self.app
        client = app.connection.client
        reads = []

        class Flaky(type(client)):
            @property
            def connected(self):
                reads.append(1)
                return len(reads) == 1  # dropped right after the first look

        client.__class__ = Flaky
        app._update_trigger_monitor()  # used to fail with None.get_input
        if app._trigger_monitor is not None:
            app._trigger_monitor.stop()
        client.__class__ = FakeClient
        with patch.object(app, "_handle_triggers", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                app._tick()
        self.assertIsNotNone(app._tick_job)  # still scheduled

    def test_window_size_stays_fixed_and_language_switches(self):
        app = self.app
        app.root.deiconify()
        app.root.update()
        size = (app.root.winfo_width(), app.root.winfo_height())
        app._set_status("播放中斷：{error}", error="x" * 300)
        app._render()
        app.toggle_language()
        app._render()
        app.root.update()
        self.assertEqual((app.root.winfo_width(), app.root.winfo_height()), size)
        self.assertIn("Connected to S2P", app.connection_label.cget("text"))

    def test_missing_permissions_are_joined_for_the_language(self):
        self.app.connection.client.granted = set()
        self.app._render()
        self.assertIn("送出鍵盤／滑鼠、讀取控制器狀態", self.app.connection_label.cget("text"))
        self.app.toggle_language()
        self.app._render()
        self.assertIn("keyboard/mouse input, reading controller state",
                      self.app.connection_label.cget("text"))

    def test_a_trigger_held_over_a_reconnect_does_not_play_again(self):
        frame = [0]

        def held():
            frame[0] += 1
            return {"frame": frame[0], "switch_buttons": ["ZR"]}

        played = []
        with patch.object(self.app, "_play", lambda name, loops=1: played.append(name) or True):
            for _session in range(3):
                client = FakeClient()
                client.get_input = held
                self.app.connection.client = client
                for _ in range(3):
                    self.app._update_trigger_monitor()
                    time.sleep(0.04)
                    self.app._handle_triggers()
        self.assertEqual(played, ["Copy"])

    def test_a_long_name_still_gets_a_free_one(self):
        for length in (78, 80, 90):
            base = "x" * length
            for _ in range(12):
                self.app.library.save(Macro(self.app._free_name(base), [Step(10)]))
        self.assertEqual(len(self.app.library.names()), 1 + 3 * 12)


if __name__ == "__main__":
    unittest.main()
