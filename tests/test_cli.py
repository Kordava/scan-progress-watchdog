"""Check worker diagnoses through the installed command."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipapp


ROOT = Path(__file__).resolve().parents[1]


class WatchdogTests(unittest.TestCase):
    """Exercise progress, liveness, job transitions, and invalid input."""

    def setUp(self):
        """Install the zipapp in an isolated working directory."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.app = self.directory / "scan-progress-watchdog"
        zipapp.create_archive(ROOT / "src", self.app, interpreter="/usr/bin/env python3.12")

    def invoke(self, path):
        """Run the installed command on the specified event file."""
        return subprocess.run(
            [self.app, path], cwd=self.directory, capture_output=True, text=True, timeout=5,
        )

    def replay(self, events):
        """Run a separate event stream with independently chosen time and thresholds."""
        path = self.directory / "worker.json"
        path.write_text(json.dumps({"now": 36, "heartbeat_max_age": 6, "stall_after": 10, "events": events}))
        return self.invoke(path)

    def test_repeated_page_stalls_with_a_fresh_heartbeat(self):
        """Use the first report of page twelve to determine time without progress."""
        response = self.invoke(ROOT / "examples/worker.json")
        self.assertEqual(response.returncode, 0, response.stderr)
        self.assertEqual(response.stdout, (ROOT / "examples/expected.json").read_text())

    def test_running_then_idle(self):
        """Treat a heartbeat at its age limit as fresh and recognize a finished job."""
        events = [
            {"type": "start", "at": 0, "job": "other"},
            {"type": "heartbeat", "at": 30},
            {"type": "page", "at": 35, "page": 8},
        ]
        running = self.replay(events)
        self.assertEqual(running.returncode, 0, running.stderr)
        self.assertEqual(json.loads(running.stdout), {
            "status": "running", "heartbeat_age": 6, "job": "other", "page": 8, "progress_age": 1,
        })
        idle = self.replay([*events, {"type": "finish", "at": 36}])
        self.assertEqual(idle.returncode, 0, idle.stderr)
        self.assertEqual(json.loads(idle.stdout), {
            "status": "idle", "heartbeat_age": 6, "job": None, "page": None, "progress_age": None,
        })

    def test_stale_or_missing_heartbeat_takes_precedence(self):
        """Keep the offline diagnosis even when the job has stalled."""
        start = {"type": "start", "at": 25, "job": "other"}
        for events, age in [([start], None), ([start, {"type": "heartbeat", "at": 29}], 7)]:
            with self.subTest(age=age):
                response = self.replay(events)
                self.assertEqual(response.returncode, 0, response.stderr)
                self.assertEqual(json.loads(response.stdout), {
                    "status": "offline", "heartbeat_age": age, "job": "other", "page": 0, "progress_age": 11,
                })

    def test_rejects_bad_event_order_and_regressing_page(self):
        """Fail on events out of time order and on a decrease in page count."""
        start = {"type": "start", "at": 10, "job": "other"}
        for tail, message in [
            ([{"type": "heartbeat", "at": 9}], "time order"),
            ([{"type": "page", "at": 12, "page": 4}, {"type": "page", "at": 13, "page": 3}], "non-decreasing"),
        ]:
            with self.subTest(tail=tail):
                response = self.replay([start, *tail])
                self.assertEqual(response.returncode, 2)
                self.assertIn(message, response.stderr)
                self.assertEqual(response.stdout, "")


if __name__ == "__main__":
    unittest.main()
