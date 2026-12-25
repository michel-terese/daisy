#!/usr/bin/env python3
"""sectionowner.py <work folder>: who holds a critical section, and condition variables on one (arm64). The program ends
with 42, or with the number of a check that failed: 1: the owner's thread id and the count are not where Windows has them,
2: a second thread could take a section that is held, or free it, 3: a section left as often as it was taken is not free,
4: a wait that nobody wakes did not end as one that timed out with the section held again, 5: a wake was lost, or two
threads that hand each other a turn twenty thousand times with a condition variable did not finish in ten seconds."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
def call(f): return f' call *Li{f}(%rip)\n'
def section(f): return f' lea Lcs(%rip), %rcx\n{call(f + "CriticalSection")}'
def thread(f): return f' xor %ecx, %ecx\n xor %edx, %edx\n lea {f}(%rip), %r8\n xor %r9d, %r9d\n mov %r9, 32(%rsp)\n mov %r9, 40(%rsp)\n{call("CreateThread")} mov %rax, %rdi\n'
JOIN = f' mov %rdi, %rcx\n mov $10000, %edx\n{call("WaitForSingleObject")}'
def turns(mine, next): return f''' mov $20000, %esi
1:{section('Enter')}2: cmpl ${mine}, Lturn(%rip)\n je 3f
 lea Lcv(%rip), %rcx\n lea Lcs(%rip), %rdx\n mov $-1, %r8d\n{call("SleepConditionVariableCS")} jmp 2b
3: movl ${next}, Lturn(%rip)\n{section('Leave')} lea Lcv(%rip), %rcx\n{call("WakeConditionVariable")} dec %esi\n jne 1b
'''
CODE = f'''
 push %rbx\n push %rsi\n push %rdi\n sub $64, %rsp
{section('Initialize')}{section('Enter')}{section('Enter')} mov $1, %ebx
{call("GetCurrentThreadId")} cmp %rax, Lcs+16(%rip)\n jne 9f\n cmpl $2, Lcs+12(%rip)\n jne 9f
 mov $2, %ebx\n{thread('Lother')}{JOIN} test %eax, %eax\n jne 9f\n cmpl $0, Lgot(%rip)\n jne 9f
{section('Leave')}{thread('Lother')}{JOIN} test %eax, %eax\n jne 9f\n cmpl $0, Lgot(%rip)\n jne 9f
 mov $3, %ebx\n{section('Leave')}{thread('Lother')}{JOIN} test %eax, %eax\n jne 9f\n cmpl $1, Lgot(%rip)\n jne 9f
 mov $4, %ebx\n{section('Enter')} lea Lcv(%rip), %rcx\n lea Lcs(%rip), %rdx\n mov $20, %r8d\n{call("SleepConditionVariableCS")} test %eax, %eax\n jne 9f
{call("GetLastError")} cmp $1460, %eax\n jne 9f\n cmpl $1, Lcs+12(%rip)\n jne 9f\n{section('Leave')}
 mov $5, %ebx\n{thread('Lpong')}{thread('Lping')}{JOIN} test %eax, %eax\n jne 9f\n mov $42, %ebx
9: mov %ebx, %ecx\n{call("ExitProcess")} int3
 .p2align 4
Lother: sub $40, %rsp\n movl $0, Lgot(%rip)\n{section('Leave')}{section('TryEnter')} mov %eax, Lgot(%rip)\n test %eax, %eax\n je 1f\n{section('Leave')}1: xor %eax, %eax\n add $40, %rsp\n ret
 .p2align 4
Lping: push %rsi\n sub $32, %rsp\n{turns(0, 1)} xor %eax, %eax\n add $32, %rsp\n pop %rsi\n ret
 .p2align 4
Lpong: push %rsi\n sub $32, %rsp\n{turns(1, 0)} xor %eax, %eax\n add $32, %rsp\n pop %rsi\n ret
'''
IMPORTS = {'KERNEL32.dll': 'InitializeCriticalSection EnterCriticalSection TryEnterCriticalSection LeaveCriticalSection SleepConditionVariableCS WakeConditionVariable GetCurrentThreadId GetLastError CreateThread WaitForSingleObject ExitProcess'.split()}
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    sys.exit(not fibers.run(os.path.abspath(sys.argv[1]), 'sectionowner', fibers.program(CODE, 'Lcs: .zero 40\nLcv: .quad 0\nLturn: .long 0\nLgot: .long 0\n', IMPORTS), 'a critical section knows its owner, a wake is not lost'))
