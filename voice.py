"""Optional GPT-Live WebRTC bootstrap with a narrow tool allowlist."""
import json
import os
from urllib.request import Request, urlopen

from booking import BookingError


def tool(name, description, fields):
    return dict(type="function", name=name, description=description, strict=True, parameters={
        "type": "object",
        "properties": {field: {"type": "string", "description": text} for field, text in fields.items()},
        "required": list(fields),
        "additionalProperties": False,
    })


class LiveVoice:
    def __init__(self, key, opener=urlopen):
        self.key, self.opener = key, opener

    def start(self, calendar, sdp):
        if not isinstance(sdp, str) or not sdp.startswith("v=0") or len(sdp) > 32000:
            raise BookingError("Invalid WebRTC offer.")
        instructions = (
            f"You are the AI scheduling assistant for {calendar.service}. "
            f"Today is {calendar.now().astimezone(calendar.zone).date()} and the booking timezone is {calendar.zone.key}. "
            "Greet the caller and ask which date they prefer. Delegate scheduling to the configured tools. "
            "Use only returned times and identifiers. A prepared review requires confirmation on screen. "
            "Never say that a booking is confirmed. Ask only for a short guest name and scheduling preferences."
        )
        session = {
            "model": os.getenv("OPENAI_LIVE_MODEL", "gpt-live-1.1"),
            "instructions": instructions,
            "input": [{"type": "message", "role": "developer", "content": [
                {"type": "input_text", "text": "Greet the caller and ask what date works for them."}
            ]}],
            "delegation": {"type": "responses", "responses": {
                "model": os.getenv("OPENAI_DELEGATION_MODEL", "gpt-6-luna"),
                "instructions": instructions,
                "parallel_tool_calls": False,
                "tools": [
                    tool("availability", "Find slots on a local date.", {"date": "YYYY-MM-DD"}),
                    tool("review", "Prepare a booking review for on-screen confirmation.",
                         {"slot": "Exact slot identifier from availability", "name": "Short guest name"}),
                ],
            }},
        }
        payload = {"session": session, "transport": {"type": "webrtc", "sdp": sdp}}
        req = Request("https://api.openai.com/v1/live/sessions", json.dumps(payload).encode(), headers={
            "Authorization": "Bearer " + self.key, "Content-Type": "application/json",
        })
        try:
            with self.opener(req, timeout=20) as response:
                answer = json.load(response)["transport"]["sdp"]
            if not isinstance(answer, str) or not answer.startswith("v=0"):
                raise ValueError("invalid answer")
        except (OSError, KeyError, ValueError, TypeError):
            raise BookingError("Voice could not connect. Choose a time in the calendar.", 503) from None
        return {"sdp": answer}
