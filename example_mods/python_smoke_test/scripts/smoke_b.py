"""Second independent Python script module for the smoke test."""

import sys
import types

import fnf


def on_create():
    module = sys.modules[__name__]
    other_scripts = [
        name
        for name, candidate in sys.modules.items()
        if name.startswith("fnf_script_")
        and isinstance(candidate, types.ModuleType)
        and candidate is not module
    ]
    fnf.log(
        f"SMOKE_B_CREATE name={__name__} type={type(module).__name__}"
        f" is_main={__name__ == '__main__'}"
        f" cpython={sys.implementation.name == 'cpython'}"
        f" other_fnf_modules={len(other_scripts)}"
    )


def on_event(name, value):
    if name != "python_smoke_test":
        return
    if isinstance(value, dict):
        fnf.log(f"SMOKE_B_ON_EVENT answer={value.get('answer')}")
    else:
        fnf.warn(f"SMOKE_B_ON_EVENT unexpected value type={type(value).__name__}")


def on_destroy():
    fnf.log("SMOKE_B_DESTROY")
