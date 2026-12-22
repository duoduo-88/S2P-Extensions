import threading
import time
import unittest
from unittest.mock import patch

import _paths  # noqa: F401

from s2p_macro import engine
from s2p_macro.engine import MacroPlayer, MacroRecorder, state_from_input
from s2p_macro.model import Step


class FakeS2P:
    def __init__(self):
        self.sent = []
        self.releases = 0
        self.lock = threading.Lock()
        self.fail_after = None

    def send(self, step, sticks):
        with self.lock:
            if self.fail_after is not None and len(self.sent) >= self.fail_after:
                raise ConnectionError("S2P closed")
            self.sent.append((time.perf_counter(), step, frozenset(sticks)))

    def release(self):
        with self.lock:
            self.releases += 1


def wait_done(player, timeout=5.0):
    deadline = time.monotonic() + timeout
    while player.running and time.monotonic() < deadline:
        time.sleep(0.005)
    return not player.running


class RecorderLimitTests(unittest.TestCase):
    def test_ends_by_itself_at_the_step_limit(self):
        frames = iter(range(1, 100))

        def get_input():
            frame = next(frames)
            return {"frame": frame, "buttons": ["A"] if frame % 2 else ["B"]}

        with patch.object(engine, "MAX_STEPS", 3):
            recorder = MacroRecorder(get_input, poll_seconds=0.001)
            recorder.start()
            recorder._thread.join(2.0)
            self.assertFalse(recorder.running)
        self.assertTrue(recorder.limit_reached)
        self.assertIsNone(recorder.error)
        self.assertEqual(recorder.preview_steps(), recorder.stop())
        self.assertEqual([step.buttons for step in recorder.stop()], [("A",), ("B",), ("A",)])


class PlayerTests(unittest.TestCase):
    def setUp(self):
        self.s2p = FakeS2P()
        self.player = MacroPlayer(self.s2p.send, self.s2p.release)
        self.addCleanup(self.player.stop)

    def test_steps_follow_the_schedule_and_end_released(self):
        steps = [Step(40, ("A",)), Step(40, ("B",)), Step(40)]
        finished = []
        started = time.perf_counter()
        self.player.play(steps, on_finished=lambda done, error: finished.append((done, error)))
        self.assertTrue(wait_done(self.player))
        elapsed = time.perf_counter() - started
        self.assertEqual([item[1] for item in self.s2p.sent], steps)
        offsets = [item[0] - self.s2p.sent[0][0] for item in self.s2p.sent]
        self.assertAlmostEqual(offsets[1], 0.040, delta=0.015)
        self.assertAlmostEqual(offsets[2], 0.080, delta=0.015)
        self.assertGreaterEqual(elapsed, 0.115)
        self.assertEqual(self.s2p.releases, 1)
        self.assertEqual(finished, [(1, None)])

    def test_playback_goes_on_from_now_after_falling_far_behind(self):
        s2p, jump = FakeS2P(), [0.0]
        player = MacroPlayer(s2p.send, s2p.release, clock=lambda: time.perf_counter() + jump[0])
        player.play([Step(20, ("A",)), Step(20)], loops=0)
        time.sleep(0.1)
        before = len(s2p.sent)
        jump[0] = 3600.0  # the PC slept for an hour
        time.sleep(0.2)
        self.assertLess(len(s2p.sent) - before, 20)  # used to send thousands
        player.stop()
        self.assertFalse(player.running)

    def test_stop_works_while_every_step_is_late(self):
        s2p = FakeS2P()

        def slow(step, sticks):
            time.sleep(0.003)

        player = MacroPlayer(slow, s2p.release)
        player.play([Step(1, ("A",)), Step(1)], loops=0, loop_gap_ms=0)
        time.sleep(0.05)
        player.stop()
        self.assertFalse(player.running)

    def test_long_holds_send_heartbeats(self):
        self.player.play([Step(700, ("A",))])
        self.assertTrue(wait_done(self.player))
        # Initial send plus a resend every 250 ms keeps S2P's 1 s timeout away.
        self.assertGreaterEqual(len(self.s2p.sent), 3)
        gaps = [b[0] - a[0] for a, b in zip(self.s2p.sent, self.s2p.sent[1:])]
        self.assertLess(max(gaps), engine.HEARTBEAT_SECONDS + 0.05)

    def test_loops_insert_a_release_gap_and_speed_scales(self):
        self.player.play([Step(40, ("A",))], loops=3, speed=2.0, loop_gap_ms=20)
        self.assertTrue(wait_done(self.player))
        buttons = [item[1].buttons for item in self.s2p.sent]
        self.assertEqual(buttons, [("A",), (), ("A",), (), ("A",)])

    def test_stop_does_not_wait_for_a_silent_s2p(self):
        sending, answer, released = threading.Event(), threading.Event(), threading.Event()
        self.addCleanup(answer.set)

        def send(*_state):
            sending.set()
            answer.wait(10)

        player = MacroPlayer(send, released.set)
        player.play([Step(20, ("A",))], loops=0)
        self.assertTrue(sending.wait(2))
        started = time.monotonic()
        player.stop()
        self.assertLess(time.monotonic() - started, 1.0)
        with self.assertRaises(RuntimeError):  # never two playbacks at once
            player.play([Step(20, ("A",))])
        answer.set()  # S2P goes on: everything is released
        self.assertTrue(released.wait(2))
        player.stop()
        self.assertFalse(player.running)

    def test_stop_releases_immediately(self):
        finished = []
        self.player.play([Step(5000, ("X",))], loops=0,
                         on_finished=lambda done, error: finished.append(done))
        time.sleep(0.05)
        started = time.perf_counter()
        self.player.stop()
        self.assertLess(time.perf_counter() - started, 0.2)
        self.assertEqual(self.s2p.releases, 1)
        self.assertEqual(finished, [0])

    def test_lost_connection_ends_playback_and_reports_it(self):
        self.s2p.fail_after = 1
        finished = []
        self.player.play([Step(20, ("A",)), Step(20, ("B",))],
                         on_finished=lambda done, error: finished.append(error))
        self.assertTrue(wait_done(self.player))
        self.assertIsInstance(finished[0], ConnectionError)
        self.assertEqual(self.s2p.releases, 1)

    def test_sticks_are_passed_through(self):
        self.player.play([Step(10, left=(5, 5))], sticks={"left"})
        self.assertTrue(wait_done(self.player))
        self.assertEqual(self.s2p.sent[0][2], frozenset({"left"}))

    def test_invalid_requests(self):
        with self.assertRaises(ValueError):
            self.player.play([])
        with self.assertRaises(ValueError):
            self.player.play([Step(10)], speed=50)


class RecorderTests(unittest.TestCase):
    def test_records_changes_after_first_input(self):
        script = [
            {"frame": 1, "buttons": []},
            {"frame": 2, "buttons": []},
            {"frame": 3, "buttons": ["A"]},
            {"frame": 3, "buttons": ["A"]},  # same frame: ignored
            {"frame": 4, "buttons": ["A"]},
            {"frame": 5, "buttons": ["A", "B"], "rt": 255},
            {"frame": 6, "buttons": []},
        ]
        position = {"index": 0}

        def get_input():
            index = min(position["index"], len(script) - 1)
            position["index"] += 1
            return script[index]

        recorder = MacroRecorder(get_input, poll_seconds=0.01)
        recorder.start()
        deadline = time.monotonic() + 2
        while position["index"] < len(script) + 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        steps = recorder.stop()
        self.assertEqual([step.buttons for step in steps], [("A",), ("A", "B")])
        self.assertEqual(steps[1].rt, 255)
        self.assertEqual(recorder.change_count, 3)
        self.assertGreater(recorder.elapsed, 0)
        self.assertEqual((recorder.frames_seen, recorder.frames_missed), (4, 0))

    def test_counts_reports_missed_between_reads(self):
        # Frames 2-3 and 6-8 were never read; the gap before the first input
        # (idle time, not recorded) and a restart of S2P (frame drops) do not count.
        script = [
            {"frame": 10, "buttons": []},
            {"frame": 20, "buttons": ["A"]},
            {"frame": 21, "buttons": ["A"]},
            {"frame": 24, "buttons": ["B"]},
            {"frame": 25, "buttons": ["B"]},
            {"frame": 29, "buttons": []},
            {"frame": 1, "buttons": ["X"]},
            {"frame": 2, "buttons": []},
        ]
        replies = iter(script)

        def get_input():
            reply = next(replies, None)
            if reply is None:
                raise ConnectionError("end of script")  # ends the loop below
            return reply

        # Run the polling loop in this thread: the result must not depend on
        # how fast a background thread happens to be scheduled.  Every read
        # comes 30 ms after the previous one: the recorder stalled.
        ticks = iter(range(10_000))
        recorder = MacroRecorder(get_input, poll_seconds=0, clock=lambda: next(ticks) * 0.03)
        recorder._run()
        self.assertIsInstance(recorder.error, ConnectionError)
        self.assertEqual(recorder.frames_missed, 2 + 3)
        self.assertEqual(recorder.frames_seen, 7)
        self.assertEqual(recorder.frames_total, 12)

    def test_reports_skipped_by_a_fast_controller_are_not_missed(self):
        # A 1000 Hz pad read every 4 ms skips reports on every read; that is
        # not a stall, so nothing is reported as missed.
        script = [{"frame": 1, "buttons": ["A"]}] + [
            {"frame": frame, "buttons": ["A"] if frame < 20 else []} for frame in range(5, 40, 4)
        ]
        replies = iter(script)

        def get_input():
            reply = next(replies, None)
            if reply is None:
                raise ConnectionError("end of script")
            return reply

        ticks = iter(range(10_000))
        recorder = MacroRecorder(get_input, poll_seconds=0, clock=lambda: next(ticks) * 0.004)
        recorder._run()
        self.assertEqual(recorder.frames_missed, 0)
        self.assertEqual(recorder.frames_seen, len(script))

    def test_an_unknown_button_ends_recording_with_an_error(self):
        replies = iter([{"frame": 1, "buttons": ["A"]}, {"frame": 2, "buttons": ["NEW"]}])
        recorder = MacroRecorder(lambda: next(replies), poll_seconds=0.001)
        recorder.start()
        recorder._thread.join(2)
        self.assertIn("NEW", str(recorder.error))
        self.assertEqual([step.buttons for step in recorder.stop()], [("A",)])

    def test_connection_error_stops_recording(self):
        def get_input():
            raise ConnectionError("gone")

        recorder = MacroRecorder(get_input, poll_seconds=0.01)
        recorder.start()
        time.sleep(0.05)
        self.assertFalse(recorder.running)
        self.assertEqual(recorder.stop(), [])
        self.assertIsInstance(recorder.error, ConnectionError)

    def test_stick_recording_is_optional_and_ignores_noise(self):
        reply = {"buttons": [], "lx": 500, "ly": -300, "rx": 20000, "ry": 0}
        self.assertTrue(state_from_input(reply, record_sticks=False).is_neutral)
        state = state_from_input(reply, record_sticks=True)
        self.assertEqual((state.left, state.right), ((0, 0), (20000, 0)))



class TriggerMonitorTests(unittest.TestCase):
    def run_script(self, frames, triggers, events=("press",)):
        """Feed frames straight into process(): deterministic, no thread timing."""
        monitor = engine.TriggerMonitor(lambda: {}, lambda event, name: None)
        monitor.set_triggers(triggers)
        fired = []
        for number, buttons in enumerate(frames, start=1):
            for _repeat in range(2):  # a repeated poll of the same frame is ignored
                for event, name in monitor.process({"frame": number, "buttons": buttons}):
                    if event in events:
                        fired.append(name if len(events) == 1 else (event, name))
        return fired

    def test_thread_reports_triggers(self):
        frames = iter([[], ["A", "B"]] + [[]] * 1000)
        fired = []
        counter = {"frame": 0}

        def get_input():
            counter["frame"] += 1
            return {"frame": counter["frame"], "buttons": next(frames)}

        monitor = engine.TriggerMonitor(
            get_input, lambda event, name: fired.append((event, name)), poll_seconds=0.001)
        monitor.set_triggers({"Combo": ("A", "B")})
        monitor.start()
        deadline = time.monotonic() + 2
        while len(fired) < 2 and time.monotonic() < deadline:
            time.sleep(0.005)
        monitor.stop()
        self.assertEqual(fired, [("press", "Combo"), ("release", "Combo")])

    def test_fires_once_per_press_on_the_rising_edge(self):
        frames = [[], ["BACK"], ["BACK", "Y"], ["BACK", "Y"], ["BACK"], ["BACK", "Y"], []]
        self.assertEqual(self.run_script(frames, {"Dash": ("BACK", "Y")}), ["Dash", "Dash"])

    def test_reports_the_release_when_any_trigger_button_is_let_go(self):
        frames = [[], ["BACK", "Y"], ["BACK", "Y", "A"], ["BACK"], [], ["BACK", "Y"], []]
        fired = self.run_script(frames, {"Dash": ("BACK", "Y")}, events=("press", "release"))
        self.assertEqual(fired, [
            ("press", "Dash"), ("release", "Dash"), ("press", "Dash"), ("release", "Dash"),
        ])

    def test_a_new_monitor_goes_on_from_the_buttons_held_before(self):
        def first_events(buttons):
            monitor = engine.TriggerMonitor(
                lambda: {}, lambda event, name: None, held=frozenset({"BACK", "Y"}))
            monitor.set_triggers({"Dash": ("BACK", "Y")})
            return monitor.process({"frame": 1, "buttons": buttons})

        self.assertEqual(first_events(["BACK", "Y"]), [])  # still held: no new press
        self.assertEqual(first_events(["BACK"]), [("release", "Dash")])  # let go meanwhile

    def test_the_largest_matching_combination_wins(self):
        frames = [[], ["BACK", "Y", "X"], []]
        fired = self.run_script(frames, {"Small": ("BACK", "Y"), "Big": ("BACK", "Y", "X")})
        self.assertEqual(fired, ["Big"])

    def test_an_answer_after_stop_starts_nothing(self):
        asked, answer = threading.Event(), threading.Event()
        self.addCleanup(answer.set)
        events = []

        def get_input():
            asked.set()
            answer.wait(10)
            return {"frame": 1, "buttons": ["LB"], "switch_buttons": ["L"]}

        monitor = engine.TriggerMonitor(get_input, lambda *event: events.append(event))
        monitor.set_triggers({"m": ("LB",)})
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

    def test_lost_connection_stops_the_monitor(self):
        def get_input():
            raise ConnectionError("gone")

        monitor = engine.TriggerMonitor(get_input, lambda name: None, poll_seconds=0.002)
        monitor.start()
        time.sleep(0.05)
        self.assertFalse(monitor.running)
        self.assertIsInstance(monitor.error, ConnectionError)


if __name__ == "__main__":
    unittest.main()
