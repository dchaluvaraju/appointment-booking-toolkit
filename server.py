"""Local HTTP entry point for the appointment booking template."""
import json
import os
import re
import secrets
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from booking import BookingError, Calendar
from voice import LiveVoice

ROOT = Path(__file__).resolve().parent
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css"), "/voice.js": ("voice.js", "text/javascript")}


def handler(calendar, origin, voice=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            # Avoid retaining request URLs, names, or audio metadata.
            pass

        def do_GET(self):
            asset = ASSETS.get(self.path)
            if not asset:
                return self.send_error(404)
            filename, content_type = asset
            self.reply(200, (ROOT / "static" / filename).read_bytes(), content_type)

        def reply(self, status, body, content_type, session=None):
            self.send_response(status)
            self.send_header("Content-Type", content_type + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; base-uri 'none'; frame-ancestors 'none'")
            if session:
                self.send_header("Set-Cookie", f"booking_session={session}; Path=/api/; HttpOnly; SameSite=Strict")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if self.headers.get("Origin") != origin:
                return self.send_error(403)
            if self.headers.get_content_type() != "application/json":
                return self.send_error(415)
            cookies = SimpleCookie()
            cookies.load(self.headers.get("Cookie", ""))
            cookie = cookies.get("booking_session")
            owner = cookie.value if cookie and re.fullmatch(r"[a-f0-9]{48}", cookie.value) else secrets.token_hex(24)
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 65536:
                    raise BookingError("Invalid request size.", 413)
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise BookingError("Expected a JSON object.")
                result, status = self.route(owner, body), 200
            except BookingError as exc:
                result, status = {"error": str(exc)}, exc.status
            except (ValueError, TypeError):
                result, status = {"error": "Invalid request."}, 400
            self.reply(status, json.dumps(result).encode(), "application/json", owner)

        def route(self, owner, body):
            if self.path == "/api/calendar":
                return dict(service=calendar.service, duration=calendar.duration, timezone=calendar.zone.key,
                            slots=calendar.availability(body.get("date")), bookings=calendar.mine(owner),
                            voice=bool(voice))
            if self.path == "/api/review":
                return calendar.review(owner, body.get("slot"), body.get("name"))
            if self.path == "/api/confirm":
                return calendar.confirm(owner, body.get("id"))
            if self.path == "/api/cancel":
                calendar.cancel(owner, body.get("id"))
                return {"cancelled": True}
            if self.path == "/api/voice":
                if voice is None:
                    raise BookingError("Voice is unavailable. Choose a time in the calendar.", 503)
                return voice.start(calendar, body.get("sdp"))
            raise BookingError("Unknown endpoint.", 404)

    return Handler


def main():
    config = json.loads(Path(os.getenv("BOOKING_CONFIG", ROOT / "schedule.json")).read_text())
    database = Path(os.getenv("BOOKING_DB", ROOT / "var/bookings.sqlite"))
    database.parent.mkdir(parents=True, exist_ok=True)
    port = int(os.getenv("PORT", "8000"))
    origin = f"http://127.0.0.1:{port}"
    key = os.getenv("OPENAI_API_KEY") if os.getenv("BOOKING_ENABLE_VOICE") == "1" else None
    voice = LiveVoice(key) if key else None
    with ThreadingHTTPServer(("127.0.0.1", port), handler(Calendar(database, config), origin, voice)) as server:
        print(f"Booking demo at {origin}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
