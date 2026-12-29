#!/usr/bin/env python3
"""sealapp.py <work folder>: an app signed with tools/seal.py is the one codesign alone makes, byte for byte (same list
of files, same cdhash): links, empty files, names with accents and signs, .DS_Store, a file over the size that is read
ahead, a universal and a thin executable, entitlements, a second signature over the first. A changed file is seen. An
app the tool does not take is given back whole."""
import os, plistlib, shutil, subprocess, sys
H = os.path.dirname(os.path.abspath(__file__)); SEAL = os.path.join(H, '../../tools/seal.py'); bad = 0
def ok(c, what):
    global bad; bad += not c; print('ok  ' if c else 'FAIL', what, flush=True)
def sh(*a): return subprocess.run(a, capture_output=True, text=True)
def seal(how, app): return sh(sys.executable, '-B', SEAL, how, app).returncode
def cd(app): return [l for l in sh('/usr/bin/codesign', '-dvvv', app).stderr.splitlines() if l.startswith('CDHash=')]
def tree(app): return sorted((os.path.relpath(os.path.join(d, f), app), os.lstat(os.path.join(d, f)).st_size) for d, ds, fs in os.walk(app) for f in ds + fs if not os.path.isdir(os.path.join(d, f)) or os.path.islink(os.path.join(d, f)))
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.realpath(sys.argv[1]); shutil.rmtree(w, ignore_errors=True); os.makedirs(w); open(w + '/m.c', 'w').write('int main(void) { return 7; }')
    ent = w + '/e.plist'; plistlib.dump({'com.apple.security.files.user-selected.read-write': True}, open(ent, 'wb'))
    for kind, arch in ('universal', ['-arch', 'arm64', '-arch', 'x86_64']), ('thin', []):
        a, b, c = (f'{w}/{kind}/{x}/T.app' for x in 'abc'); C = a + '/Contents'; R = C + '/Resources'
        for d in ('MacOS', 'Helpers', 'Resources/sc', 'Resources/drive_c/data/d é/empty', 'Resources/drive_c/data/tool.app/Contents'): os.makedirs(f'{C}/{d}')
        for o in ('MacOS/T', 'Helpers/h', 'Resources/drive_c/data/tool'): subprocess.run(['clang', *arch, '-o', f'{C}/{o}', w + '/m.c'], check=True)
        plistlib.dump({'CFBundleExecutable': 'T', 'CFBundleIdentifier': 'daisy.sealtest'}, open(C + '/Info.plist', 'wb'))
        for n, t in {'plain.txt': b'x', 'drive_c/.DS_Store': b'f', 'drive_c/data/nothing': b'', 'drive_c/data/d é/™ & <x> "y".txt': b'q', 'drive_c/data/Info.plist': b'{}', 'drive_c/data/PkgInfo': b'p',
                     'drive_c/data/big': os.urandom(50 << 20), **{f'sc/{i}.metal': b'%d' % i for i in range(50)}}.items(): open(f'{R}/{n}', 'wb').write(t)
        os.symlink('big', R + '/drive_c/data/link'); os.symlink('d é', R + '/drive_c/data/folder'); os.symlink('nowhere', R + '/drive_c/data/dead')
        for x in b, c: shutil.copytree(a, x, symlinks=True)
        was = tree(a); sign = lambda app, *more: subprocess.run(['/usr/bin/codesign', '-s', '-', '-f', *more, '--entitlements', ent, app], capture_output=True).returncode
        ok(sign(a, '--deep') == 0 and sign(a) == 0 and seal('aside', b) == 0 and sign(b, '--deep') == 0 and sign(b) == 0 and seal('seal', b) == 0, f'{kind}: both are signed')
        same = open(a + '/Contents/_CodeSignature/CodeResources', 'rb').read() == open(b + '/Contents/_CodeSignature/CodeResources', 'rb').read()
        ok(same and cd(a) == cd(b) and len(cd(a)) == 1, f'{kind}: the same list and the same cdhash as codesign')
        ok(sh('/usr/bin/codesign', '--verify', '--all-architectures', b).returncode == 0 and sh(b + '/Contents/MacOS/T').returncode == 7, f'{kind}: valid, and it runs')
        ok([x[0] for x in tree(a)] == [x[0] for x in tree(b)] and os.listdir(f'{w}/{kind}/b') == ['T.app'], f'{kind}: every file is back')
        f = open(b + '/Contents/Resources/drive_c/data/big', 'r+b'); f.seek(40 << 20); f.write(b'changed'); f.close(); ok(sh('/usr/bin/codesign', '--verify', b).returncode != 0, f'{kind}: a changed file is seen')
        os.makedirs(c + '/Contents/Resources/drive_c/data/en.lproj'); r = seal('aside', c), sign(c, '--deep'), seal('seal', c)
        ok(r == (0, 0, 3) and all(x in [y[0] for y in tree(c)] for x, _ in was) and sign(c) == 0 and sh('/usr/bin/codesign', '--verify', c).returncode == 0, f'{kind}: an app it does not take is whole, and codesign signs it {r}')
    shutil.rmtree(w); sys.exit(bad != 0)
