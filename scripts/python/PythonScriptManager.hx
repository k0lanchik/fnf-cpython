package funkin.modding.python;

#if android
import funkin.external.android.JNIUtil;
#end
import flixel.FlxG;
import funkin.Conductor;
import funkin.data.song.SongData.SongEventData;
import funkin.modding.events.ScriptEvent;
import funkin.modding.events.ScriptEvent.HitNoteScriptEvent;
import funkin.modding.events.ScriptEvent.NoteScriptEvent;
import funkin.modding.events.ScriptEvent.SongEventScriptEvent;
import funkin.play.PlayState;
import funkin.play.notes.NoteSprite;
import polymod.Polymod;
import polymod.fs.PolymodFileSystem.IFileSystem;

using StringTools;

private typedef ScriptFile =
{
  var path:String;
  var source:String;
}

private typedef ResolvedProperty =
{
  var found:Bool;
  var parent:Dynamic;
  var field:String;
}

/**
 * Owns the embedded CPython runtime and the lifecycle of Python mod scripts.
 *
 * The CPython runtime is initialized exactly once (`fnfpy_init` uses
 * `Py_InitializeEx(0)` on desktop and `PyConfig`/`Py_InitializeFromConfig`
 * on Android, then releases the GIL), and every Haxe -> Python entry point
 * reacquires the GIL through `withGIL`. Callbacks invoked from Python
 * already hold the GIL.
 */
class PythonScriptManager
{
  static final MAX_EVENT_DEPTH:Int = 8;
  static final MAX_PROPERTY_DEPTH:Int = 16;

  static final BLOCKED_SEGMENTS:Array<String> = [
    'class',
    'Class',
    'Type',
    'Std',
    'Reflect',
    'Sys',
    'cpp',
    'cxx',
    'python',
    'lib',
    'function',
    'prototype',
    'constructor',
    '__proto__',
    'super',
    'this',
    'bind',
    'call',
    'apply',
    'getClass',
    'toString',
    'getProperty',
    'setProperty',
    'equals',
    'hashCode',
    'copy',
    'clone'
  ];

  static var initialized:Bool = false;
  static var runtimeReady:Bool = false;
  static var scripts:Array<PythonScript> = [];
  static var scriptsLoaded:Bool = false;
  static var eventDepth:Int = 0;

  /**
   * Initialize the embedded CPython runtime. Safe to call multiple times.
   * Should be called once at game startup.
   */
  public static function init():Void
  {
    if (initialized) return;
    initialized = true;

    try
    {
      CPythonExtern.fnfpy_install_callbacks(
        cpp.Callable.fromStaticFunction(onLog),
        cpp.Callable.fromStaticFunction(onGetDouble),
        cpp.Callable.fromStaticFunction(onGetInt),
        cpp.Callable.fromStaticFunction(onSetDouble),
        cpp.Callable.fromStaticFunction(onTriggerEvent),
        cpp.Callable.fromStaticFunction(onGetProperty),
        cpp.Callable.fromStaticFunction(onSetProperty)
      );

      #if android
      var pythonHome:String = prepareAndroidPythonHome();
      if (pythonHome == "")
      {
        trace('[python] Failed to prepare Android Python home directory.');
        return;
      }
      CPythonExtern.fnfpy_set_home(cpp.ConstCharStar.fromString(pythonHome));
      #end

      var result = CPythonExtern.fnfpy_init();
      if (result != 0)
      {
        trace('[python] Failed to initialize CPython runtime (code ${result}).');
        return;
      }
      runtimeReady = true;
      trace('[python] CPython runtime initialized.');
    }
    catch (e:Dynamic)
    {
      trace('[python] Failed to initialize CPython runtime: ' + Std.string(e));
    }
  }

  #if android
  static function prepareAndroidPythonHome():String
  {
    try
    {
      var prepareHome:Null<Dynamic> = JNIUtil.createStaticMethod('funkin/util/PythonAssetUtil', 'preparePythonHome', '()Ljava/lang/String;');
      if (prepareHome == null) return '';

      var home:Dynamic = prepareHome();
      if (home == null) return '';

      return Std.string(home);
    }
    catch (e:Dynamic)
    {
      trace('[python] Android Python home preparation failed: ' + Std.string(e));
      return '';
    }
  }
  #end

  /**
   * Unload all scripts and finalize the CPython runtime.
   * Safe to call multiple times and after `init()` failed.
   */
  public static function shutdown():Void
  {
    if (!initialized) return;

    unloadForPlayState();

    if (runtimeReady)
    {
      runtimeReady = false;
      try
      {
        CPythonExtern.fnfpy_finalize();
        trace('[python] CPython runtime finalized.');
      }
      catch (e:Dynamic)
      {
        trace('[python] Error while finalizing CPython runtime: ' + Std.string(e));
      }
    }

    initialized = false;
    scriptsLoaded = false;
  }

  /**
   * Run `fn` while holding the Python GIL.
   */
  public static function withGIL(fn:Void->Void):Void
  {
    if (!runtimeReady || CPythonExtern.fnfpy_is_initialized() != 1) return;

    var state = CPythonExtern.fnfpy_gil_ensure();
    try
    {
      fn();
    }
    catch (e:Dynamic)
    {
      trace('[python] Internal error: ' + Std.string(e));
    }
    CPythonExtern.fnfpy_gil_release(state);
  }

  // ---------------------------------------------------------------------------
  // PlayState lifecycle.
  // ---------------------------------------------------------------------------

  /**
   * Discover and load all Python scripts relevant to the current PlayState,
   * then run `on_create` for every script and `on_create_post` afterwards.
   * Called at the end of `PlayState.create()`.
   */
  public static function loadForPlayState():Void
  {
    if (!initialized) init();
    if (!runtimeReady) return;

    unloadForPlayState();

    var files = discoverScriptFiles();
    if (files.length == 0)
    {
      scriptsLoaded = true;
      trace('[python] No Python scripts found.');
      return;
    }

    scripts = [];
    withGIL(() ->
    {
      for (file in files)
      {
        var script = PythonScript.load(file.path, file.source);
        if (script != null) scripts.push(script);
      }
    });

    trace('[python] Loaded ${scripts.length} of ${files.length} Python script(s).');

    withGIL(() ->
    {
      for (i in 0...scripts.length)
      {
        var script = scripts[i];
        if (script != null) script.invoke0('on_create');
      }
      for (i in 0...scripts.length)
      {
        var script = scripts[i];
        if (script != null) script.invoke0('on_create_post');
      }
    });

    scriptsLoaded = true;
  }

  /**
   * Hot-reload scripts while staying in the same PlayState (retry / restart).
   * Runs `on_destroy` for old scripts and `on_create` for freshly loaded ones.
   */
  public static function reloadForPlayState():Void
  {
    loadForPlayState();
  }

  /**
   * Unload all scripts, running `on_destroy` and releasing every Python
   * reference. Idempotent, so destroy/close/reloadAssets can call it freely.
   */
  public static function unloadForPlayState():Void
  {
    var toUnload = scripts;
    scripts = [];
    scriptsLoaded = false;
    eventDepth = 0;

    if (toUnload.length == 0) return;
    if (!runtimeReady)
    {
      trace('[python] Runtime not ready while unloading ${toUnload.length} script(s); references skipped.');
      return;
    }

    withGIL(() ->
    {
      for (i in 0...toUnload.length)
      {
        var script = toUnload[i];
        if (script != null) script.unload();
      }
    });
  }

  // ---------------------------------------------------------------------------
  // PlayState hooks.
  // ---------------------------------------------------------------------------

  public static function onUpdate(elapsed:Float):Void
  {
    if (!runtimeReady || scripts.length == 0) return;
    if (!anyScriptHasHook('on_update')) return;
    withGIL(() ->
    {
      for (i in 0...scripts.length)
      {
        var script = scripts[i];
        if (script != null) script.invoke1('on_update', elapsed);
      }
    });
  }

  public static function onUpdatePost(elapsed:Float):Void
  {
    if (!runtimeReady || scripts.length == 0) return;
    if (!anyScriptHasHook('on_update_post')) return;
    withGIL(() ->
    {
      for (i in 0...scripts.length)
      {
        var script = scripts[i];
        if (script != null) script.invoke1('on_update_post', elapsed);
      }
    });
  }

  public static function onStepHit(step:Int):Void
  {
    if (!runtimeReady || scripts.length == 0) return;
    if (!anyScriptHasHook('on_step_hit')) return;
    withGIL(() ->
    {
      for (i in 0...scripts.length)
      {
        var script = scripts[i];
        if (script != null) script.invoke1('on_step_hit', step);
      }
    });
  }

  public static function onBeatHit(beat:Int):Void
  {
    if (!runtimeReady || scripts.length == 0) return;
    if (!anyScriptHasHook('on_beat_hit')) return;
    withGIL(() ->
    {
      for (i in 0...scripts.length)
      {
        var script = scripts[i];
        if (script != null) script.invoke1('on_beat_hit', beat);
      }
    });
  }

  public static function onSongStart():Void
  {
    invokeAll0('on_song_start');
  }

  public static function onSongEnd():Void
  {
    invokeAll0('on_song_end');
  }

  /**
   * Dispatch hook notifications for ScriptEvents routed through
   * `PlayState.dispatchEvent`: note hits, note misses and song events.
   */
  public static function onScriptEvent(event:ScriptEvent):Void
  {
    if (event == null || !runtimeReady || scripts.length == 0) return;

    try
    {
      var eventType:String = Std.string(event.type);

      if (eventType == 'NOTE_HIT')
      {
        if (Std.isOfType(event, NoteScriptEvent))
        {
          var noteEvent:NoteScriptEvent = cast event;
          var payload = buildNoteDataDict(noteEvent.note);
          if (payload != null && anyScriptHasHook('on_note_hit'))
          {
            withGIL(() ->
            {
              for (i in 0...scripts.length)
              {
                var script = scripts[i];
                if (script != null) script.invoke1('on_note_hit', payload);
              }
            });
          }
        }
      }
      else if (eventType == 'NOTE_MISS')
      {
        if (Std.isOfType(event, NoteScriptEvent))
        {
          var noteEvent:NoteScriptEvent = cast event;
          var payload = buildNoteDataDict(noteEvent.note);
          if (payload != null && anyScriptHasHook('on_note_miss'))
          {
            withGIL(() ->
            {
              for (i in 0...scripts.length)
              {
                var script = scripts[i];
                if (script != null) script.invoke1('on_note_miss', payload);
              }
            });
          }
        }
      }
      else if (eventType == 'SONG_EVENT')
      {
        if (Std.isOfType(event, SongEventScriptEvent))
        {
          var songEvent:SongEventScriptEvent = cast event;
          var eventData = songEvent.eventData;
          if (eventData != null && anyScriptHasHook('on_event'))
          {
            var kind:String = eventData.eventKind != null ? eventData.eventKind : '';
            var value:Dynamic = eventData.value;
            withGIL(() -> dispatchPythonEvent(kind, value));
          }
        }
      }
    }
    catch (e:Dynamic)
    {
      trace('[python] Error while processing script event: ' + Std.string(e));
    }
  }

  static function invokeAll0(hook:String):Void
  {
    if (!runtimeReady || scripts.length == 0) return;
    if (!anyScriptHasHook(hook)) return;
    withGIL(() ->
    {
      for (i in 0...scripts.length)
      {
        var script = scripts[i];
        if (script != null) script.invoke0(hook);
      }
    });
  }

  static function anyScriptHasHook(hook:String):Bool
  {
    for (i in 0...scripts.length)
    {
      var script = scripts[i];
      if (script != null && script.hasHook(hook)) return true;
    }
    return false;
  }

  static function buildNoteDataDict(note:NoteSprite):Dynamic
  {
    if (note == null) return null;
    var noteData = note.noteData;
    if (noteData == null) return null;

    var params:Array<Dynamic> = [];
    if (noteData.params != null)
    {
      for (param in noteData.params)
      {
        if (param == null) continue;
        params.push({name: param.name, value: param.value});
      }
    }

    return {
      time: noteData.time,
      data: noteData.data,
      length: noteData.length,
      kind: noteData.kind,
      params: params
    };
  }

  /**
   * Deliver an event to every script's `on_event(name, value)` hook.
   * Must be called with the GIL held.
   */
  static function dispatchPythonEvent(name:String, value:Dynamic):Void
  {
    if (eventDepth >= MAX_EVENT_DEPTH)
    {
      trace('[python] WARNING: Event recursion limit reached while dispatching "${name}".');
      return;
    }

    eventDepth++;
    try
    {
      for (i in 0...scripts.length)
      {
        var script = scripts[i];
        if (script != null) script.invoke2('on_event', name, value);
      }
    }
    catch (e:Dynamic)
    {
      trace('[python] Error while dispatching event "${name}": ' + Std.string(e));
    }
    eventDepth--;
  }

  // ---------------------------------------------------------------------------
  // Script discovery through Polymod.
  // ---------------------------------------------------------------------------

  static function discoverScriptFiles():Array<ScriptFile>
  {
    var files:Array<ScriptFile> = [];
    var seenFiles:Map<String, Bool> = new Map();
    var seenDirs:Map<String, Bool> = new Map();

    var modDirs:Array<String> = [];
    try
    {
      var loaded = Polymod.getLoadedModDirs();
      if (loaded != null) modDirs = loaded.copy();
    }
    catch (e:Dynamic)
    {
      trace('[python] Could not query loaded mod directories: ' + Std.string(e));
      return files;
    }

    var fs:IFileSystem = null;
    try
    {
      fs = Polymod.getFileSystem();
    }
    catch (e:Dynamic)
    {
      trace('[python] Could not access Polymod filesystem: ' + Std.string(e));
      return files;
    }
    if (fs == null) return files;

    var songId = '';
    var stageId = '';
    var noteStyleId = '';
    var characterIds:Array<String> = [];

    var playState = PlayState.instance;
    if (playState != null)
    {
      try
      {
        var song = playState.currentSong;
        if (song != null && song.id != null) songId = song.id;

        var chart = playState.currentChart;
        if (chart != null)
        {
          if (chart.stage != null && chart.stage != '') stageId = chart.stage;
          if (chart.noteStyle != null && chart.noteStyle != '') noteStyleId = chart.noteStyle;
          addCharacterIds(characterIds, chart.characters);
        }

        if (stageId == '')
        {
          var currentStageId = playState.currentStageId;
          if (currentStageId != null) stageId = currentStageId;
        }
      }
      catch (e:Dynamic)
      {
        trace('[python] Could not resolve current song context for discovery: ' + Std.string(e));
      }
    }

    for (modDir in modDirs)
    {
      if (modDir == null || modDir == '') continue;
      var root = stripTrailingSlash(normalizePath(modDir));

      collectDirectory(fs, root + '/scripts', seenDirs, seenFiles, files);

      if (songId != '')
      {
        collectDirectory(fs, root + '/songs/' + songId + '/scripts', seenDirs, seenFiles, files);
      }
      if (stageId != '')
      {
        collectDirectory(fs, root + '/data/stages/' + stageId, seenDirs, seenFiles, files);
      }
      for (characterId in characterIds)
      {
        collectDirectory(fs, root + '/data/characters/' + characterId, seenDirs, seenFiles, files);
      }
      if (noteStyleId != '')
      {
        collectDirectory(fs, root + '/data/notetypes/' + noteStyleId, seenDirs, seenFiles, files);
        // The shipped game stores note styles under `data/notestyles/`.
        collectDirectory(fs, root + '/data/notestyles/' + noteStyleId, seenDirs, seenFiles, files);
      }
    }

    files.sort((a, b) ->
    {
      if (a.path < b.path) return -1;
      if (a.path > b.path) return 1;
      return 0;
    });

    return files;
  }

  static function addCharacterIds(target:Array<String>, characters:Dynamic):Void
  {
    if (characters == null) return;
    try
    {
      var fields = ['player', 'girlfriend', 'opponent'];
      for (field in fields)
      {
        var value:Dynamic = Reflect.getProperty(characters, field);
        if (value != null)
        {
          var id:String = Std.string(value);
          if (id != '' && target.indexOf(id) < 0) target.push(id);
        }
      }
    }
    catch (e:Dynamic) {}
  }

  static function collectDirectory(fs:IFileSystem, dir:String, seenDirs:Map<String, Bool>, seenFiles:Map<String, Bool>, files:Array<ScriptFile>):Void
  {
    if (dir == null || dir == '') return;
    dir = stripTrailingSlash(dir);
    if (seenDirs.exists(dir)) return;
    seenDirs.set(dir, true);

    var isDir = false;
    try
    {
      isDir = fs.exists(dir) && fs.isDirectory(dir);
    }
    catch (e:Dynamic)
    {
      isDir = false;
    }
    if (!isDir) return;

    var relativeFiles:Array<String> = [];
    try
    {
      relativeFiles = fs.readDirectoryRecursive(dir);
    }
    catch (e:Dynamic)
    {
      relativeFiles = [];
    }
    if (relativeFiles == null) return;

    for (relative in relativeFiles)
    {
      if (relative == null) continue;
      var normalized = normalizePath(relative);
      if (!normalized.toLowerCase().endsWith('.py')) continue;

      var fullPath = dir + '/' + normalized;
      if (seenFiles.exists(fullPath)) continue;
      seenFiles.set(fullPath, true);

      var source:Null<String> = null;
      try
      {
        source = fs.getFileContent(fullPath);
      }
      catch (e:Dynamic)
      {
        source = null;
      }
      if (source == null)
      {
        trace('[python] Could not read script "${fullPath}", skipping.');
        continue;
      }

      files.push({path: fullPath, source: source});
    }
  }

  static function normalizePath(path:String):String
  {
    return path.split('\\').join('/');
  }

  static function stripTrailingSlash(path:String):String
  {
    while (path.length > 1 && path.endsWith('/')) path = path.substr(0, path.length - 1);
    return path;
  }

  // ---------------------------------------------------------------------------
  // Callbacks invoked from the CPython bridge (already holding the GIL unless
  // noted otherwise).
  // ---------------------------------------------------------------------------

  static function onLog(level:Int, message:cpp.ConstCharStar):Void
  {
    try
    {
      var text = message != null ? message.toString() : '';
      if (level == 2) trace('[python] ERROR: ' + text);
      else if (level == 1) trace('[python] WARN: ' + text);
      else trace('[python] ' + text);
    }
    catch (e:Dynamic) {}
  }

  static function onGetDouble(id:Int):Float
  {
    try
    {
      switch (id)
      {
        case 0:
          return Conductor.instance.songPosition;
        case 1:
          return Conductor.instance.bpm;
        case 2:
          return PlayState.instance != null ? PlayState.instance.songScore : 0.0;
        case 3:
          return PlayState.instance != null ? PlayState.instance.health : 0.0;
        default:
          return 0.0;
      }
    }
    catch (e:Dynamic)
    {
      return 0.0;
    }
  }

  static function onGetInt(id:Int):Int
  {
    try
    {
      switch (id)
      {
        case 0:
          return Conductor.instance.currentStep;
        case 1:
          return Conductor.instance.currentBeat;
        default:
          return 0;
      }
    }
    catch (e:Dynamic)
    {
      return 0;
    }
  }

  static function onSetDouble(id:Int, value:Float):Void
  {
    try
    {
      var playState = PlayState.instance;
      if (playState == null) return;
      if (id == 0)
      {
        playState.health = value;
      }
      else if (id == 1)
      {
        playState.currentCameraZoom = value;
        if (FlxG.camera != null) FlxG.camera.zoom = value * playState.cameraBopMultiplier;
      }
    }
    catch (e:Dynamic) {}
  }

  static function onTriggerEvent(name:cpp.ConstCharStar, value:cpp.RawPointer<cpp.Void>):Void
  {
    // Called from Python, so the GIL is already held.
    try
    {
      var eventName = name != null ? name.toString() : '';
      var haxeValue = PythonConversion.fromPy(value);
      dispatchPythonEvent(eventName, haxeValue);
    }
    catch (e:Dynamic)
    {
      trace('[python] Error in trigger_event callback: ' + Std.string(e));
    }
  }

  static function onGetProperty(path:cpp.ConstCharStar):cpp.RawPointer<cpp.Void>
  {
    // Called from Python, so the GIL is already held.
    try
    {
      var propertyPath = path != null ? path.toString() : '';
      var resolved = resolvePropertyPath(propertyPath);
      if (!resolved.found) return PythonConversion.toPy(null);

      var value:Dynamic = Reflect.getProperty(resolved.parent, resolved.field);
      return PythonConversion.toPy(value);
    }
    catch (e:Dynamic)
    {
      trace('[python] Error in get_property callback: ' + Std.string(e));
      return CPythonExtern.fnfpy_new_none();
    }
  }

  static function onSetProperty(path:cpp.ConstCharStar, value:cpp.RawPointer<cpp.Void>):Int
  {
    // Called from Python, so the GIL is already held.
    try
    {
      var propertyPath = path != null ? path.toString() : '';
      var resolved = resolvePropertyPath(propertyPath);
      if (!resolved.found) return 0;

      var converted = PythonConversion.fromPy(value);
      Reflect.setProperty(resolved.parent, resolved.field, converted);
      return 1;
    }
    catch (e:Dynamic)
    {
      trace('[python] Error in set_property callback: ' + Std.string(e));
      return 0;
    }
  }

  // ---------------------------------------------------------------------------
  // Safe property path traversal.
  // ---------------------------------------------------------------------------

  static function resolvePropertyPath(path:String):ResolvedProperty
  {
    var notFound:ResolvedProperty = {found: false, parent: null, field: null};
    if (path == null || path == '') return notFound;

    var root = PlayState.instance;
    if (root == null) return notFound;

    var segments = path.split('.');
    if (segments.length == 0 || segments.length > MAX_PROPERTY_DEPTH) return notFound;

    for (segment in segments)
    {
      if (!isValidSegment(segment)) return notFound;
    }

    var current:Dynamic = root;
    for (i in 0...segments.length - 1)
    {
      var segment = segments[i];
      if (!hasReflectField(current, segment)) return notFound;
      var next:Dynamic = Reflect.getProperty(current, segment);
      if (!isTraversable(next)) return notFound;
      current = next;
    }

    var finalField = segments[segments.length - 1];
    if (!hasReflectField(current, finalField)) return notFound;

    return {found: true, parent: current, field: finalField};
  }

  static function hasReflectField(obj:Dynamic, field:String):Bool
  {
    if (obj == null) return false;
    try
    {
      var fields = Reflect.fields(obj);
      if (fields == null) return false;
      return fields.indexOf(field) >= 0;
    }
    catch (e:Dynamic)
    {
      return false;
    }
  }

  static function isTraversable(value:Dynamic):Bool
  {
    if (value == null) return false;
    if (Reflect.isFunction(value)) return false;
    if (Std.isOfType(value, String) || Std.isOfType(value, Array) || Std.isOfType(value, Bool) || Std.isOfType(value, Int) || Std.isOfType(value, Float))
    {
      return false;
    }
    if (Type.getClass(value) != null) return true;
    return Reflect.isObject(value);
  }

  static function isValidSegment(segment:String):Bool
  {
    if (segment == null || segment.length == 0) return false;
    if (segment.charCodeAt(0) == 95) return false; // '_' prefix

    var first = segment.charCodeAt(0);
    if (!((first >= 65 && first <= 90) || (first >= 97 && first <= 122))) return false;

    for (i in 0...segment.length)
    {
      var code = segment.charCodeAt(i);
      var isAlpha = (code >= 65 && code <= 90) || (code >= 97 && code <= 122);
      var isDigit = code >= 48 && code <= 57;
      if (!isAlpha && !isDigit && code != 95) return false;
    }

    for (blocked in BLOCKED_SEGMENTS)
    {
      if (blocked == segment) return false;
    }
    return true;
  }
}
