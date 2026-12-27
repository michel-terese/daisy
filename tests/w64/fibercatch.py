#!/usr/bin/env python3
"""fibercatch.py <work folder>: exceptions caught on a fiber's stack and on its thread's (arm64). The two stacks can lie
either way round in memory, so both are tried: the fiber catches one, then calls InitOnceExecuteOnce, whose callback
switches back to the thread's own fiber; that one catches one too, and lets the callback and the fiber go on. The
program ends with 42, or with the number of the step it did not get past."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
IMPORTS = {'KERNEL32.dll': 'ConvertThreadToFiber CreateFiber SwitchToFiber InitOnceExecuteOnce RaiseException ExitProcess __C_specific_handler'.split()}
RVA = lambda l: f'{l} - LS + 0x1000'
DATA = f'''Lmain: .quad 0\nLother: .quad 0\nLonce: .quad 0\nLstep: .long 1
 .p2align 2
Lunwind: .byte 9, 4, 1, 0, 4, 0x42, 0, 0
 .long {RVA("Lhandler")}, 1, {RVA("Ltry")}, {RVA("Lcaught")}, 1, {RVA("Lcaught")}
 .org 0x1f00
 .long {RVA("Ltry")}, {RVA("Ltryend")}, {RVA("Lunwind")}
'''
CODE = '''
 sub $40, %rsp
 xor %ecx, %ecx\n call *LiConvertThreadToFiber(%rip)\n mov %rax, Lmain(%rip)
 xor %ecx, %ecx\n lea Lfiber(%rip), %rdx\n xor %r8d, %r8d\n call *LiCreateFiber(%rip)\n mov %rax, Lother(%rip)
 mov %rax, %rcx\n call *LiSwitchToFiber(%rip)
 cmpl $3, Lstep(%rip)\n jne 1f
 call Ltry\n test %eax, %eax\n je 1f\n movl $4, Lstep(%rip)
 mov Lother(%rip), %rcx\n call *LiSwitchToFiber(%rip)
 cmpl $6, Lstep(%rip)\n jne 1f\n movl $42, Lstep(%rip)
1: mov Lstep(%rip), %ecx\n call *LiExitProcess(%rip)\n int3
 .p2align 4
Lfiber: sub $40, %rsp
 call Ltry\n test %eax, %eax\n je 1f\n movl $2, Lstep(%rip)
 lea Lonce(%rip), %rcx\n lea Lcallback(%rip), %rdx\n xor %r8d, %r8d\n xor %r9d, %r9d\n call *LiInitOnceExecuteOnce(%rip)
 cmpl $5, Lstep(%rip)\n jne 1f\n movl $6, Lstep(%rip)
1: mov Lmain(%rip), %rcx\n call *LiSwitchToFiber(%rip)\n int3
 .p2align 4
Lcallback: sub $40, %rsp
 movl $3, Lstep(%rip)\n mov Lmain(%rip), %rcx\n call *LiSwitchToFiber(%rip)
 cmpl $4, Lstep(%rip)\n jne 1f\n movl $5, Lstep(%rip)
1: mov $1, %eax\n add $40, %rsp\n ret
 .p2align 4
Ltry: sub $40, %rsp
 mov $0xe0000001, %ecx\n xor %edx, %edx\n xor %r8d, %r8d\n xor %r9d, %r9d\n call *LiRaiseException(%rip)
 xor %eax, %eax\n add $40, %rsp\n ret
Lcaught: mov $1, %eax\n add $40, %rsp\n ret
Ltryend: .p2align 4
Lhandler: jmp *Li__C_specific_handler(%rip)
'''
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    sys.exit(not fibers.run(os.path.abspath(sys.argv[1]), 'fibercatch', fibers.program(CODE, DATA, IMPORTS), 'an exception is caught on the stack it is on'))
