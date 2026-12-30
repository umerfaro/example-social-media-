# Adapted under the MIT license in providers/LICENSE.
import time

MAX_AHEAD = 366 * 86400


def _when(at) -> float:
    """A time picked by hand on the schedule: a Unix time, now or later (a minute's slack for a slow click)."""
    try:
        t = float(at)
    except (TypeError, ValueError):
        raise ValueError("Pick a date and time for this post.")
    if t != t or t < time.time() - 60:
        raise ValueError("That time has already passed. Pick a time from now on.")
    if t > time.time() + MAX_AHEAD:
        raise ValueError("Posts can be planned up to a year ahead.")
    return max(t, time.time())
