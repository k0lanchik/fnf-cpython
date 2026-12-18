# FNF v-slice + встроенный CPython — сборка APK через GitHub Actions

Собирает **Friday Night Funkin' v-slice** (по умолчанию `v0.8.7`) для Android со встроенным
CPython для Python-модов. **8D-аудио в сборку не добавляется.**

## Что делает сборка

1. Клонирует `FunkinCrew/Funkin` указанного тега и публичные сабмодули ассетов.
2. Устанавливает Haxe-зависимости и применяет патч встроенного CPython-скриптинга
   (`scripts/apply_python_scripting.py`).
3. Кросс-компилирует настоящий **CPython `3.13.18`** под Android NDK официальным скриптом
   `Android/android.py`: собирает build-Python для хоста, затем `arm64-v8a` (и `armeabi-v7a`,
   если включён параметр) с внешними зависимостями (OpenSSL, SQLite, libffi, bzip2, xz).
   Готовые `libpython3.13.so` и `lib{crypto,ssl,sqlite3}_python.so` упаковываются в `jniLibs`
   через Lime NDLL, а стандартная библиотека (`stdlib` + `lib-dynload/*.so`) — в asset
   `assets/python3.13.zip`.
4. Меняет `applicationId`, чтобы сборка ставилась рядом с официальной игрой:
   `com.<ваш-github-логин>.fnfcpython`.
5. Отключает рекламу, IAP/IAR, age signals и Newgrounds-интеграцию — для офлайн-сборки они не нужны.
6. Собирает **release APK**, подписывает сгенерированным одноразовым ключом и публикует в GitHub Releases.

В APK попадает реальный CPython C API (не MicroPython/Transcrypt/Brython и без внешнего
процесса `python3`): при первом запуске `PythonAssetUtil` распаковывает stdlib из
`assets/python3.13.zip` в `filesDir/python`, после чего `PythonScriptManager` инициализирует
CPython через `PyConfig` (`home`, `argv`), а `.py`-скрипты из `mods` работают через Polymod
из коробки.

## Запуск

1. Откройте вкладку **Actions** → **Build FNF CPython APK** → **Run workflow**.
2. Параметры:
   - `fnf_ref` — тег/ветка FNF (по умолчанию `v0.8.7`);
   - `include_armv7` — собрать ещё и 32-битную ARM-версию (дольше примерно в 2 раза).
3. Готовый APK появится в **Releases** (тег `fnf-<номер сборки>`), а также временно в артефактах workflow.

Сборка идёт на `ubuntu-latest`: Android SDK/NDK r29, JDK 17, Haxe 4.3.7, HaxeFlixel/Lime из `hmm.json`.
Первый запуск обычно занимает **2–3 часа** (включая кросс-сборку CPython), повторные — быстрее за счёт кэша.

В том же workflow есть отдельная job **Linux host build + CPython smoke test**: она собирает
Linux-таргет `cpp` с реально встроенным CPython, проверяет `ldd`/`readelf` на `libpython` и
запускает headless smoke-тесты `scripts/run_python_smoke.py` (`end` и `reset`) под `xvfb-run`.

## Установка

- Нужен Android 9+ (`minSdk 28`).
- Скачайте `FNF-<версия>-arm64.apk` из Releases.
- У сборки другой `applicationId` (`com.<логин>.fnfcpython`), поэтому она ставится рядом
  с официальной FNF и не конфликтует с ней. Если у вас уже стоит предыдущая сборка этого
  репозитория, её нужно удалить: каждый запуск генерирует новый ключ, и Android не даст
  обновить приложение с другой подписью.
- APK подписан одноразовым ключом. Для постоянного ключа добавьте его в secrets и поменяйте шаг
  генерации `keystore`.

## Встроенный CPython для Python-модов

Сборка умеет встраивать настоящий CPython (C API, `libpython`) в C++ таргет игры без MicroPython,
Transcrypt, Brython и без запуска внешнего процесса `python3`. Python-скрипты модов работают рядом
с ванильным HScript/Polymod и не меняют поведение игры, если `.py`-файлов нет.

### Как применяется патч

`python3 scripts/apply_python_scripting.py fnf` идемпотентно:

1. Копирует мост в `fnf/source/funkin/modding/python/`:
   `CPythonExtern.hx`, `PythonConversion.hx`, `PythonScript.hx`, `PythonScriptManager.hx`,
   `fnf_python_bridge.h`, `fnf_python_bridge.cpp`, `Build.xml`, а также Android-хелпер
   `funkin/util/PythonAssetUtil.java` в `fnf/source/funkin/external/android/java/`.
2. Патчит `project.hxp`:
   - для desktop (`linux`/`macos`/`windows`) находит заголовки и библиотеку CPython
     (`python3-dev`/`python3-config` или переменные `FNF_PYTHON_INCLUDE_DIR`,
     `FNF_PYTHON_LIB_DIR`, `FNF_PYTHON_LIB_NAME`);
   - для Android использует переменные `FNF_PYTHON_LIB_NAME`, `FNF_PYTHON_STDLIB_ZIP`,
     `FNF_PYTHON_ANDROID_NDLL_DIR`, `FNF_PYTHON_INCLUDE_DIR_ARM64`, `FNF_PYTHON_LIB_DIR_ARM64`
     (и `_ARMV7`-аналоги, если armv7 не исключён через `-DEXCLUDE_ARMV7`), проверяет наличие
     `Python.h`, `libpython*.so` и NDLL-файлов, регистрирует NDLL `python3.13`,
     `crypto_python`, `ssl_python`, `sqlite3_python` для копирования в `jniLibs` и добавляет
     asset `python3.13.zip`;
   - выставляет haxedef `python_scripting` и переменные окружения для `Build.xml`.
   При `-DNO_PYTHON_SCRIPTING` CPython не требуется, пакет `funkin.modding.python.*`
   исключается из сборки, и игра ведёт себя как ванильная.
3. Патчит `InitState.hx` (однократная инициализация CPython в `PythonScriptManager.init()`),
   `Main.hx` (`Py_FinalizeEx` при выходе) и `PlayState.hx` (хуки `create/update/stepHit/beatHit`,
   события нот/песен, горячая перезагрузка при retry и очистка при `destroy`/`close`).
4. Копирует тестовый мини-мод `example_mods/python_smoke_test/`.

### API для `.py`-модов

- Автообнаружение через Polymod: `<mod>/scripts/**/*.py`,
  `<mod>/songs/<songId>/scripts/**/*.py`, `<mod>/data/stages/<stageId>/**/*.py`,
  `<mod>/data/characters/<charId>/**/*.py`, `<mod>/data/notetypes/<noteStyleId>/**/*.py`
  (и fallback `data/notestyles/<noteStyleId>`).
- Каждый `.py` выполняется как отдельный `types.ModuleType` (не `__main__`), с `__file__`.
- Хуки (вызываются только если определены): `on_create`, `on_create_post`, `on_update(elapsed)`,
  `on_update_post(elapsed)`, `on_beat_hit(beat)`, `on_step_hit(step)`, `on_song_start`,
  `on_song_end`, `on_note_hit(note_data)`, `on_note_miss(note_data)`, `on_event(name, value)`,
  `on_destroy`.
- Встроенный модуль `fnf`: `log`, `warn`, `error`, `get_song_position`, `get_bpm`, `get_step`,
  `get_beat`, `get_score`, `get_health`, `set_health`, `set_camera_zoom`, `trigger_event(name, value)`,
  `get_property(path)`, `set_property(path, value)`.
- Конвертация значений: `None` ↔ `Null`, `bool` ↔ `Bool`, `int` ↔ `Int`, `float` ↔ `Float`,
  `str` ↔ `String`, `list` ↔ `Array`, `dict` ↔ `Map`/анонимные структуры.
- Ошибки Python перехватываются, в лог печатается traceback с файлом и именем хука; игра не падает.
  После 3 подряд ошибок одного хука он отключается только для этого скрипта с предупреждением.
- При `restartSong`/retry скрипты перезагружаются с диска без перезапуска игры; при
  `PlayState.destroy` вызывается `on_destroy()`, ссылки `Py_DecRef` освобождаются, модули
  удаляются из `sys.modules`.

### Сборка

Для Linux/desktop `cpp` нужен пакет `python3-dev` (заголовки и `libpython`). Если `python3-config`
не подходит, задайте явно:

```bash
export FNF_PYTHON_INCLUDE_DIR=/usr/include/python3.12
export FNF_PYTHON_LIB_DIR=/usr/lib/x86_64-linux-gnu
export FNF_PYTHON_LIB_NAME=python3.12
haxelib run lime build linux -debug
```

Патч также понимает `FNF_PYTHON_CONFIG`/`PYTHON_CONFIG` (путь к `python3-config`), а по умолчанию
сам ищет системный `python3-config` (сначала `/usr/bin/python3-config` и versioned
`/usr/bin/python3.X-config`, затем `python3-config` из `PATH`).

Проверенная headless-сборка Linux-таргета (на `aarch64`/Debian, CPython 3.14):

```bash
haxelib run lime build linux -debug -DSONG=bopeebo
```

`-DSONG=bopeebo` — отладочный авто-старт песни (патч делает его null-safe), удобен для
автоматического smoke-теста. Без него собирается обычный запуск с меню:
`haxelib run lime build linux -debug`.

Для сборки и запуска под headless Linux/Xvfb нужны:

- `python3-dev` (и `python3`) — заголовки и `libpython` для встраивания CPython;
- dev-пакеты X11/GL/ALSA/Pulse/Wayland и `libvlc-dev libvlccore-dev` — для Lime host NDLL и hxvlc;
- `vlc-plugin-base` — **обязательные runtime-плагины VLC**: без них async-инициализация hxvlc
  бросает необработанное исключение и процесс падает;
- `xvfb` и `xdotool` — для управления окном в smoke-тесте.

Запуск без физического дисплея:

```bash
LIBGL_ALWAYS_SOFTWARE=1 ALSOFT_DRIVERS=null SDL_VIDEODRIVER=x11 \
  xvfb-run -a -s "-screen 0 1280x720x24" \
  ./fnf/export/debug/linux/bin/Funkin
```

Под software-рендерингом (llvmpipe) старт до `PlayState` занимает около двух минут — это
ожидаемо для headless-стенда.

Жизненный цикл CPython: на Android `PyConfig` задаёт `home` (распакованный stdlib) и `argv`,
`write_bytecode = 0`; на desktop используется `Py_InitializeEx(0)`. После инициализации GIL
освобождается (`PyEval_SaveThread()`), каждый вход из Haxe в Python берёт GIL через
`PyGILState_Ensure/Release`, при выходе вызывается `Py_FinalizeEx`.

Без Python-скриптинга (ванильная сборка без `libpython` и моста):

```bash
haxelib run lime build linux -debug -DNO_PYTHON_SCRIPTING -DSONG=bopeebo
```

При `-DNO_PYTHON_SCRIPTING` CPython не ищется и не линкуется, пакет `funkin.modding.python.*`
исключается из Haxe-сборки, в `ldd`/`readelf` бинарника нет `libpython`/моста, а игра работает
как ванильная. Этим же флагом можно собрать Android без Python (тогда не требуются
`FNF_PYTHON_*` и stdlib-ассет).

### Android

Android-сборка в workflow (`Build FNF CPython APK`) включает Python по умолчанию:

- **Кросс-сборка CPython.** Скачивается исходник CPython `3.13.18`; NDK r29 из
  `nttld/setup-ndk` пробрасывается в `$ANDROID_HOME/ndk/27.3.13750724` (симлинк + маркер
  `package.xml`), чтобы официальный `Android/android-env.sh` не скачивал NDK 27.3 через
  `sdkmanager`. С `ANDROID_API_LEVEL=28` выполняются `android.py configure-build`,
  `make-build`, `pythoninfo-build`, затем для каждого ABI `configure-host`/`make-host`
  (`aarch64-linux-android`, при `include_armv7=true` также `arm-linux-androideabi`).
  Зависимости (`bzip2`, `libffi`, `openssl`, `sqlite`, `xz`) скачиваются из
  `beeware/cpython-android-source-deps`.
- **Упаковка runtime.** `scripts/package_android_python.py` собирает единый
  `python3.13.zip` с корнем `lib/python3.13/` (stdlib + `lib-dynload/*.so` для выбранных ABI,
  без `__pycache__`, `test`, `idlelib`, `tkinter`, `ensurepip`, `venv`, `site-packages`,
  `config-*`), проверяет целостность и наличие `os.py`, `encodings/__init__.py`,
  `lib-dynload` и `_sysconfigdata__android_*.py`. `libpython3.13.so` и
  `lib{crypto,ssl,sqlite3}_python.so` стейджатся как NDLL (`-64.so` / `-v7.so`).
- **В APK.** Lime копирует NDLL в `jniLibs/<abi>/lib<name>.so` и asset в
  `assets/python3.13.zip`; `GameActivity.getLibraries()` загружает `python3.13`,
  `crypto_python`, `ssl_python`, `sqlite3_python` до `ApplicationMain`.
- **При запуске.** `PythonAssetUtil.preparePythonHome()` (JNI из `PythonScriptManager.init()`)
  задаёт `TMPDIR` в `cacheDir`, безопасно (с zip-slip проверкой) распаковывает
  `assets/python3.13.zip` в `filesDir/python` и проверяет sentinel
  `lib/python3.13/encodings/__init__.py`, затем `fnfpy_set_home()` передаёт путь в
  `PyConfig.home`. Скрипты и `lib-dynload` загружаются из `filesDir/python`.
- **ABI.** По умолчанию только `arm64-v8a` (`-arm64 -DEXCLUDE_ARMV7`); с `include_armv7=true`
  собираются `arm64-v8a` и `armeabi-v7a`. Проверка APK в workflow проверяет наличие
  `libpython3.13.so`/`lib*_python.so`, `libApplicationMain.so` с `NEEDED libpython3.13.so`,
  `assets/python3.13.zip` и отсутствие 8D-артефактов.

Для локальной Android-сборки с Python задайте `FNF_PYTHON_LIB_NAME=python3.13`,
`FNF_PYTHON_STDLIB_ZIP=<path>/python3.13.zip`, `FNF_PYTHON_ANDROID_NDLL_DIR=<stage>/ndll`,
`FNF_PYTHON_INCLUDE_DIR_ARM64`, `FNF_PYTHON_LIB_DIR_ARM64` (и `_ARMV7` для armv7), а также
`ANDROID_SETUP=true` и пути SDK/NDK, после чего `haxelib run lime build android -release`.

### Smoke-тест

Мини-мод `example_mods/python_smoke_test/` (копируется патчером в `fnf/example_mods/`) проверяет:

- `sys.implementation.name == "cpython"`, импорты `json`, `math`, `random`, `dataclasses`;
- отдельные модули `types.ModuleType` (`fnf_script_N`, не `__main__`) для каждого `.py`;
- автообнаружение всех 8 скриптов: глобальные `scripts/`, `songs/bopeebo/scripts/`, stage,
  character, notetype и fallback `data/notestyles/`;
- `fnf.get_property/set_property`, `fnf.trigger_event` → `on_event` во все скрипты;
- хуки `on_create`, `on_create_post`, `on_update`, `on_update_post`, `on_step_hit`, `on_beat_hit`,
  `on_song_start`, `on_song_end`, `on_note_hit`, `on_note_miss`, `on_event`, `on_destroy`;
- намеренное исключение в `smoke_broken.py`: 3 traceback с файлом и хуком, затем отключение
  только этого хука с предупреждением, без падения игры;
- горячую перезагрузку при `Restart Song` (повторный `on_create` без повторной инициализации CPython);
- корректную финализацию CPython при закрытии окна и код возврата `0`.

В логе ищите строки `SMOKE_`, `CPython runtime initialized/finalized` и `Disabled hook`.
Готовый headless-драйвер:

```bash
xvfb-run -a -s "-screen 0 1280x720x24" \
  python3 scripts/run_python_smoke.py --mode end --bin-dir fnf/export/debug/linux/bin --log /tmp/smoke-end.log

xvfb-run -a -s "-screen 0 1280x720x24" \
  python3 scripts/run_python_smoke.py --mode reset --bin-dir fnf/export/debug/linux/bin --log /tmp/smoke-reset.log
```

`--mode end` завершает песню отладочной клавишей `1`, выходит с экрана результатов, проверяет
`on_song_end`, `on_destroy`, финализацию и закрывает окно; `--mode reset` открывает паузу,
выбирает `Restart Song` и проверяет горячую перезагрузку. На тестовом стенде оба сценария
прошли с `GAME_RC=0`; сборка без Python и прогон ванильной песни без `.py` также прошли.

## Важно

Это фанатская сборка открытого кода FNF. Ассеты игры принадлежат Funkin' Crew и распространяются
по их лицензии; не публикуйте APK в магазинах приложений и не продавайте его.
