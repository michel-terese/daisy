#!/usr/bin/env python3
"""games.py <program folder> <exe>: the options DAISY has for a program it knows (games/<game>/game.json), or nothing.
   games.py --selftest: every description is checked.

daisy64.py asks find() while it builds a program. For a known one it adds games/options.c, the table made here and the
sources its options name to the program, and puts daisy-game.json, the part of the description that concerns this
program, in the app: the launcher (launcher/) shows it. Any other program is built as if this folder were not there.

An option:
  id          its name in options.txt, the file the launcher writes and the program reads
  type        "integer" (min, max, both included; max "cpus" is the Mac's number of logical processors) or "switch"
  default     an integer, "game" (no variable: the program does as it would alone), or true/false
  unlimited   an integer option that also takes 0, for no limit
  variables   the environment variables it sets; on/off are a switch's values, null leaves the variable out
  programs    the programs it is for (all of the description's when absent)
  source      a C file of the game's folder built into those programs; <name>_start() is called once the options are read
  label, help, warning (shown below warn_below), advanced: for the launcher, in English and French"""
import json, os, re, sys
H = os.path.dirname(os.path.abspath(__file__))
LANGS = ('en', 'fr')
def descriptions():
    for g in sorted(os.listdir(H)):
        p = f'{H}/{g}/game.json'
        if os.path.isfile(p):
            with open(p, encoding='utf-8') as f: yield f'{H}/{g}', json.load(f)
def find(folder, exe):
    """(the game's folder, its description for this program), or None: known by its name and a text it holds"""
    path = os.path.join(folder, exe); name = os.path.basename(exe).lower()
    for d, g in descriptions():
        p = g['programs'].get(name)
        if not p: continue
        with open(path, 'rb') as f: b = f.read()
        if p['contains'].encode('utf-16le') not in b and p['contains'].encode() not in b: continue
        return d, {'program': name, 'title': p['title'], 'saves': g['saves'],
                   'options': [{k: v for k, v in o.items() if k not in ('programs', 'source')} for o in g['options'] if name in o.get('programs', g['programs'])],
                   'sources': [o['source'] for o in g['options'] if 'source' in o and name in o.get('programs', g['programs'])]}
    return None
def table(g):
    """options_table.h: the description as games/options.c reads it"""
    s = lambda v: 'NULL' if v is None else '"%s"' % v
    rows = ''
    for o in g['options']:
        v = '{%s}' % ', '.join([s(x) for x in o['variables']] + ['NULL'])
        if o['type'] == 'switch': rows += f'    {{"{o["id"]}", {v}, .on = {s(o["on"])}, .off = {s(o["off"])}, .is_switch = 1, .def = {int(o["default"])}}},\n'
        else:
            rows += (f'    {{"{o["id"]}", {v}, .min = {o["min"]}, .max = {"CPUS" if o["max"] == "cpus" else o["max"]}, .unlimited = {int(o.get("unlimited", False))}, '
                     f'.def = {"GAME" if o["default"] == "game" else o["default"]}}},\n')
    st = [os.path.splitext(x)[0] + '_start' for x in g['sources']]
    return ('static const option options[] = {\n' + rows + '};\n' + ''.join(f'void {x}(void);\n' for x in st)
            + 'static void (*const starts[])(void) = {' + ''.join(x + ', ' for x in st) + '0};\n')
def app_json(g): return json.dumps({k: v for k, v in g.items() if k != 'sources'}, ensure_ascii=False, indent=1)
def add(folder, exe, src, res):
    """put what a known program needs in its sources (src/w64) and in the app's resources; its title, or None"""
    f = find(folder, exe)
    if not f: return None
    d, g = f
    for n, t in (('options.c', open(H + '/options.c', encoding='utf-8').read()), ('options_table.h', table(g)), *((x, open(f'{d}/{x}', encoding='utf-8').read()) for x in g['sources'])):
        if os.path.exists(f'{src}/{n}'): raise SystemExit(f'games: {n} is already a file of the runtime')
        with open(f'{src}/{n}', 'w', encoding='utf-8') as o: o.write(t)
    with open(res + '/daisy-game.json', 'w', encoding='utf-8') as o: o.write(app_json(g))
    return g['title']
def problems(d, g):
    """what is wrong in a description"""
    bad = []; ids = set()
    def text(o, k):
        t = o.get(k)
        if not isinstance(t, dict) or any(not t.get(x) for x in LANGS): bad.append(f'{o.get("id")}: {k} is not in {" and ".join(LANGS)}')
    for n, p in g['programs'].items():
        if n != n.lower() or not p.get('title') or not p.get('contains'): bad.append(f'{n}: lower case, a title and a text to know it by')
    if not g.get('saves') or g['saves'].startswith('/') or '..' in g['saves']: bad.append('saves: a folder below the program\'s data')
    for o in g['options']:
        i = o.get('id', '')
        if not re.fullmatch('[a-z][a-z0-9_]*', i) or i in ids or i == 'launcher': bad.append(f'{i}: the id is missing, taken or not in a-z')
        ids.add(i); text(o, 'label'); text(o, 'help')
        v = o.get('variables') or []
        if not 1 <= len(v) <= 4 or any(not re.fullmatch('[A-Z][A-Z0-9_]*', x) for x in v): bad.append(f'{i}: one to four variables')
        if set(o.get('programs', [])) - set(g['programs']): bad.append(f'{i}: a program the description does not have')
        if 'source' in o and not (os.path.isfile(f'{d}/{o["source"]}') and f'void {os.path.splitext(o["source"])[0]}_start(void)' in open(f'{d}/{o["source"]}', encoding='utf-8').read()): bad.append(f'{i}: no {o["source"]} with its _start function')
        if o.get('type') == 'switch':
            if type(o.get('default')) is not bool or 'on' not in o or 'off' not in o or o['on'] == o['off']: bad.append(f'{i}: a switch has default, on and off')
        elif o.get('type') == 'integer':
            lo, hi, de = o.get('min'), o.get('max'), o.get('default')
            if type(lo) is not int or lo < 1 or (hi != 'cpus' and (type(hi) is not int or hi <= lo)): bad.append(f'{i}: min and max')
            elif de != 'game' and (type(de) is not int or de < lo or (hi != 'cpus' and de > hi)): bad.append(f'{i}: the default is out of bounds')
            if 'warn_below' in o: text(o, 'warning')
        else: bad.append(f'{i}: type')
    return bad
def selftest():
    import copy, tempfile
    n = bad = 0
    def ok(c, w):
        nonlocal n, bad; n += 1; bad += not c; print('ok  ' if c else 'FAIL', w)
    for d, g in descriptions():
        p = problems(d, g); ok(not p, f'{os.path.basename(d)}: the description is whole {p or ""}')
        for what, change in (('a missing translation', lambda x: x['options'][0]['label'].pop('fr')), ('a default out of bounds', lambda x: x['options'][0].update(default=1)),
                             ('an unknown program', lambda x: x['options'][0].update(programs=['no.exe'])), ('a missing source', lambda x: x['options'][0].update(source='no.c')),
                             ('the same id twice', lambda x: x['options'].append(x['options'][0]))):
            b = copy.deepcopy(g); change(b); ok(problems(d, b), f'{os.path.basename(d)}: {what} is seen')
        for exe, p in g['programs'].items():
            with tempfile.TemporaryDirectory() as t:
                with open(f'{t}/{exe}', 'wb') as f: f.write(b'MZ' + p['contains'].encode('utf-16le'))
                r = find(t, exe); ok(r and r[1]['title'] == p['title'], f'{exe} is known')
                ok(json.loads(app_json(r[1]))['options'] and 'sources' not in json.loads(app_json(r[1])), f'{exe}: the app\'s part')
                with open(f'{t}/{exe}', 'wb') as f: f.write(b'MZ another program')
                ok(find(t, exe) is None, f'another program named {exe} is not')
                os.rename(f'{t}/{exe}', f'{t}/other.exe'); ok(find(t, 'other.exe') is None, 'nor one with another name')
    print(f'{n} checks, {bad} failed'); return bad
if __name__ == '__main__':
    if sys.argv[1:] == ['--selftest']: sys.exit(1 if selftest() else 0)
    if len(sys.argv) != 3: sys.exit(__doc__)
    r = find(sys.argv[1], sys.argv[2])
    if r: print(app_json(r[1]))
