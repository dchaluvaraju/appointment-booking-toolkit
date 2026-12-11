import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

from booking import BookingError, Calendar


class BookingTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.config = json.loads(Path("schedule.json").read_text())
        self.path = Path(folder.name) / "bookings.sqlite"
        self.now = datetime(2026, 12, 11, 8, tzinfo=UTC)
        self.calendar = Calendar(self.path, self.config, lambda: self.now)
        self.slot = self.calendar.availability()[0]

    def test_retries_owner_restart_and_cancel(self):
        review = self.calendar.review("first", self.slot, "Example")
        booking = self.calendar.confirm("first", review["id"])
        self.assertEqual(self.calendar.confirm("first", review["id"]), booking)
        rebuilt = Calendar(self.path, self.config, lambda: self.now)
        self.assertEqual(rebuilt.mine("first"), [booking])
        self.assertEqual(rebuilt.mine("another"), [])
        with self.assertRaises(BookingError):
            rebuilt.cancel("another", booking["id"])
        rebuilt.cancel("first", booking["id"])
        self.assertIn(self.slot, rebuilt.availability())
        with self.assertRaises(BookingError):
            rebuilt.confirm("first", review["id"])

    def test_two_confirmations_for_the_same_slot(self):
        owners = ["one", "two"]
        reviews = [self.calendar.review(owner, self.slot, "Example") for owner in owners]

        def confirm(index):
            try:
                self.calendar.confirm(owners[index], reviews[index]["id"])
                return 200
            except BookingError as error:
                return error.status

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(confirm, [0, 1])), [200, 409])

    def test_expired_review_and_cross_session(self):
        review = self.calendar.review("first", self.slot, "Example")
        with self.assertRaises(BookingError):
            self.calendar.confirm("other", review["id"])
        self.now += timedelta(minutes=5)
        with self.assertRaises(BookingError):
            self.calendar.confirm("first", review["id"])

    def test_daylight_saving_transitions(self):
        self.config.update(horizon=1, weekly_hours={"Sunday": ["01:00", "03:00"]})
        cal = Calendar(self.path, self.config, lambda: self.now)
        self.now = datetime(2026, 3, 29, 0, tzinfo=UTC)
        self.assertEqual(cal.availability(), ["2026-03-29T01:00:00Z", "2026-03-29T01:30:00Z"])
        self.now = datetime(2026, 10, 24, 23, tzinfo=UTC)
        self.assertEqual(cal.availability(), [
            "2026-10-25T00:00:00Z", "2026-10-25T01:00:00Z", "2026-10-25T01:30:00Z",
            "2026-10-25T02:00:00Z", "2026-10-25T02:30:00Z",
        ])
