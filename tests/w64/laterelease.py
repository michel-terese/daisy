#!/usr/bin/env python3
"""laterelease.py <work folder>: a Direct3D 12 resource released once too often (arm64). As when a game ends: a buffer is
released, then 8,000 others are, 4,096 new ones are made, and the first is released again: that must not touch the new ones.
The program ends with 42; 1: Direct3D 12 did not start, 2: a new one lost its reference; anything else: it stopped on an error."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
from depthcopy import D, IMPORTS, call
R = 'ID3D12Resource'
data = 'Ldev: .quad 0\nLgone: .quad 0\nLone: .quad 0\nLmany: .zero 64000\nLiid: .zero 16\nLheap: .long 1, 0, 0, 1, 1\nLdesc: .long 1, 0\n .quad 0, 4096\n .long 1\n .short 1, 1\n .long 0, 1, 0, 1, 0, 0\n'
LOOP = ' xor %edi, %edi\n1:\n'
def made(to): return call(D, 'CreateCommittedResource', 'Ldev', '&Lheap', 0, '&Ldesc', 0, 0, '&Liid', '&' + to)
CODE = ' push %rbx\n push %rsi\n push %rdi\n sub $112, %rsp\n xor %ecx, %ecx\n mov $0xb000, %edx\n lea Liid(%rip), %r8\n lea Ldev(%rip), %r9\n call *LiD3D12CreateDevice(%rip)\n mov $1, %ebx\n test %eax, %eax\n jne Lend\n'
def each(n, body): return LOOP + body + f' inc %edi\n cmp ${n}, %edi\n jne 1b\n'
KEEP = made('Lone') + ' lea Lmany(%rip), %rsi\n mov Lone(%rip), %rax\n mov %rax, (%rsi,%rdi,8)\n'
TAKE = ' lea Lmany(%rip), %rsi\n mov (%rsi,%rdi,8), %rax\n mov %rax, Lone(%rip)\n'
CODE += made('Lgone') + each(8000, KEEP) + call(R, 'Release', 'Lgone') + each(8000, TAKE + call(R, 'Release', 'Lone')) + each(4096, KEEP)
CODE += call(R, 'Release', 'Lgone') + ' mov $2, %ebx\n' + each(4096, TAKE + call(R, 'AddRef', 'Lone') + ' cmp $2, %eax\n jne Lend\n')
CODE += ' mov $42, %ebx\nLend: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3\n'
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    sys.exit(not fibers.run(os.path.abspath(sys.argv[1]), 'laterelease', fibers.program(CODE, data, IMPORTS), 'a resource released once too often leaves the others alone'))
