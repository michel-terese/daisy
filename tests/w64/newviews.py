#!/usr/bin/env python3
"""newviews.py <work folder>: a Direct3D 12 program places its data elsewhere in one buffer for each picture, so that its
typed views are nearly all new (arm64). Four threads make 250,000 views each, no two alike. Then each makes 256 more, one
after the other in a single slot, and copies each to a place of its own in the heap a shader reads: a copied descriptor
keeps its view when the slot it came from gets another. A compute shader reads the first element through each of the 1,024
copies. The program ends with 42; 1: Direct3D 12 did not start, 2: a copy does not show its own place in the buffer, 4:
the million views left the program 512 MB larger (before macOS 26 they do: a texture is made for each)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
from depthcopy import D, IMPORTS, call, method
from stencilread import CS, RTS, byt, fnv, lst, made
THREADS, NEW, KEPT = 4, 250000, 256
METAL = """#include <metal_stdlib>
using namespace metal;
struct desc { ulong va; ulong tex; ulong more; }; struct view { ulong va; texture_buffer<uint> tex; ulong more; }; struct root { constant desc *table; };
kernel void main0(constant root &r [[buffer(2)]]) { device uint *o = (device uint *)r.table[1].va; constant view *v = (constant view *)r.table + 2; for (uint i = 0; i < %d; i++) o[i] = v[i].tex.read(0u).x; }
""" % (THREADS * KEPT)
IMPORTS = {**IMPORTS, 'KERNEL32.dll': IMPORTS['KERNEL32.dll'] + 'CreateThread WaitForSingleObject GetCurrentProcess K32GetProcessMemoryInfo'.split()}
data = ''.join(f'L{n}: .quad 0\n' for n in 'dev queue alloc list fence buf bufp out back backp plain views from slot table inc start pso'.split()) + 'Liid: .zero 16\nLqdesc: .zero 16\nLmem: .zero 72\n'
data += ''.join(f'Lheap{h}: .long {h}, 0, 0, 1, 1\n' for h in (1, 2, 3)) + f'Lpdesc: .long 0, 8, 0, 0\nLvdesc: .long 0, {2 + THREADS * KEPT}, 1, 0\n .p2align 3\nLthreads: .zero {8 * THREADS}\n'
data += ''.join(f'L{n}desc: .long 1, 0\n .quad 0, {size}\n .long 1\n .short 1, 1\n .long 0, 1, 0, 1, {flags}, 0\n' for n, size, flags in (('buf', 1 << 20, 0), ('out', 65536, 4), ('back', 65536, 0)))
data += f' .p2align 3\nLpsd: .quad 0, 0, {len(CS)}, 0, 0, 0, 0\nLcs: .byte {byt(CS)}\nLrts: .byte {byt(RTS)}\n'
# a view of eax elements (R32_UINT) from place ecx, 16 bytes each, in the descriptor r12: r13 is this thread's description of it
VIEW = f' mov %eax, 24(%r13)\n shl $2, %rcx\n mov %rcx, 16(%r13)\n mov Ldev(%rip), %rcx\n mov Lbuf(%rip), %rdx\n mov %r13, %r8\n mov %r12, %r9\n mov (%rcx), %rax\n call *{8 * method(D, "CreateShaderResourceView")}(%rax)\n'
PLACE = f' mov %ebp, %ecx\n imul ${KEPT}, %ecx, %ecx\n add %ebx, %ecx\n'   # the number of this thread's view ebx among all
CODE = ' push %rbx\n push %rsi\n push %rdi\n sub $112, %rsp\n xor %ecx, %ecx\n mov $0xb000, %edx\n lea Liid(%rip), %r8\n lea Ldev(%rip), %r9\n call *LiD3D12CreateDevice(%rip)\n mov $1, %ebx\n test %eax, %eax\n jne Lend\n'
CODE += made('CreateCommandQueue', '&Lqdesc', '&Liid', '&Lqueue') + made('CreateCommandAllocator', 0, '&Liid', '&Lalloc') + made('CreateCommandList', 0, 0, 'Lalloc', 0, '&Liid', '&Llist') + made('CreateFence', 0, 0, '&Liid', '&Lfence')
for h, n in ((2, 'buf'), (1, 'out'), (3, 'back')): CODE += made('CreateCommittedResource', f'&Lheap{h}', 0, f'&L{n}desc', 0, 0, '&Liid', f'&L{n}')
CODE += call('ID3D12Resource', 'Map', 'Lbuf', 0, 0, '&Lbufp') + ' mov Lbufp(%rip), %rdx\n xor %eax, %eax\n1: mov %eax, (%rdx,%rax,4)\n inc %eax\n cmp $262144, %eax\n jne 1b\n'
for d, h, s in (('Lpdesc', 'Lplain', 'Lfrom'), ('Lvdesc', 'Lviews', 'Lslot')): CODE += made('CreateDescriptorHeap', f'&{d}', '&Liid', f'&{h}') + call('ID3D12DescriptorHeap', 'GetCPUDescriptorHandleForHeapStart', h, f'&{s}')
CODE += call('ID3D12DescriptorHeap', 'GetGPUDescriptorHandleForHeapStart', 'Lviews', '&Ltable') + made('GetDescriptorHandleIncrementSize', 0) + ' mov %eax, %eax\n mov %rax, Linc(%rip)\n add %rax, Lslot(%rip)\n' + made('CreateUnorderedAccessView', 'Lout', 0, 0, 'Lslot') + ' mov Linc(%rip), %rax\n add %rax, Lslot(%rip)\n'
SIZE = ' call *LiGetCurrentProcess(%rip)\n mov %rax, %rcx\n lea Lmem(%rip), %rdx\n mov $72, %r8d\n call *LiK32GetProcessMemoryInfo(%rip)\n mov Lmem+16(%rip), %rax\n'
CODE += SIZE + f''' mov %rax, Lstart(%rip)\n xor %esi, %esi
1: xor %ecx, %ecx\n xor %edx, %edx\n lea Lworker(%rip), %r8\n mov %rsi, %r9\n movq $0, 32(%rsp)\n movq $0, 40(%rsp)\n call *LiCreateThread(%rip)\n lea Lthreads(%rip), %rcx\n mov %rax, (%rcx,%rsi,8)\n inc %esi\n cmp ${THREADS}, %esi\n jne 1b
1: dec %esi\n lea Lthreads(%rip), %rcx\n mov (%rcx,%rsi,8), %rcx\n mov $-1, %edx\n call *LiWaitForSingleObject(%rip)\n test %esi, %esi\n jne 1b
''' + SIZE + ' sub Lstart(%rip), %rax\n mov %rax, Lstart(%rip)\n'
CODE += made('CreateRootSignature', 0, '&Lrts', len(RTS), '&Liid', '&Lpsd') + ' lea Lcs(%rip), %rax\n mov %rax, Lpsd+8(%rip)\n' + made('CreateComputePipelineState', '&Lpsd', '&Liid', '&Lpso')
CODE += lst('SetDescriptorHeaps', 1, '&Lviews') + lst('SetComputeRootSignature', 'Lpsd') + lst('SetPipelineState', 'Lpso') + lst('SetComputeRootDescriptorTable', 0, 'Ltable') + lst('Dispatch', 1, 1, 1)
CODE += lst('CopyBufferRegion', 'Lback', 0, 'Lout', 0, 4 * THREADS * KEPT) + lst('Close') + call('ID3D12CommandQueue', 'ExecuteCommandLists', 'Lqueue', 1, '&Llist') + call('ID3D12CommandQueue', 'Signal', 'Lqueue', 'Lfence', 1)
CODE += '1: mov $1, %ecx\n call *LiSleep(%rip)\n' + call('ID3D12Fence', 'GetCompletedValue', 'Lfence') + ' cmp $1, %rax\n jb 1b\n' + call('ID3D12Resource', 'Map', 'Lback', 0, 0, '&Lbackp')
CODE += f''' mov Lbackp(%rip), %rdx\n mov $2, %ebx\n xor %ecx, %ecx
1: imul $148, %ecx, %eax\n cmp %eax, (%rdx,%rcx,4)\n jne Lend\n inc %ecx\n cmp ${THREADS * KEPT}, %ecx\n jne 1b
 mov $4, %ebx\n cmpq $0x20000000, Lstart(%rip)\n jg Lend\n mov $42, %ebx
Lend: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3\n .p2align 4
Lworker: push %rbx\n push %rbp\n push %r12\n push %r13\n sub $88, %rsp\n mov %ecx, %ebp\n mov Linc(%rip), %r12\n imul %rbp, %r12\n add Lfrom(%rip), %r12
 lea 40(%rsp), %r13\n movl $42, (%r13)\n movl $1, 4(%r13)\n movl $0x1688, 8(%r13)\n movq $0, 24(%r13)\n movq $0, 32(%r13)\n mov ${NEW}, %ebx
1: mov %ebx, %eax\n shr $15, %eax\n lea 1(%rax,%rbp,8), %eax\n mov %ebx, %ecx\n and $32767, %ecx\n{VIEW} dec %ebx\n jne 1b
1:{PLACE} imul $37, %ecx, %ecx\n mov $4, %eax\n{VIEW}{PLACE} imul Linc(%rip), %rcx\n add Lslot(%rip), %rcx\n mov %rcx, %r8\n mov %r12, %r9\n mov Ldev(%rip), %rcx\n mov $1, %edx\n movl $0, 32(%rsp)\n mov (%rcx), %rax\n call *{8 * method(D, "CopyDescriptorsSimple")}(%rax)
 inc %ebx\n cmp ${KEPT}, %ebx\n jne 1b\n mov $32767, %ecx\n mov $4, %eax\n{VIEW} xor %eax, %eax\n add $88, %rsp\n pop %r13\n pop %r12\n pop %rbp\n pop %rbx\n ret
'''
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); out = w + '/learnviews/out'; os.makedirs(out, exist_ok=True); os.environ['W64_LEARN_DIR'] = w + '/learnviews'; name = f'{out}/cs_{fnv(CS):016x}_{fnv(RTS):016x}'
    open(name + '.metal', 'w').write(METAL); json.dump({'EntryPoint': 'main0', 'state': {'tg_size': [1, 1, 1]}}, open(name + '.json', 'w'))
    sys.exit(not fibers.run(w, 'newviews', fibers.program(CODE, data, IMPORTS), 'views of new places are not kept, and a copy keeps its own'))
