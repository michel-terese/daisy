#!/usr/bin/env python3
"""rgb32view.py <work folder>: a Direct3D 12 compute shader reads a typed buffer of format R32G32B32_FLOAT (arm64), as
programs keep vertex positions; Metal has no such texture buffer. The view starts at the second element. The data comes by
a copy, once in a list of its own before the view is read, then other data in the list that reads it. The shader is METAL
below, written as Apple's converter passes arguments. The program ends with 42; 1: Direct3D 12 did not start, 2: the
element read first is wrong, 3: the one read after the second copy."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
from depthcopy import D, IMPORTS, call
from stencilread import L, RTS, byt, fnv, lst, made
CS = b'another shader, for its name....'
METAL = """#include <metal_stdlib>
using namespace metal;
struct desc { ulong va; ulong tex; ulong more; }; struct view { ulong va; texture_buffer<float> tex; ulong more; }; struct root { constant desc *table; };
kernel void main0(constant root &r [[buffer(2)]]) { *(device float4 *)r.table[1].va = ((constant view *)r.table)->tex.read(5u); }
"""
A = [i + 0.5 for i in range(24)]; B = [100 - i for i in range(24)]; at = 3 * (1 + 5)   # the sixth element of a view that starts at the second
data = ''.join(f'L{n}: .quad 0\n' for n in 'dev queue alloc list fence up upp in out back backp views slot table pso'.split()) + 'Liid: .zero 16\nLqdesc: .zero 16\n'
data += ''.join(f'Lheap{h}: .long {h}, 0, 0, 1, 1\n' for h in (1, 2, 3)) + 'Lvdesc: .long 0, 2, 1, 0\nLbarrier: .long 2, 0\n .quad 0, 0, 0\nLbufdesc: .long 1, 0\n .quad 0, 65536\n .long 1\n .short 1, 1\n .long 0, 1, 0, 1, 4, 0\n'
data += f' .p2align 3\nLsrv: .long 6, 1, 0x1688, 0\n .quad 1\n .long 7, 0, 0, 0\nLpsd: .quad 0, 0, {len(CS)}, 0, 0, 0, 0\nLcs: .byte {byt(CS)}\nLrts: .byte {byt(RTS)}\n'
data += f'Lsource: .float {byt(A + B)}\nLwant: .float {byt(A[at:at + 3] + [1] + B[at:at + 3] + [1])}\n'
def run(n): return lst('Close') + call('ID3D12CommandQueue', 'ExecuteCommandLists', 'Lqueue', 1, '&Llist') + call('ID3D12CommandQueue', 'Signal', 'Lqueue', 'Lfence', n) + f'1: mov $1, %ecx\n call *LiSleep(%rip)\n' + call('ID3D12Fence', 'GetCompletedValue', 'Lfence') + f' cmp ${n}, %rax\n jb 1b\n' + lst('Reset', 'Lalloc', 0)
def read(n): return lst('SetDescriptorHeaps', 1, '&Lviews') + lst('SetComputeRootSignature', 'Lpsd') + lst('SetPipelineState', 'Lpso') + lst('SetComputeRootDescriptorTable', 0, 'Ltable') + lst('Dispatch', 1, 1, 1) + lst('ResourceBarrier', 1, '&Lbarrier') + lst('CopyBufferRegion', 'Lback', 16 * n, 'Lout', 0, 16)
CODE = ' push %rbx\n push %rsi\n push %rdi\n sub $112, %rsp\n xor %ecx, %ecx\n mov $0xb000, %edx\n lea Liid(%rip), %r8\n lea Ldev(%rip), %r9\n call *LiD3D12CreateDevice(%rip)\n mov $1, %ebx\n test %eax, %eax\n jne Lend\n'
CODE += made('CreateCommandQueue', '&Lqdesc', '&Liid', '&Lqueue') + made('CreateCommandAllocator', 0, '&Liid', '&Lalloc') + made('CreateCommandList', 0, 0, 'Lalloc', 0, '&Liid', '&Llist') + made('CreateFence', 0, 0, '&Liid', '&Lfence')
for h, o in ((2, 'Lup'), (1, 'Lin'), (1, 'Lout'), (3, 'Lback')): CODE += made('CreateCommittedResource', f'&Lheap{h}', 0, '&Lbufdesc', 0, 0, '&Liid', f'&{o}')
CODE += call('ID3D12Resource', 'Map', 'Lup', 0, 0, '&Lupp') + call('ID3D12Resource', 'Map', 'Lback', 0, 0, '&Lbackp') + ' mov Lupp(%rip), %rdi\n lea Lsource(%rip), %rsi\n mov $48, %ecx\n cld\n rep movsl\n'
CODE += made('CreateDescriptorHeap', '&Lvdesc', '&Liid', '&Lviews') + call('ID3D12DescriptorHeap', 'GetCPUDescriptorHandleForHeapStart', 'Lviews', '&Lslot') + call('ID3D12DescriptorHeap', 'GetGPUDescriptorHandleForHeapStart', 'Lviews', '&Ltable')
CODE += made('CreateShaderResourceView', 'Lin', '&Lsrv', 'Lslot') + made('GetDescriptorHandleIncrementSize', 0) + ' mov %eax, %eax\n add %rax, Lslot(%rip)\n' + made('CreateUnorderedAccessView', 'Lout', 0, 0, 'Lslot')
CODE += made('CreateRootSignature', 0, '&Lrts', len(RTS), '&Liid', '&Lpsd') + ' lea Lcs(%rip), %rax\n mov %rax, Lpsd+8(%rip)\n' + made('CreateComputePipelineState', '&Lpsd', '&Liid', '&Lpso')
CODE += lst('CopyBufferRegion', 'Lin', 0, 'Lup', 0, 96) + run(1) + read(0) + run(2) + lst('CopyBufferRegion', 'Lin', 0, 'Lup', 96, 96) + lst('ResourceBarrier', 1, '&Lbarrier') + read(1) + run(3) + ' cld\n'
for n in (0, 1): CODE += f' mov ${2 + n}, %ebx\n mov Lbackp(%rip), %rdi\n add ${16 * n}, %rdi\n lea Lwant+{16 * n}(%rip), %rsi\n mov $4, %ecx\n repe cmpsl\n jne Lend\n'
CODE += ' mov $42, %ebx\nLend: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3\n'
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); out = w + '/learn/out'; os.makedirs(out, exist_ok=True); os.environ['W64_LEARN_DIR'] = w + '/learn'; name = f'{out}/cs_{fnv(CS):016x}_{fnv(RTS):016x}'
    open(name + '.metal', 'w').write(METAL); json.dump({'EntryPoint': 'main0', 'state': {'tg_size': [1, 1, 1]}}, open(name + '.json', 'w'))
    sys.exit(not fibers.run(w, 'rgb32view', fibers.program(CODE, data, IMPORTS), 'a buffer of three-component elements'))
