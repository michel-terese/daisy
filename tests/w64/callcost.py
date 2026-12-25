#!/usr/bin/env python3
"""callcost.py <work folder>: what a call of a Windows function costs a program (arm64). Every return, every indirect call
and every call of a Windows function goes through the dispatcher (a64_go), which has to find the code at an address; both
the program's code and our functions have to come from its cache. The program times ten million calls of a function of its
own through a pointer, then ten million calls of GetLastError, which may take five times as long at most (four, measured:
the sixteen registers are stored for our function and loaded after it, which a call inside the program does not do). Both are
timed twice and the second time counts: a processor that was idle starts slowly. The program ends
with 42, or with the number of a check that failed: 1: a result was wrong; 4: calls of Windows are too slow."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
def loop(n, call): return f' call *LiGetTickCount64(%rip)\n mov %rax, %rsi\n mov $10000000, %ebx\n1: {call}\n dec %ebx\n jne 1b\n mov %eax, %edi\n call *LiGetTickCount64(%rip)\n sub %rsi, %rax\n mov %rax, Lms+{8 * n}(%rip)\n mov $1, %ecx\n cmp $77, %edi\n jne 9f\n'
CODE = ' sub $56, %rsp\n mov $77, %ecx\n call *LiSetLastError(%rip)\n lea Lfn(%rip), %rax\n mov %rax, Lptr(%rip)\n' + 2 * (loop(0, 'call *Lptr(%rip)') + loop(1, 'call *LiGetLastError(%rip)')) + '''
 imul $5, Lms(%rip), %rax\n mov Lms+8(%rip), %rdx\n mov $42, %ecx\n cmp %rax, %rdx\n jbe 9f\n mov $4, %ecx
9: call *LiExitProcess(%rip)\n int3\n .p2align 4\nLfn: mov $77, %eax\n ret
'''
IMPORTS = {'KERNEL32.dll': 'GetTickCount64 GetLastError SetLastError ExitProcess'.split()}
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    sys.exit(not fibers.run(os.path.abspath(sys.argv[1]), 'callcost', fibers.program(CODE, 'Lms: .quad 0, 0\nLptr: .quad 0\n', IMPORTS), 'a call of Windows is found in the cache'))
