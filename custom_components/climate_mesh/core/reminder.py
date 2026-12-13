"""When to remind the user to air a room.

A reminder goes out when the air quality reaches the configured level,
ventilation would help (no window open, outside air not worse) and this has
lasted a few minutes. During quiet hours nobody is woken up. While the
condition persists, the reminder repeats at most once per interval; when
it clears, the next episode reminds again right away.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

SETTLE = timedelta(minutes=5)


@dataclass(slots=True)
class Reminder:
    interval: timedelta = timedelta(minutes=60)
    since: datetime | None = None
    last_sent: datetime | None = None

    def update(self, needed: bool, quiet_hours: bool, now: datetime) -> bool:
        """Feed the current condition; True means: send a reminder now."""
        if not needed:
            self.since = None
            self.last_sent = None
            return False
        if self.since is None:
            self.since = now
        if quiet_hours or now - self.since < SETTLE:
            return False
        if self.last_sent is not None and now - self.last_sent < self.interval:
            return False
        self.last_sent = now
        return True
