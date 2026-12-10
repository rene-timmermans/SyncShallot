from pathlib import Path
import tempfile
import unittest

from syncshallot import engine
from syncshallot.progress import Estimator, planned_bytes


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class EstimatorTests(unittest.TestCase):
    def test_speed_and_remaining_time_follow_bytes_over_time(self):
        clock = Clock()
        estimator = Estimator(total=1000, clock=clock)
        estimator.update("copy", "a", 0, 500)
        self.assertIsNone(estimator.speed())
        clock.now = 1
        estimator.update("copy", "a", 50, 500)
        self.assertIsNone(estimator.speed(), "needs two seconds of data")
        clock.now = 4
        estimator.update("copy", "a", 200, 500)
        self.assertAlmostEqual(estimator.speed(), 50)
        self.assertAlmostEqual(estimator.remaining(), 800 / 50)
        self.assertAlmostEqual(estimator.fraction(), .2)

    def test_leaving_a_phase_counts_it_as_complete_even_if_last_report_was_throttled(self):
        estimator = Estimator(total=1000, clock=Clock())
        estimator.update("copy", "a", 400, 500)
        estimator.update("verify", "a", 10, 500)
        self.assertEqual(estimator.done, 510)
        estimator.update("backup", "a", 0, 100)
        self.assertEqual(estimator.done, 1000)

    def test_same_phase_name_on_another_file_is_a_new_phase(self):
        estimator = Estimator(total=400, clock=Clock())
        estimator.update("copy", "a", 100, 100)
        estimator.update("copy", "b", 20, 100)
        self.assertEqual(estimator.done, 120)

    def test_non_byte_phases_and_empty_files_are_ignored(self):
        estimator = Estimator(total=100, clock=Clock())
        estimator.update("check", "", 0, 0)
        estimator.update("copy", "empty", 0, 0)
        self.assertEqual(estimator.done, 0)
        self.assertIsNone(estimator.key)

    def test_old_samples_leave_the_window_so_speed_reflects_recent_transfer(self):
        clock = Clock()
        estimator = Estimator(total=10_000, window=10, clock=clock)
        estimator.update("copy", "a", 0, 10_000)
        for second in range(1, 31):
            clock.now = second
            # Fast first, then slow.
            estimator.update("copy", "a", min(10_000, second * 300 if second <= 20 else 6000 + (second - 20) * 10), 10_000)
        self.assertAlmostEqual(estimator.speed(), 10, delta=1)

    def test_no_total_means_speed_but_no_eta(self):
        clock = Clock()
        estimator = Estimator(clock=clock)
        estimator.update("scan", "a", 0, 100)
        clock.now = 3
        estimator.update("scan", "a", 60, 100)
        self.assertAlmostEqual(estimator.speed(), 20)
        self.assertIsNone(estimator.remaining())
        self.assertIsNone(estimator.fraction())


class PlannedBytesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        self.left, self.right = base / "a", base / "b"
        self.left.mkdir()
        self.right.mkdir()
        (self.left / "new").write_bytes(b"x" * 10)
        (self.left / "changed").write_bytes(b"y" * 20)
        (self.right / "changed").write_bytes(b"z" * 30)
        (self.right / "extra").write_bytes(b"e" * 7)

    def tearDown(self):
        self.temp.cleanup()

    def test_copies_backups_and_isolation_are_written_and_verified(self):
        plan = engine.compare(self.left, self.right)
        next(r for r in plan.rows if r.path == "extra").action = "isolate"
        self.assertEqual(planned_bytes(plan), 2 * (10 + 20 + 30 + 7))
        next(r for r in plan.rows if r.path == "extra").action = "skip"
        self.assertEqual(planned_bytes(plan, recovery=False), 2 * (10 + 20))


if __name__ == "__main__":
    unittest.main()
