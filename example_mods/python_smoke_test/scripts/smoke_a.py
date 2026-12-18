"""Main Python smoke-test script.

Imports the standard library modules required by the bridge acceptance test,
verifies that the interpreter is real CPython, exercises the `fnf` module and
dispatches an event to every loaded script's `on_event` hook.
"""

import dataclasses
import json
import math
import random
import sys
import types

import fnf


@dataclasses.dataclass
class SmokeRecord:
    name: str
    beat: int = 0


_state = {"beats": 0}
_seen = {
    "update": False,
    "update_post": False,
    "step": False,
    "note_hit": 0,
    "note_miss": 0,
}
_REVISION = 2


def _module_info():
    module = sys.modules[__name__]
    return (
        f"name={__name__} type={type(module).__name__} "
        f"is_main={__name__ == '__main__'} "
        f"cpython={sys.implementation.name == 'cpython'}"
    )


def on_create():
    record = SmokeRecord("python_smoke_test")
    payload = json.loads('{"ok": true, "values": [1, 2, 3]}')
    root = int(math.sqrt(81))
    roll = random.randint(1, 6)
    fnf.log(
        "SMOKE_A_CREATE "
        + _module_info()
        + f" json_ok={payload['ok']} json_sum={sum(payload['values'])}"
        + f" math_root={root} random_roll={roll}"
        + f" dataclass={record.name}:{record.beat}"
    )
    fnf.log(f"SMOKE_A_REVISION rev={_REVISION}")
    if sys.implementation.name != "cpython":
        fnf.error("SMOKE_A_NOT_CPYTHON")

    song_position = fnf.get_song_position()
    bpm = fnf.get_bpm()
    step = fnf.get_step()
    beat = fnf.get_beat()
    score = fnf.get_score()
    health = fnf.get_health()
    fnf.log(
        f"SMOKE_A_API pos={song_position:.1f} bpm={bpm:.1f} step={step} beat={beat}"
        f" score={score:.1f} health={health:.2f}"
    )

    stage = fnf.get_property("currentChart.stage")
    zoom = fnf.get_property("currentCameraZoom")
    missing = fnf.get_property("thisPropertyDoesNotExist")
    status_health = fnf.set_property("health", health)
    status_zoom = fnf.set_property("currentCameraZoom", zoom if zoom is not None else 1.0)
    fnf.log(
        f"SMOKE_A_PROP stage={stage} zoom={zoom} missing={missing}"
        f" set_health={status_health} set_zoom={status_zoom}"
    )

    # These must be no-ops that keep the gameplay state unchanged.
    fnf.set_health(health)
    fnf.set_camera_zoom(float(zoom) if zoom is not None else 1.0)

    fnf.trigger_event(
        "python_smoke_test",
        {
            "answer": 42,
            "tags": ["cpython", "fnf"],
            "nested": {"ok": True},
        },
    )


def on_create_post():
    fnf.log("SMOKE_A_CREATE_POST " + _module_info())


def on_update(elapsed):
    # Called every frame while the game is running. Log only once so a long
    # session stays readable while still proving the hook is wired up.
    if not _seen["update"]:
        _seen["update"] = True
        fnf.log(f"SMOKE_A_UPDATE_ONCE elapsed={elapsed:.3f}")


def on_update_post(elapsed):
    if not _seen["update_post"]:
        _seen["update_post"] = True
        fnf.log("SMOKE_A_UPDATE_POST_ONCE")


def on_beat_hit(beat):
    _state["beats"] += 1
    count = _state["beats"]
    if count <= 4 or count % 16 == 0:
        fnf.log(f"SMOKE_A_BEAT beat={beat} count={count}")


def on_step_hit(step):
    if not _seen["step"]:
        _seen["step"] = True
        fnf.log(f"SMOKE_A_STEP_ONCE step={step}")


def _note_summary(note_data):
    if isinstance(note_data, dict):
        return (
            f"time={note_data.get('time')} data={note_data.get('data')} "
            f"length={note_data.get('length')} kind={note_data.get('kind')} "
            f"params={len(note_data.get('params') or [])}"
        )
    return f"type={type(note_data).__name__}"


def on_note_hit(note_data):
    _seen["note_hit"] += 1
    if _seen["note_hit"] <= 2:
        fnf.log(f"SMOKE_A_NOTE_HIT count={_seen['note_hit']} {_note_summary(note_data)}")


def on_note_miss(note_data):
    _seen["note_miss"] += 1
    if _seen["note_miss"] <= 3:
        fnf.log(f"SMOKE_A_NOTE_MISS count={_seen['note_miss']} {_note_summary(note_data)}")


def on_event(name, value):
    if name != "python_smoke_test":
        return
    ok = (
        isinstance(value, dict)
        and value.get("answer") == 42
        and value.get("tags") == ["cpython", "fnf"]
        and isinstance(value.get("nested"), dict)
        and value["nested"].get("ok") is True
    )
    fnf.log(f"SMOKE_A_ON_EVENT ok={ok} name={name}")
    if isinstance(value, dict):
        fnf.log(
            "SMOKE_A_EVENT_ROUNDTRIP "
            f"answer={value.get('answer')} tags={value.get('tags')} nested={value.get('nested')}"
        )


def on_destroy():
    fnf.log(
        f"SMOKE_A_DESTROY beats={_state['beats']} "
        f"hits={_seen['note_hit']} misses={_seen['note_miss']}"
    )
