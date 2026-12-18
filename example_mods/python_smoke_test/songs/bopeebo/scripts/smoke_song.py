"""Song-specific Python script, discovered only for songs/bopeebo."""

import fnf


def on_create():
    fnf.log(f"SMOKE_SONG_CREATE file={__file__}")


def on_song_start():
    fnf.log("SMOKE_SONG_START")


def on_song_end():
    fnf.log("SMOKE_SONG_END")


def on_destroy():
    fnf.log("SMOKE_SONG_DESTROY")
