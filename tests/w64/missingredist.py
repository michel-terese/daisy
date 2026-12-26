#!/usr/bin/env python3
"""missingredist.py <work folder>: a library opened by name whose own Visual C++ library is not in the program's folder (arm64).
As on Windows it must not open, with error 126, and neither must one that links to it; one that lacks nothing opens.
The program ends with 42; 1: the library opened, 2: another error than 126, 3: the one that links to it opened, 4: the
whole one did not open; anything else: it stopped on an error (the library started, and used what was not there)."""
import os, struct, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
K = 'KERNEL32.dll'
def dll(w, name, code, imports):
    subprocess.run(['clang', '-arch', 'x86_64', '-c', '-x', 'assembler', '-', '-o', f'{w}/{name}.o'], input=fibers.program(code, '', imports), text=True, check=True)
    p = f'{w}/missingredist/{name}.dll'; fibers.exe(p, fibers.section(f'{w}/{name}.o')); b = bytearray(open(p, 'rb').read())
    struct.pack_into('<H', b, 64 + 22, 0x2022); open(p, 'wb').write(b)
def start(f, then=''): return f' sub $40, %rsp\n call *Li{f}(%rip)\n{then} mov $1, %eax\n add $40, %rsp\n ret\n'
def load(n): return f' lea L{n}(%rip), %rcx\n call *LiLoadLibraryA(%rip)\n test %rax, %rax\n'
CODE = ' sub $40, %rsp\n mov $1, %ebx\n' + load('needy') + ' jne 9f\n mov $2, %ebx\n call *LiGetLastError(%rip)\n cmp $126, %eax\n jne 9f\n mov $3, %ebx\n' + load('chained') \
    + ' jne 9f\n mov $4, %ebx\n' + load('whole') + ' je 9f\n mov $42, %ebx\n9: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3\n'
DATA = ''.join(f'L{n}: .asciz "{n}.dll"\n' for n in ('needy', 'chained', 'whole'))
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); os.makedirs(f'{w}/missingredist', exist_ok=True)
    dll(w, 'needy', start('AfxGetThing', ' movl $0, (%rax)\n'), {'mfc140u.dll': ['AfxGetThing']})
    dll(w, 'chained', start('Any'), {'needy.dll': ['Any']})
    dll(w, 'whole', start('GetCurrentThreadId'), {K: ['GetCurrentThreadId']})
    sys.exit(not fibers.run(w, 'missingredist', fibers.program(CODE, DATA, {K: ['LoadLibraryA', 'GetLastError', 'ExitProcess']}), 'a library whose own library is missing does not open'))
