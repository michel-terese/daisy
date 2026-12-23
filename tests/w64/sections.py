#!/usr/bin/env python3
"""sections.py <work folder>: a critical section that is taken when another thread wants it (arm64). Engines share small jobs
between a dozen threads under sections held for a moment; a thread that finds one taken has to turn for a while before it
sleeps, for to sleep and wake costs far more than the wait. Two thousand times the program's thread holds a section for 2
microseconds while a second one asks for it. The program ends with 42; 1: the section let two threads in, 2: one taken twice
by its own thread was not free after the second leave, 3: SetCriticalSectionSpinCount does not give back the count asked for
before, 4: most times the second thread got the section more than 2 microseconds after it was left."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
CLOCK = ' rdtsc\n shl $32, %rdx\n or %rdx, %rax\n'   # 24 a microsecond
def thread(f): return f' xor %ecx, %ecx\n xor %edx, %edx\n lea {f}(%rip), %r8\n xor %r9d, %r9d\n mov %r9, 32(%rsp)\n mov %r9, 40(%rsp)\n call *LiCreateThread(%rip)\n mov %rax, %rdi\n'
def section(f): return f' lea Lcs(%rip), %rcx\n call *Li{f}CriticalSection(%rip)\n'
CODE = f'''
 push %rbx\n push %rsi\n push %rdi\n sub $64, %rsp
 lea Lcs(%rip), %rcx\n mov $5000, %edx\n call *LiInitializeCriticalSectionAndSpinCount(%rip)
 lea Lcs(%rip), %rcx\n mov $4000, %edx\n call *LiSetCriticalSectionSpinCount(%rip)\n mov %eax, Lwas(%rip)
{section('Initialize')}{thread('Lworker')} mov $1, %esi
1:{section('Enter')} mov %rsi, Lturn(%rip)
2: pause\n cmp %rsi, Lasks(%rip)\n jne 2b
{CLOCK} lea 48(%rax), %rbx
2:{CLOCK} cmp %rbx, %rax\n jb 2b
 incq Linside(%rip)\n mov $1, %ebx\n cmpq $1, Linside(%rip)\n jne 9f\n decq Linside(%rip)
{CLOCK} mov %rax, Lleft(%rip)
{section('Leave')}2: pause\n cmp %rsi, Lhad(%rip)\n jne 2b
 inc %rsi\n cmp $2001, %rsi\n jne 1b
 mov %rdi, %rcx\n mov $3000, %edx\n call *LiWaitForSingleObject(%rip)
 cmpq $0, Lbad(%rip)\n jne 9f
{section('Enter')}{section('Enter')}{section('Leave')}{section('Leave')}{thread('Ltaker')} mov %rdi, %rcx\n mov $3000, %edx\n call *LiWaitForSingleObject(%rip)\n mov $2, %ebx\n test %eax, %eax\n jne 9f
 mov $4, %ebx\n cmpq $1000, Lslow(%rip)\n ja 9f
 mov $3, %ebx\n cmpl $5000, Lwas(%rip)\n jne 9f\n mov $42, %ebx
9: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3
 .p2align 4
Ltaker: sub $40, %rsp\n{section('Enter')}{section('Leave')} xor %eax, %eax\n add $40, %rsp\n ret
 .p2align 4
Lworker: push %rsi\n sub $32, %rsp\n mov $1, %esi
1: pause\n cmp %rsi, Lturn(%rip)\n jne 1b
 mov %rsi, Lasks(%rip)
{section('Enter')}{CLOCK} sub Lleft(%rip), %rax\n cmp $48, %rax\n jbe 2f\n incq Lslow(%rip)
2: incq Linside(%rip)\n cmpq $1, Linside(%rip)\n je 2f\n incq Lbad(%rip)
2: decq Linside(%rip)
{section('Leave')} mov %rsi, Lhad(%rip)\n inc %rsi\n cmp $2001, %rsi\n jne 1b
 xor %eax, %eax\n add $32, %rsp\n pop %rsi\n ret
'''
IMPORTS = {'KERNEL32.dll': 'InitializeCriticalSection InitializeCriticalSectionAndSpinCount SetCriticalSectionSpinCount EnterCriticalSection LeaveCriticalSection CreateThread WaitForSingleObject ExitProcess'.split()}
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    sys.exit(not fibers.run(os.path.abspath(sys.argv[1]), 'sections', fibers.program(CODE, 'Lcs: .zero 40\n' + ''.join(f'L{n}: .quad 0\n' for n in 'was turn asks had left inside bad slow'.split()), IMPORTS), 'a taken critical section is waited for awake'))
