import ctypes
import os
import sys
import threading
import unittest
import uuid
from unittest.mock import patch

import _paths  # noqa: F401

from s2p_ext import single_instance
from s2p_ext.single_instance import SingleInstance, quit_event_name


@unittest.skipUnless(sys.platform == "win32", "Windows named events")
class SingleInstanceTests(unittest.TestCase):
    def test_second_launch_wakes_the_first_and_exits(self):
        name = f"Local\\S2P-Joystick-Macro.test-{uuid.uuid4().hex}"
        shown = threading.Event()
        first = SingleInstance(shown.set, name=name)
        self.assertTrue(first.acquire())
        self.addCleanup(first.release)
        second = SingleInstance(lambda: None, name=name)
        self.assertFalse(second.acquire())
        self.assertTrue(shown.wait(2.0))
        # After the first copy quits, a new launch becomes the primary again.
        first.release()
        third = SingleInstance(lambda: None, name=name)
        self.assertTrue(third.acquire())
        third.release()

    def test_second_launch_hands_the_foreground_to_the_running_copy_only(self):
        name = f"Local\\S2P-Joystick-Macro.test-{uuid.uuid4().hex}"
        first = SingleInstance(lambda: None, name=name)
        self.assertTrue(first.acquire())
        self.addCleanup(first.release)
        second = SingleInstance(lambda: None, name=name)
        with patch.object(single_instance, "allow_foreground_handoff") as handoff:
            self.assertFalse(second.acquire())
        # Both copies run in this test process, so the published id is ours.
        handoff.assert_called_once_with(os.getpid())

    def test_s2p_quit_event_reaches_the_running_copy(self):
        name = f"Local\\S2P-Joystick-Macro.test-{uuid.uuid4().hex}"
        quit_name = f"Local\\S2P-Extensions.quit-test-{uuid.uuid4().hex}"
        quit = threading.Event()
        first = SingleInstance(lambda: None, name=name, on_quit=quit.set, quit_name=quit_name)
        self.assertTrue(first.acquire())
        self.addCleanup(first.release)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenEventW.restype = ctypes.c_void_p
        kernel32.OpenEventW.argtypes = (ctypes.c_ulong, ctypes.c_int, ctypes.c_wchar_p)
        kernel32.SetEvent.argtypes = (ctypes.c_void_p,)
        kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)
        handle = kernel32.OpenEventW(0x0002, False, quit_name)  # what S2P does
        self.assertTrue(handle)
        kernel32.SetEvent(handle)
        kernel32.CloseHandle(handle)
        self.assertTrue(quit.wait(2.0))


class QuitEventNameTests(unittest.TestCase):
    def test_name_follows_the_normalized_path(self):
        name = quit_event_name(r"C:\Tools\KBM.exe")
        self.assertTrue(name.startswith("Local\\S2P-XInput-Lite.Extension.Quit."))
        self.assertEqual(name, quit_event_name(r"c:\tools\..\Tools\kbm.EXE"))

    def test_name_matches_the_one_s2p_sets(self):
        source = _paths.s2p_source()
        if source is None:
            self.skipTest("S2P-XInput-Lite source not found")
        sys.path.insert(0, str(source))
        self.addCleanup(sys.path.remove, str(source))
        from extension_bridge import tool_quit_event_name

        for path in (r"C:\Tools\S2P-KBM-Macro.exe", r"D:\工具\巨集.exe", r"macro\s2p_macro\__main__.py"):
            self.assertEqual(quit_event_name(path), tool_quit_event_name(path))


if __name__ == "__main__":
    unittest.main()
