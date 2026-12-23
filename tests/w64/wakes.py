#!/usr/bin/env python3
"""wakes.py <work folder>: a signal wakes the threads that wait for it (arm64). The program's thread and a second one
hand each other two events ten thousand times, alone, then with sixty threads asleep, each on an event of its own that
nobody signals: that may take three times as long at most, and a tenth of a second on top. Then three thousand times a
semaphore gives four turns to four threads; who takes the last one sets an event, which the program's thread waits for
together with one that nobody signals. The program ends with 42; 1: a wait ended with something else than its object, 4: the threads that sleep cost too much, 5: turns were
lost (a thread that is not woken looks again after a tenth of a second)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
def call(f): return f' call *Li{f}(%rip)\n'
EVENT = f' xor %ecx, %ecx\n xor %edx, %edx\n xor %r8d, %r8d\n xor %r9d, %r9d\n{call("CreateEventW")}'
def thread(f, arg): return f' xor %ecx, %ecx\n xor %edx, %edx\n lea {f}(%rip), %r8\n mov {arg}, %r9\n movq $0, 32(%rsp)\n movq $0, 40(%rsp)\n{call("CreateThread")}'
def wait(h): return f' mov {h}, %rcx\n mov $-1, %edx\n{call("WaitForSingleObject")} test %eax, %eax\n jne Lwrong\n'
def signal(h): return f' mov {h}, %rcx\n{call("SetEvent")}'
def rounds(to): return f'{call("GetTickCount64")} mov %rax, %rdi\n mov $10000, %ebx\n1:{signal("Lping(%rip)")}{wait("Lpong(%rip)")} dec %ebx\n jne 1b\n{call("GetTickCount64")} sub %rdi, %rax\n mov %rax, {to}(%rip)\n'
CODE = f'''
 push %rbx\n push %rsi\n push %rdi\n sub $64, %rsp
{EVENT} mov %rax, Lping(%rip)\n{EVENT} mov %rax, Lpong(%rip)
{thread('Lpartner', '$0')}{rounds('Lalone')} mov $60, %ebx
1:{EVENT}{thread('Lsleeper', '%rax')} dec %ebx\n jne 1b
 mov $300, %ecx\n{call('Sleep')}{rounds('Lcrowd')} mov Lalone(%rip), %rax\n lea 100(%rax,%rax,2), %rax\n mov $4, %ecx\n cmp %rax, Lcrowd(%rip)\n ja 9f
 xor %ecx, %ecx\n xor %edx, %edx\n mov $4, %r8d\n xor %r9d, %r9d\n{call('CreateSemaphoreW')} mov %rax, Lsem(%rip)
 mov Lpong(%rip), %rax\n mov %rax, Lboth(%rip)\n{EVENT} mov %rax, Lboth+8(%rip)\n mov $4, %ebx
1:{thread('Lworker', '$0')} dec %ebx\n jne 1b
{call('GetTickCount64')} mov %rax, %rdi\n mov $3000, %ebx
1: movl $4, Lleft(%rip)\n mov Lsem(%rip), %rcx\n mov $4, %edx\n xor %r8d, %r8d\n{call('ReleaseSemaphore')}
 mov $2, %ecx\n lea Lboth(%rip), %rdx\n xor %r8d, %r8d\n mov $-1, %r9d\n{call('WaitForMultipleObjects')} test %eax, %eax\n jne Lwrong\n dec %ebx\n jne 1b
{call('GetTickCount64')} sub %rdi, %rax\n mov $5, %ecx\n cmp $1500, %rax\n ja 9f\n mov $42, %ecx
9:{call('ExitProcess')} int3
Lwrong: mov $1, %ecx\n jmp 9b
 .p2align 4
Lpartner: sub $56, %rsp\n1:{wait('Lping(%rip)')}{signal('Lpong(%rip)')} jmp 1b
 .p2align 4
Lsleeper: sub $56, %rsp\n{wait('%rcx')} jmp Lwrong
 .p2align 4
Lworker: sub $56, %rsp\n1:{wait('Lsem(%rip)')} lock decl Lleft(%rip)\n jne 1b\n{signal('Lpong(%rip)')} jmp 1b
'''
IMPORTS = {'KERNEL32.dll': 'CreateEventW SetEvent CreateSemaphoreW ReleaseSemaphore WaitForSingleObject WaitForMultipleObjects CreateThread GetTickCount64 Sleep ExitProcess'.split()}
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    sys.exit(not fibers.run(os.path.abspath(sys.argv[1]), 'wakes', fibers.program(CODE, 'Lboth: .quad 0, 0\n' + ''.join(f'L{n}: .quad 0\n' for n in 'ping pong sem left alone crowd'.split()), IMPORTS), 'a signal wakes the threads that wait for it'))
