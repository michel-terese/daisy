#!/usr/bin/env python3
"""installer.py <work folder> [install|disks]: the installer the launcher makes of a converted game (launcher/Logic/PackageMaker.swift).
It is made of a small app, opened by macOS's own installer for this user only (~/Applications), and the app has to be
whole, signed, and start at once; the saves come back when there are none, and a second installation leaves those that
are there, and no file of the app before. An app DAISY did not make is not replaced. A stopped one leaves nothing. "disks" makes it on
APFS, exFAT and Mac OS Extended disks; the two parts can run at the same time, each with a work folder."""
import os, plistlib, shutil, subprocess, sys, threading, time, unicodedata
H = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); bad = 0
def ok(c, w, more=''):
    global bad; bad += not c; print('ok  ' if c else 'FAIL', w, '' if c else more, flush=True)
def sh(*a, **k): return subprocess.run(a, capture_output=True, text=True, **k)
if __name__ == '__main__':
    if len(sys.argv) not in (2, 3): sys.exit(__doc__)
    part = (sys.argv + [''])[2]; own = 'daisy.installertest.logic' + part
    w = os.path.realpath(sys.argv[1]); shutil.rmtree(w, ignore_errors=True); os.makedirs(w + '/out'); t = f'DAISY essai {os.getpid()} & é'
    logic = sorted(f'{H}/launcher/Logic/{f}' for f in os.listdir(H + '/launcher/Logic'))
    r = sh('xcrun', '-sdk', 'macosx', 'swiftc', '-O', '-parse-as-library', '-swift-version', '6', '-default-isolation', 'MainActor', '-target', os.uname().machine + '-apple-macos14.0', *logic, H + '/tests/launcher/installer_main.swift', '-o', w + '/logic')
    if r.returncode: sys.exit(r.stderr[-3000:])
    app, name = f'{w}/{t}.app', f'~/Library/Application Support/DAISY/essai-{os.getpid()}/{t}'; d = os.path.expanduser(name); C = app + '/Contents'; there = os.path.expanduser(f'~/Applications/{t}.app')
    # in a sandbox, as in a converted game: its own temporary folder, the DAISY folder, and the place it is given
    L = w + '/Logic.app/Contents'; os.makedirs(L + '/MacOS'); os.rename(w + '/logic', L + '/MacOS/logic'); plistlib.dump({'CFBundleExecutable': 'logic', 'CFBundleIdentifier': own, 'CFBundlePackageType': 'APPL', 'CFBundleDocumentTypes': [{'CFBundleTypeName': 'folder', 'CFBundleTypeRole': 'Editor', 'LSItemContentTypes': ['public.folder']}]}, open(L + '/Info.plist', 'wb'))
    plistlib.dump({'com.apple.security.app-sandbox': True, 'com.apple.security.files.user-selected.executable': True, 'com.apple.security.files.user-selected.read-write': True, 'com.apple.security.temporary-exception.files.absolute-path.read-only': [app + '/'], 'com.apple.security.temporary-exception.files.home-relative-path.read-write': ['/Library/Application Support/DAISY/']}, open(w + '/e.plist', 'wb'))
    subprocess.run(['codesign', '-s', '-', '-f', '--entitlements', w + '/e.plist', w + '/Logic.app'], check=True, capture_output=True); T = os.path.expanduser('~/Library/Containers/' + own + '/Data/tmp')
    os.makedirs(C + '/MacOS'); os.makedirs(C + '/Resources/drive_c/data/sub'); open(w + '/m.c', 'w').write('#include <unistd.h>\nconst volatile int n = %d; int main(void) { return n == -1 ? 1 : 7; }' % os.getpid())
    subprocess.run(['clang', '-o', C + '/MacOS/T', w + '/m.c'], check=True); plistlib.dump({'CFBundleExecutable': 'T', 'CFBundleIdentifier': f'daisy.installertest{os.getpid()}', 'CFBundlePackageType': 'APPL'}, open(C + '/Info.plist', 'wb'))
    open(C + '/Resources/daisy-root', 'w').write(name + '\n'); open(C + '/Resources/drive_c/data/big', 'wb').write(os.urandom(600 << 20)); os.symlink('big', C + '/Resources/drive_c/data/link'); os.makedirs(C + '/Resources/drive_c/é/vide'); open(C + '/Resources/drive_c/é/words & co', 'w').write('some words ' * 9000000); open(C + '/Resources/drive_c/é/empty', 'w'); sh('xattr', '-w', 'com.example.test', 'a value', C + '/Resources/drive_c/é/empty'); os.chmod(C + '/Resources/drive_c/data/big', 0o600); os.chmod(C + '/Resources/drive_c/data', 0o700)
    subprocess.run(['codesign', '-s', '-', '-f', app], check=True, capture_output=True)
    os.makedirs(d + '/data/AppData'); open(d + '/data/AppData/1.save', 'w').write('first'); open(d + '/options.txt', 'w').write('cores=4\n'); open(d + '/.DS_Store', 'w').write('x')
    def names(): return sorted(unicodedata.normalize('NFC', x) for x in os.listdir(w + '/out'))
    def make(*more, place=w + '/out'):
        f = T[:-3] + 'result.txt'; os.path.exists(f) and os.unlink(f); sh('open', '-n', '-W', '-a', w + '/Logic.app', place, '--args', app, d, *more)
        return open(f).read() if os.path.exists(f) else 'no answer'
    def install(f): return sh('/usr/sbin/installer', '-pkg', f'{w}/out/{f}', '-target', 'CurrentUserHomeDirectory')
    def temp(): return [x for x in os.listdir(T) if x.startswith('installer-')]
    try:
        if part != 'disks':
            r = make('cancel'); ok(r.startswith('cancelled') and os.listdir(w + '/out') == [] and temp() == [], 'stopped: nothing is left', r + str(os.listdir(w + '/out')) + str(temp()))
            r = make(); ok(unicodedata.normalize('NFC', r) == f'{t}.pkg followed' and names() == [t + '.pkg'] and temp() == [] and sh('xattr', '-p', 'com.apple.quarantine', f'{w}/out/{t}.pkg').returncode, 'the installer is made and followed, and macOS opens it without a warning', r + str(temp()))
            shutil.rmtree(d); r = install(t + '.pkg'); ok(r.returncode == 0, 'it installs', r.stdout + r.stderr)
            ok(sh('codesign', '--verify', '--strict', there).returncode == 0 and os.readlink(there + '/Contents/Resources/drive_c/data/link') == 'big', 'the app is whole, under its signature'); e = there + '/Contents/Resources/drive_c/é/'; ok(sh('xattr', '-p', 'com.example.test', e + 'empty').stdout == 'a value\n' and os.path.isdir(e + 'vide') and sh('cmp', e + 'words & co', C + '/Resources/drive_c/é/words & co').returncode == 0, 'with its attributes, empty folders and compressed files')
            ok(os.stat(there + '/Contents/Resources/drive_c/data').st_mode & 0o777 == 0o755 and os.stat(there + '/Contents/Resources/drive_c/data/big').st_mode & 0o777 == 0o644, 'every account of the Mac can read it')
            s = time.time(); r = sh(there + '/Contents/MacOS/T'); s = time.time() - s; ok(r.returncode == 7 and s < 1, f'it starts at once ({s:.2f} s)')
            got = sorted(os.path.relpath(os.path.join(a, f), d) for a, _, fs in os.walk(d) for f in fs); ok(got == ['data/AppData/1.save', 'options.txt'] and open(d + '/data/AppData/1.save').read() == 'first', f'the saves are back ({got})')
            open(d + '/data/AppData/1.save', 'w').write('later'); os.unlink(d + '/options.txt'); open(there + '/Contents/Resources/old', 'w').write('x')
            r = install(t + '.pkg'); ok(r.returncode == 0 and open(d + '/data/AppData/1.save').read() == 'later' and not os.path.exists(d + '/options.txt'), 'installed again: the saves that are there stay', r.stdout + r.stderr)
            ok(not os.path.exists(there + '/Contents/Resources/old') and sh('codesign', '--verify', there).returncode == 0, 'and nothing of the app before')
            os.unlink(there + '/Contents/Resources/daisy-root'); r = install(t + '.pkg'); ok(r.returncode != 0 and not os.path.exists(there + '/Contents/Resources/daisy-root'), 'an app DAISY did not make is not replaced')
            r = make(); ok(names() == sorted([t + '.pkg', t + ' 2.pkg']), 'a second installer does not replace the first')
            sh('xattr', '-w', 'com.apple.quarantine', '0081;00000000;Safari;', app); said = make(); r = sh('xattr', '-p', 'com.apple.quarantine', f'{w}/out/{t} 3.pkg'); sh('xattr', '-d', 'com.apple.quarantine', app)
            ok(r.stdout.startswith('00') and sh('spctl', '-a', '-t', 'install', f'{w}/out/{t} 3.pkg').returncode != 0, 'the installer of a downloaded program is marked as one', said + r.stdout + r.stderr)
            img = w + '/small.dmg'; sh('hdiutil', 'create', '-size', '100m', '-fs', 'APFS', '-volname', f'essai{os.getpid()}', img); m = w + '/mnt'; os.makedirs(m); sh('hdiutil', 'attach', img, '-mountpoint', m, '-nobrowse')
            try: r = make(place=m); ok('noRoom' in r and not [x for x in os.listdir(m) if x.startswith('.installer')] and temp() == [], 'a disk too small is told before the work', r)
            finally: sh('hdiutil', 'detach', m, '-force')
            # a file over 8 GB is cut in parts in the package; macOS's own tool puts it together and checks the sums
            shutil.rmtree(there); huge = C + '/Resources/drive_c/huge'; open(huge, 'w').close(); os.truncate(huge, 9007267840); os.makedirs(w + '/huge'); make(place=w + '/huge'); os.unlink(huge)
            r = sh('/usr/sbin/installer', '-pkg', f'{w}/huge/{t}.pkg', '-target', 'CurrentUserHomeDirectory'); h = there + '/Contents/Resources/drive_c/huge'
            ok(r.returncode == 0 and os.path.getsize(h) == 9007267840 and sh('cksum', h).stdout.startswith('3440176752 '), 'a file over 8 GB is whole', r.stdout + r.stderr)
            os.rename(C + '/Resources/drive_c', C + '/Resources/other'); ok(make() == 'none', 'no installer for a program whose files are not in its app'); os.rename(C + '/Resources/other', C + '/Resources/drive_c')
        if part != 'install':
            for fs in ('APFS', 'ExFAT', 'HFS+'):   # another disk: written there and nowhere else, on a disk that has no room for the content twice
                img, m = f'{w}/{fs}.dmg', f'{w}/{fs}'; os.makedirs(m); sh('hdiutil', 'create', '-size', '1400m', '-fs', fs, '-volname', f'E{os.getpid()}', img); sh('hdiutil', 'attach', img, '-mountpoint', m, '-nobrowse')
                def left(): return temp() + [x for x in os.listdir(m) if x.startswith(('.installer', '._.installer'))]
                shutil.rmtree(there, ignore_errors=True); most, done = [0], threading.Event()
                def watch():
                    while not done.wait(.3): most[0] = max(most[0], sum(os.lstat(os.path.join(a, f)).st_size for a, _, x in os.walk(T) for f in x if os.path.lexists(os.path.join(a, f))))
                try:
                    r = make('cancel', place=m); ok(r.startswith('cancelled') and left() == [], f'{fs} disk: stopped, nothing is left', r + str(left()))
                    h = threading.Thread(target=watch); h.start(); r = make(place=m); done.set(); h.join()
                    ok(unicodedata.normalize('NFC', r) == f'{t}.pkg followed' and left() == [] and most[0] < 50 << 20, f"{fs} disk: made there, with {most[0] >> 20} MB on the Mac's own", r + str(left()))
                    r = sh('/usr/sbin/installer', '-pkg', f'{m}/{t}.pkg', '-target', 'CurrentUserHomeDirectory') if fs != 'HFS+' else None
                    if r: ok(r.returncode == 0 and sh('codesign', '--verify', '--strict', there).returncode == 0 and sh('xattr', '-p', 'com.apple.quarantine', f'{m}/{t}.pkg').returncode != 0, 'and it installs, without a warning', r.stdout + r.stderr)
                finally: done.set(); sh('hdiutil', 'detach', m, '-force')
    finally:
        shutil.rmtree(there, ignore_errors=True); shutil.rmtree(os.path.dirname(d), ignore_errors=True); sh('pkgutil', '--volume', os.path.expanduser('~'), '--forget', f'daisy.installertest{os.getpid()}.installer')
    shutil.rmtree(w); print(f'{bad} failed'); sys.exit(bool(bad))
