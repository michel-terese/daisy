# Options and launcher of a known game

Some programs get options of their own: settings of DAISY's runtime, and small additions that only make sense for one
program. `games/<game>/game.json` describes them, `games/games.py` documents the format and checks it
(`--selftest`), and `launcher/` shows them in a window. A program no description names is built as if none of this existed.

## From the description to the game

1. `tools/daisy64.py` asks `games.find()`: a program is known by its file name **and** a text its file holds. It then adds
   to the program `games/options.c`, a table made from the description, and the C files its options name, and puts
   `daisy-game.json` (the options of this program only) in the app's Resources.
2. `app/convert.sh` copies the launcher, built beforehand with DAISY (`launcher/build.sh`), beside the program in
   `Contents/MacOS`.
3. The launcher writes `options.txt` in the game's DAISY folder, the one the sandbox lets the app write in. A new
   conversion keeps it. One `id=value` a line: a number, `on`, `off`, or `game` (the game does as it would alone).
4. The game reads it before anything else runs (the first constructor, `tests/w64/exe_main.c`), brings numbers within
   bounds, uses the default for what is not a value, sets the environment variables the runtime reads, and only then
   starts the C files of the options (`<name>_start()`). The log says what was chosen, and from where.

A variable that is already in the environment wins over the file, so a run from the Terminal is not changed by it.

## One app, one process

The app starts as the game. Its first act is to give its place to the launcher with `posix_spawn` and
`POSIX_SPAWN_SETEXEC`, and Play gives it back the same way. The process, its Dock icon, its sandbox and its container stay
the same, and `[NSBundle mainBundle]` is the game's app in both, so `Contents/Helpers` is found. An `open` of the game
from the launcher would lose the environment and make a second icon.

- The launcher needs macOS 14; on macOS 13 the game starts without it. It is skipped when `options.txt` says
  `launcher=off`, unless ⌥ is held. `DAISY_LAUNCHER=0` skips it and `DAISY_LAUNCHER=1` shows it, whatever the file says.
- It is signed with `com.apple.security.files.user-selected.read-write` alone. macOS ends a program that asks for a sandbox
  again in a process that has one, unless it asks to inherit it, and then shows it no panel to choose a folder.
- A converted game asks for one pixel a point in the `Info.plist` both share; the launcher changes that key in memory
  (`launcher/Views/Main.swift`).

## Adding a game

Write `games/<game>/game.json`, and a C file for an addition that is not in the runtime already. Such a file checks
that it knows the program before it changes anything in it, and says so in the log when it does not.

Only the 64-bit route reads options today. For a 32-bit program, `runtime/k32_core.c` tells of the processors in two ways:
`GetSystemInfo` asks `sysctlbyname`, as the 64-bit runtime does, while `GetProcessAffinityMask` always answers 8. An option
for the number of cores has to cover both.

## Checking

`python3 -I -B games/games.py --selftest`, then `python3 -I -B tests/launcher/run.py <work folder>`: the launcher's logic,
and the same files read by the launcher and by the game.
