# Appointment Booking Toolkit

Run a small configurable appointment calendar with a Python server, SQLite and
a dependency-free browser interface. The optional GPT-Live assistant reads
available slots and prepares a booking review. The visitor confirms in the
browser. The demo uses a fictional consultation service.

## Run it locally

With Python 3.11+ and IANA timezone data installed, run:

```sh
python3 server.py
```

Open <http://127.0.0.1:8000>. Pick a date and time, use a synthetic name such as
Demo Guest, and choose **Review booking**, then **Confirm booking**. Find the
appointment under **Your bookings**. Cancelling returns the slot to availability.
Bookings persist across server restarts while the browser session and database
are retained. Clearing the browser session removes access to its bookings.

Edit [schedule.json](schedule.json) and restart to change the service name,
duration in minutes, IANA time zone, opening window for each weekday, or number
of days to offer. One window per weekday and one appointment per slot are
supported. Use a new database when repurposing the template for a different
service. Set `PORT`, `BOOKING_CONFIG`, or `BOOKING_DB` to override the defaults.
Demo data defaults to the ignored `var/` directory. Use synthetic data throughout.

## Optional voice

With a GPT-Live-enabled OpenAI project, inject your API key into the server
environment as `OPENAI_API_KEY`, then run `BOOKING_ENABLE_VOICE=1 python3 server.py`.
The demo defaults to `gpt-live-1.1` and `gpt-6-luna`. Deployers can override
these with `OPENAI_LIVE_MODEL` and `OPENAI_DELEGATION_MODEL`. A compatible
browser on localhost with microphone access is required. Audio is sent to
OpenAI during voice sessions. The app stores appointment records in SQLite.
Current release verification covers mocked GPT-Live setup and tool delegation.
See the [GPT-Live API guide](https://developers.openai.com/api/docs/guides/live).

## Test and contribute

```sh
python3 -m unittest discover -s tests -v
node --test tests/*.test.mjs
```

File an issue with the steps to reproduce and a synthetic example, or open a
pull request with the relevant test. The built-in server binds to loopback and
is intended for local development. A hosted deployment handling real identities
needs production-grade authentication, hosting, retention, and provider review.

[MIT license](LICENSE)
