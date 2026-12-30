# Options and launcher of a converted Windows program

A converted Windows program with a window opens on a launcher: the number of processor cores it is told of, a limit to
its frames per second, and, under Advanced, what helps to look into a problem. `games/general.json` describes these
options. `games/<game>/game.json` changes them, or adds some that only make sense for one program, with small additions
to DAISY's runtime. `games/games.py` documents the format and checks it (`--selftest`), and `launcher/` shows the options.

A console program has none of this: it runs in a Terminal, or for another program. Nor do the .NET, Java, Linux and Mac
routes, which have entry points of their own.

## From the description to the program

1. `tools/daisy64.py` (64-bit) or `tools/build.py` (32-bit) asks `games.find()`. A game is known by its file name **and**
   a text its file holds; any other program has the general options. They add to the program `games/options.c`, a table
   made from the description, and the C files its options name. `daisy-game.json` (the options of this program only) goes
   in the app's Resources.
2. `app/convert.sh` copies the launcher, built beforehand with DAISY (`launcher/build.sh`), beside the program in
   `Contents/MacOS`. The launcher is built for the processor of the Mac that builds DAISY, or for what `DAISY_ARCH` says;
   on another processor a program starts without it.
3. The launcher writes `options.txt` in the game's DAISY folder, the one the sandbox lets the app write in. A new
   conversion keeps it. One `id=value` a line: a number, `on`, `off`, or `game` (the game does as it would alone).
4. The game reads it before anything else runs (the first constructor, `tests/w64/exe_main.c` or `runtime/main.c`),
   brings numbers within bounds, uses the default for what is not a value, sets the environment variables the runtime
   reads, and only then starts the C files of the options (`<name>_start()`). The log says what was chosen, and from where.

"Full screen" (32-bit programs with Direct3D 9) is not in this file: the game changes it too, with Control-Command-F, and
keeps it as a preference of the app, `DAISYWindowed`. The launcher reads and writes that one (`off_preference`).

A variable that is already in the environment wins over the file, so a run from the Terminal is not changed by it.

## One app, one process

The app starts as the game. Its first act is to give its place to the launcher with `posix_spawn` and
`POSIX_SPAWN_SETEXEC`, and Play gives it back the same way. The process, its Dock icon, its sandbox and its container stay
the same, and `[NSBundle mainBundle]` is the game's app in both, so `Contents/Helpers` is found. An `open` of the game
from the launcher would lose the environment and make a second icon.

- The launcher needs macOS 14; on macOS 13 the game starts without it. It is skipped when `options.txt` says
  `launcher=off`, unless ⌥ is held. `DAISY_LAUNCHER=0` skips it and `DAISY_LAUNCHER=1` shows it, whatever the file says.
- Its window is ordered in front: macOS opens the window of an app started from a Terminal beneath the Terminal's own. A
  first start can take several seconds before it, the time macOS needs to load a large program.
- It is signed with `com.apple.security.files.user-selected.read-write` and `.executable` alone. macOS ends a program that asks for a sandbox
  again in a process that has one, unless it asks to inherit it, and then shows it no panel to choose a folder.
- Most converted games ask for one pixel a point in the `Info.plist` both share; the launcher changes that key in memory
  (`launcher/Views/Main.swift`). A 32-bit program built with the full window layer asks for a Retina screen's density: its
  text is drawn with it (`w64/draw.h`, `DAISY_DENSE=0` turns it off), and what the program reads stays the same.

## The installer

"Create Installer…" makes one `.pkg` with the app (the program's files are in it) and an archive of its DAISY folder, in a
folder the user chooses (`launcher/Logic/PackageMaker.swift`). It needs neither DAISY nor Xcode. A
program that keeps its files outside its app (.NET, Unity's Mono, Chromium, LuaJIT) has no such button.

- macOS checks all an app holds before its first start, unless Installer put it there: 128 GB take minutes, with nothing
  on the screen. An app that is copied is checked again, an installed one starts at once.
- The app is the package's root, not a component: Installer would else update a copy it finds elsewhere, a backup for
  instance. The scripts (`launcher/Logic/InstallerScripts.swift`) remove a former copy, and only one DAISY made, give the
  app to the user, and restore the DAISY folder only when there is none.
- The launcher writes the package itself (`PackageWriter.swift`, `PackageContent.swift`), in the format of `pkgbuild
  --large-payload --compression latest`: a `xar` archive whose `LargeSegmentedPayload` is a `cpio` archive, with files cut
  in parts of 1 GB, in `pbzx` blocks of 16 MB. A block that hardly gets smaller is stored as it is, as `pkgbuild` does. All
  the cores work, and the content is written once, straight to the chosen disk, whatever its format: 6.5 GB of a game take
  19 s. `pkgbuild` writes the content twice, cannot work on exFAT, and was at 40 MB a second. `mkbom` makes the list.
- macOS 12 is the first that reads this format. `tests/launcher/installer.py` has macOS's own installer read it.
- A file that a sandboxed app writes is quarantined: macOS would refuse the scripts and warn about the package. In a
  folder the user chose, `com.apple.security.files.user-selected.executable` lifts that. A sandboxed tool has the rights
  of its parent, that folder included. The mark of a downloaded program is put on its installer.

## Adding a game

Write `games/<game>/game.json`, and a C file for an addition that is not in the runtime already. Such a file checks
that it knows the program before it changes anything in it, and says so in the log when it does not. An option with the
id of a general one only says what is different: UNCHARTED 4 has other bounds, another default and a warning for `cores`.
Chessmaster has "Sharp board": `PE2_BACKBUFFER=2:4:4:0.7` draws its Direct3D 9 back buffer twice as large as the game knows,
with 4 samples a pixel, and makes its flat drawings (letters, icons, 2D pieces) 4 times larger as they are loaded; 0.7 is the
part of its round icons it shows, which cut them off (`runtime/d3d9_device.m art_fit`). The game's own setting, `antialiasing_samples`, is read by none of its files.

## Slow motion

UNCHARTED has a key (F8 unless another is chosen) that slows the game down, for its jumps, and gives it its speed back.
`w64_now` in `w64/k32.c` is the clock a 64-bit program reads: QueryPerformanceCounter, GetTickCount, timeGetTime, rdtsc on
Apple silicon and the times that come with sound. `W64_SLOW=50` makes it run at 50 % once the key `W64_SLOW_KEY` was pressed (its Mac code). The
game draws as many frames as before, each a shorter step of its own time. The date, the waits and the sound keep the Mac's
time, so voices and effects are heard at their usual speed. A message at the top
right says what the key did, in the Mac's language; `W64_SLOW_STAYS=1` keeps it while the game is slow. An option of type `key` is chosen in the launcher by pressing
the key; the game never sees that one. On an Intel Mac, a program that reads rdtsc itself is not slowed.

## The number of cores

`games/cores.c` stands in for `sysctlbyname`, by which both runtimes learn the number of processors, whatever function
the program asks with. A 32-bit program is told of 8 at most by `GetProcessAffinityMask`. Without a choice nothing
changes. A program that another one starts (`--companion`) is told of all of them.

## Checking

`python3 -I -B games/games.py --selftest`, then `python3 -I -B tests/launcher/run.py <work folder>`: the launcher's logic,
and the same files read by the launcher and by the program. `tests/launcher/cores32.py <work folder>` converts a 32-bit
program and checks what it is told of the processors. `tests/launcher/installer.py <work folder>` makes an installer and
installs it, for this user only.
