import os
import sys
import threading
import unittest

import _paths  # noqa: F401

from s2p_ext import AutoConnection, ProcessExitWatcher, S2PError


class HostWatcherTests(unittest.TestCase):
    def test_no_watcher_is_left_behind_after_stop(self):
        # A connect that finishes after stop() must not start a new watcher.
        connection = AutoConnection(lambda: None, on_host_exit=lambda: None)
        connection.stop()
        connection._watch_host(os.getpid())
        self.assertIsNone(connection._host_watcher)

    def test_same_host_keeps_one_watcher(self):
        connection = AutoConnection(lambda: None, on_host_exit=lambda: None)
        self.addCleanup(connection.stop)
        connection._watch_host(os.getpid())
        first = connection._host_watcher
        connection._watch_host(os.getpid())  # a reconnect to the same S2P
        self.assertIs(connection._host_watcher, first)

    @unittest.skipUnless(sys.platform == "win32", "Windows process handles")
    def test_stopping_a_watcher_does_not_report_an_exit(self):
        fired = threading.Event()
        watcher = ProcessExitWatcher(os.getpid(), fired.set)
        self.assertTrue(watcher.start())
        watcher.stop()
        self.assertFalse(fired.wait(0.2))



class RejectionRetryTests(unittest.TestCase):
    def count_attempts(self, code, seconds=0.6):
        attempts = []

        class Refused:
            def connect(self):
                attempts.append(code)
                raise S2PError(code)

        connection = AutoConnection(Refused, retry_seconds=0.01, rejected_retry_seconds=0.25)
        connection.PERMISSION_FAST_SECONDS = 0.1
        connection.start()
        threading.Event().wait(seconds)
        connection.stop()
        return len(attempts)

    def test_missing_permission_is_retried_quickly_only_for_a_while(self):
        # About 10 quick tries in the first 0.1 s, then one every 0.25 s; an
        # endless quick retry would make about 60.
        self.assertLess(self.count_attempts("permission_denied"), 30)
        self.assertGreater(self.count_attempts("permission_denied"), 3)

    def test_other_refusals_retry_slowly(self):
        self.assertLessEqual(self.count_attempts("unauthorized"), 4)


if __name__ == "__main__":
    unittest.main()
