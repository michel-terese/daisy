#!/usr/bin/env python3
"""fencevalue.py <work folder>: a Direct3D 12 fence takes the value of the last signal, also a lower one (arm64). UNCHARTED
makes one at the highest value there is, signals the number of each picture and waits until it reads that very number. The
program ends with 42; 1: Direct3D 12 did not start, 2: the fence does not start at its first value, 3: a signal from a queue
does not lower it, 4: a signal from the processor does not, 5: the queue did not go on after a wait for the lower value."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
from depthcopy import D, IMPORTS, call
Q, F, N = 'ID3D12CommandQueue', 'ID3D12Fence', [0]
def reads(v, bad):
    """wait two seconds at most until the fence reads v"""
    N[0] += 1; k = N[0]
    return f' mov ${bad}, %ebx\n movl $2000, Lleft(%rip)\nLw{k}:\n' + call(F, 'GetCompletedValue', 'Lfence') + f' cmp ${v}, %rax\n je Lk{k}\n mov $1, %ecx\n call *LiSleep(%rip)\n decl Lleft(%rip)\n jne Lw{k}\n jmp Lend\nLk{k}:\n'
def signal(v): return call(Q, 'Signal', 'Lqueue', 'Lfence', v)
CODE = ' push %rbx\n sub $112, %rsp\n xor %ecx, %ecx\n mov $0xb000, %edx\n lea Liid(%rip), %r8\n lea Ldev(%rip), %r9\n call *LiD3D12CreateDevice(%rip)\n mov $1, %ebx\n test %eax, %eax\n jne Lend\n'
CODE += call(D, 'CreateCommandQueue', 'Ldev', '&Lqdesc', '&Liid', '&Lqueue') + call(D, 'CreateFence', 'Ldev', -1, 0, '&Liid', '&Lfence') + reads(-1, 2)
CODE += signal(7) + reads(7, 3) + signal(8) + reads(8, 3) + call(F, 'Signal', 'Lfence', 5) + reads(5, 4) + signal(6) + call(Q, 'Wait', 'Lqueue', 'Lfence', 6) + signal(9) + reads(9, 5) + '''
 mov $42, %ebx
Lend: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3
'''
DATA = 'Ldev: .quad 0\nLqueue: .quad 0\nLfence: .quad 0\nLleft: .quad 0\nLiid: .zero 16\nLqdesc: .zero 16\n'
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    sys.exit(not fibers.run(os.path.abspath(sys.argv[1]), 'fencevalue', fibers.program(CODE, DATA, IMPORTS), 'a fence takes a lower value'))
