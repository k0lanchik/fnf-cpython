"""Stage-specific Python script, discovered for stage mainStage."""

import fnf


def on_create():
    fnf.log(f"SMOKE_STAGE_CREATE file={__file__}")
