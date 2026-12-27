#!/usr/bin/env python3
"""namedviews.py <work folder>: a Direct3D 12 program keeps three-component elements in an upload heap, and views of them in
a large descriptor heap (arm64). Descriptors that are never written again keep the views of old pictures named, thousands of
them in UNCHARTED: a command list must pay only for the views its descriptor tables hold. The program times 200 command
lists that read one view, then 200 more once a thousand others stand in descriptors that no table names. The shader is that
of rgb32view.py. The program ends with 42; 1: Direct3D 12 did not start, 2: the element read first is wrong, 3: the one read
through the last of the thousand views, with new data, is wrong, 4: the lists took more than twice as long, and 200 ms,
with the thousand views there."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
from depthcopy import IMPORTS, call
from stencilread import RTS, byt, fnv, lst, made
from rgb32view import CS, METAL
IMPORTS = {**IMPORTS, 'KERNEL32.dll': IMPORTS['KERNEL32.dll'] + ['GetTickCount64']}
A = [i + 0.5 for i in range(24)]; B = [100 - i for i in range(24)]; at = 3 * (1 + 5)   # the sixth element of a view that starts at the second
data = ''.join(f'L{n}: .quad 0\n' for n in 'dev queue alloc list fence up upp out back backp views slot table pso round left start before'.split()) + 'Liid: .zero 16\nLqdesc: .zero 16\n'
data += ''.join(f'Lheap{h}: .long {h}, 0, 0, 1, 1\n' for h in (1, 2, 3)) + 'Lvdesc: .long 0, 1010, 1, 0\nLbarrier: .long 2, 0\n .quad 0, 0, 0\nLbufdesc: .long 1, 0\n .quad 0, 1048576\n .long 1\n .short 1, 1\n .long 0, 1, 0, 1, 4, 0\n'
data += f' .p2align 3\nLsrv: .long 6, 1, 0x1688, 0\n .quad 1\n .long 16000, 0, 0, 0\nLpsd: .quad 0, 0, {len(CS)}, 0, 0, 0, 0\nLcs: .byte {byt(CS)}\nLrts: .byte {byt(RTS)}\n'
data += f'Lsource: .float {byt(A + B)}\nLwant: .float {byt(A[at:at + 3] + [1] + B[at:at + 3] + [1])}\n'
RUN = ' incq Lround(%rip)\n' + lst('Close') + call('ID3D12CommandQueue', 'ExecuteCommandLists', 'Lqueue', 1, '&Llist') + call('ID3D12CommandQueue', 'Signal', 'Lqueue', 'Lfence', 'Lround') + '1: mov $1, %ecx\n call *LiSleep(%rip)\n' + call('ID3D12Fence', 'GetCompletedValue', 'Lfence') + ' cmp Lround(%rip), %rax\n jb 1b\n' + lst('Reset', 'Lalloc', 0)
VIEW = made('CreateShaderResourceView', 'Lup', '&Lsrv', 'Lslot')
def fill(k): return f' mov Lupp(%rip), %rdi\n lea Lsource+{96 * k}(%rip), %rsi\n mov $24, %ecx\n cld\n rep movsl\n'
def read(n): return lst('SetDescriptorHeaps', 1, '&Lviews') + lst('SetComputeRootSignature', 'Lpsd') + lst('SetPipelineState', 'Lpso') + lst('SetComputeRootDescriptorTable', 0, 'Ltable') + lst('Dispatch', 1, 1, 1) + lst('ResourceBarrier', 1, '&Lbarrier') + lst('CopyBufferRegion', 'Lback', 16 * n, 'Lout', 0, 16)
STEP = made('GetDescriptorHandleIncrementSize', 0) + ' mov %eax, %eax\n add %rax, Lslot(%rip)\n'
def times(n, body): return f' movq ${n}, Lleft(%rip)\n3:\n{body} decq Lleft(%rip)\n jne 3b\n'
TIMED = ' call *LiGetTickCount64(%rip)\n mov %rax, Lstart(%rip)\n' + times(200, read(0) + RUN) + ' call *LiGetTickCount64(%rip)\n sub Lstart(%rip), %rax\n'
CODE = ' push %rbx\n push %rsi\n push %rdi\n sub $112, %rsp\n xor %ecx, %ecx\n mov $0xb000, %edx\n lea Liid(%rip), %r8\n lea Ldev(%rip), %r9\n call *LiD3D12CreateDevice(%rip)\n mov $1, %ebx\n test %eax, %eax\n jne Lend\n'
CODE += made('CreateCommandQueue', '&Lqdesc', '&Liid', '&Lqueue') + made('CreateCommandAllocator', 0, '&Liid', '&Lalloc') + made('CreateCommandList', 0, 0, 'Lalloc', 0, '&Liid', '&Llist') + made('CreateFence', 0, 0, '&Liid', '&Lfence')
for h, o in ((2, 'Lup'), (1, 'Lout'), (3, 'Lback')): CODE += made('CreateCommittedResource', f'&Lheap{h}', 0, '&Lbufdesc', 0, 0, '&Liid', f'&{o}')
CODE += call('ID3D12Resource', 'Map', 'Lup', 0, 0, '&Lupp') + call('ID3D12Resource', 'Map', 'Lback', 0, 0, '&Lbackp') + made('CreateDescriptorHeap', '&Lvdesc', '&Liid', '&Lviews')
CODE += call('ID3D12DescriptorHeap', 'GetCPUDescriptorHandleForHeapStart', 'Lviews', '&Lslot') + call('ID3D12DescriptorHeap', 'GetGPUDescriptorHandleForHeapStart', 'Lviews', '&Ltable') + made('GetDescriptorHandleIncrementSize', 0) + ' mov %eax, %eax\n add %rax, Lslot(%rip)\n' + made('CreateUnorderedAccessView', 'Lout', 0, 0, 'Lslot')
CODE += made('GetDescriptorHandleIncrementSize', 0) + ' mov %eax, %eax\n sub %rax, Lslot(%rip)\n' + VIEW + made('CreateRootSignature', 0, '&Lrts', len(RTS), '&Liid', '&Lpsd') + ' lea Lcs(%rip), %rax\n mov %rax, Lpsd+8(%rip)\n' + made('CreateComputePipelineState', '&Lpsd', '&Liid', '&Lpso')
CODE += fill(0) + read(0) + RUN + TIMED + ' mov %rax, Lbefore(%rip)\n' + STEP + times(1000, STEP + VIEW) + TIMED + ' mov Lbefore(%rip), %rcx\n lea 200(%rcx,%rcx), %rcx\n mov %rax, Lstart(%rip)\n mov %rcx, Lbefore(%rip)\n'
CODE += STEP + made('CreateUnorderedAccessView', 'Lout', 0, 0, 'Lslot') + made('GetDescriptorHandleIncrementSize', 0) + ' imul $1001, %rax\n add %rax, Ltable(%rip)\n' + fill(1) + read(1) + RUN + ' cld\n'
for n in (0, 1): CODE += f' mov ${2 + n}, %ebx\n mov Lbackp(%rip), %rdi\n add ${16 * n}, %rdi\n lea Lwant+{16 * n}(%rip), %rsi\n mov $4, %ecx\n repe cmpsl\n jne Lend\n'
CODE += ' mov $4, %ebx\n mov Lstart(%rip), %rax\n cmp Lbefore(%rip), %rax\n ja Lend\n mov $42, %ebx\nLend: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3\n'
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); out = w + '/learn/out'; os.makedirs(out, exist_ok=True); os.environ['W64_LEARN_DIR'] = w + '/learn'; name = f'{out}/cs_{fnv(CS):016x}_{fnv(RTS):016x}'
    open(name + '.metal', 'w').write(METAL); json.dump({'EntryPoint': 'main0', 'state': {'tg_size': [1, 1, 1]}}, open(name + '.json', 'w'))
    sys.exit(not fibers.run(w, 'namedviews', fibers.program(CODE, data, IMPORTS), 'views that no table of the list names'))
