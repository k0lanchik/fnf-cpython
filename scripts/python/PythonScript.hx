package funkin.modding.python;

/**
 * Typed holder for a cached Python callable.
 *
 * Raw CPython pointers must never be stored in `Dynamic` containers (such as
 * `Map<String, cpp.RawPointer<...>>`), because hxcpp boxes them into pointer
 * objects and corrupts the value on retrieval. Class fields keep the native
 * `void*` representation.
 */
private class PythonHook
{
  public final name:String;
  public final callable:cpp.RawPointer<cpp.Void>;

  public function new(name:String, callable:cpp.RawPointer<cpp.Void>)
  {
    this.name = name;
    this.callable = callable;
  }
}

/**
 * A single Python script loaded from a mod.
 *
 * Every script gets its own `types.ModuleType` module (never `__main__`), and its
 * hooks are cached as strong references until the script is unloaded.
 *
 * All methods in this class must be called while the caller holds the Python GIL.
 */
class PythonScript
{
  static var nextScriptId:Int = 0;

  static final HOOK_NAMES:Array<String> = [
    'on_create',
    'on_create_post',
    'on_update',
    'on_update_post',
    'on_beat_hit',
    'on_step_hit',
    'on_song_start',
    'on_song_end',
    'on_note_hit',
    'on_note_miss',
    'on_event',
    'on_destroy'
  ];

  static final ERROR_THRESHOLD:Int = 3;

  /**
   * Full virtual path of the script, used for `__file__`, diagnostics and cache keys.
   */
  public final filePath:String;

  /**
   * Display-friendly path shown in logs.
   */
  public final displayName:String;

  final moduleName:String;

  var module:cpp.RawPointer<cpp.Void> = null;

  var hooks:Map<String, PythonHook> = new Map();

  var consecutiveErrors:Map<String, Int> = new Map();

  var disabledHooks:Map<String, Bool> = new Map();

  public var loaded(default, null):Bool = false;

  function new(filePath:String, moduleName:String, module:cpp.RawPointer<cpp.Void>)
  {
    this.filePath = filePath;
    this.displayName = filePath;
    this.moduleName = moduleName;
    this.module = module;
  }

  /**
   * Create a fresh module, execute `source` in it and cache all defined hooks.
   * Returns `null` (and logs the traceback) if loading fails.
   * Requires the GIL to be held.
   */
  public static function load(filePath:String, source:String):Null<PythonScript>
  {
    final moduleName = 'fnf_script_' + Std.string(++nextScriptId);

    var module = CPythonExtern.fnfpy_module_new(cpp.ConstCharStar.fromString(moduleName), cpp.ConstCharStar.fromString(filePath));
    if (module == null)
    {
      var error = fetchTraceback();
      trace('[python] Error creating module for ${filePath}: ${error}');
      return null;
    }

    if (CPythonExtern.fnfpy_module_exec(module, cpp.ConstCharStar.fromString(source), cpp.ConstCharStar.fromString(filePath)) != 0)
    {
      var error = fetchTraceback();
      trace('[python] Error loading ${filePath}: ${error}');
      CPythonExtern.fnfpy_module_unregister(cpp.ConstCharStar.fromString(moduleName));
      CPythonExtern.fnfpy_decref(module);
      return null;
    }

    var script = new PythonScript(filePath, moduleName, module);

    for (hookName in HOOK_NAMES)
    {
      var hook = CPythonExtern.fnfpy_get_hook(module, cpp.ConstCharStar.fromString(hookName));
      if (hook != null)
      {
        script.hooks.set(hookName, new PythonHook(hookName, hook));
      }
    }

    script.loaded = true;
    return script;
  }

  static function fetchTraceback():String
  {
    var raw = CPythonExtern.fnfpy_fetch_traceback();
    if (raw == null) return 'Unknown Python error';

    var result:String = raw.toString();
    CPythonExtern.fnfpy_free_string(raw);
    return result;
  }

  public function hasHook(name:String):Bool
  {
    return loaded && hooks.exists(name) && disabledHooks.get(name) != true;
  }

  public function invoke0(name:String):Void
  {
    runHook(name, 0, null, null);
  }

  public function invoke1(name:String, arg0:Dynamic):Void
  {
    var pyArg0 = PythonConversion.toPy(arg0);
    runHook(name, 1, pyArg0, null);
    if (pyArg0 != null) CPythonExtern.fnfpy_decref(pyArg0);
  }

  public function invoke2(name:String, arg0:Dynamic, arg1:Dynamic):Void
  {
    var pyArg0 = PythonConversion.toPy(arg0);
    var pyArg1 = PythonConversion.toPy(arg1);
    runHook(name, 2, pyArg0, pyArg1);
    if (pyArg0 != null) CPythonExtern.fnfpy_decref(pyArg0);
    if (pyArg1 != null) CPythonExtern.fnfpy_decref(pyArg1);
  }

  function runHook(name:String, argc:Int, arg0:cpp.RawPointer<cpp.Void>, arg1:cpp.RawPointer<cpp.Void>):Void
  {
    if (!loaded || disabledHooks.get(name) == true) return;

    var hook = hooks.get(name);
    if (hook == null) return;

    var callable = hook.callable;
    var result:cpp.RawPointer<cpp.Void>;
    if (argc == 0)
    {
      result = CPythonExtern.fnfpy_call0(callable);
    }
    else if (argc == 1)
    {
      result = CPythonExtern.fnfpy_call1(callable, arg0);
    }
    else
    {
      result = CPythonExtern.fnfpy_call2(callable, arg0, arg1);
    }

    if (result == null)
    {
      recordHookError(name);
      return;
    }

    // The return value is a new reference; we ignore Python return values.
    CPythonExtern.fnfpy_decref(result);
    consecutiveErrors.set(name, 0);
  }

  function recordHookError(name:String):Void
  {
    // Fetch the traceback before calling any other Python API.
    var error = fetchTraceback();
    trace('[python] Error in ${displayName} (${name}):\n${error}');

    var count:Int = (consecutiveErrors.exists(name) ? consecutiveErrors.get(name) : 0) + 1;
    consecutiveErrors.set(name, count);

    if (count >= ERROR_THRESHOLD && disabledHooks.get(name) != true)
    {
      disabledHooks.set(name, true);
      trace('[python] WARNING: Disabled hook "${name}" in ${displayName} after ${ERROR_THRESHOLD} consecutive errors.');
    }
  }

  /**
   * Invoke `on_destroy()` once, release all hook references and the module reference,
   * and unregister the module from `sys.modules`. Safe to call more than once.
   * Requires the GIL to be held.
   */
  public function unload():Void
  {
    if (!loaded) return;

    // Keep loaded=true while running on_destroy so the hook can actually execute.
    invoke0('on_destroy');
    loaded = false;

    for (hook in hooks)
    {
      CPythonExtern.fnfpy_decref(hook.callable);
    }
    hooks.clear();
    consecutiveErrors.clear();
    disabledHooks.clear();

    CPythonExtern.fnfpy_module_unregister(cpp.ConstCharStar.fromString(moduleName));
    if (module != null)
    {
      CPythonExtern.fnfpy_decref(module);
      module = null;
    }
  }
}
