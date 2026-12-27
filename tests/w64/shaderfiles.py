#!/usr/bin/env python3
"""shaderfiles.py <work folder> <folder of libmetalirconverter.dylib>: uinttarget.py's program, kept alive after it drew
(arm64). It must hold none of its converted shaders' files open: a game has thousands of them, and a program started
from the Terminal or the Finder may open few files, after which its other shaders were missing."""
import os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers, uinttarget as u
if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit(__doc__)
    w, lib = map(os.path.abspath, sys.argv[1:]); learn = w + '/learn'; subprocess.run(['rm', '-rf', learn], check=True); os.makedirs(learn); os.environ['W64_LEARN_DIR'] = learn
    u.conv12.build(w, lib); code = u.CODE.replace('Lend: mov %ebx, %ecx\n', 'Lend: mov $3000, %ecx\n call *LiSleep(%rip)\n mov %ebx, %ecx\n')
    print('(first run: records the shaders)'); fibers.run(w, 'shaderfiles', fibers.program(code, u.data, u.IMPORTS), 'draws'); subprocess.run([w + '/conv12', learn, learn + '/out'], check=True)
    p = subprocess.Popen([w + '/shaderfiles.out/shaderfiles.app/Contents/MacOS/shaderfiles'], env={**os.environ, 'W64_NOALERT': '1'}, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    time.sleep(2); held = [l for l in subprocess.run(['/usr/sbin/lsof', '-p', str(p.pid)], capture_output=True, text=True).stdout.splitlines() if learn in l and l.split()[3][0].isdigit()]
    err = p.communicate(timeout=60)[1]; ok = p.returncode == 42 and not held
    print('ok  ' if ok else 'FAIL', f'shaderfiles: shaders keep no file open (exit {p.returncode}, {len(held)} open)', '' if ok else err[-300:]); sys.exit(not ok)
