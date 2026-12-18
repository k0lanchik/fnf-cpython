"""Intentionally failing script.

Raises on every beat so the bridge must print a traceback, keep the game
running, and disable only this script's `on_beat_hit` hook after 3 consecutive
errors with a warning.
"""

import fnf


_errors = 0


def on_create():
    fnf.warn(
        "SMOKE_BROKEN_READY: raising RuntimeError on every on_beat_hit; "
        "expect 3 tracebacks and then hook disable"
    )


def on_beat_hit(beat):
    global _errors
    _errors += 1
    raise RuntimeError(f"intentional smoke-test error #{_errors} on beat {beat}")


def on_destroy():
    fnf.log(f"SMOKE_BROKEN_DESTROY errors={_errors}")
