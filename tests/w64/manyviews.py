#!/usr/bin/env python3
"""manyviews.py <work folder>: a Direct3D 12 program makes the same views of a texture again for each picture (arm64), and has
thousands of them: to find one made before has to cost little. The program makes two million constant buffer views, for
which there is nothing to find, then as many of one texture, in turn 8,192 different ones (2,048 slices, four orders of the channels), each made once before
the clock starts. The program ends with 42; 1: Direct3D 12 did not start, 4: the texture's views took more than five times as long,
and 100 ms."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
from depthcopy import IMPORTS, call
from stencilread import made
IMPORTS = {**IMPORTS, 'KERNEL32.dll': IMPORTS['KERNEL32.dll'] + ['GetTickCount64']}
data = ''.join(f'L{n}: .quad 0\n' for n in 'dev tex views slot left start few'.split()) + 'Liid: .zero 16\nLheap: .long 1, 0, 0, 1, 1\nLvdesc: .long 0, 1, 1, 0\n'
data += 'Ltexdesc: .long 3, 0\n .quad 0, 4\n .long 4\n .short 2048, 1\n .long 28, 1, 0, 0, 0, 0\n .p2align 3\nLcbv: .quad 0, 256\nLsrv: .long 28, 5, 0x1688, 0, 0, 1, 0, 1, 0, 0\n'
PLACE = ' mov Lleft(%rip), %rax\n mov %eax, %ecx\n and $2047, %eax\n mov %eax, Lsrv+24(%rip)\n shr $11, %ecx\n and $3, %ecx\n or $0x1688, %ecx\n mov %ecx, Lsrv+8(%rip)\n'
def times(n, body): return f' movq ${n}, Lleft(%rip)\n3:\n{body} decq Lleft(%rip)\n jne 3b\n'
def timed(body): return ' call *LiGetTickCount64(%rip)\n mov %rax, Lstart(%rip)\n' + times(2000000, body) + ' call *LiGetTickCount64(%rip)\n sub Lstart(%rip), %rax\n'
OFTEX = PLACE + made('CreateShaderResourceView', 'Ltex', '&Lsrv', 'Lslot'); PLAIN = PLACE + made('CreateConstantBufferView', '&Lcbv', 'Lslot')
CODE = ' push %rbx\n push %rsi\n push %rdi\n sub $112, %rsp\n xor %ecx, %ecx\n mov $0xb000, %edx\n lea Liid(%rip), %r8\n lea Ldev(%rip), %r9\n call *LiD3D12CreateDevice(%rip)\n mov $1, %ebx\n test %eax, %eax\n jne Lend\n'
CODE += made('CreateCommittedResource', '&Lheap', 0, '&Ltexdesc', 0, 0, '&Liid', '&Ltex') + made('CreateDescriptorHeap', '&Lvdesc', '&Liid', '&Lviews') + call('ID3D12DescriptorHeap', 'GetCPUDescriptorHandleForHeapStart', 'Lviews', '&Lslot')
CODE += timed(PLAIN) + ' mov %rax, Lfew(%rip)\n' + times(8192, OFTEX) + timed(OFTEX) + ' mov Lfew(%rip), %rcx\n lea 100(%rcx,%rcx,4), %rcx\n mov $4, %ebx\n cmp %rcx, %rax\n ja Lend\n mov $42, %ebx\nLend: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3\n'
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    sys.exit(not fibers.run(os.path.abspath(sys.argv[1]), 'manyviews', fibers.program(CODE, data, IMPORTS), 'thousands of views of one texture, made again'))
