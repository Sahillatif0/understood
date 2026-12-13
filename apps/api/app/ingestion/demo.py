"""Two built-in snapshots for the local beta. No network or model is needed."""

from hashlib import sha256

from app.ingestion.models import IngestionError, Language, Snapshot, SourceFile

DEMO_KEY = "demo:booking-v1"
DEMO_NAME = "Booking rules demo"
DEMO_BEFORE = "demo-before"
DEMO_AFTER = "demo-after"
BOOKING_PATH = "src/booking.ts"

BOOKING_BEFORE = """// Bookings express time in whole minutes before an appointment.

export function bookingAllowed(minutesBefore: number): boolean {
  return minutesBefore >= 60;
}

export function validPartySize(size: number): boolean {
  return Number.isInteger(size) && size >= 1 && size <= 6;
}
"""
BOOKING_AFTER = """// Bookings express time in whole minutes before an appointment.

const bookingCutoffMinutes = 30;

export function bookingAllowed(minutesBefore: number): boolean {
  return minutesBefore >= bookingCutoffMinutes;
}

export function validPartySize(size: number): boolean {
  return Number.isInteger(size) && size >= 1 && size <= 6;
}
"""


def load_demo_snapshot(branch: str | None) -> Snapshot:
    if branch not in {DEMO_BEFORE, DEMO_AFTER}:
        raise IngestionError("This demo revision is unavailable.")
    text = BOOKING_BEFORE if branch == DEMO_BEFORE else BOOKING_AFTER
    fingerprint = sha256(text.encode()).hexdigest()
    return Snapshot(
        source_key=DEMO_KEY,
        name=DEMO_NAME,
        branch=branch,
        # Stable synthetic revision identity, not an external Git commit.
        commit_sha=fingerprint[:40],
        files=(SourceFile(BOOKING_PATH, Language.TYPESCRIPT, text, fingerprint),),
    )
