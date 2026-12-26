#!/usr/bin/env python3
"""backtable32.py <work folder>: a 32-bit program without relocations jumps through a table with an index it has just
negated, so the table is read downwards from the address in the jump, as the C runtime's memmove does for its last 0 to 7
dwords (neg ecx; jmp [ecx*4 + table]). Every case has to be known to the converter: 0 to 7 are each taken, and case n adds
n. Ends with 42, or with the first case that went wrong."""
import os, shutil, subprocess, sys
HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, HERE + '/tests/launcher'); import cores32
A = cores32.A
CODE = f'''.text
LS: .zero 0x1000
 xor %ebx, %ebx
1: mov %ebx, %ecx\n call Lsteps\n cmp %ebx, %eax\n jne 9f\n inc %ebx\n cmp $8, %ebx\n jb 1b\n mov $42, %ebx
9: push %ebx\n call *{A('LiExitProcess')}\n int3
.p2align 4
Lsteps: xor %eax, %eax\n cmp $8, %ecx\n jb 2f\n mov $99, %eax\n ret
.p2align 4, 0x90
2: neg %ecx\n jmp *{A('Ltab')}(,%ecx,4)
.p2align 2, 0x90
{''.join(f'.long {A(f"Lc{n}")}{chr(10)}' for n in range(7, 0, -1))}Ltab: .long {A('Lc0')}
{''.join(f'Lc{n}: add $1, %eax{chr(10)}' for n in range(7, 0, -1))}Lc0: ret
.org 0x2000
.long Lnames - LS, 0, 0, Ldll - LS, Ltable - LS\n.zero 20
Lnames: .long LnExitProcess - LS, 0
Ltable:
LiExitProcess: .long LnExitProcess - LS, 0
Ldll: .asciz "KERNEL32.dll"
LnExitProcess: .short 0\n.asciz "ExitProcess"
.org 0x3000
'''
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); os.makedirs(w + '/data', exist_ok=True); open(w + '/b.s', 'w').write(CODE)
    subprocess.run(['clang', '-target', 'i386-apple-macos10.13', '-c', w + '/b.s', '-o', w + '/b.o'], check=True); cores32.exe(w + '/data/backtable.exe', cores32.section(w + '/b.o'))
    b = subprocess.run([sys.executable, '-I', '-B', HERE + '/tools/build.py', w + '/data', w + '/o', 'backtable.exe', '--auto', '--arch', 'arm64'], capture_output=True, text=True)
    if b.returncode: sys.exit('FAIL the conversion: ' + (b.stdout + b.stderr)[-1500:])
    os.makedirs(w + '/o/data', exist_ok=True); shutil.copy(w + '/data/backtable.exe', w + '/o/data')
    r = subprocess.run([w + '/o/backtable'], env={**os.environ, 'DAISY_LAUNCHER': '0', 'W64_NOALERT': '1'}, cwd=w, capture_output=True, text=True, timeout=60); ok = r.returncode == 42
    print('ok  ' if ok else 'FAIL', f'backtable32: a table read downwards (exit {r.returncode})', '' if ok else r.stderr[-400:]); sys.exit(not ok)
