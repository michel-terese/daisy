#!/usr/bin/env python3
"""loadingrate.py <work folder>: a limit of 30 frames a second (PE2_MAX_FPS) and a Direct3D 11 program that asks for no sync
while it loads (arm64). With W64_FPS_SYNCED=1, 45 frames without sync take a second and a half as the program starts, 75
synced ones two and a half, then 45 without sync wait for nothing: that is a loading. After 30 synced frames the limit
holds again, sync or not. Without that variable the third step waits too. The program ends with 42, or with the step
that failed, 2 to 6; 1: no swap chain."""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers, hiddenwin
from interval import DATA, IMPORTS, frames
CODE = hiddenwin.CODE.replace(' mov $500, %ecx\n call *LiSleep(%rip)\n', frames(45, 0, 2, 1300, 2200) + frames(75, 1, 3, 2300, 3200) + frames(45, 0, 4, 0, 700) + frames(30, 1, 5, 800, 1600) + frames(45, 0, 6, 1300, 2200))
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); os.environ.update(PE2_MAX_FPS='30', W64_FPS_SYNCED='1')
    if not fibers.run(w, 'loadingrate', fibers.program(CODE, DATA, IMPORTS), 'no limit while a program loads'): sys.exit(1)
    del os.environ['W64_FPS_SYNCED']; r = subprocess.run([w + '/loadingrate.out/loadingrate.app/Contents/MacOS/loadingrate'], env={**os.environ, 'W64_NOALERT': '1'}, capture_output=True, timeout=60).returncode
    print('ok  ' if r == 4 else 'FAIL', f'loadingrate: without W64_FPS_SYNCED the limit always holds (exit {r})'); sys.exit(r != 4)
