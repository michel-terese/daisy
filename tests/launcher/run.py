#!/usr/bin/env python3
"""run.py <work folder>: the options of a program, from the launcher's logic to the variables the program gets.
The Swift logic is checked by itself (main.swift). games/options.c is built with the table of UNCHARTED 4 and run on
files with good, wrong and out of bounds values: the variables have to be the ones the launcher's own reading gives. The
same with the general options, those of any 64 or 32-bit program."""
import json, os, subprocess, sys
H = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, H + '/games'); import games
bad = 0
def ok(c, w, more=''):
    global bad; bad += not c; print('ok  ' if c else 'FAIL', w, '' if c else more, flush=True)
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); a = w + '/x/Essai.app/Contents'; os.makedirs(a + '/MacOS', exist_ok=True); os.makedirs(a + '/Resources', exist_ok=True); os.makedirs(w + '/src', exist_ok=True)
    text = next(g for d, g in games.descriptions() if 'u4.exe' in g['programs'])['programs']['u4.exe']['contains']
    os.makedirs(w + '/game', exist_ok=True); open(w + '/game/u4.exe', 'wb').write(games.sample(text.encode('utf-16le') + b'd3d12.dll')); g = games.find(w + '/game', 'u4.exe')
    open(w + '/src/options_table.h', 'w').write(games.table(g)); open(w + '/game.json', 'w').write(games.app_json(g))
    env = {k: v for k, v in os.environ.items() if k not in [x for o in g['options'] for x in o['variables']] + ['DAISY_LAUNCHER']}
    logic = sorted(f'{H}/launcher/Logic/{f}' for f in os.listdir(H + '/launcher/Logic'))
    sw = subprocess.Popen(['xcrun', '-sdk', 'macosx', 'swiftc', '-swift-version', '6', '-default-isolation', 'MainActor', '-target', os.uname().machine + '-apple-macos14.0', *logic, H + '/tests/launcher/main.swift', '-o', w + '/logic'])
    exe = a + '/MacOS/Essai'
    subprocess.run(['clang', '-Wall', '-Wno-unused-function', '-mmacosx-version-min=13.0', '-I', w + '/src', '-framework', 'ApplicationServices', H + '/games/options.c', H + '/games/cores.c', H + '/tests/launcher/options_main.c', '-o', exe], check=True)
    if sw.wait(): sys.exit('the logic did not build')
    ok(subprocess.run([w + '/logic', w + '/game.json', w + '/logic-work'], env=env).returncode == 0, 'the logic of the launcher')
    n = os.cpu_count(); f = w + '/x/options.txt'
    def game(**more): return subprocess.run([exe], env={**env, **more}, capture_output=True, text=True)
    def variables(r): return dict(l.split('=', 1) for l in r.stdout.splitlines() if '=' in l)
    if os.path.exists(f): os.unlink(f)
    v = variables(game()); c = str(min(12, n))
    ok(v == {'DAISY_CPUS': c, 'PE2_MAX_FPS': '-', 'W64_FPS_SYNCED': '-', 'W64_ARGS': 'skiplogos', 'U4_CHARGE': '1', 'U4_GALAXY': '1', 'W64_GPUSERIAL': '-', 'W64_MISSING': '-', 'W64_EXC': '-', 'W64_TRACE': '-', 'PE2_TRACE': '-', 'W64_WORDS': 'skipcompatchecks', 'W64_SLOW_KEY': '100', 'W64_SLOW': '50', 'W64_SLOW_STAYS': '-', 'told': c}, 'without a file: the defaults', v)
    for t in ('cores=8\nfps=60\nloading=off\ngalaxy=off\ngpu=off\nlog=on\n', 'cores=1\nfps=10\n', 'cores=500\nfps=500\n', 'cores=game\nfps=game\ngpu=no\n', 'fps=0\ncores=0\n', 'fps=\ncores=-8\nloading=1\n',
              'fps=60 \ncores= 8\n', 'fps=+60\ncores=0x8\n', 'fps=40\nfps=50\nother=3\nfpsx=70\n= \n\n', 'fps=60\r\ncores=6\r\n', 'fps=99999999999999999999\n', 'slow_key=0\nslow=30\n', 'slow_key=200\nslow=5\n', 'slow_key=game\nslow=\n', 'slow_key=-1\nslow_stays=on\n'):
        open(f, 'w', newline='').write(t); v = variables(game()); r = dict(l.split('=', 1) for l in subprocess.run([w + '/logic', w + '/game.json', '--read', f, str(n)], capture_output=True, text=True).stdout.splitlines())
        want = {}
        for o in g['options']:
            for x in o['variables']: y = {'on': o.get('on'), 'off': o.get('off'), 'game': None}.get(r[o['id']], r[o['id']]); want[x] = '-' if y is None else y
        want['PE2_TRACE'] = '-'; want['W64_WORDS'] = g['arguments'] or '-'; want['told'] = want['DAISY_CPUS']
        ok(v == want, f'the game and the launcher read {t!r} alike', f'{v} {want}')
    open(f, 'w').write('cores=8\nfps=60\n'); r = game(DAISY_CPUS='10', PE2_MAX_FPS='0'); v = variables(r)
    ok(v['DAISY_CPUS'] == '10' and v['PE2_MAX_FPS'] == '0' and 'DAISY_CPUS=10, from the environment' in r.stderr, 'a variable already set wins', r.stderr)
    ok(variables(game())['told'] == '8' and 'start loading' in game().stdout, 'the parts of a game start after the options are read')
    # the launcher's place in the start: a script stands in for it and gives the process back to the game
    p = a + '/MacOS/launcher'; open(p, 'w').write('#!/bin/sh\necho "launcher $$"\nDAISY_LAUNCHER=0 exec "${0%/*}/Essai"\n'); os.chmod(p, 0o755)
    def shown(t, **more): open(f, 'w').write(t); return game(OPTIONS_LAUNCH='1', **more).stdout
    ok('launcher ' in shown('') and 'DAISY_LAUNCHER=0' in shown(''), 'the launcher comes first, then the game, once')
    ok('launcher ' not in shown('launcher=off\n'), 'not when it is hidden (fails while ⌥ is held)')
    ok('launcher ' in shown('launcher=off\n', DAISY_LAUNCHER='1') and 'launcher ' not in shown('launcher=on\n', DAISY_LAUNCHER='0'), 'DAISY_LAUNCHER decides over the file')
    open(p, 'wb').write(b'\0' * 64); r = shown(''); ok('game after' in r, 'a launcher that this Mac cannot run: the game starts', r)
    os.unlink(p); ok('game after' in shown(''), 'without a launcher in the app the game starts')
    # any other program
    for bits, log in ((64, ['W64_MISSING', 'W64_EXC', 'W64_TRACE']), (32, ['PE2_TRACE', 'W64_TRACE'])):
        s = f'{w}/src{bits}'; os.makedirs(s, exist_ok=True); open(w + '/game/any.exe', 'wb').write(games.sample(b'', bits)); os.path.exists(w + '/game/u4.exe') and os.unlink(w + '/game/u4.exe')
        g = games.find(w + '/game', 'any.exe'); open(s + '/options_table.h', 'w').write(games.table(g)); open(s + '/game.json', 'w').write(games.app_json(g))
        subprocess.run(['clang', '-Wall', '-Wno-unused-function', '-mmacosx-version-min=13.0', '-I', s, '-framework', 'ApplicationServices', H + '/games/options.c', H + '/games/cores.c', H + '/tests/launcher/options_main.c', '-o', exe], check=True)
        if os.path.exists(f): os.unlink(f)
        v = variables(game()); ok(v['told'] == str(n) and v['PE2_MAX_FPS'] == '-' and all(v[x] == '-' for x in log), f'{bits}-bit, without a file: as alone', v)
        open(f, 'w').write('cores=1\nfps=60\nlog=on\nloading=off\n'); v = variables(game()); r = subprocess.run([w + '/logic', s + '/game.json', '--read', f, str(n)], capture_output=True, text=True).stdout
        ok(v['told'] == '1' and v['PE2_MAX_FPS'] == '60' and all(v[x] == '1' for x in log) and v['U4_CHARGE'] == '-' and r == 'cores=1\nfps=60\nlog=on\n', f'{bits}-bit: the choices, read alike', f'{v} {r}')
        ok(subprocess.run([w + '/logic', s + '/game.json', '--general'], env=env).returncode == 0, f'{bits}-bit: the launcher without saves')
    open(w + '/game/any.exe', 'wb').write(games.sample(b'd3d9.dll', 32)); open(w + '/full.json', 'w').write(games.app_json(games.find(w + '/game', 'any.exe')))
    r = subprocess.run([w + '/logic', w + '/full.json', '--preference', w + '/preference'], env=env, capture_output=True, text=True); ok(r.returncode == 0, 'full screen: the game and the launcher share one choice', r.stdout + r.stderr)
    print(f'{bad} failed'); sys.exit(bool(bad))
