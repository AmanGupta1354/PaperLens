"""Slows down password guessing and sign-up floods. Kept in memory, which is fine for the one backend process."""

import threading
import time
from collections import deque

from .errors import ApiError

MAX_KEYS = 20_000


class Throttle:
    """Allows `limit` tries per key within `seconds`."""

    def __init__(self, limit: int, seconds: int):
        self._limit = limit
        self._seconds = seconds
        self._tries: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def take(self, key: str) -> None:
        """Count a try, or raise when there were too many."""
        moment = time.monotonic()
        with self._lock:
            if len(self._tries) > MAX_KEYS:
                self._tries = {name: tries for name, tries in self._tries.items() if tries[-1] > moment - self._seconds}
            tries = self._tries.setdefault(key, deque())
            while tries and tries[0] <= moment - self._seconds:
                tries.popleft()
            if len(tries) < self._limit:
                tries.append(moment)
                return
            minutes = max(1, round((tries[0] + self._seconds - moment) / 60))
        wait = "a minute" if minutes == 1 else f"{minutes} minutes"
        raise ApiError(429, "too_many_tries", f"Too many tries. Wait {wait}, then try again.")

    def clear(self, key: str) -> None:
        with self._lock:
            self._tries.pop(key, None)


class Throttles:
    """One set per running app."""

    def __init__(self):
        quarter, hour = 15 * 60, 60 * 60
        # One person's own typing mistakes, then guessing from many places, then guessing many accounts.
        self.sign_in_here = Throttle(10, quarter)
        self.sign_in_email = Throttle(100, quarter)
        self.sign_in_address = Throttle(50, quarter)
        self.sign_up_address = Throttle(10, hour)
        self.mail_person = Throttle(3, hour)
        self.mail_address = Throttle(10, hour)
        self.link_address = Throttle(30, hour)
