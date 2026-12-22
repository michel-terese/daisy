#!/usr/bin/env python3
"""uinttarget.py <work folder> <folder of libmetalirconverter.dylib>: a Direct3D 12 pixel shader that returns a float4,
drawn into an R16G16B16A16_UINT target (arm64). Direct3D makes the pipeline and stores the floats' bits; Metal wants the
types to agree. The program runs twice: once to record its shaders, which conv12 then converts, once with them. It ends
with 42; 1: Direct3D 12 did not start, 2: nothing was drawn, or not the bits of 1 and 0 as 16-bit integers."""
import os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + '/arm64')
import conv12, fibers
from depthcopy import D, call, place, sub, buf
L = 'ID3D12GraphicsCommandList'; RGBA16UI = 12
IMPORTS = {'KERNEL32.dll': ['ExitProcess', 'Sleep'], 'd3d12.dll': ['D3D12CreateDevice']}
SRC = open(fibers.HERE + '/tests/d3d12/shaders.h').read(); RTS = conv12.rootsig()
blob = lambda k: re.search(r'g_%s\[\] = \{([\d,\s]+)\}' % k, SRC).group(1).strip(', \n')
LEN = {k: blob(k).count(',') + 1 for k in ('vs', 'ps')}
data = ''.join(f'L{n}: .quad 0\n' for n in 'dev queue alloc list fence up back upp backp heap handle rs pso tex view'.split()) + 'Lviewsize: .long 84, 28\n'
data += 'Liid: .zero 16\nLqdesc: .zero 16\nLhdesc: .long 2, 1, 0, 0\n' + ''.join(f'Lheap{h}: .long {h}, 0, 0, 1, 1\n' for h in (1, 2, 3))
data += 'Lbufdesc: .long 1, 0\n .quad 0, 65536\n .long 1\n .short 1, 1\n .long 0, 1, 0, 1, 0, 0\n'
data += f'Ltexdesc: .long 3, 0\n .quad 0, 64\n .long 64\n .short 1, 1\n .long {RGBA16UI}, 1, 0, 0, 1, 0\nLdst: .zero 48\nLsrc: .zero 48\n'
data += 'Lviewport: .float 0, 0, 64, 64, 0, 1\nLscissor: .long 0, 0, 64, 64\nLverts: .float ' + ', '.join(f'{x}, {y}, 0.5, 1, 1, 0, 1' for x, y in ((-1, -1), (-1, 3), (3, -1))) + '\nLtint: .float 1, 1, 1, 1\n'
data += 'Lpos: .asciz "POSITION"\nLcol: .asciz "COLOR"\n .p2align 3\nLlayout: .quad 0\n .long 0, 6, 0, 0, 0, 0\n .quad 0\n .long 0, 2, 0, 12, 0, 0\n'
psd = {164: 15, 448: 0xffffffff, 452: 3, 456: 1, 560: 2, 572: 3, 576: 1, 580: RGBA16UI, 616: 1}   # D3D12_GRAPHICS_PIPELINE_STATE_DESC: write mask, samples, fill, cull, inputs, triangles, targets
data += 'Lpsd: .long ' + ', '.join(str(psd.get(o, 0)) for o in range(0, 656, 4)) + '\n'
data += f'Lvs: .byte {blob("vs")}\nLps: .byte {blob("ps")}\nLrts: .byte {", ".join(map(str, RTS))}\n'
def put(at, label): return f' lea {label}(%rip), %rax\n mov %rax, {at}(%rip)\n'
def made(face, name, *a): return call(face, name, 'Ldev', *a)
CODE = ' push %rbx\n push %rsi\n push %rdi\n sub $112, %rsp\n xor %ecx, %ecx\n mov $0xb000, %edx\n lea Liid(%rip), %r8\n lea Ldev(%rip), %r9\n call *LiD3D12CreateDevice(%rip)\n mov $1, %ebx\n test %eax, %eax\n jne Lend\n'
CODE += made(D, 'CreateCommandQueue', '&Lqdesc', '&Liid', '&Lqueue') + made(D, 'CreateCommandAllocator', 0, '&Liid', '&Lalloc') + made(D, 'CreateCommandList', 0, 0, 'Lalloc', 0, '&Liid', '&Llist') + made(D, 'CreateFence', 0, 0, '&Liid', '&Lfence')
CODE += made(D, 'CreateCommittedResource', '&Lheap2', 0, '&Lbufdesc', 0, 0, '&Liid', '&Lup') + made(D, 'CreateCommittedResource', '&Lheap3', 0, '&Lbufdesc', 0, 0, '&Liid', '&Lback') + made(D, 'CreateCommittedResource', '&Lheap1', 0, '&Ltexdesc', 0, 0, '&Liid', '&Ltex')
CODE += call('ID3D12Resource', 'Map', 'Lup', 0, 0, '&Lupp') + call('ID3D12Resource', 'Map', 'Lback', 0, 0, '&Lbackp') + ' mov Lupp(%rip), %rdi\n lea Lverts(%rip), %rsi\n mov $25, %ecx\n cld\n rep movsl\n'
CODE += made(D, 'CreateDescriptorHeap', '&Lhdesc', '&Liid', '&Lheap') + call('ID3D12DescriptorHeap', 'GetCPUDescriptorHandleForHeapStart', 'Lheap', '&Lhandle') + made(D, 'CreateRenderTargetView', 'Ltex', 0, 'Lhandle')
CODE += made(D, 'CreateRootSignature', 0, '&Lrts', len(RTS), '&Liid', '&Lrs') + put('Llayout', 'Lpos') + put('Llayout+32', 'Lcol') + put('Lpsd+552', 'Llayout') + put('Lpsd+8', 'Lvs') + put('Lpsd+24', 'Lps')
CODE += f' movl ${LEN["vs"]}, Lpsd+16(%rip)\n movl ${LEN["ps"]}, Lpsd+32(%rip)\n mov Lrs(%rip), %rax\n mov %rax, Lpsd(%rip)\n' + made(D, 'CreateGraphicsPipelineState', '&Lpsd', '&Liid', '&Lpso')
CODE += call('ID3D12Resource', 'GetGPUVirtualAddress', 'Lup') + ' mov %rax, Lview(%rip)\n'
CODE += call(L, 'SetGraphicsRootSignature', 'Llist', 'Lrs') + call(L, 'SetPipelineState', 'Llist', 'Lpso') + call(L, 'OMSetRenderTargets', 'Llist', 1, '&Lhandle', 0, 0) + call(L, 'RSSetViewports', 'Llist', 1, '&Lviewport') + call(L, 'RSSetScissorRects', 'Llist', 1, '&Lscissor')
CODE += call(L, 'IASetPrimitiveTopology', 'Llist', 4) + call(L, 'IASetVertexBuffers', 'Llist', 0, 1, '&Lview') + ' addq $84, Lview(%rip)\n' + call(L, 'SetGraphicsRootConstantBufferView', 'Llist', 0, 'Lview') + call(L, 'DrawInstanced', 'Llist', 3, 1, 0, 0)
CODE += place('Ldst', **buf('Lback', 0, RGBA16UI)).replace('$256', '$512') + place('Lsrc', **sub('Ltex')) + call(L, 'CopyTextureRegion', 'Llist', '&Ldst', 0, 0, 0, '&Lsrc', 0)
CODE += call(L, 'Close', 'Llist') + call('ID3D12CommandQueue', 'ExecuteCommandLists', 'Lqueue', 1, '&Llist') + call('ID3D12CommandQueue', 'Signal', 'Lqueue', 'Lfence', 1)
CODE += '1: mov $1, %ecx\n call *LiSleep(%rip)\n' + call('ID3D12Fence', 'GetCompletedValue', 'Lfence') + ''' cmp $1, %rax\n jb 1b
 mov Lbackp(%rip), %rdx\n mov $2, %ebx\n mov $0xffff0000ffffffff, %rax\n cmp %rax, 16640(%rdx)\n jne Lend\n mov $42, %ebx
Lend: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3
'''
if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit(__doc__)
    w, lib = map(os.path.abspath, sys.argv[1:]); learn = w + '/learn'; subprocess.run(['rm', '-rf', learn], check=True); os.makedirs(learn); os.environ['W64_LEARN_DIR'] = learn
    asm = fibers.program(CODE, data, IMPORTS); what = "a float4 goes into a target of integers"; conv12.build(w, lib)
    print('(first run: records the shaders)'); fibers.run(w, 'uinttarget', asm, what); subprocess.run([w + '/conv12', learn, learn + '/out'], check=True)
    r = subprocess.run([f'{w}/uinttarget.out/uinttarget.app/Contents/MacOS/uinttarget'], env={**os.environ, 'W64_NOALERT': '1'}, capture_output=True, text=True, timeout=60)
    print('ok  ' if r.returncode == 42 else 'FAIL', f'uinttarget: {what} (exit {r.returncode})', '' if r.returncode == 42 else (r.stdout + r.stderr)[-500:]); sys.exit(r.returncode != 42)
