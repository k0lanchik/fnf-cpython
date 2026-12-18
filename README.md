# FNF v-slice 8D — сборка APK через GitHub Actions

Собирает базовую игру **Friday Night Funkin' v-slice** (по умолчанию `v0.8.7`) для Android
и включает **8D-звук на уровне аудиодвижка**: вращается не отдельный трек, а вся звуковая сцена.

## Как работает 8D

В игру добавляется плагин, который каждый кадр поворачивает слушателя OpenAL вокруг оси Y.
Все звуки — музыка песен, меню, голоса, UI-щелчки, удары нот и звуки из модов — проходят через
один и тот же аудиодвижок, поэтому все они вращаются вокруг головы одновременно.

Чтобы OpenAL мог панорамировать стерео-источники (а музыка в FNF стерео), в Lime включается
пространственная обработка (`AL_SOFT_source_spatialize`) вместо прямого вывода каналов.
Микширование переключается на бинауральный HRTF (в OpenAL Soft встроена HRTF-база), поэтому
вращение звучит как объёмное движение вокруг головы, а не просто как перекладывание влево-вправо.
Дополнительно можно включить короткое глобальное эхо — оно добавляет ощущение объёма.
Лучше всего эффект слышен в наушниках.

## Что делает сборка

1. Клонирует `FunkinCrew/Funkin` указанного тега и публичные сабмодули ассетов.
2. Устанавливает Haxe-зависимости и патчит Lime: стерео-источники начинают пространственно
   микшироваться, включается HRTF, к каждому источнику подключается общее эхо (если включено).
3. Добавляет в игру `EightDPlugin`, который вращает слушателя OpenAL с заданной скоростью.
4. Применяет патч встроенного CPython-скриптинга (в Android APK он выключен через
   `-DNO_PYTHON_SCRIPTING`, см. раздел ниже).
5. Меняет `applicationId`, чтобы сборка ставилась рядом с официальной игрой:
   `com.<ваш-github-логин>.fnf8d`.
6. Отключает рекламу, IAP/IAR, age signals и Newgrounds-интеграцию — для офлайн-сборки они не нужны.
7. Собирает **release APK**, подписывает сгенерированным одноразовым ключом и публикует в GitHub Releases.

## Запуск

1. Откройте вкладку **Actions** → **Build FNF 8D APK** → **Run workflow**.
2. Параметры:
   - `fnf_ref` — тег/ветка FNF (по умолчанию `v0.8.7`);
   - `rotation_hz` — скорость вращения: `0.0833` = 12 секунд на оборот, `0.1` = быстрее;
   - `reverb` — добавлять короткое глобальное эхо;
   - `hrtf` — бинауральный HRTF-рендеринг (лучший эффект, чуть больше нагрузки на CPU);
   - `include_armv7` — собрать ещё и 32-битную ARM-версию (дольше примерно в 2 раза).
3. Готовый APK появится в **Releases** (тег `fnf8d-<номер сборки>`), а также временно в артефактах workflow.

Сборка идёт на `ubuntu-latest`: Android SDK/NDK r29, JDK 17, Haxe 4.3.7, HaxeFlixel/Lime из `hmm.json`.
Первый запуск обычно занимает **1,5–3 часа**, повторные — быстрее за счёт кэша.

В том же workflow есть отдельная job **Linux host build + CPython smoke test**: она собирает
Linux-таргет `cpp` с реально встроенным CPython, проверяет `ldd`/`readelf` на `libpython` и
запускает headless smoke-тесты `scripts/run_python_smoke.py` (`end` и `reset`) под `xvfb-run`.
При этом Android APK по-прежнему собирается с `-DNO_PYTHON_SCRIPTING`.

## Установка

- Нужен Android 9+ (`minSdk 28`).
- Скачайте `FNF-8D-<версия>-arm64.apk` из Releases.
- У сборки другой `applicationId` (`com.<логин>.fnf8d`), поэтому она ставится рядом с официальной FNF
  и не конфликтует с ней. Но если у вас уже стоит **старая 8D-сборка**, её нужно удалить:
  каждый запуск генерирует новый ключ, и Android не даст обновить приложение с другой подписью.
- APK подписан одноразовым ключом. Для постоянного ключа добавьте его в secrets и поменяйте шаг
  генерации `keystore`.
- Для максимального эффекта используйте наушники: HRTF создаёт бинауральные эффекты (включая
  небольшие задержки между ушами), поэтому в наушниках вращение звучит объёмно, а на динамиках
  телефона эффект слабее. Если на слабом устройстве появятся заикания, пересоберите APK
  с выключенным `hrtf`.

## Встроенный CPython для Python-модов

Сборка умеет встраивать настоящий CPython (C API, `libpython`) в C++ таргет игры без MicroPython,
Transcrypt, Brython и без запуска внешнего процесса `python3`. Python-скрипты модов работают рядом
с ванильным HScript/Polymod и не меняют поведение игры, если `.py`-файлов нет.

### Как применяется патч

`python3 scripts/apply_python_scripting.py fnf` идемпотентно:

1. Копирует мост в `fnf/source/funkin/modding/python/`:
   `CPythonExtern.hx`, `PythonConversion.hx`, `PythonScript.hx`, `PythonScriptManager.hx`,
   `fnf_python_bridge.h`, `fnf_python_bridge.cpp`, `Build.xml`.
2. Патчит `project.hxp`: находит заголовки и библиотеку CPython (`python3-dev`/`python3-config`
   или переменные `FNF_PYTHON_INCLUDE_DIR`, `FNF_PYTHON_LIB_DIR`, `FNF_PYTHON_LIB_NAME`),
   выставляет haxedef `python_scripting` и переменные окружения для `Build.xml`.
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

Без Python-скриптинга (например, для Android APK, где пока нет кросс-скомпилированного `libpython`):

```bash
haxelib run lime build linux -debug -DNO_PYTHON_SCRIPTING -DSONG=bopeebo
```

При `-DNO_PYTHON_SCRIPTING` CPython не ищется и не линкуется, пакет `funkin.modding.python.*`
исключается из Haxe-сборки, в `ldd`/`readelf` бинарника нет `libpython`/моста, а игра работает
как ванильная.

Android-сборка в workflow собирается с `-DNO_PYTHON_SCRIPTING`. Чтобы включить Python в APK,
нужно отдельно собрать CPython под нужные ABI Android NDK. Сейчас в workflow этого нет, не хватает:

- headers CPython для Android NDK;
- кросс-скомпилированной `libpython3.X.so` под `arm64-v8a` (и `armeabi-v7a`, если включён);
- окружения `FNF_PYTHON_INCLUDE_DIR`, `FNF_PYTHON_LIB_DIR`, `FNF_PYTHON_LIB_NAME` для шага сборки.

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
