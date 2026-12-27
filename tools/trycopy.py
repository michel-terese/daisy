#!/usr/bin/env python3
"""trycopy.py <converted app> <work folder> [VARIABLE=value ...]: try a change of the runtime in a 32-bit program that is
already converted, without converting it again, building DAISY or touching the installed app and its saves.

The first run clones (APFS copies that take no room) the app, its saves and its cache of rewritten modules in the work
folder. Each run compiles the runtime sources of this checkout that changed, links them with those modules, puts the
program in <work>/<name>-try.app, which has a bundle id of its own, and starts it with the variables given. The program's
log is ~/Library/Logs/DAISY/<name>.log, the one of the installed app; its windows' titles are the program's.
  --build   only build          --stop   end the copy that runs          --hires yes|no   NSHighResolutionCapable
arm64 only. A change of the rewriter (pe2mac/) or of runtime/arm64/x86cpu.h needs a conversion: the modules are kept as
they are. A Steam game's bridge is left out. One copy at a time. To be done with it, delete the work folder."""
import glob, hashlib, json, os, plistlib, re, shutil, signal, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); RT = HERE + '/runtime'
DAISY = os.path.expanduser('~/Library/Application Support/DAISY')
GUI = ('gui32.m', 'gui32_font.m', 'gui32_more.m', 'gui32_wapi.m', 'w32glue.m')
TARGET = ['clang', '-target', 'arm64-apple-macos13']
def clone(a, b): subprocess.run(['/bin/cp', '-cR', a, b], check=True)
def stop(work):
    """end the copy this script started, if it is still that program"""
    try: pid, exe = open(work + '/pid').read().split('\n')[:2]
    except OSError: return
    if exe in subprocess.run(['ps', '-o', 'command=', '-p', pid], capture_output=True, text=True).stdout: os.kill(int(pid), signal.SIGTERM)
    os.remove(work + '/pid')
def first(app, work):
    """the clones; the cache is the one whose program is the app's"""
    program = json.load(open(app + '/Contents/Resources/daisy-game.json'))['program']; stem = os.path.splitext(program)[0].lower()
    caches = [c for c in glob.glob(DAISY + '/cache/*') if os.path.exists(f'{c}/{stem}') and os.path.exists(c + '/modules.c') and glob.glob(c + '/m_*.a64.o')]
    if not caches: sys.exit(f'trycopy: no cache of {program} for arm64 in {DAISY}/cache: convert it once')
    saves = os.path.expanduser(open(app + '/Contents/Resources/daisy-root').read().strip()); os.makedirs(work, exist_ok=True)
    clone(max(caches, key=lambda c: os.path.getmtime(f'{c}/{stem}')), work + '/cache'); clone(app, work + '/try.app')
    if os.path.isdir(saves): clone(saves, work + '/saves')
    else: os.makedirs(work + '/saves')
    return program
def build(work, program):
    out, objs = work + '/cache', work + '/objs'; os.makedirs(objs, exist_ok=True); full = os.path.exists(out + '/a64inv_gui32.m')
    sys.path.insert(0, HERE + '/games'); import games
    od = out + '/options'; shutil.rmtree(od, ignore_errors=True); os.makedirs(od); data = work + '/try.app/Contents/Resources/drive_c/data'
    exe = next((os.path.relpath(os.path.join(r, f), data) for r, _, fs in os.walk(data) for f in fs if f.lower() == program), None)
    if not exe: sys.exit(f'trycopy: no {program} in the app')
    g = games.find(data, exe); extra = [f'{od}/{n}' for n in games.add(g, od, od)] if g else []
    left = {'steam32.c', 'user32.m'} if full else {'steam32.c', *GUI}
    src = [f'{RT}/{f}' for f in sorted(os.listdir(RT)) if f.endswith(('.c', '.m')) and f not in left] + [RT + '/arm64/glue.c', out + '/modules.c'] + extra
    flags = ['-O1', '-g', '-w', '-I', RT] + ['-DPE2_GUI32'] * full + ['-DEXE_OPTIONS'] * bool(g)
    near = hashlib.md5(b''.join(open(f, 'rb').read() for f in sorted(glob.glob(HERE + '/w64/*.[hmc]') + glob.glob(RT + '/*.h') + glob.glob(RT + '/arm64/*.h') + glob.glob(od + '/*.h')))).hexdigest() + ' '.join(flags)
    def one(f):
        b = os.path.basename(f); o = f'{objs}/{b}.o'; key = hashlib.md5(open(f, 'rb').read() + near.encode()).hexdigest()
        if os.path.exists(o) and os.path.exists(o + '.key') and open(o + '.key').read() == key: return ''
        if b in GUI:
            s = f'{out}/a64inv_{b}'; r = subprocess.run([sys.executable, '-I', '-B', HERE + '/tools/a64thunks.py', '--invokers', f, s, '-I', RT] + ['-DPE2_GUI32'] * full, capture_output=True, text=True)
            if r.returncode: return b + ': ' + r.stderr[-2000:]
            f = s
        r = subprocess.run(TARGET + flags + ['-c', f, '-o', o], capture_output=True, text=True)
        if r.returncode: return b + ': ' + r.stderr[:3000]
        open(o + '.key', 'w').write(key); return ''
    with ThreadPoolExecutor(8) as pool: bad = [r for r in pool.map(one, src) if r]
    if bad: sys.exit('\n'.join(bad))
    libs = sorted(set(re.findall(r"'-framework', '(\w+)'", open(HERE + '/tools/build.py').read())))   # as a conversion links
    r = subprocess.run(TARGET + ['-o', work + '/program'] + [f'{objs}/{os.path.basename(f)}.o' for f in src] + sorted(glob.glob(out + '/m_*.a64.o')) + ['-Wl,-U,_pe2_layer_trace', '-Wl,-U,_pe2_present_surface', '-Wl,-w'] + [x for f in libs for x in ('-framework', f)], capture_output=True, text=True)
    if r.returncode: sys.exit(r.stderr[-3000:])
    return od + '/daisy-game.json' if g else None
def main():
    a = sys.argv[1:]; only = '--build' in a; end = '--stop' in a; hires = None; a = [x for x in a if x not in ('--build', '--stop')]
    if '--hires' in a: k = a.index('--hires'); hires = a[k + 1] == 'yes'; del a[k:k + 2]
    if len(a) < 2 or any('=' not in x for x in a[2:]): sys.exit(__doc__)
    app, work = os.path.abspath(a[0]), os.path.abspath(a[1])
    if end: stop(work); return
    if not os.path.isdir(work + '/try.app'): first(app, work)
    stop(work); program = json.load(open(app + '/Contents/Resources/daisy-game.json'))['program']; desc = build(work, program)
    c = work + '/try.app/Contents'; p = plistlib.load(open(c + '/Info.plist', 'rb')); exe = p['CFBundleExecutable']
    if desc: shutil.copy(desc, c + '/Resources/')
    t = f'{c}/MacOS/{exe}'; os.remove(t); clone(work + '/program', t)
    open(c + '/Resources/daisy-root', 'w').write(work + '/saves')
    if not p['CFBundleIdentifier'].startswith('daisy.try.'): p['CFBundleIdentifier'] = 'daisy.try.' + exe; p['CFBundleName'] = 'try-' + exe[:12]
    if hires is not None: p['NSHighResolutionCapable'] = hires
    plistlib.dump(p, open(c + '/Info.plist', 'wb')); subprocess.run(['codesign', '-s', '-', '-f', '--deep', work + '/try.app'], check=True, capture_output=True)   # no sandbox: it reads the work folder
    if only: print('built', work + '/try.app'); return
    env = {**os.environ, 'DAISY_LAUNCHER': '0', **dict(x.split('=', 1) for x in a[2:])}
    q = subprocess.Popen([t], env=env, stdout=subprocess.DEVNULL, stderr=open(work + '/start.log', 'w'), start_new_session=True); open(work + '/pid', 'w').write(f'{q.pid}\n{t}\n')
    print(f'started {q.pid}: {work}/try.app, log ~/Library/Logs/DAISY/{exe}.log')
if __name__ == '__main__': main()
