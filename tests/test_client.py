import os
import sys
import threading
import time
import unittest
from unittest.mock import patch

import _paths  # noqa: F401

from s2p_ext import AutoConnection, ExtensionClient, ProcessExitWatcher, S2PError
from s2p_ext import client as client_module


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


class SessionTests(unittest.TestCase):
    def test_a_session_closed_during_a_request_is_a_connection_error(self):
        client = ExtensionClient("test")

        class Pipe:
            closed = False

            def write(self, data):
                client._drop()  # another thread's close() gets in here

            def read(self, size):
                if self.closed:
                    raise ValueError("I/O operation on closed file")

            def close(self):
                self.closed = True

        client._pipe = Pipe()
        # What AutoConnection and the tools catch; anything else ends their thread.
        with self.assertRaises(ConnectionError):  # shown as "connection lost"
            client.ping()
        self.assertFalse(client.connected)

    def test_a_broken_reply_is_a_connection_error(self):
        class Pipe:
            def write(self, data):
                pass

            def read(self, size):
                return self.reply

            def close(self):
                pass

        for reply in (b"not json\n", b"[]\n", b"\n"):
            with self.subTest(reply=reply):
                client = ExtensionClient("test")
                client._pipe = Pipe()
                client._pipe.reply = reply
                with self.assertRaises(ConnectionError):
                    client.get_input()
                self.assertFalse(client.connected)

    @unittest.skipUnless(sys.platform == "win32", "Windows pipes")
    def test_stopping_does_not_wait_for_an_unanswered_handshake(self):
        read_end, write_end = os.pipe()  # nothing is ever written to it
        self.addCleanup(os.close, write_end)
        greeted = threading.Event()

        class Pipe:
            def __init__(self):
                self.file = os.fdopen(read_end, "rb", buffering=0)
                self.fileno, self.read, self.close = self.file.fileno, self.file.read, self.file.close

            def write(self, data):
                greeted.set()

        connection = AutoConnection(lambda: ExtensionClient("test"))
        with patch.object(client_module, "open", lambda *_args, **_kw: Pipe(), create=True):
            connection.start()
            self.assertTrue(greeted.wait(2))
            time.sleep(0.1)
            started = time.monotonic()
            connection.stop()
        self.assertLess(time.monotonic() - started, 0.9)
        self.assertFalse(connection._thread.is_alive())
        self.assertIsNone(connection.client)

    @unittest.skipUnless(sys.platform == "win32", "Windows pipes")
    def test_closing_does_not_wait_for_a_silent_s2p(self):
        read_end, write_end = os.pipe()  # nothing is ever written to it
        self.addCleanup(os.close, write_end)

        class Pipe:
            def __init__(self):
                self.file = os.fdopen(read_end, "rb", buffering=0)
                self.fileno, self.read, self.close = self.file.fileno, self.file.read, self.file.close

            def write(self, data):
                pass

        client = ExtensionClient("test")
        client._pipe = Pipe()
        errors = []

        def request():
            try:
                client.ping()
            except OSError as exc:
                errors.append(exc)

        thread = threading.Thread(target=request, daemon=True)
        thread.start()
        time.sleep(0.1)
        started = time.monotonic()
        client.close()
        self.assertLess(time.monotonic() - started, 0.9)
        thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(len(errors), 1)

    @unittest.skipUnless(sys.platform == "win32", "Windows pipes")
    def test_closing_does_not_write_to_a_pipe_a_silent_s2p_left_full(self):
        read_end, write_end = os.pipe()  # nothing is ever read from it
        reader = os.fdopen(read_end, "rb", buffering=0)
        self.addCleanup(reader.close)
        client = ExtensionClient("test")
        client._pipe = os.fdopen(write_end, "wb", buffering=0)
        errors, sent = [], []

        def play():
            try:
                while True:
                    client.send_state(("A",))
                    sent.append(1)
            except OSError as exc:
                errors.append(exc)

        thread = threading.Thread(target=play, daemon=True)
        thread.start()
        before = -1
        while before != len(sent):  # until a send waits for room
            before = len(sent)
            time.sleep(0.1)
        closing = threading.Thread(target=client.close, daemon=True)
        closing.start()
        closing.join(1.0)
        blocked = closing.is_alive()
        if blocked:
            reader.read(65536)  # let the threads end
        thread.join(2)
        self.assertFalse(blocked)
        self.assertEqual(len(errors), 1)

    def test_closing_an_answering_s2p_says_goodbye(self):
        class Pipe:
            sent, closed = b"", False

            def write(self, data):
                self.sent += data

            def close(self):
                self.closed = True

        client = ExtensionClient("test")
        client._pipe = pipe = Pipe()
        client.close()
        self.assertEqual((pipe.sent, pipe.closed), (b'{"type":"bye"}\n', True))

    def test_closing_while_another_thread_drops_the_pipe_is_silent(self):
        class Pipe:
            def write(self, data):
                raise ValueError("write to closed file")

            def close(self):
                pass

        client = ExtensionClient("test")
        client._pipe = Pipe()
        client.close()  # used to keep a tool from quitting
        self.assertFalse(client.connected)
        client._pipe = Pipe()
        with self.assertRaises(ConnectionError):
            client.release_all()

    def connect_while(self, interrupt):
        """Run ``interrupt(connection)`` during the first connect."""
        clients, connecting, go_on = [], threading.Event(), threading.Event()

        class Client:
            welcome = None

            def __init__(self, claim):
                self.claim, self.connected = claim, False
                clients.append(self)

            def connect(self):
                if len(clients) == 1:
                    connecting.set()
                    go_on.wait(2)
                self.connected = True

            def ping(self):
                pass

            def close(self):
                self.connected = False

        claims = ["old"]
        connected = threading.Event()
        connection = AutoConnection(lambda: Client(claims[0]), on_change=lambda state, _detail:
                                    state == "connected" and connected.set())
        self.addCleanup(connection.stop)
        connection.start()
        self.assertTrue(connecting.wait(2))
        claims[0] = "new"
        interrupt(connection, go_on)
        return connection, clients, connected

    def test_reconnect_during_a_connect_is_not_lost(self):
        def interrupt(connection, go_on):
            connection.reconnect()  # e.g. a stick claim given back at once
            go_on.set()

        connection, clients, connected = self.connect_while(interrupt)
        self.assertTrue(connected.wait(2))
        self.assertEqual(connection.client.claim, "new")
        self.assertFalse(clients[0].connected)  # the outdated session was closed

    def test_stop_during_a_connect_leaves_no_session(self):
        def interrupt(connection, go_on):
            threading.Timer(0.05, go_on.set).start()
            connection.stop()

        connection, clients, _connected = self.connect_while(interrupt)
        self.assertIsNone(connection.client)
        self.assertFalse(clients[0].connected)


class RejectionRetryTests(unittest.TestCase):
    def count_attempts(self, code, seconds=0.6):
        attempts = []

        class Refused:
            def connect(self):
                attempts.append(code)
                raise S2PError(code)

            def close(self):
                pass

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
