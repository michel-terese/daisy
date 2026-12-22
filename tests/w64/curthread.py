#!/usr/bin/env python3
"""curthread.py <work folder>: a program asks about its own thread by the handle GetCurrentThread gives, which stands for
whichever thread uses it (arm64). It ends with 42; 1: another thread's id, 2: the thread is said to have ended."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
CODE = '''
 push %rbx\n sub $48, %rsp
 call *LiGetCurrentThreadId(%rip)\n mov %eax, %ebx
 call *LiGetCurrentThread(%rip)\n mov %rax, %rcx\n call *LiGetThreadId(%rip)\n mov $1, %ecx\n cmp %eax, %ebx\n jne 1f
 call *LiGetCurrentThread(%rip)\n mov %rax, %rcx\n lea Lcode(%rip), %rdx\n call *LiGetExitCodeThread(%rip)\n mov $2, %ecx\n cmpl $259, Lcode(%rip)\n jne 1f
 mov $42, %ecx
1: call *LiExitProcess(%rip)\n int3
'''
IMPORTS = {'KERNEL32.dll': ['GetCurrentThread', 'GetCurrentThreadId', 'GetThreadId', 'GetExitCodeThread', 'ExitProcess']}
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    sys.exit(not fibers.run(os.path.abspath(sys.argv[1]), 'curthread', fibers.program(CODE, 'Lcode: .quad 0\n', IMPORTS), "GetCurrentThread's handle is a thread's"))
