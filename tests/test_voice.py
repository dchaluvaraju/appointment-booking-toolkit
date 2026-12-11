import io
import json
import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from zoneinfo import ZoneInfo

from booking import BookingError
from voice import LiveVoice


class VoiceTest(unittest.TestCase):
    def setUp(self):
        self.calendar = SimpleNamespace(service="Demo", zone=ZoneInfo("UTC"), now=lambda: datetime.now(UTC))

    def test_creation_uses_only_lookup_and_review_tools(self):
        opener = Mock(return_value=io.BytesIO(b'{"transport":{"sdp":"v=0 answer"}}'))
        self.assertEqual(LiveVoice("fixture-token", opener).start(self.calendar, "v=0 offer"), {"sdp": "v=0 answer"})
        request = opener.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.openai.com/v1/live/sessions")
        tools = json.loads(request.data)["session"]["delegation"]["responses"]["tools"]
        self.assertEqual([tool["name"] for tool in tools], ["availability", "review"])

    def test_failure_keeps_manual_booking_available(self):
        with self.assertRaises(BookingError) as failure:
            LiveVoice("fixture-token", Mock(side_effect=OSError)).start(self.calendar, "v=0 offer")
        self.assertEqual(failure.exception.status, 503)
