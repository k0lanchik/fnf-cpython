package funkin.modding.python;

/**
 * Low-level bindings to the embedded CPython runtime.
 *
 * The direct `Py*` functions are declared here for completeness and are used
 * where their signatures map cleanly onto Haxe values. Most operations that
 * pass around `PyObject*` values go through the small C++ shim in
 * `fnf_python_bridge.cpp`, because hxcpp represents `RawPointer<Void>` as
 * `void*`, which is not implicitly convertible to `PyObject*` in C++.
 */
@:include("Python.h")
@:include("fnf_python_bridge.h")
@:build(funkin.util.macro.LinkerMacro.xml('Build.xml'))
extern class CPythonExtern
{
  // ---------------------------------------------------------------------------
  // Direct CPython C API bindings.
  // ---------------------------------------------------------------------------

  @:native("Py_InitializeEx")
  public static function Py_InitializeEx(initsigs:Int):Void;

  @:native("Py_FinalizeEx")
  public static function Py_FinalizeEx():Int;

  @:native("PyImport_AppendInittab")
  public static function PyImport_AppendInittab(name:cpp.ConstCharStar, initfunc:cpp.RawPointer<cpp.Void>):Int;

  @:native("PyImport_AddModule")
  public static function PyImport_AddModule(name:cpp.ConstCharStar):cpp.RawPointer<cpp.Void>;

  @:native("PyModule_GetDict")
  public static function PyModule_GetDict(module:cpp.RawPointer<cpp.Void>):cpp.RawPointer<cpp.Void>;

  @:native("PyRun_StringFlags")
  public static function PyRun_StringFlags(code:cpp.ConstCharStar, start:Int, globals:cpp.RawPointer<cpp.Void>, locals:cpp.RawPointer<cpp.Void>,
    flags:cpp.RawPointer<cpp.Void>):cpp.RawPointer<cpp.Void>;

  @:native("PyObject_GetAttrString")
  public static function PyObject_GetAttrString(obj:cpp.RawPointer<cpp.Void>, name:cpp.ConstCharStar):cpp.RawPointer<cpp.Void>;

  @:native("PyObject_CallObject")
  public static function PyObject_CallObject(callable:cpp.RawPointer<cpp.Void>, args:cpp.RawPointer<cpp.Void>):cpp.RawPointer<cpp.Void>;

  @:native("Py_IncRef")
  public static function Py_IncRef(obj:cpp.RawPointer<cpp.Void>):Void;

  @:native("Py_DecRef")
  public static function Py_DecRef(obj:cpp.RawPointer<cpp.Void>):Void;

  @:native("PyErr_Fetch")
  public static function PyErr_Fetch(ptype:cpp.RawPointer<cpp.Void>, pvalue:cpp.RawPointer<cpp.Void>, ptraceback:cpp.RawPointer<cpp.Void>):Void;

  @:native("PyErr_NormalizeException")
  public static function PyErr_NormalizeException(ptype:cpp.RawPointer<cpp.Void>, pvalue:cpp.RawPointer<cpp.Void>,
    ptraceback:cpp.RawPointer<cpp.Void>):Void;

  @:native("PyEval_SaveThread")
  public static function PyEval_SaveThread():cpp.RawPointer<cpp.Void>;

  @:native("PyGILState_Ensure")
  public static function PyGILState_Ensure():Int;

  @:native("PyGILState_Release")
  public static function PyGILState_Release(state:Int):Void;

  // ---------------------------------------------------------------------------
  // C++ shim: lifecycle, GIL, modules and callables.
  // ---------------------------------------------------------------------------

  @:native("fnfpy_install_callbacks")
  public static function fnfpy_install_callbacks(log_cb:cpp.Callable<(level:Int, msg:cpp.ConstCharStar)->Void>,
    get_double_cb:cpp.Callable<(id:Int)->Float>, get_int_cb:cpp.Callable<(id:Int)->Int>,
    set_double_cb:cpp.Callable<(id:Int, value:Float)->Void>, event_cb:cpp.Callable<(name:cpp.ConstCharStar, value:cpp.RawPointer<cpp.Void>)->Void>,
    get_property_cb:cpp.Callable<(path:cpp.ConstCharStar)->cpp.RawPointer<cpp.Void>>,
    set_property_cb:cpp.Callable<(path:cpp.ConstCharStar, value:cpp.RawPointer<cpp.Void>)->Int>):Void;

  @:native("fnfpy_set_home")
  public static function fnfpy_set_home(home:cpp.ConstCharStar):Void;

  @:native("fnfpy_init")
  public static function fnfpy_init():Int;

  @:native("fnfpy_is_initialized")
  public static function fnfpy_is_initialized():Int;

  @:native("fnfpy_finalize")
  public static function fnfpy_finalize():Int;

  @:native("fnfpy_gil_ensure")
  public static function fnfpy_gil_ensure():Int;

  @:native("fnfpy_gil_release")
  public static function fnfpy_gil_release(state:Int):Void;

  @:native("fnfpy_module_new")
  public static function fnfpy_module_new(name:cpp.ConstCharStar, filename:cpp.ConstCharStar):cpp.RawPointer<cpp.Void>;

  @:native("fnfpy_module_unregister")
  public static function fnfpy_module_unregister(name:cpp.ConstCharStar):Void;

  @:native("fnfpy_module_exec")
  public static function fnfpy_module_exec(module:cpp.RawPointer<cpp.Void>, source:cpp.ConstCharStar, filename:cpp.ConstCharStar):Int;

  @:native("fnfpy_get_hook")
  public static function fnfpy_get_hook(module:cpp.RawPointer<cpp.Void>, name:cpp.ConstCharStar):cpp.RawPointer<cpp.Void>;

  @:native("fnfpy_call0")
  public static function fnfpy_call0(callable:cpp.RawPointer<cpp.Void>):cpp.RawPointer<cpp.Void>;

  @:native("fnfpy_call1")
  public static function fnfpy_call1(callable:cpp.RawPointer<cpp.Void>, arg0:cpp.RawPointer<cpp.Void>):cpp.RawPointer<cpp.Void>;

  @:native("fnfpy_call2")
  public static function fnfpy_call2(callable:cpp.RawPointer<cpp.Void>, arg0:cpp.RawPointer<cpp.Void>,
    arg1:cpp.RawPointer<cpp.Void>):cpp.RawPointer<cpp.Void>;

  @:native("fnfpy_fetch_traceback")
  public static function fnfpy_fetch_traceback():cpp.ConstCharStar;

  @:native("fnfpy_free_string")
  public static function fnfpy_free_string(str:cpp.ConstCharStar):Void;

  @:native("fnfpy_incref")
  public static function fnfpy_incref(obj:cpp.RawPointer<cpp.Void>):Void;

  @:native("fnfpy_decref")
  public static function fnfpy_decref(obj:cpp.RawPointer<cpp.Void>):Void;

  @:native("fnfpy_clear_error")
  public static function fnfpy_clear_error():Void;

  // ---------------------------------------------------------------------------
  // C++ shim: object builders and inspection.
  // ---------------------------------------------------------------------------

  @:native("fnfpy_new_none")
  public static function fnfpy_new_none():cpp.RawPointer<cpp.Void>;

  @:native("fnfpy_new_bool")
  public static function fnfpy_new_bool(value:Int):cpp.RawPointer<cpp.Void>;

  @:native("fnfpy_new_int")
  public static function fnfpy_new_int(value:Int):cpp.RawPointer<cpp.Void>;

  @:native("fnfpy_new_float")
  public static function fnfpy_new_float(value:Float):cpp.RawPointer<cpp.Void>;

  @:native("fnfpy_new_str")
  public static function fnfpy_new_str(value:cpp.ConstCharStar):cpp.RawPointer<cpp.Void>;

  @:native("fnfpy_new_list")
  public static function fnfpy_new_list():cpp.RawPointer<cpp.Void>;

  @:native("fnfpy_list_append")
  public static function fnfpy_list_append(list:cpp.RawPointer<cpp.Void>, item:cpp.RawPointer<cpp.Void>):cpp.RawPointer<cpp.Void>;

  @:native("fnfpy_new_dict")
  public static function fnfpy_new_dict():cpp.RawPointer<cpp.Void>;

  @:native("fnfpy_dict_set")
  public static function fnfpy_dict_set(dict:cpp.RawPointer<cpp.Void>, key:cpp.ConstCharStar,
    value:cpp.RawPointer<cpp.Void>):cpp.RawPointer<cpp.Void>;

  @:native("fnfpy_type_of")
  public static function fnfpy_type_of(obj:cpp.RawPointer<cpp.Void>):Int;

  @:native("fnfpy_len")
  public static function fnfpy_len(obj:cpp.RawPointer<cpp.Void>):Int;

  @:native("fnfpy_seq_get")
  public static function fnfpy_seq_get(seq:cpp.RawPointer<cpp.Void>, index:Int):cpp.RawPointer<cpp.Void>;

  @:native("fnfpy_dict_size")
  public static function fnfpy_dict_size(dict:cpp.RawPointer<cpp.Void>):Int;

  @:native("fnfpy_dict_key_at")
  public static function fnfpy_dict_key_at(dict:cpp.RawPointer<cpp.Void>, index:Int):cpp.RawPointer<cpp.Void>;

  @:native("fnfpy_dict_value_at")
  public static function fnfpy_dict_value_at(dict:cpp.RawPointer<cpp.Void>, index:Int):cpp.RawPointer<cpp.Void>;

  @:native("fnfpy_as_bool")
  public static function fnfpy_as_bool(obj:cpp.RawPointer<cpp.Void>):Int;

  @:native("fnfpy_as_int")
  public static function fnfpy_as_int(obj:cpp.RawPointer<cpp.Void>):Int;

  @:native("fnfpy_as_float")
  public static function fnfpy_as_float(obj:cpp.RawPointer<cpp.Void>):Float;

  @:native("fnfpy_str_utf8")
  public static function fnfpy_str_utf8(obj:cpp.RawPointer<cpp.Void>):cpp.ConstCharStar;

  @:native("fnfpy_unicode_utf8")
  public static function fnfpy_unicode_utf8(obj:cpp.RawPointer<cpp.Void>):cpp.ConstCharStar;
}
