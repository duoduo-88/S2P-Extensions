"""Smoke test of the Tk window with a fake S2P connection."""

import gc
import queue
import sys
import tempfile
import time
import tkinter as tk
from tkinter import ttk
import unittest
from pathlib import Path
from unittest.mock import patch

import _paths  # noqa: F401

from s2p_macro import app as app_module
from s2p_macro import model as macro_model
from s2p_macro.model import Macro, MacroLibrary, Step
from s2p_macro.settings import AppSettings


class FakeClient:
    connected = True

    def __init__(self, granted=("input", "read"), sticks=()):
        self.granted = set(granted)
        self.granted_sticks = set(sticks)
        self.states = []
        self.released = 0
        self.frames = []

    def send_state(self, buttons, lt=None, rt=None, left=None, right=None):
        self.states.append((tuple(buttons), left))

    def release_all(self):
        self.released += 1

    def get_input(self):
        return self.frames.pop(0) if self.frames else {"frame": 0}


class FakeConnection:
    """Mimics AutoConnection: a reconnect builds a client from the factory."""

    def __init__(self, factory, on_change, on_host_exit=None):
        self.factory = factory
        self.on_change = on_change
        self.on_host_exit = on_host_exit
        self.client = FakeClient()
        self.claims = []

    def start(self):
        self.on_change("connected", "")

    def reconnect(self):
        wanted = tuple(self.factory().sticks)
        self.claims.append(wanted)
        self.client = FakeClient(sticks=wanted)

    def stop(self):
        pass



def _all_widgets(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _all_widgets(child)


class MacroAppTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.data = Path(temporary.name)
        settings = AppSettings(notice_accepted=True, language="en")
        settings.save(self.data / "settings.json")
        library = MacroLibrary(self.data / "macros")
        library.save(Macro("Buttons", [Step(30, ("A",)), Step(30, ("B",))]))
        library.save(Macro("Stick", [Step(30, ("A",)), Step(30, ("B",), left=(0, 1000))]))
        self.root = tk.Tk()
        self.root.withdraw()
        self.stopped_connections = []
        self.app = app_module.MacroApp(
            self.root, data_dir=self.data, connection_factory=FakeConnection,
        )
        self.addCleanup(self._close)

    def _close(self):
        try:
            if self.root.winfo_exists():
                self.app.close()
        except tk.TclError:
            pass
        # Free this window's Tk objects now, on the main thread.  Left to the
        # garbage collector they may be freed later on a worker thread of
        # another test, where Tk raises "main thread is not in main loop".
        self.app = self.root = None
        gc.collect()

    def pump(self, seconds):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.01)

    def select(self, name):
        names = self.app.macro_list.get(0, "end")
        self.app.macro_list.selection_clear(0, "end")
        self.app.macro_list.selection_set(names.index(name))
        self.app.select_macro()

    def test_title_is_not_translated_and_has_a_v_version(self):
        self.assertEqual(self.root.title(), f"S2P-Joystick-Macro v{app_module.__version__}")
        self.app.toggle_language()
        self.assertEqual(self.root.title(), f"S2P-Joystick-Macro v{app_module.__version__}")
        self.assertEqual(self.app.record_button.cget("text"), "錄製")
        self.assertEqual(AppSettings.load(self.data / "settings.json").language, "zh")

    def test_lists_macros_and_shows_steps(self):
        self.assertEqual(self.app.macro_list.get(0, "end"), ("Buttons", "Stick"))
        self.select("Stick")
        self.assertEqual(len(self.app.step_tree.get_children()), 2)
        self.assertEqual(self.app.step_tree.set("0", "buttons"), "A")
        self.assertIn("Steps: 2", self.app.summary_label.cget("text"))
        self.pump(0.2)
        self.assertIn("Connected to S2P (input / read)", self.app.connection_label.cget("text"))

    def test_steps_a_game_may_miss_are_marked(self):
        tree = self.app.step_tree
        self.app.refresh_steps(steps=[Step(20, ("A",)), Step(33, ("A", "B")), Step(32, ())])
        self.assertEqual([tree.item(item, "tags") for item in tree.get_children()],
                         [("short",), "", ("short",)])
        self.assertEqual(tree.set("1", "buttons"), "A + B")
        self.assertEqual(self.app.short_label.cget("text"), "Orange steps (2): under 33 ms as played")
        self.app.refresh_steps(steps=[Step(40, ("A",))])
        self.assertEqual(self.app.short_label.cget("text"), "")

    def test_the_growing_last_step_of_a_recording_is_not_marked(self):
        tree = self.app.step_tree
        self.app.refresh_steps(steps=[Step(40, ("A",)), Step(5, ("B",))], follow=True)
        self.assertEqual(tree.item("1", "tags"), "")
        self.assertEqual(self.app.short_label.cget("text"), "")
        # The recording ends with that step still short: now it is marked.
        self.app.refresh_steps(steps=[Step(40, ("A",)), Step(5, ("B",))])
        self.assertEqual(tree.item("1", "tags"), ("short",))
        self.assertIn("Orange steps (1)", self.app.short_label.cget("text"))

    def test_game_input_rate_sets_the_short_step_limit(self):
        tree = self.app.step_tree
        self.select("Buttons")  # two 30 ms steps
        self.assertEqual(self.app.game_input_var.get(), "60 Hz")
        self.assertEqual(tree.item("0", "tags"), ("short",))
        self.app.set_game_input_rate(144)
        self.assertEqual(self.app.game_input_var.get(), "144 Hz or more")
        self.assertEqual(tree.item("0", "tags"), "")
        self.assertEqual(self.app.short_label.cget("text"), "")
        self.app.game_input_var.set("30 Hz")  # as picked in the list
        self.app.set_game_input_rate()
        self.assertEqual(self.app.short_label.cget("text"), "Orange steps (2): under 66 ms as played")
        self.assertEqual(AppSettings.load(self.data / "settings.json").game_input_hz, 30)
        self.app.toggle_language()
        self.assertEqual(self.app.game_input_var.get(), "30 Hz")
        self.app.set_game_input_rate(144)
        self.assertEqual(self.app.game_input_var.get(), "144 Hz 以上")
        # A value from a hand-edited settings file that is not offered falls back to 60.
        (self.data / "odd.json").write_text('{"game_input_hz": 75}', encoding="utf-8")
        self.assertEqual(AppSettings.load(self.data / "odd.json").game_input_hz, 60)

    def test_game_input_rate_help_opens_on_hover(self):
        help_tip = self.app.rate_help
        self.assertIn("16 ms at 144 Hz", help_tip.text)
        help_tip.show()
        self.assertTrue(help_tip.shown)
        help_tip.hide()
        self.assertFalse(help_tip.shown)
        # The limits in the help come from GAME_INPUT_RATES.
        for hz, ms in app_module.GAME_INPUT_RATES.items():
            self.assertIn(f"{ms} ms at {hz} Hz", help_tip.text)

    def test_short_marks_follow_the_playback_speed(self):
        tree = self.app.step_tree
        self.select("Buttons")  # two 30 ms steps, 60 Hz: short at 1x
        self.assertEqual(tree.item("0", "tags"), ("short",))
        self.app.speed_var.set("0.5x")  # plays 60 ms
        self.app._speed_changed()
        self.assertEqual(tree.item("0", "tags"), "")
        self.assertEqual(self.app.short_label.cget("text"), "")
        self.app.speed_var.set("2x")
        self.app._speed_changed()
        self.app.refresh_steps(steps=[Step(50, ("A",))])  # plays 25 ms
        self.assertEqual(tree.item("0", "tags"), ("short",))

    def test_a_short_loop_gap_is_flagged_when_repeating(self):
        self.app.refresh_steps(steps=[Step(100, ("A",))])
        self.app.loops_var.set("1")
        self.app.gap_var.set("20")
        self.assertEqual(self.app.short_label.cget("text"), "")  # played once: no gap
        self.app.loops_var.set("5")
        self.assertEqual(self.app.short_label.cget("text"), "Loop gap: under 33 ms as played")
        self.assertEqual(str(self.app.gap_label.cget("foreground")), app_module.SHORT_STEP_COLOR)
        self.app.gap_var.set("50")
        self.assertEqual(self.app.short_label.cget("text"), "")
        self.app.settings.speed = 2.0  # Speed does not change the gap
        self.app._update_short_note()
        self.assertEqual(self.app.short_label.cget("text"), "")
        self.app.settings.speed = 0.5
        self.app.gap_var.set("20")
        self.assertEqual(self.app.short_label.cget("text"), "Loop gap: under 33 ms as played")
        self.app.gap_var.set("0")  # no gap at all is the user's choice
        self.assertEqual(self.app.short_label.cget("text"), "")

    def test_buttons_only_macro_plays_without_claiming_sticks(self):
        self.select("Buttons")
        self.app.start_playback()
        self.pump(0.3)
        connection = self.app.connection
        self.assertEqual(connection.claims, [])
        self.assertEqual([state for state, _left in connection.client.states[:2]], [("A",), ("B",)])
        self.assertEqual(connection.client.released, 1)
        self.assertIn("Playback finished", self.app.status_label.cget("text"))

    def test_finished_recording_reports_missed_frames(self):
        class Recorded:
            error = None
            limit_reached = False
            frames_missed = 3
            frames_total = 120

            def stop(self):
                return [Step(30, ("A",))]

        self.app.recorder = Recorded()
        self.app._finish_recording()
        self.assertIn("Missed 3 of 120 frames", self.app.status_text)
        Recorded.frames_missed = 0
        self.app.recorder = Recorded()
        self.app._finish_recording()
        self.assertNotIn("missed", self.app.status_text)

    def test_status_line_follows_a_language_switch(self):
        self.app.toggle_language()  # zh: record finds nothing
        self.app._set_status("沒有錄到任何輸入。")
        self.pump(0.1)
        self.assertIn("沒有錄到任何輸入。", self.app.status_label.cget("text"))
        self.app.toggle_language()  # back to English
        self.pump(0.1)
        self.assertIn("No input was recorded.", self.app.status_label.cget("text"))
        self.assertNotIn("沒有", self.app.status_label.cget("text"))

    def test_skipped_stick_warning_is_translated_when_shown(self):
        self.app._status = ((
            "{sticks}正由其他擴充工具控制，播放時會略過搖桿動作。",
            {"sticks": lambda: self.app._stick_names({"left", "right"})},
        ),)
        self.assertIn("controls the Left stick and Right stick", self.app.status_text)
        self.app.toggle_language()
        self.assertTrue(self.app.status_text.startswith("左搖桿、右搖桿正由"), self.app.status_text)

    def test_every_chinese_text_has_an_english_translation(self):
        import ast
        import re

        from s2p_macro.i18n import EN

        cjk = re.compile(r"[㐀-鿿　-〿＀-￯]")
        allowed = {"中", "、"}  # the language button and the Chinese list separator
        package = Path(app_module.__file__).resolve().parent
        missing = []
        for path in sorted(package.glob("*.py")):
            if path.name in ("i18n.py", "tooltip_layout.py"):  # not UI text
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                        and cjk.search(node.value) and node.value not in EN
                        and node.value not in allowed):
                    missing.append(f"{path.name}:{node.lineno}: {node.value}")
        self.assertEqual(missing, [])

    def test_stick_macro_claims_the_stick_then_gives_it_back(self):
        self.select("Stick")
        self.app.start_playback()
        self.assertIn("Taking control", self.app.status_text)
        connection = self.app.connection
        self.assertEqual(connection.claims, [("left",)])
        playing_client = connection.client
        self.pump(0.4)
        self.assertEqual(playing_client.states[1], (("B",), (0, 1000)))
        # After playback the claim is released for other tools.
        self.assertEqual(connection.claims, [("left",), ()])

    @property
    def folder_path(self):
        return self.data

    def use_trigger(self):
        self.app.library.save(Macro("Combo", [Step(30)], trigger=("BACK", "Y")))
        self.app.refresh_macro_list("Combo")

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

    def test_a_locked_macro_shows_an_error(self):
        self.select("Buttons")
        error = PermissionError("in use")
        with patch.object(MacroLibrary, "delete", side_effect=error), \
                patch.object(MacroLibrary, "rename", side_effect=error), \
                patch.object(app_module.messagebox, "askyesno", return_value=True), \
                patch.object(self.app, "_ask_name", return_value="New"), \
                patch.object(self.app, "_message") as message:
            self.app.delete_macro()
            self.app.rename_macro()
        self.assertEqual([call.args for call in message.call_args_list], [
            ("showerror", "Could not delete the macro: in use"),
            ("showerror", "Could not rename the macro: in use"),
        ])
        self.assertIn("Buttons", self.app.macro_list.get(0, "end"))

    def test_a_new_step_is_the_only_one_selected(self):
        self.select("Buttons")
        self.app.step_tree.selection_set("0")
        with patch.object(self.app, "edit_step_dialog", return_value=Step(50, ("X",))):
            self.app.add_step()
        self.assertEqual(self.app._selected_steps(), [1])  # Edit must open this one

    def test_errors_from_s2p_are_shown_in_the_selected_language(self):
        self.app._on_finished(0, OSError(22, "Invalid argument"))
        self.app._tick_once()  # not a timed pump: a busy machine may skip the tick
        self.assertIn("Playback interrupted: the connection to S2P was lost",
                      self.app.status_label.cget("text"))
        self.app.toggle_language()
        self.app._tick_once()
        self.assertIn("播放中斷：與 S2P 的連線已中斷", self.app.status_label.cget("text"))

    def test_the_step_limit_blocks_new_steps_and_export_shows_errors(self):
        self.select("Buttons")
        with patch.object(app_module, "MAX_STEPS", 2), \
                patch.object(self.app, "edit_step_dialog") as dialog, \
                patch.object(self.app, "_message") as message:
            self.app.add_step()
        dialog.assert_not_called()
        self.assertEqual(message.call_args.args, ("showinfo", "This macro already has the maximum of 2 steps."))
        self.app.macro.steps.append(Step(10))
        target = self.data / "out.json"
        with patch.object(macro_model, "MAX_STEPS", 2), \
                patch.object(app_module.filedialog, "asksaveasfilename", return_value=str(target)), \
                patch.object(self.app, "_message") as message:
            self.app.export_macro()
        self.assertEqual(message.call_args.args, (
            "showerror", "Could not save the macro: a macro can have at most 2 steps"))
        self.assertFalse(target.exists())

    def test_a_withdrawn_permission_is_not_called_a_refused_connection(self):
        text = self.app._link_error(app_module.S2PError("permission_denied", "no"))
        self.assertEqual(text, "S2P withdrew a permission this needs")

    def test_the_smallest_window_cuts_no_label(self):
        root = self.root
        root.deiconify()
        for language in ("en", "zh"):
            if self.app.settings.language != language:
                self.app.toggle_language()
            width, height = root.minsize()
            root.geometry(f"{width}x{height}")
            root.update()
            for widget in _all_widgets(root):
                if isinstance(widget, (ttk.Label, ttk.Button, ttk.Checkbutton)) and widget.winfo_ismapped():
                    self.assertGreaterEqual(widget.winfo_width() + 1, widget.winfo_reqwidth(),
                                            (language, widget.cget("text")))

    def test_every_refusal_fits_its_label(self):
        app = self.app
        self.root.deiconify()
        for _language in range(2):
            self.root.update()
            for code in app_module.REJECT_REASON:
                app._connection_state = ("rejected", code)
                app._render_connection()
                self.root.update_idletasks()
                label = app.connection_label
                fits = tk.Label(self.root, text=label.cget("text"), justify="left",
                                wraplength=label.cget("wraplength"))
                self.assertLessEqual(fits.winfo_reqheight(), label.winfo_reqheight(), code)
                self.assertLessEqual(fits.winfo_reqwidth(), label.winfo_width() + 1, code)
                fits.destroy()
            app.toggle_language()

    def test_a_recording_adds_rows_without_redrawing_the_others(self):
        app, inserted = self.app, []
        insert = app.step_tree.insert
        steps = [Step(20, ("A",) if number % 2 else ("B",)) for number in range(5)]
        app.refresh_steps(steps=[])
        with patch.object(app.step_tree, "insert", side_effect=lambda *args, **options: (
                inserted.append(options["iid"]), insert(*args, **options))[1]):
            for count in range(1, 6):
                app.refresh_steps(steps=steps[:count], follow=True)
        self.assertEqual(inserted, ["0", "0", "1", "1", "2", "2", "3", "3", "4"])
        self.assertEqual([app.step_tree.set(row, "start") for row in app.step_tree.get_children()],
                         ["0.000", "0.020", "0.040", "0.060", "0.080"])
        self.assertIn("Orange steps (4)", app.short_label.cget("text"))
        self.assertIn("Steps: 5, total: 0.10 s", app.summary_label.cget("text"))

    def test_recording_shows_steps_live_and_lists_the_new_macro(self):
        client = self.app.connection.client
        client.frames = [
            {"frame": 1, "buttons": ["A"]}, {"frame": 2, "buttons": ["A"]},
            {"frame": 3, "buttons": ["A", "X"]},
        ]
        self.app.start_recording()
        self.assertEqual(self.app.macro_list.get("end"), "● Recording…")
        self.pump(0.3)
        rows = [self.app.step_tree.set(item, "buttons") for item in self.app.step_tree.get_children()]
        self.assertEqual(rows, ["A", "A + X"])
        self.app.stop_all()
        names = self.app.macro_list.get(0, "end")
        self.assertEqual(len(names), 3)
        self.assertTrue(self.app.macro.name.startswith("Rec "))
        self.assertNotIn("● Recording…", names)

    def test_controller_trigger_plays_and_stops_the_macro(self):
        library = MacroLibrary(self.data / "macros")
        library.save(Macro("Long", [Step(3000, ("X",))], trigger=("BACK", "Y")))
        self.app.refresh_macro_list("Buttons")
        self.assertEqual(self.app._triggers, {"Long": ("Y", "BACK")})
        self.pump(0.2)
        self.assertIsNotNone(self.app._trigger_monitor)  # read is granted
        self.app._trigger_events.put(("press", "Long"))  # what the monitor reports
        self.pump(0.2)
        self.assertEqual(self.app.macro.name, "Long")
        self.assertTrue(self.app.player.running)
        self.assertEqual(self.app.trigger_label.cget("text"), "Y + BACK")
        self.app._trigger_events.put(("release", "Long"))  # letting go keeps it playing
        self.pump(0.2)
        self.assertTrue(self.app.player.running)
        self.app._trigger_events.put(("press", "Long"))  # same combination again: stop
        self.pump(0.2)
        self.assertFalse(self.app.player.running)
        self.assertEqual(self.app.connection.client.released, 1)

    def test_hold_trigger_repeats_until_the_combination_is_let_go(self):
        self.app.settings.loops = 1
        MacroLibrary(self.data / "macros").save(
            Macro("Mash", [Step(20, ("A",))], trigger=("BACK", "Y"), trigger_mode="hold"))
        self.app.refresh_macro_list("Buttons")
        self.assertEqual(self.app._hold_triggers, {"Mash"})
        self.app._trigger_events.put(("press", "Mash"))
        self.pump(0.3)  # far longer than one 20 ms pass plus the loop gap
        self.assertEqual(self.app.macro.name, "Mash")
        self.assertEqual(self.app.trigger_label.cget("text"), "Y + BACK (hold to repeat)")
        self.assertTrue(self.app.player.running)
        self.assertGreater(self.app.connection.client.states.count((("A",), None)), 2)
        self.app._trigger_events.put(("release", "Mash"))
        self.pump(0.2)
        self.assertFalse(self.app.player.running)
        self.assertEqual(self.app.connection.client.released, 1)
        self.assertEqual(self.app.settings.loops, 1)  # the Repeat setting is untouched

    def hold_pad(self, name, steps, mode="hold"):
        """Add a BACK+Y macro and a controller whose held buttons every S2P
        session reports; returns that controller (set ``held`` on it)."""
        class Pad(FakeClient):
            held = ()
            frame = 0

            def get_input(self):
                Pad.frame += 1
                return {"frame": Pad.frame, "buttons": list(Pad.held)}

        fakes = patch.object(sys.modules[__name__], "FakeClient", Pad)
        fakes.start()
        self.addCleanup(fakes.stop)
        MacroLibrary(self.data / "macros").save(
            Macro(name, steps, trigger=("BACK", "Y"), trigger_mode=mode))
        self.app.connection.client = Pad()
        self.app.refresh_macro_list("Buttons")
        self.pump(0.2)
        return Pad

    def test_turning_triggers_off_stops_a_held_macro(self):
        pad = self.hold_pad("Mash", [Step(20, ("A",))])
        pad.held = ("BACK", "Y")
        self.pump(0.3)
        self.assertTrue(self.app.player.running)
        self.app.trigger_enabled_var.set(False)
        self.app._save_options()  # nothing watches for the release from now on
        self.pump(0.2)
        self.assertFalse(self.app.player.running)

    def test_changing_the_trigger_of_a_held_macro_stops_it(self):
        pad = self.hold_pad("Mash", [Step(20, ("A",))])
        pad.held = ("BACK", "Y")
        self.pump(0.3)
        self.app.refresh_macro_list("Mash")  # nothing changed: keeps playing
        self.assertTrue(self.app.player.running)
        MacroLibrary(self.data / "macros").save(
            Macro("Mash", [Step(20, ("A",))], trigger=("LB", "RB"), trigger_mode="hold"))
        self.app.refresh_macro_list("Mash")
        self.assertFalse(self.app.player.running)

    def test_a_held_stick_macro_survives_the_reconnect_that_claims_the_stick(self):
        pad = self.hold_pad("Spin", [Step(20, ("A",), left=(0, 1000))])
        pad.held = ("BACK", "Y")
        self.pump(0.6)
        self.assertTrue(self.app.player.running)
        self.assertEqual(self.app.connection.claims, [("left",)])  # claimed once, kept
        pad.held = ()
        self.pump(0.4)
        self.assertFalse(self.app.player.running)
        self.assertEqual(self.app.connection.claims, [("left",), ()])

    def test_letting_go_during_the_reconnect_still_stops_a_held_macro(self):
        pad = self.hold_pad("Spin", [Step(20, ("A",), left=(0, 1000))])
        connection = self.app.connection
        reconnect = connection.reconnect

        def slow_reconnect():
            connection.client = None
            # Let go while no session is there to report it.
            self.root.after(150, lambda: setattr(pad, "held", ()))
            self.root.after(250, reconnect)

        connection.reconnect = slow_reconnect
        pad.held = ("BACK", "Y")
        self.pump(1.0)
        self.assertFalse(self.app.player.running)
        self.assertIsNone(self.app._pending_play)

    def test_a_press_trigger_still_held_at_the_end_does_not_play_again(self):
        pad = self.hold_pad("Once", [Step(150, ("A",), left=(0, 1000))], mode="press")
        pad.held = ("BACK", "Y")
        self.pump(1.2)
        self.assertEqual(self.app.connection.claims, [("left",), ()])
        self.assertFalse(self.app.player.running)
        pad.held = ()
        self.pump(0.1)
        pad.held = ("BACK", "Y")  # a new press plays it again
        self.pump(0.2)
        self.assertEqual(self.app.connection.claims, [("left",), (), ("left",)])

    def test_playing_another_macro_is_not_stopped_by_an_old_hold_trigger(self):
        self.app._hold_active = "Mash"  # its playback ended with an error
        self.select("Buttons")
        self.app.start_playback(loops=0)
        self.app._trigger_events.put(("release", "Mash"))
        self.pump(0.2)
        self.assertTrue(self.app.player.running)

    def test_a_recording_is_not_ended_by_an_old_hold_trigger(self):
        pad = self.hold_pad("Mash", [Step(20, ("A",))])
        pad.held = ("BACK", "Y")
        self.pump(0.2)
        self.assertTrue(self.app.player.running)
        with patch.object(self.app.client, "send_state", side_effect=ConnectionError("gone")):
            self.pump(0.2)  # the playback ends by itself, the buttons stay held
        self.assertFalse(self.app.player.running)
        self.app.start_recording()
        self.pump(0.2)
        self.assertIsNotNone(self.app.recorder)
        self.app.stop_all()

    def test_a_trigger_does_not_change_the_macro_an_open_dialog_is_about(self):
        pad = self.hold_pad("Mash", [Step(20, ("A",))])
        self.select("Stick")

        def press(*_args, **_options):  # while the dialog waits for the user
            pad.held = ("BACK", "Y")
            self.pump(0.2)
            pad.held = ()
            self.pump(0.2)

        def rename():
            dialog = next(child for child in self.root.winfo_children()
                          if isinstance(child, tk.Toplevel))
            press()
            entry = next(child for child in dialog.winfo_children()[0].winfo_children()
                         if child.winfo_class() == "TEntry")
            entry.delete(0, "end")
            entry.insert(0, "Renamed")
            dialog.event_generate("<Return>")

        self.root.after(50, rename)
        self.app.rename_macro()
        self.assertEqual(sorted(self.app.library.names()), ["Buttons", "Mash", "Renamed"])
        exported = self.data / "out.json"
        with patch.object(app_module.filedialog, "asksaveasfilename",
                          side_effect=lambda **_options: press() or str(exported)):
            self.app.export_macro()
        self.assertEqual(MacroLibrary.load_file(exported).name, "Renamed")
        with patch.object(app_module.messagebox, "askyesno",
                          side_effect=lambda *_args, **_options: press() or True):
            self.app.delete_macro()
        self.assertEqual(sorted(self.app.library.names()), ["Buttons", "Mash"])
        pad.held = ("BACK", "Y")  # works again once every dialog is closed
        self.pump(0.2)
        self.assertTrue(self.app.player.running)

    def test_a_message_from_a_trigger_does_not_stop_the_timer(self):
        pad = self.hold_pad("Empty", [], mode="press")
        timers = []

        def box(*_args, **_options):
            timers.append(self.app._tick_job is not None)
            if len(timers) == 1:
                pad.held = ()
                self.pump(0.1)
                pad.held = ("BACK", "Y")  # no second box on top of the open one
                self.pump(0.2)

        with patch.object(app_module.messagebox, "showinfo", side_effect=box):
            pad.held = ("BACK", "Y")
            self.pump(0.6)
        self.assertEqual(timers, [True])

    def test_trigger_monitor_needs_read_permission(self):
        MacroLibrary(self.data / "macros").save(Macro("T", [Step(30)], trigger=("A", "B")))
        self.app.connection.client.granted = {"input"}
        self.app.refresh_macro_list()
        self.pump(0.2)
        self.assertIsNone(self.app._trigger_monitor)
        self.assertIn("Allow reading controller state", self.app.status_label.cget("text"))

    def test_playback_survives_a_client_dropped_after_the_check(self):
        self.select("Buttons")
        client = self.app.client
        reads = []

        def dropping(_app):
            reads.append(1)
            return client if len(reads) == 1 else None

        with patch.object(app_module.MacroApp, "client", property(dropping)):
            self.app.start_playback()  # used to fail with None.granted_sticks
        self.assertFalse(self.app.player.running)

    def test_timer_survives_an_unexpected_error(self):
        with patch.object(self.app, "_handle_triggers", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                self.app._tick()
        self.assertIsNotNone(self.app._tick_job)
        self.root.withdraw()
        self.app._show_requests.put("show")  # still answers S2P's Open
        self.pump(0.2)
        self.assertNotEqual(self.root.state(), "withdrawn")

    def test_close_button_only_closes_the_window_and_stays_connected(self):
        with patch.object(app_module.messagebox, "showinfo") as hint:
            self.app.hide_window()
            self.app.hide_window()
        hint.assert_called_once()  # the hint is shown only the first time
        self.assertEqual(self.root.state(), "withdrawn")
        self.assertIsNotNone(self.app.client)  # still connected to S2P
        self.app._show_requests.put("show")  # S2P's tray menu or Open
        self.pump(0.2)
        self.assertNotEqual(self.root.state(), "withdrawn")

    def test_close_hint_shows_once_after_upgrading_from_the_tray_version(self):
        path = self.data / "settings.json"
        path.write_text('{"notice_accepted": true, "tray_hint_shown": true}', encoding="utf-8")
        self.app.settings = AppSettings.load(path)  # what 0.1.0 left behind
        with patch.object(app_module.messagebox, "showinfo") as hint:
            self.app.hide_window()
        hint.assert_called_once()

    def test_close_button_quits_when_s2p_could_not_show_it_again(self):
        self.app._connection_state = ("connecting", "")
        with patch.object(app_module, "started_in_background", return_value=False):
            self.app.hide_window()
        with self.assertRaises(tk.TclError):
            self.root.winfo_exists() and self.root.state()

    def test_started_by_s2p_stays_hidden(self):
        root = tk.Tk()
        app = app_module.MacroApp(
            root, data_dir=self.data, connection_factory=FakeConnection, start_hidden=True,
        )
        self.addCleanup(lambda: root.winfo_exists() and app.close())
        self.assertEqual(root.state(), "withdrawn")
        app.connection.start()
        self.assertIsNotNone(app.client)  # connects without a window

    def test_background_start_still_shows_the_notice_the_first_time(self):
        data = self.data / "fresh"
        AppSettings(notice_accepted=False).save(data / "settings.json")
        root = tk.Tk()
        with patch.object(app_module.MacroApp, "show_notice", return_value=True) as notice:
            app = app_module.MacroApp(
                root, data_dir=data, connection_factory=FakeConnection, start_hidden=True,
            )
        self.addCleanup(lambda: root.winfo_exists() and app.close())
        notice.assert_called_once()
        self.assertNotEqual(root.state(), "withdrawn")

    def test_background_flag_comes_from_s2p(self):
        with patch.dict(app_module.os.environ, {"S2P_EXTENSION_BACKGROUND": "1"}):
            self.assertTrue(app_module.started_in_background())
        with patch.dict(app_module.os.environ, {}, clear=True), \
                patch.object(app_module.sys, "argv", ["S2P-Joystick-Macro.exe"]):
            self.assertFalse(app_module.started_in_background())

    def test_second_launch_shows_the_hidden_window(self):
        with patch.object(app_module.messagebox, "showinfo"):
            self.app.hide_window()
        self.app._show_requests.put("show")  # what SingleInstance reports
        self.pump(0.2)
        self.assertNotEqual(self.root.state(), "withdrawn")

    def test_open_restores_a_minimized_window_and_brings_it_to_front(self):
        self.root.deiconify()
        self.root.iconify()
        self.pump(0.1)
        self.assertEqual(self.root.state(), "iconic")
        with patch.object(app_module, "bring_to_front") as front:
            self.app._show_requests.put("show")  # S2P's Open on a running copy
            self.pump(0.2)
        self.assertEqual(self.root.state(), "normal")
        front.assert_called_once_with(self.root)

    def test_closing_s2p_closes_the_tool(self):
        self.select("Buttons")
        self.app.start_playback()
        client = self.app.connection.client
        self.app.connection.on_host_exit()  # what the host watcher reports
        self.pump(0.2)
        self.assertGreaterEqual(client.released, 1)  # playback released its input
        with self.assertRaises(tk.TclError):
            self.root.winfo_exists() and self.root.state()

    def test_disabling_in_s2p_quits(self):
        self.app._show_requests.put("exit")  # S2P set the tool's quit event
        self.pump(0.2)
        with self.assertRaises(tk.TclError):
            self.root.winfo_exists() and self.root.state()

    def test_record_requires_read_permission(self):
        self.app.connection.client.granted = {"input"}
        with patch.object(app_module.messagebox, "showwarning") as warning:
            self.app.start_recording()
            self.pump(0.05)  # the message is shown from its own event
        warning.assert_called_once()
        self.assertIsNone(self.app.recorder)

    def test_a_recording_that_could_not_be_saved_stays_for_export(self):
        class Recorder:
            error, frames_missed, limit_reached = None, 0, False

            def stop(self):
                return [Step(10, ("A",)), Step(20, ("B",))]

        self.app.recorder = Recorder()
        with patch.object(self.app.library, "save", side_effect=OSError("disk full")), \
                patch.object(self.app, "_message") as message:
            self.app._finish_recording()
        self.assertIn("disk full", message.call_args.args[1])
        self.assertIn("not saved", self.app.status_text)
        self.assertEqual(len(self.app.macro.steps), 2)
        self.assertEqual(len(self.app.step_tree.get_children()), 2)
        name = self.app.macro.name
        self.assertEqual(self.app.macro_list.get(0, "end"), ("Buttons", "Stick", name))

        self.app.toggle_language()  # rebuilds the window
        self.assertEqual((self.app.macro.name, len(self.app.macro.steps)), (name, 2))
        self.assertIn("尚未存檔", self.app.status_text)
        self.select("Buttons")  # as a controller trigger does
        self.assertEqual(self.app.macro.name, "Buttons")
        self.assertNotEqual(self.app._unique_name(name), name)
        self.select(name)
        self.assertEqual(len(self.app.macro.steps), 2)

        with patch.object(self.app, "_ask_name", return_value="Kept"):
            self.app.rename_macro()  # writes the file first
        self.assertEqual(self.app.macro_list.get(0, "end"), ("Buttons", "Kept", "Stick"))
        self.assertNotIn("尚未存檔", self.app.status_text)
        self.assertEqual(len(self.app.library.load("Kept").steps), 2)

    def test_step_edits_that_could_not_be_saved_are_kept(self):
        new = Step(77, ("Y",))
        edits = (
            ("add", self.app.add_step, lambda steps: steps[:1] + [new] + steps[1:]),
            ("edit", self.app.edit_step, lambda steps: [new] + steps[1:]),
            ("move", lambda: self.app.move_step(1), lambda steps: [steps[1], steps[0]] + steps[2:]),
            ("delete", self.app.delete_steps, lambda steps: steps[1:]),
        )
        for label, action, expected in edits:
            with self.subTest(label):
                self.app.library.save(Macro("Buttons", [Step(50, ("A",)), Step(60, ("B",))]))
                self.select("Buttons")
                wanted = expected(list(self.app.macro.steps))
                self.app.step_tree.selection_set("0")
                with patch.object(self.app.library, "save", side_effect=OSError("disk full")), \
                        patch.object(self.app, "_message"), \
                        patch.object(self.app, "edit_step_dialog", return_value=new):
                    action()
                self.assertIn("Buttons", self.app.status_text)
                self.assertTrue("not saved" in self.app.status_text or "尚未存檔" in self.app.status_text)
                self.app.toggle_language()  # rebuilds the window
                self.select("Stick")        # as a controller trigger does
                self.select("Buttons")
                self.assertEqual(self.app.macro.steps, wanted)
                self.assertEqual(self.app.macro_list.get(0, "end"), ("Buttons", "Stick"))
                self.app._save_steps()  # the next change that can be saved
                self.assertEqual(self.app.library.load("Buttons").steps, wanted)
                self.assertEqual((self.app._unsaved, self.app.status_text), ({}, ""))

    def test_saving_another_macro_keeps_the_unsaved_message(self):
        self.select("Stick")
        with patch.object(self.app.library, "save", side_effect=OSError("disk full")), \
                patch.object(self.app, "_message"):
            self.app.step_tree.selection_set("0")
            self.app.move_step(1)
        self.select("Buttons")
        self.app.step_tree.selection_set("0")
        self.app.move_step(1)  # this one can be saved
        self.assertIn('"Stick" is not saved', self.app.status_text)
        self.assertEqual(list(self.app._unsaved), ["Stick"])

    def notice_app(self):
        root, requests = tk.Tk(), queue.SimpleQueue()
        self.addCleanup(gc.collect)
        return root, requests, lambda: app_module.MacroApp(
            root, data_dir=self.data / "fresh", connection_factory=FakeConnection,
            show_requests=requests, start_hidden=True)

    def test_s2p_can_end_the_tool_while_the_notice_is_open(self):
        root, requests, start = self.notice_app()
        root.after(300, lambda: requests.put("exit"))
        guard = root.after(5000, root.destroy)
        started = time.monotonic()
        start()
        self.assertLess(time.monotonic() - started, 3)
        root.after_cancel(guard)
        root.update()  # closes itself, as after "Exit"
        with self.assertRaises(tk.TclError):
            root.winfo_exists()

    def test_open_in_s2p_shows_the_notice(self):
        root, requests, start = self.notice_app()
        seen = []

        def look():
            dialog = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
            seen.append((shown.call_count, dialog.focus_lastfor().winfo_class()))
            dialog.destroy()

        root.after(300, lambda: requests.put("show"))
        root.after(1200, look)
        with patch.object(app_module.MacroApp, "show_window") as shown:
            start()
        root.update()
        self.assertEqual(seen, [(1, "TButton")])

    def test_closing_tries_to_save_an_unsaved_recording_again(self):
        self.app._unsaved["Rec"] = Macro("Rec", [Step(10, ("A",))])
        library = self.app.library
        self.app.close()
        self.assertEqual(library.load("Rec").steps, [Step(10, ("A",))])

    def test_an_unsaved_recording_can_be_deleted(self):
        self.app._unsaved["Rec"] = Macro("Rec", [Step(10, ("A",))])
        self.app.refresh_macro_list("Rec")
        with patch.object(app_module.messagebox, "askyesno", return_value=True):
            self.app.delete_macro()
        self.assertEqual(self.app.macro_list.get(0, "end"), ("Buttons", "Stick"))
        self.assertEqual(self.app.status_text, "")

    def test_a_language_switch_keeps_typed_options_and_the_recording_row(self):
        self.app.loops_var.set("7")
        self.app.gap_var.set("120")
        self.app.toggle_language()
        self.assertEqual((self.app.loops_var.get(), self.app.gap_var.get()), ("7", "120"))
        self.select("Buttons")
        self.app.start_recording()
        self.app.toggle_language()
        self.assertEqual(self.app.macro_list.get(0, "end"), ("Buttons", "Stick", "● Recording…"))
        self.assertEqual(self.app.macro_list.curselection(), (2,))
        self.app.stop_all()
        self.assertEqual(self.app.macro_list.get(0, "end"), ("Buttons", "Stick"))

    def test_a_macro_waiting_for_a_stick_gives_up_when_s2p_is_gone(self):
        connection = self.app.connection

        def reconnect():  # S2P closed at this moment
            connection.client = None
            connection.on_change("connecting", "")

        for state in ("connecting", "rejected"):
            with self.subTest(state=state), \
                    patch.object(app_module, "STICK_CLAIM_TIMEOUT", 0.15), \
                    patch.object(connection, "reconnect", reconnect):
                connection.client = FakeClient()
                self.select("Stick")
                self.app.start_playback()
                connection.on_change(state, "")
                self.pump(0.6)
                self.assertIsNone(self.app._pending_play)
                self.assertIn("Not connected", self.app.status_text)
                connection.client = client = FakeClient(sticks=("left",))
                connection.on_change("connected", "")
                self.pump(0.2)
                self.assertEqual(client.states, [])  # nobody pressed Play

    def test_a_refused_stick_claim_still_plays_without_the_stick(self):
        connection = self.app.connection
        reconnect = connection.reconnect

        def refuse():
            connection.reconnect = reconnect
            connection.client = None
            connection.on_change("rejected", "stick_in_use")

        connection.reconnect = refuse
        self.select("Stick")
        self.app.start_playback()
        self.pump(0.4)
        self.assertIsNone(self.app._pending_play)
        self.assertIn((("B",), None), connection.client.states)

    def test_a_long_name_still_gets_a_free_one(self):
        for length in (78, 80, 90):
            base = "x" * length
            for _ in range(12):
                self.app.library.save(Macro(self.app._unique_name(base), [Step(10)]))
        self.assertEqual(len(self.app.library.names()), 2 + 3 * 12)


if __name__ == "__main__":
    unittest.main()
