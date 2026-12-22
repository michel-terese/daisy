#!/usr/bin/env python3
"""stencilread.py <work folder>: a Direct3D 12 compute shader reads the stencil of a depth texture (arm64), which Direct3D
puts in the green channel and Metal in the red one. The stencil is cleared to 0xa5 and one texel, read through a view of
format X32_TYPELESS_G8X24_UINT, goes into a buffer. The shader is METAL below, written as Apple's converter passes
arguments, under the name the program's stand-in for it asks for. The program ends with 42; 1: Direct3D 12 did not start,
2: the texel is not 0, 0xa5, 0, 1."""
import json, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
from depthcopy import D, IMPORTS, call
L = 'ID3D12GraphicsCommandList'
METAL = """#include <metal_stdlib>
using namespace metal;
struct desc { ulong va; ulong tex; ulong more; }; struct view { ulong va; texture2d<uint> tex; ulong more; }; struct root { constant desc *table; };
kernel void main0(constant root &r [[buffer(2)]]) { *(device uint4 *)r.table[1].va = ((constant view *)r.table)->tex.read(uint2(3, 3)); }
"""
CS = b'a shader, for its name only.....'
def rootsig():
    """one table for all stages: a texture t0, then a writable buffer u0"""
    body = struct.pack('<6I', 1, 1, 24, 0, 84, 0) + struct.pack('<3I2I', 0, 0, 36, 2, 44) + struct.pack('<5I', 0, 1, 0, 0, 0) + struct.pack('<5I', 1, 1, 0, 0, 1)
    return struct.pack('<4s16sIIII', b'DXBC', b'', 1, 44 + len(body), 1, 36) + struct.pack('<4sI', b'RTS0', len(body)) + body
def fnv(b):
    h = 0xcbf29ce484222325
    for c in b: h = (h ^ c) * 0x100000001b3 & 2 ** 64 - 1
    return h
RTS = rootsig(); byt = lambda b: ', '.join(map(str, b))
data = ''.join(f'L{n}: .quad 0\n' for n in 'dev queue alloc list fence depth out back backp dheap dslot views slot table pso'.split()) + 'Liid: .zero 16\nLqdesc: .zero 16\nLone: .float 1\n'
data += ''.join(f'Lheap{h}: .long {h}, 0, 0, 1, 1\n' for h in (1, 3)) + 'Ldhdesc: .long 3, 1, 0, 0\nLvdesc: .long 0, 2, 1, 0\nLbarrier: .long 2, 0\n .quad 0, 0, 0\n'
data += 'Lbufdesc: .long 1, 0\n .quad 0, 65536\n .long 1\n .short 1, 1\n .long 0, 1, 0, 1, 4, 0\nLdepthdesc: .long 3, 0\n .quad 0, 64\n .long 64\n .short 1, 1\n .long 19, 1, 0, 0, 2, 0\n'
data += f'Ldsv: .long 20, 3, 0, 0, 0, 0\nLsrv: .long 22, 4, 0x1688, 0, 0, 1, 0, 0, 0, 0\n .p2align 3\nLpsd: .quad 0, 0, {len(CS)}, 0, 0, 0, 0\nLcs: .byte {byt(CS)}\nLrts: .byte {byt(RTS)}\n'
def made(name, *a): return call(D, name, 'Ldev', *a)
def lst(name, *a): return call(L, name, 'Llist', *a)
CODE = ' push %rbx\n sub $112, %rsp\n xor %ecx, %ecx\n mov $0xb000, %edx\n lea Liid(%rip), %r8\n lea Ldev(%rip), %r9\n call *LiD3D12CreateDevice(%rip)\n mov $1, %ebx\n test %eax, %eax\n jne Lend\n'
CODE += made('CreateCommandQueue', '&Lqdesc', '&Liid', '&Lqueue') + made('CreateCommandAllocator', 0, '&Liid', '&Lalloc') + made('CreateCommandList', 0, 0, 'Lalloc', 0, '&Liid', '&Llist') + made('CreateFence', 0, 0, '&Liid', '&Lfence')
for h, d, o in ((1, 'Ldepthdesc', 'Ldepth'), (1, 'Lbufdesc', 'Lout'), (3, 'Lbufdesc', 'Lback')): CODE += made('CreateCommittedResource', f'&Lheap{h}', 0, f'&{d}', 0, 0, '&Liid', f'&{o}')
CODE += made('CreateDescriptorHeap', '&Ldhdesc', '&Liid', '&Ldheap') + call('ID3D12DescriptorHeap', 'GetCPUDescriptorHandleForHeapStart', 'Ldheap', '&Ldslot') + made('CreateDepthStencilView', 'Ldepth', '&Ldsv', 'Ldslot')
CODE += made('CreateDescriptorHeap', '&Lvdesc', '&Liid', '&Lviews') + call('ID3D12DescriptorHeap', 'GetCPUDescriptorHandleForHeapStart', 'Lviews', '&Lslot') + call('ID3D12DescriptorHeap', 'GetGPUDescriptorHandleForHeapStart', 'Lviews', '&Ltable')
CODE += made('CreateShaderResourceView', 'Ldepth', '&Lsrv', 'Lslot') + made('GetDescriptorHandleIncrementSize', 0) + ' mov %eax, %eax\n add %rax, Lslot(%rip)\n' + made('CreateUnorderedAccessView', 'Lout', 0, 0, 'Lslot')
CODE += made('CreateRootSignature', 0, '&Lrts', len(RTS), '&Liid', '&Lpsd') + ' lea Lcs(%rip), %rax\n mov %rax, Lpsd+8(%rip)\n' + made('CreateComputePipelineState', '&Lpsd', '&Liid', '&Lpso')
CODE += ' movss Lone(%rip), %xmm3\n' + lst('ClearDepthStencilView', 'Ldslot', 3, 0, 0xa5, 0, 0) + lst('ResourceBarrier', 1, '&Lbarrier')
CODE += lst('SetDescriptorHeaps', 1, '&Lviews') + lst('SetComputeRootSignature', 'Lpsd') + lst('SetPipelineState', 'Lpso') + lst('SetComputeRootDescriptorTable', 0, 'Ltable') + lst('Dispatch', 1, 1, 1) + lst('ResourceBarrier', 1, '&Lbarrier')
CODE += lst('CopyBufferRegion', 'Lback', 0, 'Lout', 0, 16) + lst('Close') + call('ID3D12CommandQueue', 'ExecuteCommandLists', 'Lqueue', 1, '&Llist') + call('ID3D12CommandQueue', 'Signal', 'Lqueue', 'Lfence', 1)
CODE += '1: mov $1, %ecx\n call *LiSleep(%rip)\n' + call('ID3D12Fence', 'GetCompletedValue', 'Lfence') + ' cmp $1, %rax\n jb 1b\n' + call('ID3D12Resource', 'Map', 'Lback', 0, 0, '&Lbackp')
CODE += ''' mov Lbackp(%rip), %rdx\n mov $2, %ebx\n mov $0xa500000000, %rax\n cmp %rax, (%rdx)\n jne Lend\n mov $0x100000000, %rax\n cmp %rax, 8(%rdx)\n jne Lend\n mov $42, %ebx
Lend: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3
'''
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); out = w + '/learn/out'; os.makedirs(out, exist_ok=True); os.environ['W64_LEARN_DIR'] = w + '/learn'; name = f'{out}/cs_{fnv(CS):016x}_{fnv(RTS):016x}'
    open(name + '.metal', 'w').write(METAL); json.dump({'EntryPoint': 'main0', 'state': {'tg_size': [1, 1, 1]}}, open(name + '.json', 'w'))
    sys.exit(not fibers.run(w, 'stencilread', fibers.program(CODE, data, IMPORTS), 'a shader finds the stencil in green'))
