#!/usr/bin/env python3
"""needdlls.py <game folder> <program>: the libraries a Windows program needs that its folder does not have and DAISY does
not supply. Their setup program puts them in Windows' own folders, so a copied game folder lacks them, and the converted
program stops at the first call. Prints one line for each, tab-separated: need|maybe, the library, where it comes from,
what asks for it.
  need    the program cannot start without it: it imports it, or a library that it imports does;
  maybe   it is optional: loaded while the program runs (a delayed import, or its name is in the program), or imported by
          a library that is itself loaded that way, which Windows refuses to open without it and the program goes on.
What DAISY supplies is read from its own sources (runtime/, w64/): a library of which it has only some functions counts
when the program uses another one. A library that is part of Windows itself is never listed: DAISY answers for those.
  needdlls.py --note <game folder> <program>    the needed ones as one sentence, for the app's last message, and whether
                                                there are optional ones
  needdlls.py --summary <game folder> <program> all of them, for the end of the build log
  needdlls.py --selftest"""
import functools, glob, gzip, json, os, re, struct, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VC = 'https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist'
DX = 'https://www.microsoft.com/download/details.aspx?id=8109'
VCYEAR = {'70': '.NET 2002', '71': '.NET 2003', '80': '2005', '90': '2008', '100': '2010', '110': '2012', '120': '2013', '140': '2015-2022'}
def source(d, cpu):
    """where a library that comes with no program's own files is found, or None when its name says nothing"""
    b = d[:-4]; m = re.fullmatch(r'(msvcp|mfc|atl|vcomp|msvcm|concrt|vcamp|vccorlib)(\d+)(_\w+|[a-z]{1,3})?', b)
    if m and m.group(2) in VCYEAR: return f'Microsoft Visual C++ {VCYEAR[m.group(2)]} redistributable, {cpu}: {VC}'
    if re.fullmatch(r'(d3dx9|d3dx10|d3dx11|d3dcompiler|xactengine\d|xinput\d|xaudio\d|x3daudio\d|xapofx\d)_\d+(_\d+)?|d3dcsx_\d+|microsoft\.directx\S*', b): return f'DirectX End-User Runtimes (June 2010), {cpu}: {DX}'
    if re.fullmatch(r'msvcp60|msvcirt|mfc4[0-2]u?|msvbvm[56]0|vb40032|dplayx|dpnet|d3drm|d3dxof', b): return 'a Windows PC: C:\\Windows\\' + ('SysWOW64' if cpu == 'x86' else 'System32')
    if re.match(r'physx|cudart', b): return 'NVIDIA PhysX System Software'
    if b in ('openal32', 'wrap_oal'): return 'the OpenAL installer'
    if b == 'xlive': return 'Games for Windows - LIVE'
    return None
IGNORE = re.compile(r'(api|ext)-ms-|nv(api|cuda|d3d|opt)|ati|amd|aticfx|igd|steamclient|mscoree\.')   # Windows' API sets, the graphics driver's and Steam's own

def image(p):
    """(32 or 64, {library: {function names, or numbers}}, {the same for delayed imports}), or None for no PE"""
    try:
        with open(p, 'rb') as f: d = f.read()
        pe = struct.unpack_from('<I', d, 60)[0]
        if d[:2] != b'MZ' or d[pe:pe + 4] != b'PE\0\0': return None
        o = pe + 24; is64 = struct.unpack_from('<H', d, o)[0] == 0x20b; base = struct.unpack_from('<Q' if is64 else '<I', d, o + (24 if is64 else 28))[0]
        so, n = o + struct.unpack_from('<H', d, pe + 20)[0], struct.unpack_from('<H', d, pe + 6)[0]; dd = o + (112 if is64 else 96); nd = struct.unpack_from('<I', d, dd - 4)[0]
        secs = [struct.unpack_from('<IIII', d, so + 40 * i + 8) for i in range(n)]
    except (OSError, struct.error): return None
    def off(r): return next((r - va + ro for vs, va, rs, ro in secs if va <= r < va + max(vs, rs)), None)
    def name(r, skip=0):
        x = off(r); return d[x + skip:d.index(b'\0', x + skip)].decode('latin-1') if x is not None else ''
    def table(k, size, at):
        out = {}; r = struct.unpack_from('<I', d, dd + 8 * k)[0] if k < nd else 0; p_ = off(r) if r else None
        while p_ is not None and p_ + size <= len(d):
            e = struct.unpack_from(f'<{size // 4}I', d, p_); p_ += size
            sub = 0 if k == 1 or e[0] & 1 else base   # an old delayed import holds addresses, not offsets
            nm, t = e[at[0]], e[at[1]] or e[at[2]]
            if not nm: break
            fs = out.setdefault(name(nm - sub).lower(), set()); q = off(t - sub); w = 8 if is64 else 4
            while q is not None and q + w <= len(d):
                v = struct.unpack_from('<Q' if is64 else '<I', d, q)[0]; q += w
                if not v: break
                fs.add(v & 0xffff if v >> (8 * w - 1) else name(v - sub, 2))
        out.pop('', None); return out
    try: return 64 if is64 else 32, table(1, 20, (3, 0, 4)), table(13, 32, (1, 4, 3)), d.lower()
    except (struct.error, ValueError): return 64 if is64 else 32, {}, {}, d.lower()

@functools.lru_cache(None)
def supplied(bits):
    """what DAISY's layer registers: {library: {functions}}, the functions registered for several libraries by a macro,
    and every word of the sources (a library by number only is found by its name)"""
    libs, shared, words = {}, set(), set()
    for f in (glob.glob(f'{HERE}/runtime/*.[cm]') if bits == 32 else glob.glob(f'{HERE}/w64/**/*.[cmh]', recursive=True)):
        t = open(f, errors='replace').read(); macros = set(re.findall(r'#define \w+\(([\w, ]+)\)', t)); params = {p.strip() for m in macros for p in m.split(',')}
        for lib, fn in re.findall(r'\b(?:NATIVE|NATIVE_ORD|CDECL|PE2_REG|W64\w*)\( *(\w+) *, *(\w+)', t):
            if lib in params: shared.add(fn)
            else: libs.setdefault(lib.lower(), set()).add(fn)
        words |= {w.lower() for w in re.findall(r'\b[A-Za-z]\w*\d\w*\b', t)}
    return libs, shared, words
def has(d, fns, bits):
    b = d[:-4]; libs, shared, words = supplied(bits); b = 'd3dx9' if b.startswith('d3dx9_') and bits == 32 else b
    if re.fullmatch(r'msvcr(t|\d+)d?|ucrtbased?|vcruntime\d+\w*', b): return True          # the C runtime
    if os.path.exists(os.path.join(HERE, 'sys32' if bits == 32 else 'sys', d)): return True   # shipped with DAISY
    if b not in words and b not in libs: return False
    if not fns: return b != 'd3dx9'   # only its name is known: of D3DX, DAISY has a few functions
    mine = libs.get(b, set()) | shared
    return all(isinstance(f, int) or f in mine for f in fns)

@functools.lru_cache(None)
def windows():
    try: return {k if '.' in k else k + '.dll' for k in json.load(gzip.open(os.path.join(HERE, 'tools', 'apiargs.json.gz'), 'rt'))}
    except OSError: return set()

def needs(folder, exe):
    """[(need|maybe, library, source, [what asks for it])] for a program in a folder"""
    idx = {}
    for r, ds, fs in os.walk(folder):
        ds.sort()
        for f in sorted(fs): idx.setdefault(f.lower(), []).append(os.path.join(r, f))
    start = exe if os.path.isabs(exe) else os.path.join(folder, exe)
    if not os.path.isfile(start): start = (idx.get(os.path.basename(exe).lower()) or [''])[0]
    main = image(start)
    if not main: return []
    bits, cpu = main[0], 'x86' if main[0] == 32 else 'x64'; need, maybe, seen = {}, {}, set()
    def own(d):   # the program's own copy, for its processor
        for p in idx.get(d, []):
            i = image(p)
            if i and i[0] == bits and not re.match(rb'wine (builtin|placeholder) dll', i[3][64:96]): return i   # Wine's own copy calls Wine: no use here
    dlls = {d: own(d) for d in idx if d.endswith('.dll')}; me = os.path.basename(start).lower(); q = [(me, main)]
    must, w = {me}, [main]; users = {}   # what is loaded before the program starts: its imports, followed through
    while w:
        for d in w.pop()[1]:
            if dlls.get(d) and d not in must: must.add(d); w.append(dlls[d])
    while q:
        who, (_, imp, late, raw) = q.pop(); redist = source(who, cpu)   # what Microsoft's own libraries may load is not the program's need
        first = need if who in must else maybe
        for to, t in ((first, imp),) if redist else ((first, imp), (maybe, late)):
            for d, fns in t.items():
                if dlls.get(d):
                    if d not in seen: seen.add(d); q.append((d, dlls[d]))
                elif d.endswith('.dll'): to.setdefault(d, set()).update(fns); users.setdefault(d, set()).add(who)
        for d, i in dlls.items():   # a library it loads by name
            if i and d not in seen and (d.encode() in raw or d.encode('utf-16le') in raw): seen.add(d); q.append((d, i))
        for w in [] if redist else re.findall(rb'[a-z0-9_]{3,20}\.dll', raw) + [x.replace(b'\0', b'') for x in re.findall(rb'(?:[a-z0-9_]\0){3,20}\.\0d\0l\0l\0', raw)]:
            d = w.decode(); s = source(d, cpu)
            if s and 'Windows PC' not in s and not dlls.get(d) and d not in need: maybe.setdefault(d, set()).add('?'); users.setdefault(d, set()).add(who)
    out = []; kin = lambda d: re.match(r'[a-z]+\d?', d).group() if '_' in d else d   # d3dx9_31 is d3dx9_42's kin: one is enough
    got = {kin(d) for d in [*need, *(d for d in seen if dlls.get(d))]}; maybe = {d: f for d, f in maybe.items() if f != {'?'} or kin(d) not in got}
    for kind, t in (('need', need), ('maybe', maybe)):
        for d in sorted(t):
            s = source(d, cpu)
            if (kind == 'maybe' and d in need) or IGNORE.match(d) or (not s and d in windows()) or has(d, t[d] - {'?'}, bits): continue
            out.append((kind, d, s or 'not part of Windows: the program, or something its setup installs, brings it', sorted(users[d])))
    return out

def note(l, exe):
    """for DAISY's window: what stops the program, by name; what does not is only mentioned"""
    by = {}; exe = os.path.basename(exe)
    for kind, d, s, _ in l:
        if kind == 'need': by.setdefault(s, []).append(d)
    n = '; '.join(f'{", ".join(v)} ({s})' for s, v in by.items())
    return ' '.join(x for x in (f'{exe} needs libraries that are not in its folder: {n}. Put them beside {exe} and convert it again.' if n else '',
                                'Some optional DLLs were not converted. The full list is at the end of last-build.log.' if any(x[0] == 'maybe' for x in l) else '') if x)
def summary(l, exe):
    """for the end of the build log: every one, with what asks for it and where it comes from"""
    exe = os.path.basename(exe); out = []
    for kind, head in (('need', f'REQUIRED: {exe} does not start, or stops, without them. Put them beside {exe} and convert it again.'),
                       ('maybe', f'OPTIONAL: {exe} starts without them. There is nothing to do, unless one of its features is missing or it stops: then put them beside {exe} and convert it again.')):
        if any(x[0] == kind for x in l): out += ['', head] + [f'  {d} - asked for by {", ".join(who)} - from: {s}' for k, d, s, who in l if k == kind]
    return '\n'.join([f'==== DLLs that are not in the folder of {exe} ====', *out[1:]]) if out else ''

def _pe(path, bits, imports, tail=b''):
    """a PE with nothing but an import table, {library: [function or number]}"""
    w, va = (8, '<Q') if bits == 64 else (4, '<I'), 0x1000; w, f = w; b = bytearray(20 * (len(imports) + 1)); hi = 1 << (8 * w - 1)
    for i, (d, fns) in enumerate(imports.items()):
        ts = []
        for x in fns:
            if isinstance(x, int): ts.append(hi | x)
            else: ts.append(va + len(b)); b += b'\0\0' + x.encode() + b'\0'
        t = len(b); b += b''.join(struct.pack(f, x) for x in ts + [0]); n = len(b); b += d.encode() + b'\0'
        struct.pack_into('<IIIII', b, 20 * i, va + t, 0, 0, va + n, va + t)
    b += tail; oh = 240 if bits == 64 else 224; h = bytearray(0x400); h[:2] = b'MZ'; struct.pack_into('<I', h, 60, 64); h[64:68] = b'PE\0\0'
    struct.pack_into('<HHIIIHH', h, 68, 0x8664 if bits == 64 else 0x14c, 1, 0, 0, 0, oh, 2); struct.pack_into('<H', h, 88, 0x20b if bits == 64 else 0x10b)
    dd = 88 + (112 if bits == 64 else 96); struct.pack_into('<I', h, dd - 4, 16); struct.pack_into('<II', h, dd + 8, va, 20 * (len(imports) + 1))
    struct.pack_into('<8sIIII', h, 88 + oh, b'.rdata', len(b), va, len(b), 0x400); open(path, 'wb').write(h + b)
def selftest():
    import tempfile
    bad = 0
    with tempfile.TemporaryDirectory() as T:
        def case(what, bits, files, want):
            nonlocal bad
            d = tempfile.mkdtemp(dir=T)
            for n, (b, i, *t) in files.items(): _pe(os.path.join(d, n), b, i, *t)
            got = [(k, n) for k, n, *_ in needs(d, 'Game.EXE')]; ok = got == want; bad += not ok; print('ok  ' if ok else 'FAIL', what, '' if ok else got)
        k = {'KERNEL32.dll': ['CreateFileA'], 'USER32.dll': ['CreateWindowExA'], 'MSVCR90.dll': ['malloc'], 'XINPUT1_3.dll': [2, 3]}
        case("Windows, the C runtime and XInput are DAISY's", 32, {'game.exe': (32, k)}, [])
        case('the C++ library and D3DX are named', 32, {'game.exe': (32, {**k, 'MSVCP90.dll': ['x'], 'd3dx9_42.dll': ['D3DXCreateTexture']})}, [('need', 'd3dx9_42.dll'), ('need', 'msvcp90.dll')])
        case('the functions of D3DX that DAISY has need no library', 32, {'game.exe': (32, {'d3dx9_42.dll': ['D3DXCreateFontA']})}, [])
        case("a library in the folder is not named, what it needs is", 32, {'game.exe': (32, {'engine.dll': ['a']}), 'Engine.dll': (32, {'msvcp100.dll': ['x']})}, [('need', 'msvcp100.dll')])
        case('what a library loaded by name needs is optional', 32, {'game.exe': (32, k, b'\0engine.dll\0'), 'Engine.dll': (32, {'msvcp100.dll': ['x']})}, [('maybe', 'msvcp100.dll')])
        case('and needed when an imported library needs it too', 32, {'game.exe': (32, {'core.dll': ['a']}, b'\0engine.dll\0'), 'Engine.dll': (32, {'msvcp100.dll': ['x']}), 'core.dll': (32, {'msvcp100.dll': ['x']})}, [('need', 'msvcp100.dll')])
        case('a 64-bit copy does not serve a 32-bit program', 32, {'game.exe': (32, {'msvcp90.dll': ['x']}), 'msvcp90.dll': (64, {})}, [('need', 'msvcp90.dll')])
        w = os.path.join(T, 'wine'); os.mkdir(w); _pe(w + '/game.exe', 32, {'msvcp90.dll': ['x']}); _pe(w + '/msvcp90.dll', 32, {}); b = bytearray(open(w + '/msvcp90.dll', 'rb').read())
        b[64:] = b'Wine builtin DLL'.ljust(64, b'\0') + b[64:]; struct.pack_into('<I', b, 60, 128); so = 128 + 24 + 224; struct.pack_into('<I', b, so + 20, 0x440); open(w + '/msvcp90.dll', 'wb').write(b)
        ok = [x[:2] for x in needs(w, 'game.exe')] == [('need', 'msvcp90.dll')]; bad += not ok; print('ok  ' if ok else 'FAIL', "Wine's own copy does not serve")
        case('a library nothing loads does not count', 32, {'game.exe': (32, k), 'other.dll': (32, {'msvcp100.dll': ['x']})}, [])
        case('a name in the program is a maybe', 32, {'game.exe': (32, k, b'\0d3dx9_30.dll\0')}, [('maybe', 'd3dx9_30.dll')])
        case('another version of a D3DX it imports is not a second need', 32, {'game.exe': (32, {'d3dx9_42.dll': ['D3DXCreateTexture']}, b'\0d3dx9_30.dll\0')}, [('need', 'd3dx9_42.dll')])
        case('a library of no known origin is named', 32, {'game.exe': (32, {'somelib.dll': ['a']})}, [('need', 'somelib.dll')])
        case('a 64-bit program', 64, {'game.exe': (64, {'KERNEL32.dll': ['CreateFileW'], 'MSVCP120.dll': ['x'], 'XINPUT1_3.dll': ['XInputGetState']})}, [('need', 'msvcp120.dll')])
    n, m = ('need', 'a.dll', 'X', ['game.exe']), ('maybe', 'b.dll', 'Y', ['c.dll'])
    for what, ok in (('the window names what is needed, not what is optional', 'a.dll (X)' in note([n, m], 'game.exe') and 'b.dll' not in note([n, m], 'game.exe') and 'optional' in note([n, m], 'game.exe')),
                     ('only optional ones: nothing to put beside the program', 'beside' not in note([m], 'game.exe') and note([m], 'game.exe').startswith('Some optional')),
                     ('only needed ones: no optional one is mentioned', 'optional' not in note([n], 'game.exe')), ('nothing missing: nothing said', note([], 'game.exe') == summary([], 'game.exe') == ''),
                     ('the log has both, apart', 0 < summary([n, m], 'game.exe').find('REQUIRED') < summary([n, m], 'game.exe').find('  a.dll') < summary([n, m], 'game.exe').find('OPTIONAL') < summary([n, m], 'game.exe').find('  b.dll - asked for by c.dll'))):
        bad += not ok; print('ok  ' if ok else 'FAIL', what)
    print('needdlls: ' + (f'{bad} failed' if bad else 'all passed')); return bad != 0
if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['--selftest']: sys.exit(selftest())
    if a[:1] == ['--note'] and len(a) == 3: s = note(needs(a[1], a[2]), a[2]); s and print(s); sys.exit(0)
    if a[:1] == ['--summary'] and len(a) == 3: s = summary(needs(a[1], a[2]), a[2]); s and print('\n' + s); sys.exit(0)
    if len(a) != 2: sys.exit(__doc__)
    for *x, who in needs(*a): print('\t'.join([*x, ', '.join(who)]))
