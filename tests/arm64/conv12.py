#!/usr/bin/env python3
"""conv12.py <work folder> <folder of libmetalirconverter.dylib>: tools/msc12/conv12.c built for this Mac's processor
converts a vertex and a pixel shader (tests/d3d12/shaders.h) to Metal libraries that name their entry points, and leaves
out a shader of model 5, which Apple's converter cannot read, without losing the others. What is asked for as a compute shader
is converted with bounds checks on its buffers, into a file whose name ends in _b: the runtime must not take an older one."""
import json, os, platform, re, shutil, struct, subprocess, sys
HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
def rootsig():
    """a root signature that takes vertex buffers and has a constant buffer b0, which the pixel shader reads, in its container"""
    body = struct.pack('<6I', 1, 1, 24, 0, 44, 1) + struct.pack('<3I2I', 2, 0, 36, 0, 0)   # one parameter: a CBV, all stages, its register at 36
    return struct.pack('<4s16sIIII', b'DXBC', b'', 1, 44 + len(body), 1, 36) + struct.pack('<4sI', b'RTS0', len(body)) + body
def build(w, lib):
    subprocess.run(['clang', '-arch', platform.machine(), '-O2', '-w', '-o', w + '/conv12', HERE + '/tools/msc12/conv12.c', '-L' + lib, '-lmetalirconverter', '-Wl,-rpath,' + lib], check=True)
if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit(__doc__)
    w, lib = map(os.path.abspath, sys.argv[1:]); i, o = w + '/in', w + '/out'
    for d in (i, o): shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    build(w, lib)
    src = open(HERE + '/tests/d3d12/shaders.h').read(); open(i + f'/{9:016x}.rts', 'wb').write(rootsig()); bad = 0
    for n, (k, entry) in enumerate((('vs', 'VSMain'), ('ps', 'PSMain')), 1):
        open(i + f'/{n:016x}.dxc', 'wb').write(bytes(map(int, re.search(r'g_%s\[\] = \{([\d,\s]+)\}' % k, src).group(1).strip(', \n').split(',')))); open(i + f'/{k}_{n:016x}_{9:016x}.req', 'w').close()
    open(i + f'/cs_{1:016x}_{9:016x}.req', 'w').close()   # the bytes of the vertex shader do: only the name and the setting depend on the kind
    open(i + f'/{3:016x}.dxc', 'wb').write(struct.pack('<4s16s4I4s2I', b'DXBC', b'', 1, 48, 1, 36, b'SHEX', 4, 0x50)); open(i + f'/ps_{3:016x}_{9:016x}.req', 'w').close()
    r = subprocess.run([w + '/conv12', i, o], capture_output=True, text=True); ok = r.returncode == 0 and '3 converted, 0 already there, 1 not' in r.stdout
    print('ok  ' if ok else 'FAIL', f'model 5 left out (exit {r.returncode})', '' if ok else r.stdout + r.stderr); bad += not ok
    open(o + f'/ps_{3:016x}_{9:016x}.metal', 'w').close(); r = subprocess.run([w + '/conv12', i, o], capture_output=True, text=True); ok = r.stdout == '0 converted, 4 already there, 0 not\n'
    print('ok  ' if ok else 'FAIL', 'once dxone.py has made it, it is not reported', '' if ok else r.stdout + r.stderr); bad += not ok
    for n, (k, entry) in enumerate((('vs', 'VSMain'), ('ps', 'PSMain')), 1):
        b = f'{o}/{k}_{n:016x}_{9:016x}'; ok = os.path.exists(b + '.metallib') and open(b + '.metallib', 'rb').read(4) == b'MTLB' and json.load(open(b + '.json'))['EntryPoint'] == entry
        ok = ok and [(x['Type'], x['Slot']) for x in json.load(open(b + '.json'))['TopLevelArgumentBuffer']] == [('CBV', 0)]
        print('ok  ' if ok else 'FAIL', entry, '' if ok else r.stdout + r.stderr); bad += not ok
    b = f'{o}/cs_{1:016x}_{9:016x}'; ok = os.path.exists(b + '_b.metallib') and os.path.exists(b + '_b.json') and not os.path.exists(b + '.metallib'); print('ok  ' if ok else 'FAIL', 'compute shader with bounds checks'); bad += not ok
    sys.exit(bad)
