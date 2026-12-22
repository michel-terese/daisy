#!/usr/bin/env python3
"""queuedcalls.py <work folder>: calls queued to a thread with QueueUserAPC (arm64). One queued to the program's own
thread waits for an alertable sleep; one queued to a thread that sleeps for good, alertable, runs there and ends its
sleep, which is how asio's threads are joined. The program ends with 42; 1: a call ran in a plain sleep, 2: the alertable
sleep did not run it, or did not say so, 3: the second thread never woke, 4: it did not run its call."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
CODE = '''
 push %rbx\n sub $48, %rsp
 call *LiGetCurrentThread(%rip)\n lea Lcall(%rip), %rcx\n mov %rax, %rdx\n mov $5, %r8d\n call *LiQueueUserAPC(%rip)
 xor %ecx, %ecx\n xor %edx, %edx\n call *LiSleepEx(%rip)\n mov $1, %ebx\n cmpl $0, Lsum(%rip)\n jne 1f
 xor %ecx, %ecx\n mov $1, %edx\n call *LiSleepEx(%rip)\n mov $2, %ebx\n cmp $0xc0, %eax\n jne 1f\n cmpl $5, Lsum(%rip)\n jne 1f
 xor %ecx, %ecx\n xor %edx, %edx\n xor %r8d, %r8d\n xor %r9d, %r9d\n call *LiCreateEventA(%rip)\n mov %rax, Levent(%rip)
 xor %ecx, %ecx\n xor %edx, %edx\n lea Lworker(%rip), %r8\n xor %r9d, %r9d\n mov %r9, 32(%rsp)\n mov %r9, 40(%rsp)\n call *LiCreateThread(%rip)\n mov %rax, Lthread(%rip)
 mov Levent(%rip), %rcx\n mov $-1, %edx\n call *LiWaitForSingleObject(%rip)
 lea Lcall(%rip), %rcx\n mov Lthread(%rip), %rdx\n mov $32, %r8d\n call *LiQueueUserAPC(%rip)
 mov Lthread(%rip), %rcx\n mov $3000, %edx\n call *LiWaitForSingleObject(%rip)\n mov $3, %ebx\n test %eax, %eax\n jne 1f
 mov $4, %ebx\n cmpl $42, Lsum(%rip)\n cmove Lsum(%rip), %ebx
1: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3
 .p2align 4
Lcall: mov Lsum(%rip), %eax\n lea (%rcx,%rax,2), %eax\n mov %eax, Lsum(%rip)\n ret
 .p2align 4
Lworker: sub $40, %rsp\n mov Levent(%rip), %rcx\n call *LiSetEvent(%rip)
 mov $-1, %ecx\n mov $1, %edx\n call *LiSleepEx(%rip)\n xor %eax, %eax\n add $40, %rsp\n ret
'''
IMPORTS = {'KERNEL32.dll': 'GetCurrentThread QueueUserAPC SleepEx CreateEventA SetEvent CreateThread WaitForSingleObject ExitProcess'.split()}
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    sys.exit(not fibers.run(os.path.abspath(sys.argv[1]), 'queuedcalls', fibers.program(CODE, 'Lsum: .quad 0\nLevent: .quad 0\nLthread: .quad 0\n', IMPORTS), 'a queued call runs in an alertable wait and ends it'))
