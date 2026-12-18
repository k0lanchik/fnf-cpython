#ifndef FNF_PYTHON_BRIDGE_H
#define FNF_PYTHON_BRIDGE_H

#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

/*
 * C ABI between the hxcpp/Haxe side and the embedded CPython runtime.
 *
 * All Python objects are passed across this boundary as opaque void* handles
 * (PyObject*). Unless explicitly documented otherwise, helper functions expect
 * the calling thread to already hold the Python GIL via fnfpy_gil_ensure().
 */

typedef void (*fnfpy_log_cb)(int level, const char* msg);
typedef double (*fnfpy_get_double_cb)(int id);
typedef int (*fnfpy_get_int_cb)(int id);
typedef void (*fnfpy_set_double_cb)(int id, double value);
typedef void (*fnfpy_event_cb)(const char* name, void* value_dict);
typedef void* (*fnfpy_get_property_cb)(const char* path);
typedef int (*fnfpy_set_property_cb)(const char* path, void* value);

void fnfpy_install_callbacks(fnfpy_log_cb log_cb, fnfpy_get_double_cb get_double_cb, fnfpy_get_int_cb get_int_cb,
                             fnfpy_set_double_cb set_double_cb, fnfpy_event_cb event_cb, fnfpy_get_property_cb get_property_cb,
                             fnfpy_set_property_cb set_property_cb);

/* Runtime lifecycle. fnfpy_set_home configures the Python home on Android before init;
 * fnfpy_init registers the built-in "fnf" module and releases the GIL. */
void fnfpy_set_home(const char* home);
int fnfpy_init(void);
int fnfpy_is_initialized(void);
int fnfpy_finalize(void);

int fnfpy_gil_ensure(void);
void fnfpy_gil_release(int state);

/* Module handling. */
void* fnfpy_module_new(const char* name, const char* filename);
void fnfpy_module_unregister(const char* name);
int fnfpy_module_exec(void* module, const char* source, const char* filename);
void* fnfpy_get_hook(void* module, const char* name);

/* Callables. Arguments are borrowed; the returned value is a new reference or NULL on error. */
void* fnfpy_call0(void* callable);
void* fnfpy_call1(void* callable, void* arg0);
void* fnfpy_call2(void* callable, void* arg0, void* arg1);

/* Error handling. Both return malloc'ed strings; free with fnfpy_free_string(). */
char* fnfpy_fetch_traceback(void);
void fnfpy_free_string(const char* str);

/* Reference counting and error state. */
void fnfpy_incref(void* obj);
void fnfpy_decref(void* obj);
void fnfpy_clear_error(void);

/* Object builders. All return new references. */
void* fnfpy_new_none(void);
void* fnfpy_new_bool(int value);
void* fnfpy_new_int(int value);
void* fnfpy_new_float(double value);
void* fnfpy_new_str(const char* value);
void* fnfpy_new_list(void);
void* fnfpy_list_append(void* list, void* item);
void* fnfpy_new_dict(void);
void* fnfpy_dict_set(void* dict, const char* key, void* value);

/* Object inspection. Type codes: 0=None, 1=bool, 2=int, 3=float, 4=str, 5=list, 6=tuple, 7=dict, 8=other. */
int fnfpy_type_of(void* obj);
int fnfpy_len(void* obj);
void* fnfpy_seq_get(void* seq, int index);
int fnfpy_dict_size(void* dict);
void* fnfpy_dict_key_at(void* dict, int index);
void* fnfpy_dict_value_at(void* dict, int index);
int fnfpy_as_bool(void* obj);
int fnfpy_as_int(void* obj);
double fnfpy_as_float(void* obj);
char* fnfpy_str_utf8(void* obj);
const char* fnfpy_unicode_utf8(void* obj);

#ifdef __cplusplus
}
#endif

#endif /* FNF_PYTHON_BRIDGE_H */
