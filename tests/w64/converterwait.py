#!/usr/bin/env python3
"""converterwait.py <work folder>: a Direct3D 12 program creates 40 pipelines whose shaders the app was not built with
(arm64). Each goes to the converter the app carries, which takes a few ms; a wait in steps of 50 ms made a game with
thousands of them load for many minutes. The converter here is a stand-in that notes each call and gives up after 3 ms.
The program ends with 42; 1: Direct3D 12 did not start, 2: the pipelines took over a second."""
import os, struct, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
from depthcopy import D, IMPORTS, call
from stencilread import RTS, byt, made
N = 40; CS = struct.pack('<4s16sIIII4sII', b'DXBC', b'', 1, 48, 1, 36, b'DXIL', 4, 0)
STUB = '#include <stdio.h>\n#include <unistd.h>\nint main(int n, char **a) { usleep(3000); FILE *f = fopen(CALLS, "a"); if (f) { fputc(\'x\', f); fclose(f); } return 1; }\n'
IMPORTS = {**IMPORTS, 'KERNEL32.dll': IMPORTS['KERNEL32.dll'] + ['GetTickCount64']}
data = ''.join(f'L{n}: .quad 0\n' for n in 'dev pso start'.split()) + f'Liid: .zero 16\n .p2align 3\nLpsd: .quad 0, 0, {len(CS)}, 0, 0, 0, 0\nLcs: .byte {byt(CS)}\nLrts: .byte {byt(RTS)}\n'
CODE = ' push %rbx\n sub $112, %rsp\n xor %ecx, %ecx\n mov $0xb000, %edx\n lea Liid(%rip), %r8\n lea Ldev(%rip), %r9\n call *LiD3D12CreateDevice(%rip)\n mov $1, %ebx\n test %eax, %eax\n jne Lend\n'
CODE += made('CreateRootSignature', 0, '&Lrts', len(RTS), '&Liid', '&Lpsd') + ' lea Lcs(%rip), %rax\n mov %rax, Lpsd+8(%rip)\n call *LiGetTickCount64(%rip)\n mov %rax, Lstart(%rip)\n'
CODE += f' mov ${N}, %ebx\n1: mov %ebx, Lcs+44(%rip)\n' + made('CreateComputePipelineState', '&Lpsd', '&Liid', '&Lpso') + ' dec %ebx\n jne 1b\n'
CODE += ''' call *LiGetTickCount64(%rip)\n sub Lstart(%rip), %rax\n mov $2, %ebx\n cmp $1000, %rax\n ja Lend\n mov $42, %ebx
Lend: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3
'''
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); learn, calls = w + '/learnwait', w + '/converterwait.calls'; os.makedirs(learn, exist_ok=True); os.environ['W64_LEARN_DIR'] = learn
    if not fibers.run(w, 'converterwait', fibers.program(CODE, data, IMPORTS), 'without a converter'): sys.exit(1)
    app = w + '/converterwait.out/converterwait.app/Contents'; os.makedirs(app + '/Helpers', exist_ok=True); open(w + '/converterwait.c', 'w').write(STUB); open(calls, 'w').close()
    subprocess.run(['clang', f'-DCALLS="{calls}"', '-o', app + '/Helpers/conv12', w + '/converterwait.c'], check=True)
    p = subprocess.run([app + '/MacOS/converterwait'], env={**os.environ, 'W64_NOALERT': '1'}, capture_output=True, text=True, timeout=60); n = os.path.getsize(calls); ok = p.returncode == 42 and n == N
    print('ok  ' if ok else 'FAIL', f'converterwait: {N} shaders converted in less than a second (exit {p.returncode}, {n} converted)', '' if ok else p.stderr[-300:]); sys.exit(not ok)
