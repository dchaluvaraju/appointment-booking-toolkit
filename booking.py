"""Single-calendar scheduler with session-scoped booking management."""

import re
import secrets
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


class BookingError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class Calendar:
    def __init__(self, path, config, now=lambda: datetime.now(UTC)):
        self.path, self.now = path, now
        self.service = config["service"]
        self.duration = config["duration"]
        self.horizon = config["horizon"]
        self.zone = ZoneInfo(config["timezone"])
        if not isinstance(self.service, str) or not self.service.strip():
            raise ValueError("Service name is required.")
        if type(self.duration) is not int or not 1 <= self.duration <= 720:
            raise ValueError("Duration must be between 1 and 720 minutes.")
        if type(self.horizon) is not int or not 1 <= self.horizon <= 90:
            raise ValueError("Horizon must be between 1 and 90 days.")
        self.hours = {}
        for day, window in config["weekly_hours"].items():
            if day not in DAYS or len(window) != 2 or any(
                not re.fullmatch(r"\d{2}:\d{2}", value) for value in window
            ):
                raise ValueError("Use weekday names and a start/end time in HH:MM format.")
            start, end = map(time.fromisoformat, window)
            if start >= end:
                raise ValueError("Each workday must end after it starts.")
            self.hours[day] = start, end
        with closing(self.connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS reviews (
                    id TEXT PRIMARY KEY, owner TEXT NOT NULL UNIQUE,
                    slot TEXT NOT NULL, name TEXT NOT NULL, expires REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS bookings (
                    id TEXT PRIMARY KEY, owner TEXT NOT NULL, slot TEXT NOT NULL,
                    name TEXT, status TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS booking_owner ON bookings(owner);
                CREATE UNIQUE INDEX IF NOT EXISTS active_slot
                    ON bookings(slot) WHERE status = 'confirmed';
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        return db

    def slots(self, now):
        # Generate on the UTC timeline and require the entire slot to fit
        # the wall-clock window. Repeated times have distinct UTC identities.
        local_day = now.astimezone(self.zone).date()
        step = timedelta(minutes=self.duration)
        for offset in range(self.horizon):
            day = local_day + timedelta(days=offset)
            hours = self.hours.get(DAYS[day.weekday()])
            if not hours:
                continue
            current = datetime.combine(day, hours[0])
            limit = datetime.combine(day, hours[1])
            while current + step <= limit:
                instants = {current.replace(tzinfo=self.zone, fold=fold).astimezone(UTC) for fold in (0, 1)}
                for instant in sorted(instants):
                    if instant <= now or instant.astimezone(self.zone).replace(tzinfo=None) != current:
                        continue
                    # Skip slots that cross an offset change mid-appointment.
                    end = (instant + step).astimezone(self.zone).replace(tzinfo=None)
                    if end == current + step:
                        yield instant.isoformat().replace("+00:00", "Z")
                current += step

    def availability(self, date=None):
        if date is not None and (not isinstance(date, str) or not re.fullmatch(r"\d{4}-\d\d-\d\d", date)):
            raise BookingError("Use a date in YYYY-MM-DD format.")
        with closing(self.connect()) as db:
            taken = {row["slot"] for row in db.execute("SELECT slot FROM bookings WHERE status='confirmed'")}
        slots = sorted(set(self.slots(self.now())) - taken)
        if date is not None:
            slots = [slot for slot in slots if datetime.fromisoformat(slot).astimezone(self.zone).date().isoformat() == date]
        return slots

    def mine(self, owner):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute(
                "SELECT id, slot, name, status FROM bookings WHERE owner=? AND status='confirmed' ORDER BY slot", (owner,)
            )]

    def review(self, owner, slot, name):
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 60 or not name.strip().isprintable():
            raise BookingError("Enter a name of up to 60 characters.")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            now = self.now()
            if slot not in self.slots(now) or self.taken(db, slot):
                raise BookingError("That time is no longer available.", 409)
            db.execute("DELETE FROM reviews WHERE owner=? OR expires<=?", (owner, now.timestamp()))
            token = secrets.token_urlsafe(24)
            db.execute("INSERT INTO reviews VALUES(?,?,?,?,?)", (token, owner, slot, name.strip(), now.timestamp() + 300))
        return {"id": token, "slot": slot, "name": name.strip()}

    @staticmethod
    def taken(db, slot):
        return db.execute("SELECT 1 FROM bookings WHERE slot=? AND status='confirmed'", (slot,)).fetchone()

    def confirm(self, owner, token):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT id,slot,name,status FROM bookings WHERE id=? AND owner=?", (token, owner)).fetchone()
            if existing:
                if existing["status"] != "confirmed":
                    raise BookingError("This booking was cancelled. Select a new time.", 409)
                return dict(existing)
            now = self.now()
            row = db.execute("SELECT * FROM reviews WHERE id=? AND owner=? AND expires>?", (token, owner, now.timestamp())).fetchone()
            if not row:
                raise BookingError("Review expired or replaced. Select a time again.", 409)
            if row["slot"] not in self.slots(now) or self.taken(db, row["slot"]):
                raise BookingError("That time is no longer available.", 409)
            db.execute("INSERT INTO bookings VALUES(?,?,?,?,'confirmed')", (token, owner, row["slot"], row["name"]))
            db.execute("DELETE FROM reviews WHERE id=?", (token,))
            return dict(id=token, slot=row["slot"], name=row["name"], status="confirmed")

    def cancel(self, owner, booking_id):
        with closing(self.connect()) as db, db:
            result = db.execute("UPDATE bookings SET status='cancelled', name=NULL WHERE id=? AND owner=?", (booking_id, owner))
            if not result.rowcount:
                raise BookingError("Booking unavailable.", 404)
