#!/usr/bin/env python3
"""flushzero.py <work folder>: a program that sets MXCSR's flush to zero and "denormals are zero" gets both (arm64), as
UNCHARTED does at the start of each fiber of its job system. There the spacing of a slide's particles came out as about
1e-40 where Windows has 0, and the loop that places them, which asks whether it is 0, ran 14 seconds. A fiber sets the
bits: a denormal then equals 0, a product too small is 0, and the loop ends at once, also after a switch to another fiber
and back. The first fiber, which did not set them, keeps its denormals. The program ends with 42, or with the number of a check that failed."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fibers import program, run  # noqa: E402
IMPORTS = {'KERNEL32.dll': 'ConvertThreadToFiber CreateFiber SwitchToFiber ExitProcess'.split()}
DATA = 'Ljob: .quad 0\nLback: .quad 0\nLstep: .long 71362\nLsmall: .float 1e-30\nLsc: .float 1e-10\nLdist: .float 0.12\nLmx: .long 0\n'   # Lstep: 1e-40
# a check: its number goes in ecx, and the program ends there when it fails
KEEPS = '''
 mov $%d, %%ecx\n xorps %%xmm1, %%xmm1\n movss Lstep(%%rip), %%xmm0\n ucomiss %%xmm1, %%xmm0\n je Lend
 mov $%d, %%ecx\n movss Lsmall(%%rip), %%xmm0\n mulss Lsc(%%rip), %%xmm0\n movd %%xmm0, %%eax\n test %%eax, %%eax\n je Lend
'''
FLUSHES = '''
 mov $%d, %%ecx\n xorps %%xmm1, %%xmm1\n movss Lstep(%%rip), %%xmm0\n ucomiss %%xmm1, %%xmm0\n jne Lend
 mov $%d, %%ecx\n movss Lsmall(%%rip), %%xmm0\n mulss Lsc(%%rip), %%xmm0\n movd %%xmm0, %%eax\n test %%eax, %%eax\n jne Lend
 mov $%d, %%ecx\n movss Lstep(%%rip), %%xmm0\n movaps %%xmm0, %%xmm2\n xor %%edx, %%edx
1: ucomiss %%xmm1, %%xmm2\n je 2f\n movss Ldist(%%rip), %%xmm3\n ucomiss %%xmm2, %%xmm3\n jb 2f\n inc %%edx\n addss %%xmm0, %%xmm2\n cmp $1000, %%edx\n jb 1b
2: cmp $1000, %%edx\n je Lend
'''
CODE = f'''
 sub $56, %rsp
 xor %ecx, %ecx\n call *LiConvertThreadToFiber(%rip)\n mov %rax, Lback(%rip)
 xor %ecx, %ecx\n lea Lfiber(%rip), %rdx\n xor %r8d, %r8d\n call *LiCreateFiber(%rip)\n mov %rax, Ljob(%rip)
{KEEPS % (1, 2)}
 mov Ljob(%rip), %rcx\n call *LiSwitchToFiber(%rip)
{KEEPS % (3, 4)}
 mov Ljob(%rip), %rcx\n call *LiSwitchToFiber(%rip)
{KEEPS % (5, 6)}
 mov $42, %ecx
Lend: and $-16, %rsp\n sub $32, %rsp\n call *LiExitProcess(%rip)\n int3
 .p2align 4
Lfiber: sub $40, %rsp
{KEEPS % (7, 8)}
 stmxcsr Lmx(%rip)\n orl $0x8000, Lmx(%rip)\n ldmxcsr Lmx(%rip)\n stmxcsr Lmx(%rip)\n orl $0x40, Lmx(%rip)\n ldmxcsr Lmx(%rip)
{FLUSHES % (9, 10, 11)}
 mov Lback(%rip), %rcx\n call *LiSwitchToFiber(%rip)
{FLUSHES % (12, 13, 14)}
 stmxcsr Lmx(%rip)\n andl $0xffff7fbf, Lmx(%rip)\n ldmxcsr Lmx(%rip)
{KEEPS % (15, 16)}
 mov Lback(%rip), %rcx\n call *LiSwitchToFiber(%rip)\n int3
'''
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    sys.exit(not run(os.path.abspath(sys.argv[1]), 'flushzero', program(CODE, DATA, IMPORTS), 'denormals are zero for the fiber that asks for it, and for no other'))
