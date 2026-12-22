#!/usr/bin/env python3
"""placedbuffers.py <work folder>: Direct3D 12 buffers placed in one heap share its memory (arm64). One buffer covers the
whole heap, another its second half. Words are copied into the first at the place of the second, which must give them
back, then the other way round. The program ends with 42; 1: Direct3D 12 did not start, 2: the small buffer does not see
what goes into the large one, 3: the large one does not see what goes into the small one."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
from depthcopy import D, IMPORTS, call
L = 'ID3D12GraphicsCommandList'
data = ''.join(f'L{n}: .quad 0\n' for n in 'dev queue alloc list fence up upp back backp heap whole half'.split()) + 'Liid: .zero 16\nLqdesc: .zero 16\nLat: .quad 65536\n'
data += 'Lheapdesc: .quad 131072\n .long 1, 0, 0, 1, 1, 0\n .quad 65536\n .long 0xc0, 0\n' + ''.join(f'Lheap{h}: .long {h}, 0, 0, 1, 1\n' for h in (2, 3))
data += ''.join(f'L{n}desc: .long 1, 0\n .quad 0, {z}\n .long 1\n .short 1, 1\n .long 0, 1, 0, 1, 0, 0\n' for n, z in (('whole', 131072), ('half', 65536)))
def barrier(): return call(L, 'ResourceBarrier', 'Llist', 1, '&Lbarrier')
data += 'Lbarrier: .long 1, 0\n .quad 0, 0, 0\n'   # an aliasing barrier, between any two resources
def copy(dst, at, src, frm): return call(L, 'CopyBufferRegion', 'Llist', dst, at, src, frm, 4096) + barrier()
CODE = ' push %rbx\n push %rsi\n push %rdi\n sub $112, %rsp\n xor %ecx, %ecx\n mov $0xb000, %edx\n lea Liid(%rip), %r8\n lea Ldev(%rip), %r9\n call *LiD3D12CreateDevice(%rip)\n mov $1, %ebx\n test %eax, %eax\n jne Lend\n'
CODE += call(D, 'CreateCommandQueue', 'Ldev', '&Lqdesc', '&Liid', '&Lqueue') + call(D, 'CreateCommandAllocator', 'Ldev', 0, '&Liid', '&Lalloc')
CODE += call(D, 'CreateCommandList', 'Ldev', 0, 0, 'Lalloc', 0, '&Liid', '&Llist') + call(D, 'CreateFence', 'Ldev', 0, 0, '&Liid', '&Lfence')
CODE += call(D, 'CreateCommittedResource', 'Ldev', '&Lheap2', 0, '&Lhalfdesc', 0, 0, '&Liid', '&Lup') + call(D, 'CreateCommittedResource', 'Ldev', '&Lheap3', 0, '&Lhalfdesc', 0, 0, '&Liid', '&Lback')
CODE += call(D, 'CreateHeap', 'Ldev', '&Lheapdesc', '&Liid', '&Lheap') + call(D, 'CreatePlacedResource', 'Ldev', 'Lheap', 0, '&Lwholedesc', 0, 0, '&Liid', '&Lwhole') + call(D, 'CreatePlacedResource', 'Ldev', 'Lheap', 'Lat', '&Lhalfdesc', 0, 0, '&Liid', '&Lhalf')
CODE += call('ID3D12Resource', 'Map', 'Lup', 0, 0, '&Lupp') + call('ID3D12Resource', 'Map', 'Lback', 0, 0, '&Lbackp')
CODE += ' mov Lupp(%rip), %rdx\n xor %ecx, %ecx\n1: lea 1(%rcx,%rcx,2), %eax\n mov %eax, (%rdx,%rcx,4)\n inc %ecx\n cmp $2048, %ecx\n jne 1b\n'
CODE += copy('Lwhole', 'Lat', 'Lup', 0) + copy('Lback', 0, 'Lhalf', 0) + copy('Lhalf', 8192, 'Lup', 4096) + copy('Lback', 4096, 'Lwhole', 73728)
CODE += call(L, 'Close', 'Llist') + call('ID3D12CommandQueue', 'ExecuteCommandLists', 'Lqueue', 1, '&Llist') + call('ID3D12CommandQueue', 'Signal', 'Lqueue', 'Lfence', 1)
CODE += '1: mov $1, %ecx\n call *LiSleep(%rip)\n' + call('ID3D12Fence', 'GetCompletedValue', 'Lfence') + ' cmp $1, %rax\n jb 1b\n cld\n'
for bad, at in ((2, 0), (3, 4096)): CODE += f' mov ${bad}, %ebx\n mov Lupp(%rip), %rsi\n mov Lbackp(%rip), %rdi\n add ${at}, %rsi\n add ${at}, %rdi\n mov $1024, %ecx\n repe cmpsl\n jne Lend\n'
CODE += ' mov $42, %ebx\nLend: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3\n'
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    sys.exit(not fibers.run(os.path.abspath(sys.argv[1]), 'placedbuffers', fibers.program(CODE, data, IMPORTS), 'buffers placed in one heap share its memory'))
