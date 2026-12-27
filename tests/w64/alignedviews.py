#!/usr/bin/env python3
"""alignedviews.py <work folder>: a Direct3D 12 compute shader reads typed buffers of format R16_UINT whose views start at
the sixth element (arm64): Metal takes a texture buffer only from a multiple of 16 bytes, and the converter's shaders do not
add a remainder. One view is of an upload heap, which the program fills after it made the view and fills anew later, as
UNCHARTED does for the order of its smoke's particles; the other of memory the GPU alone sees, filled by a copy. The shader is
METAL below, written as Apple's converter passes arguments. The program ends with 42; 1: Direct3D 12 did not start, 2: the
elements read through the view of the upload heap are wrong, 3: through the other, 4: the upload heap's after the change."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
from depthcopy import D, IMPORTS, call
from stencilread import RTS, byt, fnv, lst, made
from rgb32view import run
CS = b'one more shader, for its name...'
METAL = """#include <metal_stdlib>
using namespace metal;
struct desc { ulong va; ulong tex; ulong more; }; struct view { ulong va; texture_buffer<uint> tex; ulong more; }; struct root { constant desc *table; };
kernel void main0(constant root &r [[buffer(2)]]) { texture_buffer<uint> t = ((constant view *)r.table)->tex; *(device uint4 *)r.table[1].va = uint4(t.read(0u).x, t.read(3u).x, t.read(9u).x, t.get_width()); }
"""
FIRST, N = 5, 10
data = ''.join(f'L{n}: .quad 0\n' for n in 'dev queue alloc list fence up upp in out back backp views slot table table2 pso'.split()) + 'Liid: .zero 16\nLqdesc: .zero 16\n'
data += ''.join(f'Lheap{h}: .long {h}, 0, 0, 1, 1\n' for h in (1, 2, 3)) + 'Lvdesc: .long 0, 4, 1, 0\nLbarrier: .long 2, 0\n .quad 0, 0, 0\nLbufdesc: .long 1, 0\n .quad 0, 65536\n .long 1\n .short 1, 1\n .long 0, 1, 0, 1, 4, 0\n'
data += f' .p2align 3\nLsrv: .long 57, 1, 0x1688, 0\n .quad {FIRST}\n .long {N}, 0, 0, 0\nLpsd: .quad 0, 0, {len(CS)}, 0, 0, 0, 0\nLcs: .byte {byt(CS)}\nLrts: .byte {byt(RTS)}\n .p2align 3\n'
def want(k): return [k + 3 * (FIRST + i) for i in (0, 3, 9)] + [N]
data += f'Lwant: .long {byt(want(100) + want(100) + want(7))}\n'
def fill(k): return f' mov Lupp(%rip), %rdi\n mov ${k}, %eax\n mov $32, %ecx\n2: mov %ax, (%rdi)\n add $2, %rdi\n add $3, %eax\n dec %ecx\n jne 2b\n'
def read(n, table): return lst('SetDescriptorHeaps', 1, '&Lviews') + lst('SetComputeRootSignature', 'Lpsd') + lst('SetPipelineState', 'Lpso') + lst('SetComputeRootDescriptorTable', 0, table) + lst('Dispatch', 1, 1, 1) + lst('ResourceBarrier', 1, '&Lbarrier') + lst('CopyBufferRegion', 'Lback', 16 * n, 'Lout', 0, 16) + lst('ResourceBarrier', 1, '&Lbarrier')
STEP = ' add %rsi, Lslot(%rip)\n'
CODE = ' push %rbx\n push %rsi\n push %rdi\n sub $112, %rsp\n xor %ecx, %ecx\n mov $0xb000, %edx\n lea Liid(%rip), %r8\n lea Ldev(%rip), %r9\n call *LiD3D12CreateDevice(%rip)\n mov $1, %ebx\n test %eax, %eax\n jne Lend\n'
CODE += made('CreateCommandQueue', '&Lqdesc', '&Liid', '&Lqueue') + made('CreateCommandAllocator', 0, '&Liid', '&Lalloc') + made('CreateCommandList', 0, 0, 'Lalloc', 0, '&Liid', '&Llist') + made('CreateFence', 0, 0, '&Liid', '&Lfence')
for h, o in ((2, 'Lup'), (1, 'Lin'), (1, 'Lout'), (3, 'Lback')): CODE += made('CreateCommittedResource', f'&Lheap{h}', 0, '&Lbufdesc', 0, 0, '&Liid', f'&{o}')
CODE += call('ID3D12Resource', 'Map', 'Lup', 0, 0, '&Lupp') + call('ID3D12Resource', 'Map', 'Lback', 0, 0, '&Lbackp')
CODE += made('CreateDescriptorHeap', '&Lvdesc', '&Liid', '&Lviews') + call('ID3D12DescriptorHeap', 'GetCPUDescriptorHandleForHeapStart', 'Lviews', '&Lslot') + call('ID3D12DescriptorHeap', 'GetGPUDescriptorHandleForHeapStart', 'Lviews', '&Ltable')
CODE += made('GetDescriptorHandleIncrementSize', 0) + ' mov %eax, %esi\n lea (%rsi,%rsi), %rax\n add Ltable(%rip), %rax\n mov %rax, Ltable2(%rip)\n'
for b in ('Lup', 'Lin'): CODE += made('CreateShaderResourceView', b, '&Lsrv', 'Lslot') + STEP + made('CreateUnorderedAccessView', 'Lout', 0, 0, 'Lslot') + STEP
CODE += made('CreateRootSignature', 0, '&Lrts', len(RTS), '&Liid', '&Lpsd') + ' lea Lcs(%rip), %rax\n mov %rax, Lpsd+8(%rip)\n' + made('CreateComputePipelineState', '&Lpsd', '&Liid', '&Lpso')
CODE += fill(100) + lst('CopyBufferRegion', 'Lin', 0, 'Lup', 0, 64) + run(1) + read(0, 'Ltable') + read(1, 'Ltable2') + run(2) + fill(7) + read(2, 'Ltable') + run(3) + ' cld\n'
for n in range(3): CODE += f' mov ${2 + n}, %ebx\n mov Lbackp(%rip), %rdi\n add ${16 * n}, %rdi\n lea Lwant+{16 * n}(%rip), %rsi\n mov $4, %ecx\n repe cmpsl\n jne Lend\n'
CODE += ' mov $42, %ebx\nLend: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3\n'
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); out = w + '/learn/out'; os.makedirs(out, exist_ok=True); os.environ['W64_LEARN_DIR'] = w + '/learn'; name = f'{out}/cs_{fnv(CS):016x}_{fnv(RTS):016x}'
    open(name + '.metal', 'w').write(METAL); json.dump({'EntryPoint': 'main0', 'state': {'tg_size': [1, 1, 1]}}, open(name + '.json', 'w'))
    sys.exit(not fibers.run(w, 'alignedviews', fibers.program(CODE, data, IMPORTS), 'typed views off a multiple of 16 bytes'))
