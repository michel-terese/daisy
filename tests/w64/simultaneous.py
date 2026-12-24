#!/usr/bin/env python3
"""simultaneous.py <work folder>: the dispatches of a Direct3D 12 command list run at the same time between two barriers, and
in order across one (arm64). A dispatch that takes long before it writes comes ahead of one that reads what it wrote, with a
barrier between them: for writable views without a resource, a transition, an aliasing one. Then it writes the command of an
indirect dispatch, whose root constants DAISY copies by a pass of its own, and data is copied under a three-component view,
which DAISY widens by another. Last, one dispatch waits, for a while, for a number that the next one writes, with no barrier.
The shader is METAL below, written as Apple's converter passes arguments. The program ends with 42; 1: Direct3D 12 did not
start, 2, 3, 4: a barrier of those three kinds kept no order, 5: the indirect dispatch, 6: the three-component view, 7: the
last two dispatches did not run at the same time, which is what W64_GPUSERIAL=1 asks for."""
import json, os, struct, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
from depthcopy import D, IMPORTS, call
from stencilread import byt, fnv, lst, made
CS = b'one more shader, for its name...'
METAL = """#include <metal_stdlib>
using namespace metal;
struct view { ulong va; texture_buffer<float> tex; ulong more; };
struct root { uint mode, at, value, to; device uint *mid; device uint *out; constant view *table; };
static uint slow(uint v) { for (uint i = 0; i < 4000000; i++) v = (v ^ v >> 13) * 1664525 + 1013904223; return v == 1; }
kernel void main0(constant root &r [[buffer(2)]]) {
    device atomic_uint *flag = (device atomic_uint *)(r.mid + r.at);
    if (r.mode == 0) r.mid[r.at] = r.value + slow(r.value);
    if (r.mode == 1) r.out[r.to] = r.mid[r.at];
    if (r.mode == 2) { uint c[7] = {4, 0, r.value, r.to, 1, 1, 1}, late = slow(r.value); for (uint i = 0; i < 7; i++) r.mid[r.at + i] = c[i] + late; }
    if (r.mode == 3) *(device float4 *)(r.out + r.to) = r.table->tex.read(r.at);
    if (r.mode == 4) r.out[r.to] = r.value;
    if (r.mode == 5) { uint seen = 0; for (uint i = 0; i < 4000000 && !seen; i++) seen = atomic_load_explicit(flag, memory_order_relaxed); r.out[r.to] = seen; }
    if (r.mode == 6) atomic_store_explicit(flag, r.value, memory_order_relaxed);
}
"""
def rootsig():
    """four root constants, two writable buffers, a table with one texture buffer"""
    at = 24 + 4 * 12; body = struct.pack('<6I', 1, 4, 24, 0, at, 0) + struct.pack('<12I', 1, 0, at, 4, 0, at + 12, 4, 0, at + 20, 0, 0, at + 28)
    body += struct.pack('<3I', 0, 0, 4) + struct.pack('<4I', 0, 0, 1, 0) + struct.pack('<2I', 1, at + 36) + struct.pack('<5I', 0, 1, 0, 0, 0)
    return struct.pack('<4s16sIIII', b'DXBC', b'', 1, 44 + len(body), 1, 36) + struct.pack('<4sI', b'RTS0', len(body)) + body
RTS = rootsig(); N = 1 << 20   # elements of the view
UAV, INDIRECT = 8, 0x200
BARRIERS = {'uav': '.long 2, 0\n .quad 0, 0, 0', 'alias': '.long 1, 0\n .quad 0, 0, 0', 'arg': f'.long 0, 0\nLres0: .quad 0\n .long 0, {UAV}, {INDIRECT}, 0', 'unarg': f'.long 0, 0\nLres1: .quad 0\n .long 0, {INDIRECT}, {UAV}, 0'}
data = ''.join(f'L{n}: .quad 0\n' for n in 'dev queue alloc list fence up upp in mid out midva outva back backp views slot table sig pso'.split()) + 'Liid: .zero 16\nLqdesc: .zero 16\n .p2align 3\n'
data += ''.join(f'Lheap{h}: .long {h}, 0, 0, 1, 1\n' for h in (1, 2, 3)) + 'Lvdesc: .long 0, 1, 1, 0\n .p2align 3\n' + ''.join(f'L{n}: {b}\n' for n, b in BARRIERS.items())
data += ''.join(f'L{n}desc: .long 1, 0\n .quad 0, {z}\n .long 1\n .short 1, 1\n .long 0, 1, 0, 1, {fl}, 0\n' for n, z, fl in (('buf', 65536, 0), ('uavbuf', 65536, 4), ('large', 12 * N, 0)))
data += f'Lsrv: .long 6, 1, 0x1688, 0\n .quad 0\n .long {N}, 0, 0, 0\nLsigdesc: .long 28, 2\n .quad 0\n .quad 0\nLsigargs: .long 5, 0, 0, 4, 2, 0, 0, 0\n .p2align 3\n'
data += f'Lpsd: .quad 0, 0, {len(CS)}, 0, 0, 0, 0\nLcs: .byte {byt(CS)}\nLrts: .byte {byt(RTS)}\n .p2align 3\nLlast: .quad {12 * (N - 1)}\nLsource: .float 1.5, 2.5, 3.5\nLwant: .long 101, 102, 103, 104\n .float 1.5, 2.5, 3.5, 1\n'
uses = []
def dispatch(*c):
    uses.append(c); return lst('SetComputeRoot32BitConstants', 0, 4, f'&Lc{len(uses)}', 0) + lst('Dispatch', 1, 1, 1)
def barrier(name, n=1): return lst('ResourceBarrier', n, '&L' + name)
CODE = ' push %rbx\n push %rsi\n push %rdi\n sub $112, %rsp\n xor %ecx, %ecx\n mov $0xb000, %edx\n lea Liid(%rip), %r8\n lea Ldev(%rip), %r9\n call *LiD3D12CreateDevice(%rip)\n mov $1, %ebx\n test %eax, %eax\n jne Lend\n'
CODE += made('CreateCommandQueue', '&Lqdesc', '&Liid', '&Lqueue') + made('CreateCommandAllocator', 0, '&Liid', '&Lalloc') + made('CreateCommandList', 0, 0, 'Lalloc', 0, '&Liid', '&Llist') + made('CreateFence', 0, 0, '&Liid', '&Lfence')
for h, d, o in ((2, 'buf', 'Lup'), (1, 'large', 'Lin'), (1, 'uavbuf', 'Lmid'), (1, 'uavbuf', 'Lout'), (3, 'buf', 'Lback')): CODE += made('CreateCommittedResource', f'&Lheap{h}', 0, f'&L{d}desc', 0, 0, '&Liid', f'&{o}')
CODE += ' mov Lmid(%rip), %rax\n mov %rax, Lres0(%rip)\n mov %rax, Lres1(%rip)\n' + ''.join(call('ID3D12Resource', 'GetGPUVirtualAddress', f'L{o}') + f' mov %rax, L{o}va(%rip)\n' for o in ('mid', 'out'))
CODE += call('ID3D12Resource', 'Map', 'Lup', 0, 0, '&Lupp') + call('ID3D12Resource', 'Map', 'Lback', 0, 0, '&Lbackp') + ' mov Lupp(%rip), %rdi\n lea Lsource(%rip), %rsi\n mov $3, %ecx\n cld\n rep movsl\n'
CODE += made('CreateDescriptorHeap', '&Lvdesc', '&Liid', '&Lviews') + call('ID3D12DescriptorHeap', 'GetCPUDescriptorHandleForHeapStart', 'Lviews', '&Lslot') + call('ID3D12DescriptorHeap', 'GetGPUDescriptorHandleForHeapStart', 'Lviews', '&Ltable') + made('CreateShaderResourceView', 'Lin', '&Lsrv', 'Lslot')
CODE += made('CreateRootSignature', 0, '&Lrts', len(RTS), '&Liid', '&Lpsd') + ' lea Lcs(%rip), %rax\n mov %rax, Lpsd+8(%rip)\n lea Lsigargs(%rip), %rax\n mov %rax, Lsigdesc+8(%rip)\n' + made('CreateComputePipelineState', '&Lpsd', '&Liid', '&Lpso') + made('CreateCommandSignature', '&Lsigdesc', 'Lpsd', '&Liid', '&Lsig')
CODE += lst('SetDescriptorHeaps', 1, '&Lviews') + lst('SetComputeRootSignature', 'Lpsd') + lst('SetPipelineState', 'Lpso') + lst('SetComputeRootUnorderedAccessView', 1, 'Lmidva') + lst('SetComputeRootUnorderedAccessView', 2, 'Loutva') + lst('SetComputeRootDescriptorTable', 3, 'Ltable')
for k, b in enumerate((barrier('uav'), barrier('arg', 2), barrier('alias'))): CODE += dispatch(0, k, 101 + k, 0) + b + dispatch(1, k, 0, k) + barrier('uav')
CODE += dispatch(2, 64, 104, 3) + barrier('arg') + lst('ExecuteIndirect', 'Lsig', 1, 'Lmid', 256, 0, 0) + barrier('unarg')
CODE += lst('CopyBufferRegion', 'Lin', 'Llast', 'Lup', 0, 12) + barrier('uav') + dispatch(3, N - 1, 0, 4) + barrier('uav') + dispatch(5, 128, 0, 8) + dispatch(6, 128, 1, 0) + barrier('uav')
CODE += lst('CopyBufferRegion', 'Lback', 0, 'Lout', 0, 64) + lst('Close') + call('ID3D12CommandQueue', 'ExecuteCommandLists', 'Lqueue', 1, '&Llist') + call('ID3D12CommandQueue', 'Signal', 'Lqueue', 'Lfence', 1)
CODE += '1: mov $1, %ecx\n call *LiSleep(%rip)\n' + call('ID3D12Fence', 'GetCompletedValue', 'Lfence') + ' cmp $1, %rax\n jb 1b\n cld\n'
for bad, at, n in ((2, 0, 1), (3, 1, 1), (4, 2, 1), (5, 3, 1), (6, 4, 4)): CODE += f' mov ${bad}, %ebx\n mov Lbackp(%rip), %rdi\n add ${4 * at}, %rdi\n lea Lwant+{4 * at}(%rip), %rsi\n mov ${n}, %ecx\n repe cmpsl\n jne Lend\n'
CODE += ' mov $7, %ebx\n mov Lbackp(%rip), %rdi\n cmpl $1, 32(%rdi)\n jne Lend\n mov $42, %ebx\nLend: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3\n'
data += ''.join(f'Lc{i}: .long {byt(c)}\n' for i, c in enumerate(uses, 1))
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); out = w + '/learn/out'; os.makedirs(out, exist_ok=True); os.environ['W64_LEARN_DIR'] = w + '/learn'; name = f'{out}/cs_{fnv(CS):016x}_{fnv(RTS):016x}'; os.environ.pop('W64_GPUSERIAL', None)
    open(name + '.metal', 'w').write(METAL); json.dump({'EntryPoint': 'main0', 'state': {'tg_size': [1, 1, 1]}}, open(name + '.json', 'w'))
    ok = fibers.run(w, 'simultaneous', fibers.program(CODE, data, IMPORTS), 'dispatches run at the same time between barriers, in order across them')
    r = subprocess.run([w + '/simultaneous.out/simultaneous.app/Contents/MacOS/simultaneous'], env={**os.environ, 'W64_NOALERT': '1', 'W64_GPUSERIAL': '1'}, capture_output=True, text=True, timeout=60)
    print('ok  ' if r.returncode == 7 else 'FAIL', f'simultaneous: W64_GPUSERIAL=1 runs them one after the other (exit {r.returncode})'); sys.exit(not ok or r.returncode != 7)
