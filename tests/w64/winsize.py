#!/usr/bin/env python3
"""winsize.py <work folder>: a window whose WM_SIZE places it again where it is, as some games do (arm64). Windows tells a
program nothing about a window put where it already is; told of a size each time, the program never comes back. It ends
with 42; 1: told without end, 2: not told of a real change, 3: told of a place that is the same. Shows no window."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
MOVE = ' mov Lwin(%rip), %rcx\n mov $100, %edx\n mov $100, %r8d\n mov $300, %r9d\n movq $200, 32(%rsp)\n movq $0, 40(%rsp)\n call *LiMoveWindow(%rip)\n'
CODE = '''
 sub $104, %rsp
 lea Lproc(%rip), %rax\n mov %rax, Lclass+8(%rip)\n lea Lname(%rip), %rax\n mov %rax, Lclass+64(%rip)
 lea Lclass(%rip), %rcx\n call *LiRegisterClassA(%rip)
 xor %ecx, %ecx\n lea Lname(%rip), %rdx\n mov %rdx, %r8\n mov $0x80000000, %r9d
 movq $10, 32(%rsp)\n movq $10, 40(%rsp)\n movq $50, 48(%rsp)\n movq $50, 56(%rsp)
 movq $0, 64(%rsp)\n movq $0, 72(%rsp)\n movq $0, 80(%rsp)\n movq $0, 88(%rsp)\n call *LiCreateWindowExA(%rip)
 mov %rax, Lwin(%rip)\n movl $0, Lsizes(%rip)
''' + MOVE + ' mov $2, %ecx\n cmpl $1, Lsizes(%rip)\n jne 1f\n' + MOVE + ''' mov $3, %ecx\n cmpl $1, Lsizes(%rip)\n jne 1f\n mov $42, %ecx
1: call *LiExitProcess(%rip)\n int3
 .p2align 4
Lproc: sub $56, %rsp
 cmp $5, %edx\n jne 2f\n cmpq $0, Lwin(%rip)\n je 2f
 incl Lsizes(%rip)\n mov $1, %ecx\n cmpl $50, Lsizes(%rip)\n jg 1b
''' + MOVE + ' xor %eax, %eax\n add $56, %rsp\n ret\n2: call *LiDefWindowProcA(%rip)\n add $56, %rsp\n ret\n'
DATA = 'Lwin: .quad 0\nLsizes: .quad 0\nLclass: .zero 72\nLname: .asciz "same place"\n'
IMPORTS = {'KERNEL32.dll': ['ExitProcess'], 'USER32.dll': ['RegisterClassA', 'CreateWindowExA', 'MoveWindow', 'DefWindowProcA']}
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    sys.exit(not fibers.run(os.path.abspath(sys.argv[1]), 'winsize', fibers.program(CODE, DATA, IMPORTS), 'a window put where it is says nothing'))
