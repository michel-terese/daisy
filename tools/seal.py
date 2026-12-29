#!/usr/bin/env python3
"""Sign a big app fast. codesign reads every file of the app one after the other, in small pieces, and waits for the
disk most of the time: about 370 MB/s, 7 minutes for a game of 125 GB, and the converter signs an app twice. This reads at
6 GB/s.

    seal.py aside <app>    move the big folders of Contents/Resources out of the app; codesign then signs the rest
    seal.py drop <app>     delete them: the signing failed
    seal.py seal <app>     put them back, hash their files on all cores, add them to the app's seal

An ad hoc signature has no certificate: the list of files (_CodeSignature/CodeResources) is held by its hash in the
code directory of the main executable, and nothing signs that directory. The result is the one codesign makes, down to
the cdhash (tests/w64/sealapp.py compares them). Exit code 3: this app is not one for this tool (everything is back in
its place): sign it with codesign."""
import hashlib, os, plistlib, shutil, struct, sys
from concurrent.futures import ThreadPoolExecutor

BIG = ('drive_c', 'sc')          # the game's files, the shaders
CHUNK = 4 << 20

class Unfit(Exception): pass

def stash(app): return os.path.join(os.path.dirname(app), '.' + os.path.basename(app) + '.sealing')

def aside(app):
    s, r = stash(app), app + '/Contents/Resources'
    if os.path.isdir(s): shutil.rmtree(s)     # of a conversion that was stopped here
    os.makedirs(s)
    for n in BIG:
        if os.path.isdir(f'{r}/{n}') and not os.path.islink(f'{r}/{n}'): os.rename(f'{r}/{n}', f'{s}/{n}')

def back(app):
    s, r, got = stash(app), app + '/Contents/Resources', []
    if os.path.isdir(s):
        for n in sorted(os.listdir(s)): os.rename(f'{s}/{n}', f'{r}/{n}'); got.append(n)
        os.rmdir(s)
    return got

def hashes(path, pair):
    """SHA-1 and SHA-256 of a file; a big one is read ahead while its last piece goes through both at once."""
    a, b = hashlib.sha1(), hashlib.sha256()
    with open(path, 'rb', buffering=0) as f:
        big = os.fstat(f.fileno()).st_size > 8 * CHUNK
        if not big:
            while d := f.read(CHUNK): a.update(d); b.update(d)
        else:
            d = f.read(CHUNK)
            while d:
                w = pair.submit(a.update, d), pair.submit(b.update, d)
                d = f.read(CHUNK)
                for x in w: x.result()
    return a.digest(), b.digest()

def listing(app, tops):
    """What codesign lists of these folders: plain files and links. It treats .lproj folders in a way of its own."""
    c, files, links = app + '/Contents', [], {}
    def failed(e): raise e
    for t in tops:
        for d, ds, fs in os.walk(f'{c}/Resources/{t}', onerror=failed):
            if any(x.lower().endswith('.lproj') for x in ds): raise Unfit('a .lproj folder')
            for n, folder in [(x, True) for x in ds] + [(x, False) for x in fs]:
                p = f'{d}/{n}'; k = p[len(c) + 1:]
                try: k.encode()
                except UnicodeEncodeError: raise Unfit('a file name that is not UTF-8')
                if n == '.DS_Store' and folder: raise Unfit('a folder named .DS_Store')
                if os.path.islink(p): links[k] = os.readlink(p)
                elif not folder:
                    if not os.path.isfile(p): raise Unfit('a special file')
                    files.append((os.path.getsize(p), k))
    return [k for _, k in sorted(files, reverse=True)], links

def patch(exe, old, new):
    """Put the new hash of CodeResources (special slot 3) in the code directory of a thin or universal executable."""
    data = bytearray(open(exe, 'rb').read()); slices = []; done = 0
    m = struct.unpack_from('>I', data)[0]
    if m == 0xcafebabe: slices = [struct.unpack_from('>5I', data, 8 + 20 * i)[2] for i in range(struct.unpack_from('>I', data, 4)[0])]
    elif m == 0xcffaedfe: slices = [0]
    else: raise Unfit('the main executable is no 64-bit Mach-O')
    for s in slices:
        o, sig = s + 32, None
        for _ in range(struct.unpack_from('<I', data, s + 16)[0]):
            cmd, size = struct.unpack_from('<2I', data, o)
            if cmd == 0x1d: sig = s + struct.unpack_from('<I', data, o + 8)[0]
            o += size
        if sig is None or struct.unpack_from('>I', data, sig)[0] != 0xfade0cc0: raise Unfit('no signature')
        for i in range(struct.unpack_from('>I', data, sig + 8)[0]):
            kind, at = struct.unpack_from('>2I', data, sig + 12 + 8 * i); b = sig + at
            magic, blen = struct.unpack_from('>2I', data, b)
            if kind == 0x10000 and blen > 8: raise Unfit('signed with a certificate')
            if magic != 0xfade0c02: continue
            _, flags, hoff, _, nspecial = struct.unpack_from('>5I', data, b + 8)
            hsize, htype = data[b + 36], data[b + 37]
            if not flags & 2 or nspecial < 3 or htype not in (1, 2): raise Unfit('an unexpected code directory')
            h = 'sha1' if htype == 1 else 'sha256'; p = b + hoff - 3 * hsize
            if data[p:p + hsize] != hashlib.new(h, old).digest(): raise Unfit('its seal is not the one expected')
            data[p:p + hsize] = hashlib.new(h, new).digest(); done += 1
    if not done: raise Unfit('no code directory')
    # a new file: macOS remembers the signature of one it has already run
    t = exe + '.seal'
    with open(t, 'wb') as f: f.write(data)
    os.chmod(t, os.stat(exe).st_mode & 0o7777)
    return t

def seal(app):
    tops = back(app)
    if not tops: return
    c = app + '/Contents'; res = c + '/_CodeSignature/CodeResources'
    files, links = listing(app, tops)
    old = open(res, 'rb').read(); d = plistlib.loads(old)
    if 'files' not in d or 'files2' not in d: raise Unfit('an unexpected list of files')
    n = os.cpu_count() or 4
    with ThreadPoolExecutor(n) as pool, ThreadPoolExecutor(2 * n) as pair:
        for k, (a, b) in zip(files, pool.map(lambda k: hashes(f'{c}/{k}', pair), files)):
            d['files'][k] = a
            if not k.endswith('/.DS_Store'): d['files2'][k] = {'hash2': b}   # the older list holds these, and no links
    for k, v in links.items(): d['files2'][k] = {'symlink': v}
    new = plistlib.dumps(d).replace(b'.0</real>', b'</real>')          # the weights of the rules, as codesign writes them
    exe = f"{c}/MacOS/{plistlib.load(open(c + '/Info.plist', 'rb'))['CFBundleExecutable']}"
    t = patch(exe, old, new)
    with open(res + '.seal', 'wb') as f: f.write(new)
    os.replace(res + '.seal', res); os.replace(t, exe)

if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[1] not in ('aside', 'seal', 'drop'): sys.exit(__doc__)
    app = os.path.abspath(sys.argv[2])
    if sys.argv[1] == 'drop': shutil.rmtree(stash(app), ignore_errors=True); sys.exit()
    try: {'aside': aside, 'seal': seal}[sys.argv[1]](app)
    except Unfit as e: print(f'seal: {e}', file=sys.stderr); sys.exit(3)
    except Exception as e:
        print(f'seal: {type(e).__name__}: {e}', file=sys.stderr)
        try: back(app)
        except OSError as e: print(f'seal: {e}', file=sys.stderr); sys.exit(1)
        sys.exit(3)
