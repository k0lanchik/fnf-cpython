#!/usr/bin/env python3
"""
Applies the real-time 8D audio engine patch to a cloned FNF v-slice tree.

Three pieces are patched:

1. The game gets a FlxBasic plugin that rotates the OpenAL listener around
   the Y axis every frame. Because every sound (music, UI, SFX, mod audio)
   goes through OpenAL, the whole mix orbits around the player's head.

2. Lime's NativeAudioSource is changed so stereo sources are spatialized by
   OpenAL instead of being sent directly to the output. OpenAL only pans
   sources it is allowed to spatialize, so this is what makes stereo music
   participate in the rotation. Optionally, a small global echo is attached
   to every source to add the "space" part of the 8D effect.

3. Lime's AudioManager writes an OpenAL Soft config file. Its stereo encoder
   is switched from basic panning to HRTF, which renders the rotation as
   binaural audio ("8D") instead of a plain left/right pan.

Usage:
    apply_8d_engine.py <fnf-dir> <rotation-hz> <reverb:true|false> <hrtf:true|false>
"""

from __future__ import annotations

import argparse
import pathlib
import re


def fail(message: str) -> None:
    raise SystemExit(f"apply_8d_engine.py: {message}")


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        fail(f"{label}: expected exactly one match, found {count}")
    return text.replace(old, new)


PLUGIN_MARKER = "FNF8D_8D_ENGINE"


def patch_game(fnf: pathlib.Path, rotation_hz: float) -> None:
    template = pathlib.Path(__file__).with_name("EightDPlugin.hx")
    if not template.is_file():
        fail(f"plugin template not found: {template}")

    plugin_src = template.read_text(encoding="utf-8")
    plugin_src = plugin_src.replace("__ROTATION_HZ__", f"{rotation_hz:.8f}")
    plugin_path = fnf / "source/funkin/util/plugins/EightDPlugin.hx"
    plugin_path.parent.mkdir(parents=True, exist_ok=True)
    plugin_path.write_text(plugin_src, encoding="utf-8")
    print(f"Wrote {plugin_path.relative_to(fnf)}")

    init_path = fnf / "source/funkin/InitState.hx"
    if not init_path.is_file():
        fail(f"InitState not found: {init_path}")

    init = init_path.read_text(encoding="utf-8")
    if "EightDPlugin.initialize" in init:
        print("InitState already hooks EightDPlugin")
        return

    anchor = "      funkin.util.plugins.WatchPlugin.initialize();\n"
    insert = anchor + "      funkin.util.plugins.EightDPlugin.initialize();\n"
    init = replace_once(init, anchor, insert, "InitState plugin hook")
    init_path.write_text(init, encoding="utf-8")
    print("Hooked EightDPlugin into InitState")


def patch_lime(fnf: pathlib.Path, reverb: bool) -> None:
    lime_path = (
        fnf
        / ".haxelib/lime/git/src/lime/_internal/backend/native/NativeAudioSource.hx"
    )
    if not lime_path.is_file():
        fail(f"Lime NativeAudioSource not found: {lime_path}")

    text = lime_path.read_text(encoding="utf-8")
    if PLUGIN_MARKER in text:
        print("Lime NativeAudioSource already patched")
        return

    text = replace_once(
        text,
        "import lime.media.openal.AL;\n"
        "import lime.media.openal.ALBuffer;\n"
        "import lime.media.openal.ALSource;\n",
        "import lime.media.openal.AL;\n"
        "import lime.media.openal.ALAuxiliaryEffectSlot;\n"
        "import lime.media.openal.ALBuffer;\n"
        "import lime.media.openal.ALEffect;\n"
        "import lime.media.openal.ALSource;\n",
        "Lime imports",
    )

    text = replace_once(
        text,
        "\tprivate static var hasDirectChannelsExt:Null<Bool>;\n"
        "\tprivate static var hasALSoftLatencyExt:Null<Bool>;\n",
        "\t/* FNF8D_8D_ENGINE */\n"
        "\tprivate static var hasSourceSpatializeExt:Null<Bool>;\n"
        "\tprivate static var hasALSoftLatencyExt:Null<Bool>;\n"
        "\n"
        "\t#if FNF8D_ECHO\n"
        "\tprivate static var echoInitialized:Bool = false;\n"
        "\tprivate static var echoEffect:ALEffect;\n"
        "\tprivate static var echoSlot:ALAuxiliaryEffectSlot;\n"
        "\n"
        "\tstatic function initEcho():Void\n"
        "\t{\n"
        "\t\tif (echoInitialized) return;\n"
        "\t\techoInitialized = true;\n"
        "\n"
        "\t\techoEffect = AL.createEffect();\n"
        "\t\tif (echoEffect == null) return;\n"
        "\n"
        "\t\tAL.effecti(echoEffect, AL.EFFECT_TYPE, AL.EFFECT_ECHO);\n"
        "\t\tAL.effectf(echoEffect, AL.ECHO_DELAY, 0.06);\n"
        "\t\tAL.effectf(echoEffect, AL.ECHO_LRDELAY, 0.08);\n"
        "\t\tAL.effectf(echoEffect, AL.ECHO_DAMPING, 0.5);\n"
        "\t\tAL.effectf(echoEffect, AL.ECHO_FEEDBACK, 0.12);\n"
        "\t\tAL.effectf(echoEffect, AL.ECHO_SPREAD, 0.6);\n"
        "\n"
        "\t\techoSlot = AL.createAux();\n"
        "\t\tif (echoSlot == null || !AL.isAux(echoSlot))\n"
        "\t\t{\n"
        "\t\t\tif (echoEffect != null) AL.deleteEffect(echoEffect);\n"
        "\t\t\techoEffect = null;\n"
        "\t\t\techoSlot = null;\n"
        "\t\t\treturn;\n"
        "\t\t}\n"
        "\n"
        "\t\tAL.auxi(echoSlot, AL.EFFECTSLOT_EFFECT, echoEffect);\n"
        "\t\tAL.auxf(echoSlot, AL.EFFECTSLOT_GAIN, 0.22);\n"
        "\t}\n"
        "\t#end\n",
        "Lime static fields",
    )

    text = replace_once(
        text,
        "\t\tif (hasDirectChannelsExt == null)\n"
        "\t\t{\n"
        "\t\t\thasDirectChannelsExt = AL.isExtensionPresent(\"AL_SOFT_direct_channels\")\n"
        "\t\t\t\t&& AL.isExtensionPresent(\"AL_SOFT_direct_channels_remix\");\n"
        "\t\t}\n",
        "\t\tif (hasSourceSpatializeExt == null)\n"
        "\t\t{\n"
        "\t\t\thasSourceSpatializeExt = AL.isExtensionPresent(\"AL_SOFT_source_spatialize\");\n"
        "\t\t}\n"
        "\n"
        "\t\t#if FNF8D_ECHO\n"
        "\t\tinitEcho();\n"
        "\t\t#end\n",
        "Lime extension detection",
    )

    text = replace_once(
        text,
        "\t\tif (hasDirectChannelsExt)\n"
        "\t\t{\n"
        "\t\t\tAL.sourcei(handle, AL.DIRECT_CHANNELS_SOFT, AL.REMIX_UNMATCHED_SOFT);\n"
        "\t\t}\n",
        "\t\t// 8D: spatialize stereo sources instead of bypassing OpenAL panning.\n"
        "\t\tif (hasSourceSpatializeExt)\n"
        "\t\t{\n"
        "\t\t\tAL.sourcei(handle, AL.SOURCE_SPATIALIZE_SOFT, 1);\n"
        "\t\t}\n"
        "\n"
        "\t\t// Apply the stored position (default is in front); the listener rotates around it.\n"
        "\t\tAL.source3f(handle, AL.POSITION, position.x, position.y, position.z);\n"
        "\n"
        "\t\t#if FNF8D_ECHO\n"
        "\t\tif (echoSlot != null)\n"
        "\t\t{\n"
        "\t\t\tAL.source3i(handle, AL.AUXILIARY_SEND_FILTER, echoSlot, 0, null);\n"
        "\t\t}\n"
        "\t\t#end\n",
        "Lime direct channels",
    )

    text = replace_once(
        text,
        "\t\tposition = new Vector4();\n",
        "\t\tposition = new Vector4(0, 0, -1, 0);\n",
        "Lime default position",
    )

    lime_path.write_text(text, encoding="utf-8")
    echo_state = "enabled" if reverb else "disabled"
    print(f"Patched {lime_path.relative_to(fnf)} (echo {echo_state})")


def patch_audio_config(fnf: pathlib.Path, hrtf: bool) -> None:
    audio_path = fnf / ".haxelib/lime/git/src/lime/media/AudioManager.hx"
    if not audio_path.is_file():
        fail(f"Lime AudioManager not found: {audio_path}")

    text = audio_path.read_text(encoding="utf-8")
    encoding = "hrtf" if hrtf else "basic"
    config_version = f"1.1-fnf8d-{encoding}"

    version_pattern = re.compile(r'(private static var AUDIO_CONFIG_VERSION:String = ")[^"]*(";)')
    text, version_count = version_pattern.subn(
        lambda match: match.group(1) + config_version + match.group(2),
        text,
        count=1,
    )
    if version_count != 1:
        fail("AudioManager config version: pattern not found")

    encoding_pattern = re.compile(r"alConfig\.push\('stereo-encoding=[^']*'\);")
    text, encoding_count = encoding_pattern.subn(
        f"alConfig.push('stereo-encoding={encoding}');",
        text,
        count=1,
    )
    if encoding_count != 1:
        fail("AudioManager stereo encoding: pattern not found")

    audio_path.write_text(text, encoding="utf-8")
    print(
        f"Patched {audio_path.relative_to(fnf)} "
        f"(stereo-encoding={encoding}, config={config_version})"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("fnf_dir", type=pathlib.Path)
    parser.add_argument("rotation_hz", type=float)
    parser.add_argument("reverb", choices=["true", "false"])
    parser.add_argument("hrtf", choices=["true", "false"])
    args = parser.parse_args()

    if not (0.01 <= args.rotation_hz <= 5.0):
        fail("rotation_hz must be between 0.01 and 5.0")

    fnf = args.fnf_dir.resolve()
    if not (fnf / "project.hxp").is_file():
        fail(f"not an FNF source tree: {fnf}")

    patch_game(fnf, args.rotation_hz)
    patch_lime(fnf, args.reverb == "true")
    patch_audio_config(fnf, args.hrtf == "true")


if __name__ == "__main__":
    main()
