#!/usr/bin/env python3
"""interval.py <work folder>: Direct3D 11 frames presented with a sync interval (arm64): 60 at interval 1 and 30 at
interval 2 take a second each on a 60 Hz screen, 60 at interval 0 wait for nothing. The program ends with 42; 1: no swap
chain, 2: interval 1 was too fast or too slow, 3: interval 2, 4: interval 0 waited. Shows a small window for two seconds."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers, hiddenwin
from depthcopy import call
def frames(n, interval, code, low, high):
    """present n frames; leave with code when they took less than low or more than high milliseconds"""
    return f' movl ${code}, Lcode(%rip)\n movl ${n}, Lleft(%rip)\n call *LiGetTickCount64(%rip)\n mov %rax, Lstart(%rip)\n2:\n' + call('IDXGISwapChain', 'Present', 'Lswap', interval, 0) + \
        f' decl Lleft(%rip)\n jne 2b\n call *LiGetTickCount64(%rip)\n sub Lstart(%rip), %rax\n cmp ${low}, %rax\n jl 1f\n cmp ${high}, %rax\n jg 1f\n'
CODE = hiddenwin.CODE.replace(' mov $500, %ecx\n call *LiSleep(%rip)\n', frames(60, 1, 2, 900, 1400) + frames(30, 2, 3, 900, 1400) + frames(60, 0, 4, 0, 500))
DATA = 'Lleft: .quad 0\nLstart: .quad 0\n' + hiddenwin.DATA
IMPORTS = {**hiddenwin.IMPORTS, 'KERNEL32.dll': hiddenwin.IMPORTS['KERNEL32.dll'] + ['GetTickCount64']}
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    os.environ.pop('PE2_MAX_FPS', None)
    sys.exit(not fibers.run(os.path.abspath(sys.argv[1]), 'interval', fibers.program(CODE, DATA, IMPORTS), "Present keeps to its sync interval"))
