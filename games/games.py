#!/usr/bin/env python3
"""games.py <program folder> <exe>: the options of a converted Windows program, as its launcher gets them.
   games.py --selftest: every description is checked.

games/general.json has the options of every program with a window; games/<game>/game.json adds to them, or changes them,
for a program DAISY knows. daisy64.py and build.py ask find() while they build a program, and add games/options.c, the
table made here and the sources the options name. daisy-game.json, what the launcher (launcher/) shows, goes in the app.
A console program has none of this: it runs in a Terminal, or for another program.

An option:
  id          its name in options.txt, the file the launcher writes and the program reads
  type        "integer" (min, max, both included; max "cpus" is the Mac's number of logical processors) or "switch",
              or "key", a key of the keyboard: the Mac code of the key, 0 to 127
  default     an integer, "cpus", "game" (no variable: the program does as it would alone), or true/false
  unlimited   an integer option that also takes 0, for no limit
  variables   the environment variables it sets; on/off are a switch's values, null leaves the variable out
  off_preference  a switch without on/off: the program keeps the choice itself, as this Boolean preference of the app, true when
              the switch is off. The launcher reads and writes it there, options.txt has nothing of it, and a variable
              that is set only tells that the choice was made elsewhere
  source      a C file, beside the description, built into the program; <name>_start() is called once the options are read
  bits        64 or 32: only for programs of that kind
  needs       only for a program that names this library, itself or in a DLL beside it
  label, help, warning (shown below warn_below), advanced: for the launcher, in English and French
In game.json, "programs" names the programs an option is for (all of the description's when absent), and an option with
the id of a general one only says what is different.
"saves", when the launcher is to show them, is the folder of the saves, below the program's data; a program's "save_files", where its save files are in it
(folders, then *.extension): the launcher then knows a copy of any of these folders when the user imports one.
"macos" is the first macOS the game may run on, when it needs more than DAISY does: older ones refuse to open the app.
A 64-bit program's "arguments" are words it always gets on its command line, whoever starts it and whatever the options."""
import json, os, re, struct, sys
H = os.path.dirname(os.path.abspath(__file__))
LANGS = ('en', 'fr')
WINDOWS = rb'(?i)sdl2?\.dll|opengl32\.dll|d3d9\.dll|d3d11\.dll|ddraw\.dll|glfw3\.dll'   # as runtime/main.c console_program
def read(p):
    with open(p, encoding='utf-8') as f: return json.load(f)
def general(): return read(H + '/general.json')['options']
def descriptions():
    for g in sorted(os.listdir(H)):
        p = f'{H}/{g}/game.json'
        if os.path.isfile(p): yield f'{H}/{g}', read(p)
def pe(b):
    """(32 or 64, whether it is a console program) of an .exe's bytes, or None"""
    if len(b) < 64 or b[:2] != b'MZ': return None
    o = struct.unpack_from('<I', b, 60)[0]
    if o + 94 > len(b) or b[o:o + 4] != b'PE\0\0': return None
    magic, sub = struct.unpack_from('<H', b, o + 24)[0], struct.unpack_from('<H', b, o + 92)[0]
    return (64 if magic == 0x20b else 32), sub == 3 and not re.search(WINDOWS, b)
def merged(d, g, name):
    """the options of a program: the general ones, as its description (d, g) changes them, its own, the advanced ones last"""
    out = [dict(o, source=f'{H}/{o["source"]}') if 'source' in o else dict(o) for o in general()]
    for o in g['options'] if g else ():
        if name not in o.get('programs', g['programs']): continue
        o = {k: f'{d}/{v}' if k == 'source' else v for k, v in o.items() if k != 'programs'}; same = [x for x in out if x['id'] == o['id']]
        for x in same: x.update(o)
        if not same: out.append(o)
    return sorted(out, key=lambda o: bool(o.get('advanced')))
def names_library(folder, exe, lib):
    pat = b'(?i)' + re.escape(lib.encode())
    for f in [exe] + sorted(x for x in os.listdir(folder) if x.lower().endswith(('.dll', '.exe'))):
        try:
            with open(os.path.join(folder, f), 'rb') as h: b = h.read()
        except OSError: continue
        if re.search(pat, b): return True
    return False
def find(folder, exe):
    """the description of this program: a game is known by its file's name and a text it holds; None for a console program"""
    name = os.path.basename(exe).lower()
    with open(os.path.join(folder, exe), 'rb') as f: b = f.read()
    kind = pe(b)
    if not kind or kind[1]: return None
    d = g = None; r = {'program': name}
    for d2, g2 in descriptions():
        p = g2['programs'].get(name)
        if p and (p['contains'].encode('utf-16le') in b or p['contains'].encode() in b): d, g = d2, g2; r.update(title=p['title'], arguments=p.get('arguments', ''), macos=g.get('macos', ''), **{k: p[k] for k in ('save_files',) if k in p}, **{k: g[k] for k in ('saves',) if k in g}); break
    folder = os.path.dirname(os.path.join(folder, exe)); exe = os.path.basename(exe)
    opts = [o for o in merged(d, g, name) if o.get('bits', kind[0]) == kind[0] and ('needs' not in o or names_library(folder, exe, o['needs']))]
    r['options'] = [{k: v for k, v in o.items() if k not in ('source', 'bits', 'needs')} for o in opts]; r['sources'] = [o['source'] for o in opts if 'source' in o]
    return r
def table(g):
    """options_table.h: the description as games/options.c reads it"""
    s = lambda v: 'NULL' if v is None else '"%s"' % v
    rows = ''
    for o in g['options']:
        if 'off_preference' in o: continue
        v = '{%s}' % ', '.join([s(x) for x in o['variables']] + ['NULL'])
        if o['type'] == 'key': o = {**o, 'min': 0, 'max': 127}
        if o['type'] == 'switch': rows += f'    {{"{o["id"]}", {v}, .on = {s(o["on"])}, .off = {s(o["off"])}, .is_switch = 1, .def = {int(o["default"])}}},\n'
        else:
            rows += (f'    {{"{o["id"]}", {v}, .min = {o["min"]}, .max = {"CPUS" if o["max"] == "cpus" else o["max"]}, .unlimited = {int(o.get("unlimited", False))}, '
                     f'.def = {dict(game="GAME", cpus="ALL").get(o["default"], o["default"])}}},\n')
    words = 'static const char words[] = "%s";\n' % g.get('arguments', '')
    st = [os.path.splitext(os.path.basename(x))[0] + '_start' for x in g['sources']]
    return (words + 'static const option options[] = {\n' + rows + '};\n' + ''.join(f'void {x}(void);\n' for x in st)
            + 'static void (*const starts[])(void) = {' + ''.join(x + ', ' for x in st) + '0};\n')
def app_json(g): return json.dumps({k: v for k, v in g.items() if k not in ('sources', 'arguments', 'macos')}, ensure_ascii=False, indent=1)
def add(g, src, res):
    """put what a program (find) needs in its sources and in the app's resources; the names of the files to compile"""
    files = [('options.c', H + '/options.c')] + [(os.path.basename(x), x) for x in g['sources']]
    for n in [n for n, _ in files] + ['options_table.h']:
        if os.path.exists(f'{src}/{n}'): raise SystemExit(f'games: {n} is already a file of the runtime')
    for n, p in files:
        with open(p, encoding='utf-8') as i, open(f'{src}/{n}', 'w', encoding='utf-8') as o: o.write(i.read())
    with open(src + '/options_table.h', 'w', encoding='utf-8') as o: o.write(table(g))
    with open(res + '/daisy-game.json', 'w', encoding='utf-8') as o: o.write(app_json(g))
    return [n for n, _ in files]
def wrong_options(opts):
    """what is wrong in the options of a program, whole (merged)"""
    bad = []; ids = set()
    for o in opts:
        i = o.get('id', '')
        def text(k):
            t = o.get(k)
            if not isinstance(t, dict) or any(not t.get(x) for x in LANGS): bad.append(f'{i}: {k} is not in {" and ".join(LANGS)}')
        kinds = {(i, b) for b in ([o['bits']] if 'bits' in o else [32, 64])}
        if not re.fullmatch('[a-z][a-z0-9_]*', i) or kinds & ids or i == 'launcher': bad.append(f'{i}: the id is missing, taken or not in a-z')
        ids |= kinds; text('label'); text('help')
        if o.get('bits', 64) not in (32, 64): bad.append(f'{i}: bits')
        v = o.get('variables') or []
        if not 1 <= len(v) <= 4 or any(not re.fullmatch('[A-Z][A-Z0-9_]*', x) for x in v): bad.append(f'{i}: one to four variables')
        if 'source' in o and not (os.path.isfile(o['source']) and f'void {os.path.splitext(os.path.basename(o["source"]))[0]}_start(void)' in open(o['source'], encoding='utf-8').read()): bad.append(f'{i}: no {o["source"]} with its _start function')
        if 'off_preference' in o:
            if o.get('type') != 'switch' or type(o.get('default')) is not bool or {'on', 'off', 'source'} & set(o) or not re.fullmatch('[A-Za-z]+', o['off_preference']): bad.append(f'{i}: a switch kept as a preference has a default, no on, off or source')
        elif o.get('type') == 'switch':
            if type(o.get('default')) is not bool or 'on' not in o or 'off' not in o or o['on'] == o['off']: bad.append(f'{i}: a switch has default, on and off')
        elif o.get('type') == 'integer':
            lo, hi, de = o.get('min'), o.get('max'), o.get('default')
            if type(lo) is not int or lo < 1 or (hi != 'cpus' and (type(hi) is not int or hi <= lo)): bad.append(f'{i}: min and max')
            elif de != 'game' and not (de == hi == 'cpus') and (type(de) is not int or de < lo or (hi != 'cpus' and de > hi)): bad.append(f'{i}: the default is out of bounds')
            if 'warn_below' in o: text('warning')
        elif o.get('type') == 'key':
            if type(o.get('default')) is not int or not 0 <= o['default'] <= 127: bad.append(f'{i}: the default is the code of a key')
        else: bad.append(f'{i}: type')
    return bad
def problems(d, g):
    """what is wrong in a game's description"""
    bad = []; own = [o.get('id') for o in g['options']]
    if len(own) != len(set(own)): bad.append('the same id twice')
    for n, p in g['programs'].items():
        if n != n.lower() or not p.get('title') or not p.get('contains'): bad.append(f'{n}: lower case, a title and a text to know it by')
        if 'save_files' in p and ('..' in p['save_files'] or not re.fullmatch(r'([^/*]+/)+\*\.[^/*.]+', p['save_files'])): bad.append(f'{n}: save_files is folders, then *.extension')
        if not re.fullmatch(r'[\w-]*( [\w-]+)*', p.get('arguments', '')): bad.append(f'{n}: arguments are words, with a space between two')
        bad += wrong_options(merged(d, g, n))
    if 'macos' in g and not re.fullmatch(r'\d+\.\d+', str(g['macos'])): bad.append('macos: a version, as 26.0')
    if any('save_files' in p for p in g['programs'].values()) and 'saves' not in g: bad.append('save_files without saves')
    if 'saves' in g and (not g['saves'] or g['saves'].startswith('/') or '..' in g['saves']): bad.append('saves: a folder below the program\'s data')
    for o in g['options']:
        if set(o.get('programs', [])) - set(g['programs']): bad.append(f'{o.get("id")}: a program the description does not have')
    return bad
def sample(text, bits=64, console=False):
    """the start of an .exe, for the checks, with a text after it"""
    b = bytearray(512); b[:2] = b'MZ'; b[60] = 64; b[64:68] = b'PE\0\0'; struct.pack_into('<H', b, 88, 0x20b if bits == 64 else 0x10b); struct.pack_into('<H', b, 156, 3 if console else 2)
    return bytes(b) + text
def selftest():
    import copy, tempfile
    n = bad = 0
    def ok(c, w):
        nonlocal n, bad; n += 1; bad += not c; print('ok  ' if c else 'FAIL', w)
    p = wrong_options(merged(None, None, '')); ok(not p, f'general.json is whole {p or ""}')
    for d, g in descriptions():
        p = problems(d, g); ok(not p, f'{os.path.basename(d)}: the description is whole {p or ""}')
        for what, change in (('a missing translation', lambda x: x['options'][0]['help'].pop('fr')), ('a default out of bounds', lambda x: x['options'][0].update(default=1)),
                             ('save files without a folder', lambda x: x['programs'][min(x['programs'])].update(save_files='*.save')),
                             ('arguments that are not words', lambda x: x['programs'][min(x['programs'])].update(arguments='a "b')),
                             ('a macOS that is not a version', lambda x: x.update(macos='Tahoe')),
                             ('an unknown program', lambda x: x['options'][0].update(programs=['no.exe'])), ('a missing source', lambda x: x['options'][0].update(source='no.c')),
                             ('a key that is not one', lambda x: x['options'].append(dict(x['options'][0], id='other', type='key', default=128))),
                             ('the same id twice', lambda x: x['options'].append(x['options'][0]))):
            b = copy.deepcopy(g); change(b); ok(problems(d, b), f'{os.path.basename(d)}: {what} is seen')
    with tempfile.TemporaryDirectory() as t:
        def ids(b, exe='any.exe', dll=b''):
            for x in os.listdir(t): os.unlink(f'{t}/{x}')
            with open(f'{t}/{exe}', 'wb') as f: f.write(b)
            if dll:
                with open(t + '/a.DLL', 'wb') as f: f.write(dll)
            r = find(t, exe); return r and ([o['id'] for o in r['options']], r.get('title'))
        for d, g in descriptions():
            for exe, p in g['programs'].items():
                r = ids(sample(p['contains'].encode('utf-16le') + b'd3d12.dll'), exe); ok(r and r[1] == p['title'] and 'gpu' in r[0] and {o['id'] for o in g['options'] if exe in o.get('programs', [exe])} <= set(r[0]), f'{exe} is known: {r}')
                r = ids(sample(b'another program'), exe); ok(r and r[1] is None and r[0] == ['cores', 'fps', 'log'], f'another program named {exe} is not')
                r = ids(sample(p['contains'].encode('utf-16le')), 'other.exe'); ok(r and r[1] is None, 'nor one with another name')
        ok(ids(sample(b''))[0] == ['cores', 'fps', 'log'] and ids(sample(b'', 32))[0] == ['cores', 'fps', 'log'], 'any program with a window has the general options, 64 and 32-bit')
        v = [next(o['variables'] for o in find(t, 'any.exe')['options'] if o['id'] == 'log')]; ids(sample(b'')); v.append(next(o['variables'] for o in find(t, 'any.exe')['options'] if o['id'] == 'log'))
        ok('PE2_TRACE' in v[0] and 'W64_EXC' in v[1], 'each kind has its own log variables')
        ok(ids(sample(b'D3D9.dll', 32))[0] == ['cores', 'fps', 'fullscreen', 'log'] and 'fullscreen' not in ids(sample(b'd3d9.dll'))[0], 'full screen: a 32-bit program with Direct3D 9')
        ids(sample(b'd3d9.dll', 32)); r = find(t, 'any.exe'); ok('fullscreen' not in table(r) and '"off_preference": "DAISYWindowed"' in app_json(r), 'the launcher knows of it, options.c does not')
        ok(wrong_options([dict(o, on='1') if 'off_preference' in o else o for o in general()]), 'a preference with a value for a variable is seen')
        ok('gpu' in ids(sample(b'D3D12.dll'))[0] and 'gpu' in ids(sample(b''), dll=b'x d3d12.dll')[0] and 'gpu' not in ids(sample(b'd3d12.dll', 32))[0], 'the GPU option: with Direct3D 12 only')
        ok(ids(sample(b'', console=True)) is None and ids(sample(b'SDL2.dll', console=True)), 'none for a console program, unless it opens windows')
        ok(ids(b'MZ') is None, 'nor for what is not a program')
        ids(sample(b'')); r = find(t, 'any.exe'); os.makedirs(t + '/s'); j = add(r, t + '/s', t + '/s'); ok(j == ['options.c', 'cores.c'] and 'sources' not in read(t + '/s/daisy-game.json'), 'what goes in a program')
        import shutil; shutil.rmtree(t + '/s')
    print(f'{n} checks, {bad} failed'); return bad
if __name__ == '__main__':
    if sys.argv[1:] == ['--selftest']: sys.exit(1 if selftest() else 0)
    if len(sys.argv) != 3: sys.exit(__doc__)
    r = find(sys.argv[1], sys.argv[2])
    if r: print(app_json(r))
