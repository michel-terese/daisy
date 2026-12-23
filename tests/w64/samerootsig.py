#!/usr/bin/env python3
"""samerootsig.py <work folder>: root arguments stay when a Direct3D 12 list goes from one root signature to another that says
the same (arm64). Direct3D gives one object for both. UNCHARTED takes a signature out of each of its shaders and sets the
tables once for a row of them: without this its boat did not learn how high the waves are. Here two signatures differ only in
the file around them; the table is set under the first, the shader runs under the second and writes through the table. The
shader is METAL below, written as Apple's converter passes arguments. The program ends with 42; 1: Direct3D 12 did not start,
2: the shader did not write to the buffer."""
import json, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
from depthcopy import D, IMPORTS, call
from stencilread import RTS, byt, fnv, lst, made
CS = b'a shader that writes, for a name'
METAL = """#include <metal_stdlib>
using namespace metal;
struct desc { ulong va; ulong tex; ulong more; }; struct root { constant desc *table; };
kernel void main0(constant root &r [[buffer(2)]]) { *(device uint4 *)r.table[1].va = uint4(5, 6, 7, 8); }
"""
def other(b):
    """the same signature in a container with one more part"""
    body = b[44:]; more = struct.pack('<4sI', b'PRIV', 4) + b'more'
    return struct.pack('<4s16sIIIII', b'DXBC', b'', 1, 40 + len(more) + 8 + len(body), 2, 40, 40 + len(more)) + more + b[36:44] + body
RTS2 = other(RTS)
data = ''.join(f'L{n}: .quad 0\n' for n in 'dev queue alloc list fence out back backp views slot table first pso'.split()) + 'Liid: .zero 16\nLqdesc: .zero 16\n'
data += ''.join(f'Lheap{h}: .long {h}, 0, 0, 1, 1\n' for h in (1, 3)) + 'Lvdesc: .long 0, 2, 1, 0\nLbarrier: .long 2, 0\n .quad 0, 0, 0\nLbufdesc: .long 1, 0\n .quad 0, 65536\n .long 1\n .short 1, 1\n .long 0, 1, 0, 1, 4, 0\n'
data += f' .p2align 3\nLpsd: .quad 0, 0, {len(CS)}, 0, 0, 0, 0\nLcs: .byte {byt(CS)}\nLrts: .byte {byt(RTS)}\n .p2align 3\nLrts2: .byte {byt(RTS2)}\n'
CODE = ' push %rbx\n sub $112, %rsp\n xor %ecx, %ecx\n mov $0xb000, %edx\n lea Liid(%rip), %r8\n lea Ldev(%rip), %r9\n call *LiD3D12CreateDevice(%rip)\n mov $1, %ebx\n test %eax, %eax\n jne Lend\n'
CODE += made('CreateCommandQueue', '&Lqdesc', '&Liid', '&Lqueue') + made('CreateCommandAllocator', 0, '&Liid', '&Lalloc') + made('CreateCommandList', 0, 0, 'Lalloc', 0, '&Liid', '&Llist') + made('CreateFence', 0, 0, '&Liid', '&Lfence')
for h, o in ((1, 'Lout'), (3, 'Lback')): CODE += made('CreateCommittedResource', f'&Lheap{h}', 0, '&Lbufdesc', 0, 0, '&Liid', f'&{o}')
CODE += made('CreateDescriptorHeap', '&Lvdesc', '&Liid', '&Lviews') + call('ID3D12DescriptorHeap', 'GetCPUDescriptorHandleForHeapStart', 'Lviews', '&Lslot') + call('ID3D12DescriptorHeap', 'GetGPUDescriptorHandleForHeapStart', 'Lviews', '&Ltable')
CODE += made('GetDescriptorHandleIncrementSize', 0) + ' mov %eax, %eax\n add %rax, Lslot(%rip)\n' + made('CreateUnorderedAccessView', 'Lout', 0, 0, 'Lslot')
CODE += made('CreateRootSignature', 0, '&Lrts', len(RTS), '&Liid', '&Lfirst') + made('CreateRootSignature', 0, '&Lrts2', len(RTS2), '&Liid', '&Lpsd') + ' lea Lcs(%rip), %rax\n mov %rax, Lpsd+8(%rip)\n' + made('CreateComputePipelineState', '&Lpsd', '&Liid', '&Lpso')
CODE += lst('SetDescriptorHeaps', 1, '&Lviews') + lst('SetComputeRootSignature', 'Lfirst') + lst('SetComputeRootDescriptorTable', 0, 'Ltable') + lst('SetComputeRootSignature', 'Lpsd') + lst('SetPipelineState', 'Lpso') + lst('Dispatch', 1, 1, 1) + lst('ResourceBarrier', 1, '&Lbarrier')
CODE += lst('CopyBufferRegion', 'Lback', 0, 'Lout', 0, 16) + lst('Close') + call('ID3D12CommandQueue', 'ExecuteCommandLists', 'Lqueue', 1, '&Llist') + call('ID3D12CommandQueue', 'Signal', 'Lqueue', 'Lfence', 1)
CODE += '1: mov $1, %ecx\n call *LiSleep(%rip)\n' + call('ID3D12Fence', 'GetCompletedValue', 'Lfence') + ' cmp $1, %rax\n jb 1b\n' + call('ID3D12Resource', 'Map', 'Lback', 0, 0, '&Lbackp')
CODE += ''' mov Lbackp(%rip), %rdx\n mov $2, %ebx\n mov $0x600000005, %rax\n cmp %rax, (%rdx)\n jne Lend\n mov $0x800000007, %rax\n cmp %rax, 8(%rdx)\n jne Lend\n mov $42, %ebx
Lend: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3
'''
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); out = w + '/learn/out'; os.makedirs(out, exist_ok=True); os.environ['W64_LEARN_DIR'] = w + '/learn'; name = f'{out}/cs_{fnv(CS):016x}_{fnv(RTS2):016x}'
    open(name + '.metal', 'w').write(METAL); json.dump({'EntryPoint': 'main0', 'state': {'tg_size': [1, 1, 1]}}, open(name + '.json', 'w'))
    sys.exit(not fibers.run(w, 'samerootsig', fibers.program(CODE, data, IMPORTS), 'root arguments stay under an equal root signature'))
