#!/usr/bin/env python3
"""
Applies the embedded CPython scripting bridge to a cloned FNF v-slice tree.

The patch is idempotent: every modified file carries a marker comment and is
skipped on subsequent runs.

Usage:
    apply_python_scripting.py <fnf-dir>
"""

from __future__ import annotations

import pathlib
import shutil
import sys

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
PYTHON_TEMPLATES = SCRIPT_DIR / "python"
BUILDER_ROOT = SCRIPT_DIR.parent
EXAMPLE_MOD_SOURCE = BUILDER_ROOT / "example_mods" / "python_smoke_test"

MARKER = "FNF8D_PYTHON_SCRIPTING"
PROJECT_MARKER = "FNF8D_PYTHON_SCRIPTING_BEGIN"


def fail(message: str) -> None:
    raise SystemExit(f"apply_python_scripting.py: {message}")


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        fail(f"{label}: expected exactly one match, found {count}")
    return text.replace(old, new)


def copy_python_templates(fnf: pathlib.Path) -> None:
    if not PYTHON_TEMPLATES.is_dir():
        fail(f"Python template directory not found: {PYTHON_TEMPLATES}")

    target = fnf / "source/funkin/modding/python"
    target.mkdir(parents=True, exist_ok=True)

    allowed_suffixes = {".hx", ".h", ".hpp", ".cpp", ".xml"}
    copied = 0
    for item in sorted(PYTHON_TEMPLATES.iterdir()):
        if not item.is_file() or item.suffix not in allowed_suffixes:
            continue
        destination = target / item.name
        data = item.read_bytes()
        if destination.is_file() and destination.read_bytes() == data:
            continue
        shutil.copy2(item, destination)
        copied += 1
        print(f"Copied {item.name} -> {destination.relative_to(fnf)}")

    if copied == 0:
        print(f"Python bridge templates are up to date in {target.relative_to(fnf)}")


def copy_android_java(fnf: pathlib.Path) -> None:
    source = PYTHON_TEMPLATES / "PythonAssetUtil.java"
    if not source.is_file():
        fail(f"Android Python helper not found: {source}")

    destination = fnf / "source/funkin/external/android/java/funkin/util/PythonAssetUtil.java"
    destination.parent.mkdir(parents=True, exist_ok=True)

    data = source.read_bytes()
    if destination.is_file() and destination.read_bytes() == data:
        print(f"{destination.relative_to(fnf)} is up to date")
        return

    shutil.copy2(source, destination)
    print(f"Copied {source.name} -> {destination.relative_to(fnf)}")


def copy_example_mod(fnf: pathlib.Path) -> None:
    if not EXAMPLE_MOD_SOURCE.is_dir():
        fail(f"Example mod template not found: {EXAMPLE_MOD_SOURCE}")

    destination = fnf / "example_mods" / "python_smoke_test"
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(EXAMPLE_MOD_SOURCE, destination)
    print(f"Copied example mod -> {destination.relative_to(fnf)}")

    gitignore = fnf / "example_mods" / ".gitignore"
    if gitignore.is_file():
        text = gitignore.read_text(encoding="utf-8")
        if "!python_smoke_test" not in text.splitlines():
            if text and not text.endswith("\n"):
                text += "\n"
            text += "!python_smoke_test\n"
            gitignore.write_text(text, encoding="utf-8")
            print(f"Updated {gitignore.relative_to(fnf)}")


def patch_project_hxp(fnf: pathlib.Path) -> None:
    path = fnf / "project.hxp"
    if not path.is_file():
        fail(f"project.hxp not found: {path}")

    text = path.read_text(encoding="utf-8")
    if PROJECT_MARKER in text:
        print("project.hxp already patched")
        return

    text = replace_once(
        text,
        "using StringTools;\nusing tools.AnsiUtil;\n",
        "using StringTools;\nusing tools.AnsiUtil;\n\n"
        "private typedef PythonScriptingConfig =\n"
        "{\n"
        "  var includeDir:String;\n"
        "  var libDir:String;\n"
        "  var libName:String;\n"
        "}\n",
        "project.hxp typedef",
    )

    text = replace_once(
        text,
        "    configureCompileDefines();\n    configureIncludeMacros();\n",
        "    configureCompileDefines();\n    configurePythonScripting();\n    configureIncludeMacros();\n",
        "project.hxp configure call",
    )

    text = replace_once(
        text,
        "    configureASTCTextures();\n    configureAssets();\n",
        "    configureASTCTextures();\n    configureAssets();\n    configurePythonAndroidAssets();\n",
        "project.hxp asset configure call",
    )

    include_anchor = (
        "  /**\n"
        "   * Set compilation flags which manage dead code elimination.\n"
        "   */\n"
        "  function configureIncludeMacros()\n"
    )

    python_function = """  // FNF8D_PYTHON_SCRIPTING_BEGIN
  /**
   * Configure the embedded CPython scripting bridge for C++ builds.
   * Can be disabled with -DNO_PYTHON_SCRIPTING.
   */
  function configurePythonScripting():Void
  {
    if (defines.exists("NO_PYTHON_SCRIPTING") || haxedefs.exists("NO_PYTHON_SCRIPTING"))
    {
      info("Python scripting disabled (-DNO_PYTHON_SCRIPTING).");
      return;
    }

    if (!isCPP())
    {
      info("Python scripting is only available on the C++ target; skipping.");
      return;
    }

    if (isAndroid())
    {
      configurePythonScriptingAndroid();
      return;
    }

    var includeDir:Null<String> = readPythonEnv(["FNF_PYTHON_INCLUDE_DIR", "PYTHON_INCLUDE_DIR"]);
    var libDir:Null<String> = readPythonEnv(["FNF_PYTHON_LIB_DIR", "PYTHON_LIB_DIR"]);
    var libName:Null<String> = readPythonEnv(["FNF_PYTHON_LIB_NAME", "PYTHON_LIB_NAME"]);

    if (includeDir == null || libDir == null || libName == null)
    {
      var detected:Null<PythonScriptingConfig> = detectPythonConfig();
      if (detected != null)
      {
        if (includeDir == null) includeDir = detected.includeDir;
        if (libDir == null) libDir = detected.libDir;
        if (libName == null) libName = detected.libName;
      }
    }

    if (includeDir == null || includeDir == "" || libDir == null || libDir == "" || libName == null || libName == "")
    {
      error("Python scripting requires CPython development headers and library. Install python3-dev, set FNF_PYTHON_INCLUDE_DIR / FNF_PYTHON_LIB_DIR / FNF_PYTHON_LIB_NAME, or build with -DNO_PYTHON_SCRIPTING.");
      return;
    }

    if (!FileSystem.exists(includeDir + "/Python.h"))
    {
      error('Python.h was not found in "${includeDir}". Set FNF_PYTHON_INCLUDE_DIR or build with -DNO_PYTHON_SCRIPTING.');
      return;
    }

    var shimDir:String = FileSystem.fullPath("source/funkin/modding/python");
    if (!FileSystem.exists(shimDir + "/Build.xml") || !FileSystem.exists(shimDir + "/fnf_python_bridge.cpp"))
    {
      error('Python bridge files were not found in "${shimDir}". Run scripts/apply_python_scripting.py before building or build with -DNO_PYTHON_SCRIPTING.');
      return;
    }

    setHaxedef("python_scripting");
    setenv("FNF_PYTHON_INCLUDE_DIR", includeDir);
    setenv("FNF_PYTHON_LIB_DIR", libDir);
    setenv("FNF_PYTHON_LIB_NAME", libName);
    setenv("FNF_PYTHON_SHIM_DIR", shimDir);

    info('Python scripting enabled (CPython headers: ${includeDir}, linker: -L${libDir} -l${libName}).');
  }

  /**
   * Configure the embedded CPython runtime for an Android cross build.
   * Expects the CPython libraries and headers to be staged by the workflow.
   */
  function configurePythonScriptingAndroid():Void
  {
    var libNameValue:Null<String> = readPythonEnv(["FNF_PYTHON_LIB_NAME"]);
    var stdlibZipValue:Null<String> = readPythonEnv(["FNF_PYTHON_STDLIB_ZIP"]);
    var ndllDirValue:Null<String> = readPythonEnv(["FNF_PYTHON_ANDROID_NDLL_DIR"]);
    var includeDirArm64Value:Null<String> = readPythonEnv(["FNF_PYTHON_INCLUDE_DIR_ARM64"]);
    var libDirArm64Value:Null<String> = readPythonEnv(["FNF_PYTHON_LIB_DIR_ARM64"]);
    var includeArmv7:Bool = !EXCLUDE_ARMV7.isEnabled(this);
    var includeDirArmv7:String = "";
    var libDirArmv7:String = "";

    if (libNameValue == null || libNameValue == "" || stdlibZipValue == null || stdlibZipValue == "" || ndllDirValue == null || ndllDirValue == "")
    {
      error("Android Python scripting requires FNF_PYTHON_LIB_NAME, FNF_PYTHON_STDLIB_ZIP and FNF_PYTHON_ANDROID_NDLL_DIR, or build with -DNO_PYTHON_SCRIPTING.");
      return;
    }
    var libName:String = libNameValue;
    var stdlibZip:String = stdlibZipValue;
    var ndllDir:String = ndllDirValue;

    var shimDir:String = FileSystem.fullPath("source/funkin/modding/python");
    if (!FileSystem.exists(shimDir + "/Build.xml") || !FileSystem.exists(shimDir + "/fnf_python_bridge.cpp"))
    {
      error('Python bridge files were not found in "${shimDir}". Run scripts/apply_python_scripting.py before building or build with -DNO_PYTHON_SCRIPTING.');
      return;
    }

    if (!FileSystem.exists(stdlibZip))
    {
      error('Android Python stdlib archive was not found at "${stdlibZip}". Set FNF_PYTHON_STDLIB_ZIP.');
      return;
    }

    if (includeDirArm64Value == null || includeDirArm64Value == "" || libDirArm64Value == null || libDirArm64Value == "")
    {
      error("Android Python scripting requires FNF_PYTHON_INCLUDE_DIR_ARM64 and FNF_PYTHON_LIB_DIR_ARM64.");
      return;
    }
    var includeDirArm64:String = includeDirArm64Value;
    var libDirArm64:String = libDirArm64Value;
    if (!validatePythonAndroidAbi("ARM64", includeDirArm64, libDirArm64, libName, ndllDir, "-64.so"))
    {
      return;
    }

    if (includeArmv7)
    {
      var includeDirArmv7Value:Null<String> = readPythonEnv(["FNF_PYTHON_INCLUDE_DIR_ARMV7"]);
      var libDirArmv7Value:Null<String> = readPythonEnv(["FNF_PYTHON_LIB_DIR_ARMV7"]);
      if (includeDirArmv7Value == null || includeDirArmv7Value == "" || libDirArmv7Value == null || libDirArmv7Value == "")
      {
        error("Android Python scripting requires FNF_PYTHON_INCLUDE_DIR_ARMV7 and FNF_PYTHON_LIB_DIR_ARMV7 when building armeabi-v7a (or pass -DEXCLUDE_ARMV7).");
        return;
      }
      includeDirArmv7 = includeDirArmv7Value;
      libDirArmv7 = libDirArmv7Value;
      if (!validatePythonAndroidAbi("ARMV7", includeDirArmv7, libDirArmv7, libName, ndllDir, "-v7.so"))
      {
        return;
      }
    }

    setHaxedef("python_scripting");
    setenv("FNF_PYTHON_LIB_NAME", libName);
    setenv("FNF_PYTHON_STDLIB_ZIP", stdlibZip);
    setenv("FNF_PYTHON_ANDROID_NDLL_DIR", ndllDir);
    setenv("FNF_PYTHON_SHIM_DIR", shimDir);
    setenv("FNF_PYTHON_INCLUDE_DIR_ARM64", includeDirArm64);
    setenv("FNF_PYTHON_LIB_DIR_ARM64", libDirArm64);
    if (includeArmv7)
    {
      setenv("FNF_PYTHON_INCLUDE_DIR_ARMV7", includeDirArmv7);
      setenv("FNF_PYTHON_LIB_DIR_ARMV7", libDirArmv7);
    }

    @:nullSafety(Off)
    {
      var ndllNames:Array<String> = [libName, "crypto_python", "ssl_python", "sqlite3_python"];
      for (ndllName in ndllNames)
      {
        var ndll = new NDLL(ndllName, null, null, false);
        ndll.extensionPath = ndllDir;
        ndlls.push(ndll);
      }
    }

    info('Python scripting enabled for Android (ABIs: ${includeArmv7 ? "arm64-v8a + armeabi-v7a" : "arm64-v8a"}, stdlib: ${stdlibZip}).');
  }

  function validatePythonAndroidAbi(abiLabel:String, includeDir:String, libDir:String, libName:String, ndllDir:String, suffix:String):Bool
  {
    if (!FileSystem.exists(includeDir + "/Python.h"))
    {
      error('Python.h was not found in "${includeDir}" for ${abiLabel}.');
      return false;
    }
    if (!FileSystem.exists(libDir + "/lib" + libName + ".so"))
    {
      error('lib${libName}.so was not found in "${libDir}" for ${abiLabel}.');
      return false;
    }
    var requiredNdlls:Array<String> = [libName, "crypto_python", "ssl_python", "sqlite3_python"];
    for (ndllName in requiredNdlls)
    {
      var ndllPath = ndllDir + "/lib/Android/lib" + ndllName + suffix;
      if (!FileSystem.exists(ndllPath))
      {
        error('Android Python runtime library was not found at "${ndllPath}".');
        return false;
      }
    }
    return true;
  }

  /**
   * Add the CPython stdlib archive as an Android APK asset.
   * Called after configureAssets() so the asset is not overwritten by clearAssets().
   */
  function configurePythonAndroidAssets():Void
  {
    if (!isAndroid() || !isPythonScriptingEnabled()) return;

    var stdlibZip:Null<String> = readPythonEnv(["FNF_PYTHON_STDLIB_ZIP"]);
    if (stdlibZip == null || stdlibZip == "")
    {
      error("Android Python scripting requires FNF_PYTHON_STDLIB_ZIP.");
      return;
    }
    if (!FileSystem.exists(stdlibZip))
    {
      error('Android Python stdlib archive was not found at "${stdlibZip}".');
      return;
    }

    addAsset(stdlibZip, "python3.13.zip", "default", false);
    info('Bundled CPython stdlib asset: ${stdlibZip}');
  }

  /**
   * Check whether the embedded Python bridge should be compiled into this build.
   */
  function isPythonScriptingEnabled():Bool
  {
    if (defines.exists("NO_PYTHON_SCRIPTING") || haxedefs.exists("NO_PYTHON_SCRIPTING")) return false;
    return haxedefs.exists("python_scripting") || defines.exists("python_scripting");
  }

  static function readPythonEnv(names:Array<String>):Null<String>
  {
    for (name in names)
    {
      var value:Null<String> = Sys.getEnv(name);
      if ((value == null || value == "") && Sys.environment().exists(name))
      {
        value = Sys.environment().get(name);
      }
      if (value != null && value != "")
      {
        return value;
      }
    }
    return null;
  }

  static function detectPythonConfig():Null<PythonScriptingConfig>
  {
    var candidates:Array<String> = [];
    var explicit:Null<String> = Sys.getEnv("FNF_PYTHON_CONFIG");
    if (explicit == null || explicit == "") explicit = Sys.getEnv("PYTHON_CONFIG");
    if (explicit != null && explicit != "") candidates.push(explicit);

    if (FileSystem.exists("/usr/bin/python3-config"))
    {
      candidates.push("/usr/bin/python3-config");
    }

    // Prefer system versioned python3.X-config over whatever `python3-config`
    // resolves to in PATH (e.g. Termux's config inside a proot Ubuntu rootfs).
    if (FileSystem.exists("/usr/bin"))
    {
      var versioned:Array<String> = [];
      for (name in FileSystem.readDirectory("/usr/bin"))
      {
        if (name.startsWith("python3.") && name.endsWith("-config"))
        {
          versioned.push("/usr/bin/" + name);
        }
      }
      versioned.sort(function(a, b) return a > b ? -1 : (a < b ? 1 : 0));
      for (path in versioned)
      {
        if (candidates.indexOf(path) < 0) candidates.push(path);
      }
    }

    candidates.push("python3-config");

    for (candidate in candidates)
    {
      var includes:Null<String> = runPythonConfig(candidate, ["--includes"]);
      if (includes == null) continue;

      var includeDir:Null<String> = null;
      for (token in splitTokens(includes))
      {
        if (token.startsWith("-I") && token.length > 2)
        {
          var dir:String = normalizeSlashes(token.substr(2));
          if (FileSystem.exists(dir + "/Python.h"))
          {
            includeDir = dir;
            break;
          }
        }
      }
      if (includeDir == null) continue;

      var ldflags:Null<String> = runPythonConfig(candidate, ["--ldflags", "--embed"]);
      if (ldflags == null) ldflags = runPythonConfig(candidate, ["--ldflags"]);
      if (ldflags == null) continue;

      var libName:Null<String> = null;
      var libDirs:Array<String> = [];
      for (token in splitTokens(ldflags))
      {
        if (token.startsWith("-l") && token.toLowerCase().indexOf("python") >= 0)
        {
          libName = token.substr(2);
        }
        else if (token.startsWith("-L") && token.length > 2)
        {
          libDirs.push(normalizeSlashes(token.substr(2)));
        }
      }
      if (libName == null) continue;

      var libDir:Null<String> = null;
      for (dir in libDirs)
      {
        if (FileSystem.exists(dir + "/lib" + libName + ".so")
          || FileSystem.exists(dir + "/lib" + libName + ".a")
          || FileSystem.exists(dir + "/lib" + libName + ".dylib"))
        {
          libDir = dir;
          break;
        }
      }
      if (libDir == null && libDirs.length > 0) libDir = libDirs[0];
      if (libDir == null)
      {
        // Some distros print only -lpython3.X from python3-config; look in the
        // usual multiarch/system library directories.
        var commonLibDirs:Array<String> = [
          "/usr/lib/x86_64-linux-gnu",
          "/usr/lib/aarch64-linux-gnu",
          "/usr/lib/arm-linux-gnueabihf",
          "/usr/lib64",
          "/usr/lib",
          "/usr/local/lib"
        ];
        for (dir in commonLibDirs)
        {
          if (FileSystem.exists(dir + "/lib" + libName + ".so")
            || FileSystem.exists(dir + "/lib" + libName + ".a")
            || FileSystem.exists(dir + "/lib" + libName + ".dylib"))
          {
            libDir = dir;
            break;
          }
        }
      }
      if (libDir == null) continue;

      return {includeDir: includeDir, libDir: libDir, libName: libName};
    }
    return null;
  }

  static function runPythonConfig(program:String, args:Array<String>):Null<String>
  {
    try
    {
      var process = new sys.io.Process(program, args);
      var output = process.stdout.readAll().toString();
      var exitCode = process.exitCode();
      process.close();
      if (exitCode != 0) return null;
      return output;
    }
    catch (e:Dynamic)
    {
      return null;
    }
  }

  static function splitTokens(value:String):Array<String>
  {
    var result:Array<String> = [];
    var normalized = value.split("\\r").join(" ").split("\\n").join(" ").split("\\t").join(" ");
    for (token in normalized.split(" "))
    {
      if (token != "") result.push(token);
    }
    return result;
  }

  static function normalizeSlashes(path:String):String
  {
    return path.split("\\\\").join("/");
  }
  // FNF8D_PYTHON_SCRIPTING_END

"""

    text = replace_once(
        text,
        include_anchor,
        python_function + include_anchor,
        "project.hxp python function",
    )

    old_include = (
        "    addHaxeMacro(\"include('funkin', true, ['funkin.mobile.*', 'funkin.ui.debug.anim.*', 'funkin.ui.debug.charting.*', "
        "'funkin.ui.debug.stage.*', 'funkin.ui.debug.stageeditor.*', 'funkin.ui.haxeui.*'])\");\n"
    )
    new_include = (
        "    // FNF8D_PYTHON_SCRIPTING_BEGIN\n"
        "    var pythonExcludes:String = isPythonScriptingEnabled() ? '' : \", 'funkin.modding.python.*'\";\n"
        "    addHaxeMacro(\"include('funkin', true, ['funkin.mobile.*', 'funkin.ui.debug.anim.*', 'funkin.ui.debug.charting.*', "
        "'funkin.ui.debug.stage.*', 'funkin.ui.debug.stageeditor.*', 'funkin.ui.haxeui.*'\" + pythonExcludes + \"])\");\n"
        "    // FNF8D_PYTHON_SCRIPTING_END\n"
    )
    text = replace_once(text, old_include, new_include, "project.hxp include macro")

    path.write_text(text, encoding="utf-8")
    print("Patched project.hxp (CPython discovery, env vars, include guard)")


def patch_init_state(fnf: pathlib.Path) -> None:
    path = fnf / "source/funkin/InitState.hx"
    if not path.is_file():
        fail(f"InitState.hx not found: {path}")

    text = path.read_text(encoding="utf-8")
    if MARKER in text:
        print("InitState.hx already patched")
        return

    old = (
        "    ModuleHandler.callOnCreate();\n"
        "\n"
        "    funkin.input.Cursor.hide();\n"
    )
    new = (
        "    ModuleHandler.callOnCreate();\n"
        "\n"
        "    #if python_scripting\n"
        "    // FNF8D_PYTHON_SCRIPTING\n"
        "    funkin.modding.python.PythonScriptManager.init();\n"
        "    #end\n"
        "\n"
        "    funkin.input.Cursor.hide();\n"
    )
    text = replace_once(text, old, new, "InitState.hx init hook")

    # Upstream's `-DSONG=<id>` debug branch passes `Null<String>` values to
    # `startSong(songId:String, difficultyId:String)` and fails Haxe null-safety.
    # Keep the debug auto-start path usable for headless tests.
    old_song = "    startSong(defineSong(), defineDifficulty());\n"
    if old_song in text:
        text = text.replace(
            old_song,
            "    startSong(defineSong() ?? 'bopeebo', defineDifficulty() ?? 'normal');\n",
            1,
        )

    path.write_text(text, encoding="utf-8")
    print("Patched InitState.hx (PythonScriptManager.init)")


def patch_main(fnf: pathlib.Path) -> None:
    path = fnf / "source/Main.hx"
    if not path.is_file():
        fail(f"Main.hx not found: {path}")

    text = path.read_text(encoding="utf-8")
    if MARKER in text:
        print("Main.hx already patched")
        return

    old = (
        "    #if (!html5 && !mobile)\n"
        "    // Force-kill the game to prevent background processing.\n"
    )
    new = (
        "    // FNF8D_PYTHON_SCRIPTING_BEGIN\n"
        "    #if android\n"
        "    #if python_scripting\n"
        "    openfl.Lib.application.onExit.add((_) ->\n"
        "    {\n"
        "      funkin.modding.python.PythonScriptManager.shutdown();\n"
        "    }, 100);\n"
        "    #end\n"
        "    #end\n"
        "\n"
        "    #if (!html5 && !mobile)\n"
        "    // FNF8D_PYTHON_SCRIPTING\n"
        "    #if python_scripting\n"
        "    openfl.Lib.application.onExit.add((_) ->\n"
        "    {\n"
        "      funkin.modding.python.PythonScriptManager.shutdown();\n"
        "    }, 100);\n"
        "    #end\n"
        "    // FNF8D_PYTHON_SCRIPTING_END\n"
        "\n"
        "    // Force-kill the game to prevent background processing.\n"
    )
    text = replace_once(text, old, new, "Main.hx shutdown hook")
    path.write_text(text, encoding="utf-8")
    print("Patched Main.hx (PythonScriptManager.shutdown on exit)")


def patch_play_state(fnf: pathlib.Path) -> None:
    path = fnf / "source/funkin/play/PlayState.hx"
    if not path.is_file():
        fail(f"PlayState.hx not found: {path}")

    text = path.read_text(encoding="utf-8")
    if MARKER in text:
        print("PlayState.hx already patched")
        return

    text = replace_once(
        text,
        "    initialized = true;\n"
        "\n"
        "    // This step ensures z-indexes are applied properly,\n"
        "    // and it's important to call it last so all elements get affected.\n"
        "    refresh();\n",
        "    initialized = true;\n"
        "\n"
        "    // This step ensures z-indexes are applied properly,\n"
        "    // and it's important to call it last so all elements get affected.\n"
        "    refresh();\n"
        "\n"
        "    #if python_scripting\n"
        "    // FNF8D_PYTHON_SCRIPTING\n"
        "    funkin.modding.python.PythonScriptManager.loadForPlayState();\n"
        "    #end\n",
        "PlayState.hx create hook",
    )

    text = replace_once(
        text,
        "  override public function update(elapsed:Float):Void\n"
        "  {\n"
        "    if (criticalFailure) return;\n"
        "\n"
        "    super.update(elapsed);\n",
        "  override public function update(elapsed:Float):Void\n"
        "  {\n"
        "    if (criticalFailure) return;\n"
        "\n"
        "    super.update(elapsed);\n"
        "\n"
        "    #if python_scripting\n"
        "    funkin.modding.python.PythonScriptManager.onUpdate(elapsed);\n"
        "    #end\n",
        "PlayState.hx update hook",
    )

    text = replace_once(
        text,
        "    justUnpaused = false;\n"
        "    #if !mobile\n"
        "    if (Preferences.autoPause) FlxG.autoPause = !mayPauseGame;\n"
        "    #end\n"
        "  }\n",
        "    justUnpaused = false;\n"
        "    #if !mobile\n"
        "    if (Preferences.autoPause) FlxG.autoPause = !mayPauseGame;\n"
        "    #end\n"
        "\n"
        "    #if python_scripting\n"
        "    funkin.modding.python.PythonScriptManager.onUpdatePost(elapsed);\n"
        "    #end\n"
        "  }\n",
        "PlayState.hx update post hook",
    )

    text = replace_once(
        text,
        "    if (needsReset)\n"
        "    {\n"
        "      if (!assertChartExists()) return;\n"
        "\n"
        "      prevScrollTargets = [];\n",
        "    if (needsReset)\n"
        "    {\n"
        "      if (!assertChartExists()) return;\n"
        "\n"
        "      #if python_scripting\n"
        "      funkin.modding.python.PythonScriptManager.reloadForPlayState();\n"
        "      #end\n"
        "\n"
        "      prevScrollTargets = [];\n",
        "PlayState.hx restart hot-reload hook",
    )

    text = replace_once(
        text,
        "    // super.dispatchEvent(event) dispatches event to module scripts.\n"
        "    super.dispatchEvent(event);\n"
        "    // Dispatch event to song script.\n",
        "    // super.dispatchEvent(event) dispatches event to module scripts.\n"
        "    super.dispatchEvent(event);\n"
        "    #if python_scripting\n"
        "    funkin.modding.python.PythonScriptManager.onScriptEvent(event);\n"
        "    #end\n"
        "    // Dispatch event to song script.\n",
        "PlayState.hx dispatchEvent hook",
    )

    text = replace_once(
        text,
        "    dispatchEvent(new ScriptEvent(SONG_START));\n",
        "    dispatchEvent(new ScriptEvent(SONG_START));\n"
        "\n"
        "    #if python_scripting\n"
        "    funkin.modding.python.PythonScriptManager.onSongStart();\n"
        "    #end\n",
        "PlayState.hx song start hook",
    )

    text = replace_once(
        text,
        "    // Check if any events want to prevent the song from ending.\n"
        "    var event = new ScriptEvent(SONG_END, true);\n"
        "    dispatchEvent(event);\n"
        "    if (event.eventCanceled) return;\n"
        "\n"
        "    deathCounter = 0;\n",
        "    // Check if any events want to prevent the song from ending.\n"
        "    var event = new ScriptEvent(SONG_END, true);\n"
        "    dispatchEvent(event);\n"
        "    if (event.eventCanceled) return;\n"
        "\n"
        "    #if python_scripting\n"
        "    funkin.modding.python.PythonScriptManager.onSongEnd();\n"
        "    #end\n"
        "\n"
        "    deathCounter = 0;\n",
        "PlayState.hx song end hook",
    )

    text = replace_once(
        text,
        "    // Try to call hold note haptics each step hit. Works if atleast one note status is NoteStatus.isHoldNotePressed.\n"
        "    playerStrumline.noteVibrations.tryHoldNoteVibration();\n"
        "\n"
        "    return true;\n"
        "  }\n"
        "\n"
        "  override function beatHit():Bool\n",
        "    // Try to call hold note haptics each step hit. Works if atleast one note status is NoteStatus.isHoldNotePressed.\n"
        "    playerStrumline.noteVibrations.tryHoldNoteVibration();\n"
        "\n"
        "    #if python_scripting\n"
        "    funkin.modding.python.PythonScriptManager.onStepHit(Std.int(Conductor.instance.currentStep));\n"
        "    #end\n"
        "\n"
        "    return true;\n"
        "  }\n"
        "\n"
        "  override function beatHit():Bool\n",
        "PlayState.hx stepHit hook",
    )

    text = replace_once(
        text,
        "    if (playerStrumline != null) playerStrumline.onBeatHit();\n"
        "    if (opponentStrumline != null) opponentStrumline.onBeatHit();\n"
        "\n"
        "    return true;\n"
        "  }\n",
        "    if (playerStrumline != null) playerStrumline.onBeatHit();\n"
        "    if (opponentStrumline != null) opponentStrumline.onBeatHit();\n"
        "\n"
        "    #if python_scripting\n"
        "    funkin.modding.python.PythonScriptManager.onBeatHit(Std.int(Conductor.instance.currentBeat));\n"
        "    #end\n"
        "\n"
        "    return true;\n"
        "  }\n",
        "PlayState.hx beatHit hook",
    )

    text = replace_once(
        text,
        "  function performCleanup():Void\n"
        "  {\n"
        "    // If the camera is being tweened, stop it.\n"
        "    cancelAllCameraTweens();\n",
        "  function performCleanup():Void\n"
        "  {\n"
        "    // If the camera is being tweened, stop it.\n"
        "    cancelAllCameraTweens();\n"
        "\n"
        "    #if python_scripting\n"
        "    // FNF8D_PYTHON_SCRIPTING_CLEANUP\n"
        "    funkin.modding.python.PythonScriptManager.unloadForPlayState();\n"
        "    #end\n",
        "PlayState.hx cleanup hook",
    )

    path.write_text(text, encoding="utf-8")
    print("Patched PlayState.hx (create/update/step/beat/events/song/cleanup hooks)")


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        fail("usage: apply_python_scripting.py <fnf-dir>")

    fnf = pathlib.Path(argv[1]).resolve()
    if not fnf.is_dir():
        fail(f"FNF directory not found: {fnf}")

    copy_python_templates(fnf)
    copy_android_java(fnf)
    copy_example_mod(fnf)
    patch_project_hxp(fnf)
    patch_init_state(fnf)
    patch_main(fnf)
    patch_play_state(fnf)
    print("Python scripting patch applied successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
