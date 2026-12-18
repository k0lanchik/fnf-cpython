package funkin.modding.python;

/**
 * Converts values between Haxe and the embedded CPython runtime.
 *
 * Every function in this class must be called while the caller holds the Python GIL.
 * New references returned by builders are owned by the caller.
 */
class PythonConversion
{
  static final MAX_DEPTH:Int = 32;

  /**
   * Convert a Haxe value to a new CPython object reference.
   * The caller owns the returned reference and must release it with `fnfpy_decref`.
   */
  public static function toPy(value:Dynamic):cpp.RawPointer<cpp.Void>
  {
    return toPyDepth(value, 0);
  }

  static function toPyDepth(value:Dynamic, depth:Int):cpp.RawPointer<cpp.Void>
  {
    if (value == null || depth > MAX_DEPTH)
    {
      return CPythonExtern.fnfpy_new_none();
    }

    if (Std.isOfType(value, Bool))
    {
      var boolValue:Bool = cast value;
      return CPythonExtern.fnfpy_new_bool(boolValue ? 1 : 0);
    }

    if (Std.isOfType(value, Int))
    {
      var intValue:Int = cast value;
      return CPythonExtern.fnfpy_new_int(intValue);
    }

    if (Std.isOfType(value, Float))
    {
      var floatValue:Float = cast value;
      return CPythonExtern.fnfpy_new_float(floatValue);
    }

    if (Std.isOfType(value, String))
    {
      var stringValue:String = cast value;
      return CPythonExtern.fnfpy_new_str(cpp.ConstCharStar.fromString(stringValue));
    }

    if (Std.isOfType(value, Array))
    {
      var list = CPythonExtern.fnfpy_new_list();
      if (list == null) return CPythonExtern.fnfpy_new_none();

      var arrayValue:Array<Dynamic> = cast value;
      for (item in arrayValue)
      {
        var pyItem = toPyDepth(item, depth + 1);
        CPythonExtern.fnfpy_list_append(list, pyItem);
        if (pyItem != null) CPythonExtern.fnfpy_decref(pyItem);
      }
      return list;
    }

    if (Std.isOfType(value, haxe.ds.StringMap))
    {
      var dict = CPythonExtern.fnfpy_new_dict();
      if (dict == null) return CPythonExtern.fnfpy_new_none();

      var mapValue:haxe.ds.StringMap<Dynamic> = cast value;
      for (key in mapValue.keys())
      {
        var pyValue = toPyDepth(mapValue.get(key), depth + 1);
        CPythonExtern.fnfpy_dict_set(dict, cpp.ConstCharStar.fromString(key), pyValue);
        if (pyValue != null) CPythonExtern.fnfpy_decref(pyValue);
      }
      return dict;
    }

    if (Reflect.isFunction(value))
    {
      return CPythonExtern.fnfpy_new_none();
    }

    // Anonymous structures (including JSON data) become dicts.
    // Class instances fall through to Std.string() so we never expose engine objects.
    if (Reflect.isObject(value) && Type.getClass(value) == null)
    {
      var dict = CPythonExtern.fnfpy_new_dict();
      if (dict == null) return CPythonExtern.fnfpy_new_none();

      for (field in Reflect.fields(value))
      {
        var fieldValue:Dynamic = Reflect.field(value, field);
        if (Reflect.isFunction(fieldValue)) continue;

        var pyValue = toPyDepth(fieldValue, depth + 1);
        CPythonExtern.fnfpy_dict_set(dict, cpp.ConstCharStar.fromString(field), pyValue);
        if (pyValue != null) CPythonExtern.fnfpy_decref(pyValue);
      }
      return dict;
    }

    return CPythonExtern.fnfpy_new_str(cpp.ConstCharStar.fromString(Std.string(value)));
  }

  /**
   * Convert a borrowed CPython object reference to a Haxe value.
   * The input reference is not consumed or released.
   */
  public static function fromPy(obj:cpp.RawPointer<cpp.Void>):Dynamic
  {
    return fromPyDepth(obj, 0);
  }

  static function fromPyDepth(obj:cpp.RawPointer<cpp.Void>, depth:Int):Dynamic
  {
    if (obj == null || depth > MAX_DEPTH) return null;

    final typeCode:Int = CPythonExtern.fnfpy_type_of(obj);

    if (typeCode == 0) return null;
    if (typeCode == 1) return CPythonExtern.fnfpy_as_bool(obj) != 0;
    if (typeCode == 2) return CPythonExtern.fnfpy_as_int(obj);
    if (typeCode == 3) return CPythonExtern.fnfpy_as_float(obj);

    if (typeCode == 4)
    {
      // Borrowed pointer owned by the Python unicode object, no free needed.
      var utf8 = CPythonExtern.fnfpy_unicode_utf8(obj);
      if (utf8 == null) return null;
      return utf8.toString();
    }

    if (typeCode == 5 || typeCode == 6)
    {
      final length:Int = CPythonExtern.fnfpy_len(obj);
      var result:Array<Dynamic> = [];
      for (i in 0...length)
      {
        // fnfpy_seq_get returns a new reference.
        var item = CPythonExtern.fnfpy_seq_get(obj, i);
        if (item == null)
        {
          result.push(null);
          continue;
        }
        result.push(fromPyDepth(item, depth + 1));
        CPythonExtern.fnfpy_decref(item);
      }
      return result;
    }

    if (typeCode == 7)
    {
      var result:Dynamic = {};
      final size:Int = CPythonExtern.fnfpy_dict_size(obj);
      for (i in 0...size)
      {
        // Both helpers return borrowed references; do not decref them.
        var keyObj = CPythonExtern.fnfpy_dict_key_at(obj, i);
        var valueObj = CPythonExtern.fnfpy_dict_value_at(obj, i);
        if (keyObj == null) continue;

        var key:String = objectToString(keyObj);
        if (key == null) continue;

        var value:Dynamic = (valueObj != null) ? fromPyDepth(valueObj, depth + 1) : null;
        Reflect.setField(result, key, value);
      }
      return result;
    }

    return objectToString(obj);
  }

  static function objectToString(obj:cpp.RawPointer<cpp.Void>):Null<String>
  {
    var raw = CPythonExtern.fnfpy_str_utf8(obj);
    if (raw == null) return null;

    var result:String = raw.toString();
    CPythonExtern.fnfpy_free_string(raw);
    return result;
  }
}
