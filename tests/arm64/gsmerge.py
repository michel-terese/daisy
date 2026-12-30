#!/usr/bin/env python3
"""gsmerge.py <work folder>: tools/gsmerge.py with shader tools that this Mac cannot start (Intel programs, without Rosetta).
A recorded shader of model 5 is left as it is for tools/dxone.py, the stages that could not be merged are counted, and it ends
well; it used to stop at the first shader with a Python error. Tools that do start are still used."""
import os, platform, shutil, struct, subprocess, sys
HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
bad = 0
def ok(c, what, why=''):
    global bad; bad += not c; print('ok  ' if c else 'FAIL', what, '' if c else why, flush=True)
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); shutil.rmtree(w, ignore_errors=True); d = w + '/learn'; os.makedirs(d)
    open(w + '/t.c', 'w').write('#include <stdio.h>\nint main(void) { puts("started"); return 1; }\n')
    for a in ('x86_64', 'arm64'): subprocess.run(['clang', '-arch', a, '-o', f'{w}/{a}', w + '/t.c'], check=True)
    m5 = struct.pack('<4s16s4I4s2I', b'DXBC', b'', 1, 48, 1, 36, b'SHEX', 4, 0x50); open(d + f'/{3:016x}.dxc', 'wb').write(m5)
    open(d + f'/{7:016x}_{9:016x}.reqx', 'w').write(f'{1:016x} {2:016x} - - 0\n'); open(d + f'/{8:016x}_{9:016x}.reqx', 'w').write(f'{1:016x} {2:016x} - - 0\n'); open(d + f'/vx_{8:016x}_{9:016x}.req', 'w').close()   # the second is merged already
    def run(tool): return subprocess.run([sys.executable, '-I', '-B', HERE + '/tools/gsmerge.py', d], env={**os.environ, 'DAISY_DXC': tool, 'DAISY_DXASM': tool, 'DAISY_DXBC2DXIL': tool, 'DAISY_DXLIB': ''}, capture_output=True, text=True)
    def starts(t):
        try: subprocess.run([t], capture_output=True); return True
        except OSError: return False
    for tool, what in ((w + '/x86_64', 'Intel tools without Rosetta'), (w + '/none', 'no tools')):
        if tool.endswith('x86_64') and starts(tool): print('skip', what + ': this Mac runs them'); continue
        r = run(tool); ok(r.returncode == 0 and not r.stderr and r.stdout.startswith('1 geometry/tessellation stages not merged'), what, r.stdout + r.stderr[-300:])
        ok(open(d + f'/{3:016x}.dxc', 'rb').read() == m5, 'the shader of model 5 is as it was')
    r = run(f'{w}/{platform.machine()}'); ok('DXBC to DXIL: started' in r.stdout, 'tools for this processor are used', r.stdout + r.stderr[-300:])
    sys.exit(bad != 0)
