#include <Python.h>

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "fnf_python_bridge.h"

namespace
{
fnfpy_log_cb g_log_cb = nullptr;
fnfpy_get_double_cb g_get_double_cb = nullptr;
fnfpy_get_int_cb g_get_int_cb = nullptr;
fnfpy_set_double_cb g_set_double_cb = nullptr;
fnfpy_event_cb g_event_cb = nullptr;
fnfpy_get_property_cb g_get_property_cb = nullptr;
fnfpy_set_property_cb g_set_property_cb = nullptr;

bool g_initialized = false;
char* g_python_home = nullptr;

void log_init_error(const char* step, const char* detail)
{
  char buffer[1024];
  if (detail && detail[0] != '\0')
  {
    snprintf(buffer, sizeof(buffer), "CPython initialization failed during %s: %s", step, detail);
  }
  else
  {
    snprintf(buffer, sizeof(buffer), "CPython initialization failed during %s.", step);
  }
  if (g_log_cb)
  {
    g_log_cb(2, buffer);
  }
  else
  {
    fputs(buffer, stderr);
    fputc('\n', stderr);
  }
}

#if defined(__ANDROID__)
void log_init_status(const char* step, PyStatus status)
{
  char buffer[1024];
  const char* detail = status.err_msg ? status.err_msg : "unknown error";
  if (status.func && status.func[0] != '\0')
  {
    snprintf(buffer, sizeof(buffer), "CPython initialization failed during %s (%s): %s", step, status.func, detail);
  }
  else
  {
    snprintf(buffer, sizeof(buffer), "CPython initialization failed during %s: %s", step, detail);
  }
  if (g_log_cb)
  {
    g_log_cb(2, buffer);
  }
  else
  {
    fputs(buffer, stderr);
    fputc('\n', stderr);
  }
}
#endif

char* copy_utf8(PyObject* unicode)
{
  if (!unicode || !PyUnicode_Check(unicode)) return nullptr;
  const char* utf8 = PyUnicode_AsUTF8(unicode);
  if (!utf8)
  {
    PyErr_Clear();
    return nullptr;
  }
  return strdup(utf8);
}

/* Concatenate all arguments with a single space, converting non-strings with str(). */
char* format_args(PyObject* args)
{
  const Py_ssize_t count = PyTuple_GET_SIZE(args);
  if (count == 1)
  {
    PyObject* text = PyObject_Str(PyTuple_GET_ITEM(args, 0));
    if (!text) return nullptr;
    char* result = copy_utf8(text);
    Py_DecRef(text);
    return result;
  }

  PyObject* parts = PyList_New(count);
  if (!parts) return nullptr;
  for (Py_ssize_t i = 0; i < count; i++)
  {
    PyObject* text = PyObject_Str(PyTuple_GET_ITEM(args, i));
    if (!text)
    {
      Py_DecRef(parts);
      return nullptr;
    }
    PyList_SET_ITEM(parts, i, text); /* steals reference */
  }

  PyObject* separator = PyUnicode_FromString(" ");
  if (!separator)
  {
    Py_DecRef(parts);
    return nullptr;
  }

  PyObject* joined = PyUnicode_Join(separator, parts);
  Py_DecRef(separator);
  Py_DecRef(parts);
  if (!joined) return nullptr;

  char* result = copy_utf8(joined);
  Py_DecRef(joined);
  return result;
}

PyObject* py_fnf_log(PyObject* /*self*/, PyObject* args)
{
  char* message = format_args(args);
  if (!message) return nullptr;
  if (g_log_cb) g_log_cb(0, message);
  free(message);
  Py_RETURN_NONE;
}

PyObject* py_fnf_warn(PyObject* /*self*/, PyObject* args)
{
  char* message = format_args(args);
  if (!message) return nullptr;
  if (g_log_cb) g_log_cb(1, message);
  free(message);
  Py_RETURN_NONE;
}

PyObject* py_fnf_error(PyObject* /*self*/, PyObject* args)
{
  char* message = format_args(args);
  if (!message) return nullptr;
  if (g_log_cb) g_log_cb(2, message);
  free(message);
  Py_RETURN_NONE;
}

PyObject* py_fnf_get_song_position(PyObject* /*self*/, PyObject* /*args*/)
{
  return PyFloat_FromDouble(g_get_double_cb ? g_get_double_cb(0) : 0.0);
}

PyObject* py_fnf_get_bpm(PyObject* /*self*/, PyObject* /*args*/)
{
  return PyFloat_FromDouble(g_get_double_cb ? g_get_double_cb(1) : 0.0);
}

PyObject* py_fnf_get_step(PyObject* /*self*/, PyObject* /*args*/)
{
  return PyLong_FromLong(g_get_int_cb ? g_get_int_cb(0) : 0);
}

PyObject* py_fnf_get_beat(PyObject* /*self*/, PyObject* /*args*/)
{
  return PyLong_FromLong(g_get_int_cb ? g_get_int_cb(1) : 0);
}

PyObject* py_fnf_get_score(PyObject* /*self*/, PyObject* /*args*/)
{
  return PyFloat_FromDouble(g_get_double_cb ? g_get_double_cb(2) : 0.0);
}

PyObject* py_fnf_get_health(PyObject* /*self*/, PyObject* /*args*/)
{
  return PyFloat_FromDouble(g_get_double_cb ? g_get_double_cb(3) : 0.0);
}

PyObject* py_fnf_set_health(PyObject* /*self*/, PyObject* args)
{
  double value = 0.0;
  if (!PyArg_ParseTuple(args, "d", &value)) return nullptr;
  if (g_set_double_cb) g_set_double_cb(0, value);
  Py_RETURN_NONE;
}

PyObject* py_fnf_set_camera_zoom(PyObject* /*self*/, PyObject* args)
{
  double value = 0.0;
  if (!PyArg_ParseTuple(args, "d", &value)) return nullptr;
  if (g_set_double_cb) g_set_double_cb(1, value);
  Py_RETURN_NONE;
}

PyObject* py_fnf_trigger_event(PyObject* /*self*/, PyObject* args)
{
  const char* name = nullptr;
  PyObject* value = Py_None;
  if (!PyArg_ParseTuple(args, "s|O", &name, &value)) return nullptr;
  if (g_event_cb) g_event_cb(name, value);
  Py_RETURN_NONE;
}

PyObject* py_fnf_get_property(PyObject* /*self*/, PyObject* args)
{
  const char* path = nullptr;
  if (!PyArg_ParseTuple(args, "s", &path)) return nullptr;
  if (g_get_property_cb)
  {
    void* result = g_get_property_cb(path);
    if (result) return reinterpret_cast<PyObject*>(result);
  }
  Py_RETURN_NONE;
}

PyObject* py_fnf_set_property(PyObject* /*self*/, PyObject* args)
{
  const char* path = nullptr;
  PyObject* value = nullptr;
  if (!PyArg_ParseTuple(args, "sO", &path, &value)) return nullptr;
  int result = g_set_property_cb ? g_set_property_cb(path, value) : 0;
  return PyLong_FromLong(result);
}

PyMethodDef g_fnf_methods[] = {
    {"log", py_fnf_log, METH_VARARGS, "Write an informational log message through the FNF logger."},
    {"warn", py_fnf_warn, METH_VARARGS, "Write a warning log message through the FNF logger."},
    {"error", py_fnf_error, METH_VARARGS, "Write an error log message through the FNF logger."},
    {"get_song_position", py_fnf_get_song_position, METH_NOARGS, "Current song position in milliseconds."},
    {"get_bpm", py_fnf_get_bpm, METH_NOARGS, "Current BPM."},
    {"get_step", py_fnf_get_step, METH_NOARGS, "Current step."},
    {"get_beat", py_fnf_get_beat, METH_NOARGS, "Current beat."},
    {"get_score", py_fnf_get_score, METH_NOARGS, "Current song score."},
    {"get_health", py_fnf_get_health, METH_NOARGS, "Current player health."},
    {"set_health", py_fnf_set_health, METH_VARARGS, "Set the player health."},
    {"set_camera_zoom", py_fnf_set_camera_zoom, METH_VARARGS, "Set the gameplay camera zoom."},
    {"trigger_event", py_fnf_trigger_event, METH_VARARGS, "Dispatch an event to Python on_event hooks."},
    {"get_property", py_fnf_get_property, METH_VARARGS, "Safely read a PlayState property by dotted path."},
    {"set_property", py_fnf_set_property, METH_VARARGS, "Safely write a PlayState property by dotted path."},
    {nullptr, nullptr, 0, nullptr},
};

PyModuleDef g_fnf_module = {
    PyModuleDef_HEAD_INIT,
    "fnf",
    "Friday Night Funkin' Python scripting API.",
    -1,
    g_fnf_methods,
    nullptr,
    nullptr,
    nullptr,
    nullptr,
};
} // namespace

PyMODINIT_FUNC PyInit_fnf(void)
{
  return PyModule_Create(&g_fnf_module);
}

extern "C" {

void fnfpy_install_callbacks(fnfpy_log_cb log_cb, fnfpy_get_double_cb get_double_cb, fnfpy_get_int_cb get_int_cb,
                             fnfpy_set_double_cb set_double_cb, fnfpy_event_cb event_cb, fnfpy_get_property_cb get_property_cb,
                             fnfpy_set_property_cb set_property_cb)
{
  g_log_cb = log_cb;
  g_get_double_cb = get_double_cb;
  g_get_int_cb = get_int_cb;
  g_set_double_cb = set_double_cb;
  g_event_cb = event_cb;
  g_get_property_cb = get_property_cb;
  g_set_property_cb = set_property_cb;
}

void fnfpy_set_home(const char* home)
{
  free(g_python_home);
  g_python_home = nullptr;
  if (home && home[0] != '\0')
  {
    g_python_home = strdup(home);
  }
}

int fnfpy_init(void)
{
  if (g_initialized && Py_IsInitialized()) return 0;
  if (Py_IsInitialized())
  {
    g_initialized = true;
    return 0;
  }

  if (PyImport_AppendInittab("fnf", &PyInit_fnf) == -1) return -1;

#if defined(__ANDROID__)
  if (!g_python_home || g_python_home[0] == '\0')
  {
    log_init_error("configuration", "Android Python home directory is not set.");
    return -3;
  }

  PyConfig config;
  PyConfig_InitPythonConfig(&config);
  config.write_bytecode = 0;

  char* argv[] = {const_cast<char*>(""), nullptr};
  PyStatus status = PyConfig_SetBytesArgv(&config, 1, argv);
  if (PyStatus_Exception(status))
  {
    log_init_status("PyConfig_SetBytesArgv", status);
    PyConfig_Clear(&config);
    return -4;
  }

  status = PyConfig_SetBytesString(&config, &config.home, g_python_home);
  if (PyStatus_Exception(status))
  {
    log_init_status("PyConfig_SetBytesString(home)", status);
    PyConfig_Clear(&config);
    return -5;
  }

  status = Py_InitializeFromConfig(&config);
  if (PyStatus_Exception(status))
  {
    log_init_status("Py_InitializeFromConfig", status);
    PyConfig_Clear(&config);
    return -6;
  }
  PyConfig_Clear(&config);

  if (!Py_IsInitialized())
  {
    log_init_error("Py_InitializeFromConfig", "interpreter is not initialized after configuration.");
    return -2;
  }
#else
  Py_InitializeEx(0);
  if (!Py_IsInitialized()) return -2;
#endif

  /* Keep mod folders clean and avoid write failures on read-only installs. */
  PyObject* sys_module = PyImport_ImportModule("sys");
  if (sys_module)
  {
    PyObject* flag = PyBool_FromLong(1);
    if (flag)
    {
      PyObject_SetAttrString(sys_module, "dont_write_bytecode", flag);
      Py_DecRef(flag);
    }
    Py_DecRef(sys_module);
  }
  PyErr_Clear();

  /* Release the GIL; every Haxe -> Python entry point reacquires it explicitly. */
  PyEval_SaveThread();
  g_initialized = true;
  return 0;
}

int fnfpy_is_initialized(void)
{
  return (g_initialized && Py_IsInitialized()) ? 1 : 0;
}

int fnfpy_finalize(void)
{
  if (!g_initialized) return 0;
  g_initialized = false;
  if (!Py_IsInitialized()) return 0;

  PyGILState_STATE gil_state = PyGILState_Ensure();
  (void)gil_state;
  int result = Py_FinalizeEx();
  return result;
}

int fnfpy_gil_ensure(void)
{
  return static_cast<int>(PyGILState_Ensure());
}

void fnfpy_gil_release(int state)
{
  PyGILState_Release(static_cast<PyGILState_STATE>(state));
}

void* fnfpy_module_new(const char* name, const char* filename)
{
  const char* module_name = (name && name[0]) ? name : "fnf_python_script";
  PyObject* module = PyModule_New(module_name);
  if (!module) return nullptr;
  if (filename)
  {
    PyObject* file_obj = PyUnicode_FromString(filename);
    if (file_obj)
    {
      if (PyObject_SetAttrString(module, "__file__", file_obj) != 0) PyErr_Clear();
      Py_DecRef(file_obj);
    }
    else
    {
      PyErr_Clear();
    }
  }

  /* Register the script as its own module (never __main__) so dataclasses,
   * typing and traceback helpers can resolve the module by __name__. */
  PyObject* modules = PyImport_GetModuleDict();
  if (modules)
  {
    if (PyDict_SetItemString(modules, module_name, module) != 0) PyErr_Clear();
  }
  else
  {
    PyErr_Clear();
  }
  return module;
}

void fnfpy_module_unregister(const char* name)
{
  if (!name || !name[0] || !Py_IsInitialized()) return;
  PyObject* modules = PyImport_GetModuleDict();
  if (!modules)
  {
    PyErr_Clear();
    return;
  }
  if (PyDict_DelItemString(modules, name) != 0) PyErr_Clear();
}

int fnfpy_module_exec(void* module_handle, const char* source, const char* filename)
{
  if (!module_handle || !source) return -1;
  PyObject* module = reinterpret_cast<PyObject*>(module_handle);
  PyObject* code = Py_CompileString(source, filename ? filename : "<python>", Py_file_input);
  if (!code) return -1;

  PyObject* dict = PyModule_GetDict(module);
  if (!dict)
  {
    Py_DecRef(code);
    return -1;
  }

  PyObject* result = PyEval_EvalCode(code, dict, dict);
  Py_DecRef(code);
  if (!result) return -1;
  Py_DecRef(result);
  return 0;
}

void* fnfpy_get_hook(void* module_handle, const char* name)
{
  if (!module_handle || !name) return nullptr;
  PyObject* obj = PyObject_GetAttrString(reinterpret_cast<PyObject*>(module_handle), name);
  if (!obj)
  {
    PyErr_Clear();
    return nullptr;
  }
  if (!PyCallable_Check(obj))
  {
    Py_DecRef(obj);
    return nullptr;
  }
  return obj;
}

void* fnfpy_call0(void* callable)
{
  if (!callable) return nullptr;
  return PyObject_CallObject(reinterpret_cast<PyObject*>(callable), nullptr);
}

void* fnfpy_call1(void* callable, void* arg0)
{
  if (!callable) return nullptr;
  PyObject* args = PyTuple_Pack(1, arg0 ? reinterpret_cast<PyObject*>(arg0) : Py_None);
  if (!args) return nullptr;
  PyObject* result = PyObject_CallObject(reinterpret_cast<PyObject*>(callable), args);
  Py_DecRef(args);
  return result;
}

void* fnfpy_call2(void* callable, void* arg0, void* arg1)
{
  if (!callable) return nullptr;
  PyObject* args = PyTuple_Pack(2, arg0 ? reinterpret_cast<PyObject*>(arg0) : Py_None, arg1 ? reinterpret_cast<PyObject*>(arg1) : Py_None);
  if (!args) return nullptr;
  PyObject* result = PyObject_CallObject(reinterpret_cast<PyObject*>(callable), args);
  Py_DecRef(args);
  return result;
}

char* fnfpy_fetch_traceback(void)
{
  if (!PyErr_Occurred()) return nullptr;

  PyObject* ptype = nullptr;
  PyObject* pvalue = nullptr;
  PyObject* ptraceback = nullptr;
  PyErr_Fetch(&ptype, &pvalue, &ptraceback);
  PyErr_NormalizeException(&ptype, &pvalue, &ptraceback);

  if (pvalue && ptraceback && PyExceptionInstance_Check(pvalue))
  {
    if (PyException_SetTraceback(pvalue, ptraceback) != 0) PyErr_Clear();
  }

  PyObject* formatted = nullptr;
  PyObject* traceback_module = PyImport_ImportModule("traceback");
  if (traceback_module)
  {
    PyObject* format_exception = PyObject_GetAttrString(traceback_module, "format_exception");
    if (format_exception)
    {
      if (pvalue)
      {
        /* Python 3.10+ supports format_exception(exc). */
        formatted = PyObject_CallFunctionObjArgs(format_exception, pvalue, nullptr);
        if (!formatted)
        {
          PyErr_Clear();
          formatted = PyObject_CallFunctionObjArgs(format_exception, ptype ? ptype : Py_None, pvalue,
                                                    ptraceback ? ptraceback : Py_None, nullptr);
        }
      }
      else if (ptype)
      {
        formatted = PyObject_CallFunctionObjArgs(format_exception, ptype, pvalue ? pvalue : Py_None, ptraceback ? ptraceback : Py_None, nullptr);
      }
      Py_DecRef(format_exception);
    }
    Py_DecRef(traceback_module);
  }
  if (!formatted) PyErr_Clear();

  PyObject* text = nullptr;
  if (formatted)
  {
    PyObject* empty = PyUnicode_FromString("");
    if (empty)
    {
      text = PyUnicode_Join(empty, formatted);
      Py_DecRef(empty);
    }
    Py_DecRef(formatted);
  }

  if (!text && pvalue)
  {
    text = PyObject_Str(pvalue);
  }
  if (!text && ptype)
  {
    text = PyObject_Str(ptype);
  }

  char* result = nullptr;
  if (text)
  {
    result = copy_utf8(text);
    Py_DecRef(text);
  }
  if (!result) result = strdup("Unknown Python error");

  PyErr_Clear();
  Py_XDECREF(ptype);
  Py_XDECREF(pvalue);
  Py_XDECREF(ptraceback);
  return result;
}

void fnfpy_free_string(const char* str)
{
  free(const_cast<char*>(str));
}

void fnfpy_incref(void* obj)
{
  if (obj) Py_IncRef(reinterpret_cast<PyObject*>(obj));
}

void fnfpy_decref(void* obj)
{
  if (obj) Py_DecRef(reinterpret_cast<PyObject*>(obj));
}

void fnfpy_clear_error(void)
{
  if (PyErr_Occurred()) PyErr_Clear();
}

void* fnfpy_new_none(void)
{
  return Py_NewRef(Py_None);
}

void* fnfpy_new_bool(int value)
{
  return PyBool_FromLong(value ? 1 : 0);
}

void* fnfpy_new_int(int value)
{
  return PyLong_FromLong(value);
}

void* fnfpy_new_float(double value)
{
  return PyFloat_FromDouble(value);
}

void* fnfpy_new_str(const char* value)
{
  return PyUnicode_FromString(value ? value : "");
}

void* fnfpy_new_list(void)
{
  return PyList_New(0);
}

void* fnfpy_list_append(void* list_handle, void* item_handle)
{
  if (!list_handle) return nullptr;
  if (!item_handle) item_handle = Py_None;
  if (PyList_Append(reinterpret_cast<PyObject*>(list_handle), reinterpret_cast<PyObject*>(item_handle)) != 0)
  {
    PyErr_Clear();
  }
  return list_handle;
}

void* fnfpy_new_dict(void)
{
  return PyDict_New();
}

void* fnfpy_dict_set(void* dict_handle, const char* key, void* value_handle)
{
  if (!dict_handle || !key) return nullptr;
  if (!value_handle) value_handle = Py_None;
  if (PyDict_SetItemString(reinterpret_cast<PyObject*>(dict_handle), key, reinterpret_cast<PyObject*>(value_handle)) != 0)
  {
    PyErr_Clear();
  }
  return dict_handle;
}

int fnfpy_type_of(void* obj)
{
  if (!obj) return 0;
  PyObject* o = reinterpret_cast<PyObject*>(obj);
  if (o == Py_None) return 0;
  if (PyBool_Check(o)) return 1;
  if (PyLong_Check(o)) return 2;
  if (PyFloat_Check(o)) return 3;
  if (PyUnicode_Check(o)) return 4;
  if (PyList_Check(o)) return 5;
  if (PyTuple_Check(o)) return 6;
  if (PyDict_Check(o)) return 7;
  return 8;
}

int fnfpy_len(void* obj)
{
  if (!obj) return 0;
  Py_ssize_t length = PySequence_Size(reinterpret_cast<PyObject*>(obj));
  if (length < 0)
  {
    PyErr_Clear();
    return 0;
  }
  return static_cast<int>(length);
}

void* fnfpy_seq_get(void* seq, int index)
{
  if (!seq) return nullptr;
  PyObject* item = PySequence_GetItem(reinterpret_cast<PyObject*>(seq), index);
  if (!item)
  {
    PyErr_Clear();
    return nullptr;
  }
  return item;
}

int fnfpy_dict_size(void* dict)
{
  if (!dict) return 0;
  Py_ssize_t size = PyDict_Size(reinterpret_cast<PyObject*>(dict));
  if (size < 0)
  {
    PyErr_Clear();
    return 0;
  }
  return static_cast<int>(size);
}

void* fnfpy_dict_key_at(void* dict, int index)
{
  if (!dict || index < 0) return nullptr;
  PyObject* d = reinterpret_cast<PyObject*>(dict);
  Py_ssize_t pos = 0;
  PyObject* key = nullptr;
  PyObject* value = nullptr;
  int i = 0;
  while (PyDict_Next(d, &pos, &key, &value))
  {
    if (i == index) return key;
    i++;
  }
  return nullptr;
}

void* fnfpy_dict_value_at(void* dict, int index)
{
  if (!dict || index < 0) return nullptr;
  PyObject* d = reinterpret_cast<PyObject*>(dict);
  Py_ssize_t pos = 0;
  PyObject* key = nullptr;
  PyObject* value = nullptr;
  int i = 0;
  while (PyDict_Next(d, &pos, &key, &value))
  {
    if (i == index) return value;
    i++;
  }
  return nullptr;
}

int fnfpy_as_bool(void* obj)
{
  if (!obj) return 0;
  int result = PyObject_IsTrue(reinterpret_cast<PyObject*>(obj));
  if (result < 0)
  {
    PyErr_Clear();
    return 0;
  }
  return result ? 1 : 0;
}

int fnfpy_as_int(void* obj)
{
  if (!obj) return 0;
  PyObject* o = reinterpret_cast<PyObject*>(obj);
  if (PyBool_Check(o)) return o == Py_True ? 1 : 0;
  if (PyLong_Check(o))
  {
    long result = PyLong_AsLong(o);
    if (result == -1 && PyErr_Occurred())
    {
      PyErr_Clear();
      return 0;
    }
    return static_cast<int>(result);
  }
  if (PyFloat_Check(o))
  {
    double value = PyFloat_AsDouble(o);
    if (value == -1.0 && PyErr_Occurred())
    {
      PyErr_Clear();
      return 0;
    }
    return static_cast<int>(value);
  }
  return 0;
}

double fnfpy_as_float(void* obj)
{
  if (!obj) return 0.0;
  PyObject* o = reinterpret_cast<PyObject*>(obj);
  if (PyBool_Check(o)) return o == Py_True ? 1.0 : 0.0;
  double result = PyFloat_AsDouble(o);
  if (result == -1.0 && PyErr_Occurred())
  {
    PyErr_Clear();
    return 0.0;
  }
  return result;
}

char* fnfpy_str_utf8(void* obj)
{
  if (!obj) return strdup("");
  PyObject* text = PyObject_Str(reinterpret_cast<PyObject*>(obj));
  if (!text)
  {
    PyErr_Clear();
    return nullptr;
  }
  char* result = copy_utf8(text);
  Py_DecRef(text);
  return result;
}

const char* fnfpy_unicode_utf8(void* obj)
{
  if (!obj) return nullptr;
  PyObject* o = reinterpret_cast<PyObject*>(obj);
  if (!PyUnicode_Check(o)) return nullptr;
  const char* utf8 = PyUnicode_AsUTF8(o);
  if (!utf8)
  {
    PyErr_Clear();
    return nullptr;
  }
  return utf8;
}

} // extern "C"
