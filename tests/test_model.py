import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import _paths  # noqa: F401

from s2p_ext.messages import error_text

from s2p_macro import model
from s2p_macro.i18n import Translator
from s2p_macro.model import (
    Macro,
    MacroFormatError,
    MacroLibrary,
    Step,
    events_to_steps,
    safe_file_stem,
)
from s2p_macro.settings import AppSettings


class StepTests(unittest.TestCase):
    def test_buttons_are_canonical_and_validated(self):
        self.assertEqual(Step(10, ("y", "A", "lb")).buttons, ("A", "Y", "LB"))
        for bad in (
            dict(duration_ms=0), dict(duration_ms=10, buttons=("TURBO",)),
            dict(duration_ms=10, lt=256), dict(duration_ms=10, left=(40000, 0)),
            dict(duration_ms=True),
        ):
            with self.subTest(bad=bad), self.assertRaises(MacroFormatError):
                Step(**bad)

    def test_neutral_and_stick_use(self):
        self.assertTrue(Step(5).is_neutral)
        step = Step(5, right=(0, 100))
        self.assertFalse(step.is_neutral)
        self.assertTrue(step.uses_stick("right"))
        self.assertFalse(step.uses_stick("left"))


class MacroFileTests(unittest.TestCase):
    def test_round_trip(self):
        macro = Macro("Combo", [Step(50, ("A",)), Step(30, rt=200, left=(1, -2))])
        restored = Macro.from_dict(json.loads(json.dumps(macro.to_dict())))
        self.assertEqual(restored, macro)
        self.assertEqual(restored.total_ms, 80)
        self.assertEqual(restored.sticks_used(), {"left"})

    def test_foreign_or_damaged_files_are_rejected(self):
        for data in (
            {}, {"format": "other"}, {"format": "s2p-macro", "version": 9, "name": "x", "steps": []},
            {"format": "s2p-macro", "version": 1, "name": "", "steps": []},
            {"format": "s2p-macro", "version": 1, "name": "x", "steps": [{"buttons": ["A"]}]},
        ):
            with self.subTest(data=data), self.assertRaises(MacroFormatError):
                Macro.from_dict(data)

    def test_wrongly_typed_step_values_are_format_errors(self):
        # tuple(None) used to raise TypeError, which Import... does not catch.
        for step in (
            {"duration_ms": 10, "left": None}, {"duration_ms": 10, "right": None},
            {"duration_ms": 10, "left": 5}, {"duration_ms": 10, "left": [1]},
            {"duration_ms": 10, "left": [1, 2, 3]}, {"duration_ms": 10, "left": ["a", "b"]},
            {"duration_ms": 10, "lt": None}, {"duration_ms": None},
            {"duration_ms": 10, "buttons": None}, {"duration_ms": 10, "buttons": [None]},
        ):
            data = {"format": "s2p-macro", "version": 1, "name": "x", "steps": [step]}
            with self.subTest(step=step), self.assertRaises(MacroFormatError):
                Macro.from_dict(data)


class RecordingConversionTests(unittest.TestCase):
    def test_changes_become_held_steps_and_trailing_release_is_dropped(self):
        events = [
            (1.000, Step(1, ("A",))),
            (1.120, Step(1, ("A", "B"))),
            (1.200, Step(1)),
            (1.500, Step(1, ("X",))),
            (1.540, Step(1)),
        ]
        steps = events_to_steps(events, end_time=3.0)
        self.assertEqual(
            [(step.duration_ms, step.buttons) for step in steps],
            [(120, ("A",)), (80, ("A", "B")), (300, ()), (40, ("X",))],
        )

    def test_repeated_identical_states_merge(self):
        events = [(0.0, Step(1, ("A",))), (0.01, Step(1, ("A",))), (0.02, Step(1))]
        self.assertEqual(events_to_steps(events, 1.0), [Step(20, ("A",))])

    def test_still_held_at_stop_keeps_its_duration(self):
        self.assertEqual(events_to_steps([(0.0, Step(1, ("B",)))], 0.25), [Step(250, ("B",))])


class FileTests(unittest.TestCase):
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


class LibraryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.library = MacroLibrary(Path(temporary.name) / "macros")

    def test_save_list_rename_delete(self):
        self.assertEqual(self.library.names(), [])
        self.library.save(Macro("b", [Step(10, ("A",))]))
        self.library.save(Macro("A one", [Step(10)]))
        self.assertEqual(self.library.names(), ["A one", "b"])
        self.library.rename("b", "c")
        self.assertEqual(self.library.names(), ["A one", "c"])
        self.assertEqual(self.library.load("c").steps, [Step(10, ("A",))])
        self.library.delete("A one")
        self.assertEqual(self.library.names(), ["c"])

    def test_damaged_files_are_skipped_in_the_list(self):
        self.library.save(Macro("good", [Step(10)]))
        (self.library.folder / "broken.json").write_text("{", encoding="utf-8")
        self.assertEqual(self.library.names(), ["good"])
        with self.assertRaises(MacroFormatError):
            self.library.load_file(self.library.folder / "broken.json")

    def test_wrongly_typed_files_are_skipped_and_reported(self):
        self.library.save(Macro("good", [Step(10)]))
        bad = self.library.folder / "bad.json"
        bad.write_text(json.dumps({"format": "s2p-macro", "version": 1, "name": "bad",
                                   "steps": [{"duration_ms": 10, "left": None}]}),
                       encoding="utf-8")
        self.assertEqual(self.library.names(), ["good"])  # listing does not crash
        with self.assertRaises(MacroFormatError):
            self.library.load_file(bad)  # Import... shows this as a message

    def test_unsafe_names_stay_inside_the_folder(self):
        self.assertEqual(safe_file_stem('..\\a/b:c*?'), "_a_b_c__")
        macro = Macro("../../escape", [Step(10)])
        self.library.save(macro)
        self.assertEqual(self.library.path_for(macro.name).parent, self.library.folder)
        self.assertEqual(self.library.names(), ["../../escape"])



class ReviewFixTests(unittest.TestCase):
    def test_a_leftover_temp_file_is_not_a_macro(self):
        with tempfile.TemporaryDirectory() as folder:
            library = MacroLibrary(Path(folder))
            library.save(Macro("Foo", [Step(10)], trigger=("A", "B")))
            text = (Path(folder) / "Foo.json").read_text(encoding="utf-8")
            (Path(folder) / ".tmp-abc123.json").write_text(text, encoding="utf-8")
            self.assertEqual(library.names(), ["Foo"])
            self.assertEqual(list(library.trigger_settings()), ["Foo"])

    def test_version_errors_read_naturally(self):
        tr = Translator("en")
        data = Macro("A", [Step(10)]).to_dict()
        del data["version"]
        with self.assertRaises(MacroFormatError) as missing:
            Macro.from_dict(data)
        self.assertEqual(error_text(missing.exception, tr), "the macro version is missing")
        data["version"] = 99
        with self.assertRaises(MacroFormatError) as other:
            Macro.from_dict(data)
        self.assertEqual(str(other.exception), "不支援的巨集版本：99")


class TriggerFileTests(unittest.TestCase):
    def test_trigger_round_trip_and_library_map(self):
        macro = Macro("Dash", [Step(10, ("B",))], trigger=("y", "BACK"))
        self.assertEqual(macro.trigger, ("y", "BACK"))
        data = macro.to_dict()
        self.assertEqual(data["trigger"], ["Y", "BACK"])
        self.assertEqual(Macro.from_dict(data).trigger, ("Y", "BACK"))
        self.assertNotIn("trigger", Macro("Plain", [Step(10)]).to_dict())
        with tempfile.TemporaryDirectory() as folder:
            library = MacroLibrary(Path(folder))
            library.save(Macro.from_dict(data))
            library.save(Macro("Plain", [Step(10)]))
            self.assertEqual(library.triggers(), {"Dash": ("Y", "BACK")})

    def test_trigger_mode_round_trip(self):
        hold = Macro("Mash", [Step(10, ("A",))], trigger=("BACK", "Y"), trigger_mode="hold")
        data = hold.to_dict()
        self.assertEqual(data["trigger_mode"], "hold")
        self.assertEqual(Macro.from_dict(data).trigger_mode, "hold")
        # The default is not written, so older macro files stay unchanged.
        plain = Macro("Dash", [Step(10)], trigger=("A", "B")).to_dict()
        self.assertNotIn("trigger_mode", plain)
        self.assertEqual(Macro.from_dict(plain).trigger_mode, "press")
        with tempfile.TemporaryDirectory() as folder:
            library = MacroLibrary(Path(folder))
            library.save(hold)
            self.assertEqual(library.trigger_settings(), {"Mash": (("Y", "BACK"), "hold")})
        data["trigger_mode"] = "turbo"
        with self.assertRaises(MacroFormatError):
            Macro.from_dict(data)

    def test_errors_for_the_user_follow_the_language(self):
        for action, chinese, english in (
            (lambda: model.parse_int("abc", 1, 600000, "持續時間"),
             "「持續時間」必須是 1 到 600000 的整數", "Duration must be a whole number from 1 to 600000"),
            (lambda: Step(10, lt=256), "「LT」必須是 0 到 255 的整數",
             "LT must be a whole number from 0 to 255"),
            (lambda: Step(10, ("TURBO",)), "未知的按鍵：TURBO", "unknown button(s): TURBO"),
        ):
            with self.subTest(chinese), self.assertRaises(MacroFormatError) as caught:
                action()
            self.assertEqual(error_text(caught.exception, Translator("zh")), chinese)
            self.assertEqual(error_text(caught.exception, Translator("en")), english)
        self.assertEqual(error_text(OSError("disk full"), Translator("en")), "disk full")

    def test_bad_trigger_is_rejected(self):
        data = Macro("x", [Step(10)]).to_dict()
        for bad in ("A", ["TURBO"]):
            data["trigger"] = bad
            with self.subTest(trigger=bad), self.assertRaises(MacroFormatError):
                Macro.from_dict(data)


if __name__ == "__main__":
    unittest.main()
