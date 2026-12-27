#!/usr/bin/env python3
"""passes.py <work folder>: how many Metal render passes a Direct3D 12 command list takes (arm64), and that it draws the same.
A texture is cleared and then read; two targets are cleared; a draw that reads the texture goes into the first target, a
barrier for a buffer the pass does not touch follows, and a second draw; the first target is then read by a draw into the
second one. Three passes do that: a clear is how the pass on its target begins, and a barrier that has nothing to do with a
pass does not cut it in two. A small library put in the program counts them. The shaders are METAL below, written as Apple's
converter passes arguments. The program ends with 42; 1: Direct3D 12 did not start, 2: a texel of the first target differs,
3: one of the second."""
import json, os, struct, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
from depthcopy import D, IMPORTS, buf, call, place, sub
from stencilread import byt, fnv, lst, made
METAL = {'vs': '''#include <metal_stdlib>
using namespace metal;
vertex float4 main0(uint i [[vertex_id]]) { return float4(i == 1 ? 3 : -1, i == 2 ? 3 : -1, 0.5, 1); }
''', 'ps': '''#include <metal_stdlib>
using namespace metal;
struct view { ulong va; texture2d<float> tex; ulong more; }; struct root { constant view *table; };
fragment float4 main0(float4 at [[position]], constant root &r [[buffer(2)]]) { return r.table->tex.read(uint2(at.xy)).x + 0.25; }
'''}
CODES = {'vs': b'a vertex shader, for its name....', 'ps': b'a pixel shader, for its name.....'}; R32F = 41
def rootsig():
    """one table for all stages: a texture t0"""
    body = struct.pack('<6I', 1, 1, 24, 0, 64, 0) + struct.pack('<3I2I', 0, 0, 36, 1, 44) + struct.pack('<5I', 0, 1, 0, 0, 0)
    return struct.pack('<4s16sIIII', b'DXBC', b'', 1, 44 + len(body), 1, 36) + struct.pack('<4sI', b'RTS0', len(body)) + body
RTS = rootsig(); TARGET, PIXEL, COPYTO, VERTEX, COPYFROM = 4, 0x80, 0x400, 1, 0x800
data = ''.join(f'L{n}: .quad 0\n' for n in 'dev queue alloc list fence other back backp rtvs views rtv0 rtv1 rtv2 slot table0 table1 rs pso tex0 tex1 tex2'.split()) + 'Liid: .zero 16\nLqdesc: .zero 16\n'
data += ''.join(f'Lheap{h}: .long {h}, 0, 0, 1, 1\n' for h in (1, 3)) + 'Lrtvdesc: .long 2, 3, 0, 0\nLvdesc: .long 0, 2, 1, 0\n .p2align 3\nLbufdesc: .long 1, 0\n .quad 0, 65536\n .long 1\n .short 1, 1\n .long 0, 1, 0, 1, 0, 0\n'
data += f'Ltexdesc: .long 3, 0\n .quad 0, 64\n .long 64\n .short 1, 1\n .long {R32F}, 1, 0, 0, 1, 0\nLdst: .zero 48\nLsrc: .zero 48\n'
data += 'Lviewport: .float 0, 0, 64, 64, 0, 1\nLleft: .long 0, 0, 32, 64\nLcorner: .long 32, 32, 64, 64\nLcolor0: .float 0.5, 0, 0, 0\nLcolor1: .float 1, 0, 0, 0\nLcolor2: .float 2, 0, 0, 0\n .p2align 3\n'
moves = {'b0': ('tex0', TARGET, PIXEL), 'to1': ('tex1', PIXEL, TARGET), 'to2': ('tex2', PIXEL, TARGET), 'bother': ('other', COPYTO, VERTEX), 'b1': ('tex1', TARGET, PIXEL), 'b1c': ('tex1', PIXEL, COPYFROM), 'b2c': ('tex2', TARGET, COPYFROM)}
data += ''.join(f'L{n}: .long 0, 0\n .quad 0\n .long -1, {a}, {b}, 0\n' for n, (_, a, b) in moves.items())
psd = {164: 15, 448: 0xffffffff, 452: 3, 456: 1, 572: 3, 576: 1, 580: R32F, 616: 1}   # D3D12_GRAPHICS_PIPELINE_STATE_DESC, as in uinttarget.py
data += 'Lpsd: .long ' + ', '.join(str(psd.get(o, 0)) for o in range(0, 656, 4)) + f'\nLvs: .byte {byt(CODES["vs"])}\nLps: .byte {byt(CODES["ps"])}\nLrts: .byte {byt(RTS)}\n'
def put(at, label): return f' lea {label}(%rip), %rax\n mov %rax, {at}(%rip)\n'
def move(n, k=1): return lst('ResourceBarrier', k, '&L' + n)   # k that follow one another
def draw(where): return lst('RSSetScissorRects', 1, '&L' + where) + lst('DrawInstanced', 3, 1, 0, 0)
CODE = ' push %rbx\n sub $112, %rsp\n xor %ecx, %ecx\n mov $0xb000, %edx\n lea Liid(%rip), %r8\n lea Ldev(%rip), %r9\n call *LiD3D12CreateDevice(%rip)\n mov $1, %ebx\n test %eax, %eax\n jne Lend\n'
CODE += made('CreateCommandQueue', '&Lqdesc', '&Liid', '&Lqueue') + made('CreateCommandAllocator', 0, '&Liid', '&Lalloc') + made('CreateCommandList', 0, 0, 'Lalloc', 0, '&Liid', '&Llist') + made('CreateFence', 0, 0, '&Liid', '&Lfence')
CODE += made('CreateDescriptorHeap', '&Lrtvdesc', '&Liid', '&Lrtvs') + made('CreateDescriptorHeap', '&Lvdesc', '&Liid', '&Lviews')
for h, d, o in ((1, 'buf', 'other'), (3, 'buf', 'back'), (1, 'tex', 'tex0'), (1, 'tex', 'tex1'), (1, 'tex', 'tex2')): CODE += made('CreateCommittedResource', f'&Lheap{h}', 0, f'&L{d}desc', 0, 0, '&Liid', f'&L{o}')
CODE += call('ID3D12DescriptorHeap', 'GetCPUDescriptorHandleForHeapStart', 'Lrtvs', '&Lslot') + made('GetDescriptorHandleIncrementSize', 2) + ' mov %eax, %eax\n mov Lslot(%rip), %rcx\n mov %rcx, Lrtv0(%rip)\n add %rax, %rcx\n mov %rcx, Lrtv1(%rip)\n add %rax, %rcx\n mov %rcx, Lrtv2(%rip)\n'
for k in range(3): CODE += made('CreateRenderTargetView', f'Ltex{k}', 0, f'Lrtv{k}')
CODE += call('ID3D12DescriptorHeap', 'GetCPUDescriptorHandleForHeapStart', 'Lviews', '&Lslot') + call('ID3D12DescriptorHeap', 'GetGPUDescriptorHandleForHeapStart', 'Lviews', '&Ltable0') + made('CreateShaderResourceView', 'Ltex0', 0, 'Lslot')
CODE += made('GetDescriptorHandleIncrementSize', 0) + ' mov %eax, %eax\n add %rax, Lslot(%rip)\n add Ltable0(%rip), %rax\n mov %rax, Ltable1(%rip)\n' + made('CreateShaderResourceView', 'Ltex1', 0, 'Lslot')
CODE += ''.join(f' mov L{t}(%rip), %rax\n mov %rax, L{n}+8(%rip)\n' for n, (t, _, _) in moves.items())
CODE += made('CreateRootSignature', 0, '&Lrts', len(RTS), '&Liid', '&Lrs') + put('Lpsd+8', 'Lvs') + put('Lpsd+24', 'Lps') + f' movl ${len(CODES["vs"])}, Lpsd+16(%rip)\n movl ${len(CODES["ps"])}, Lpsd+32(%rip)\n mov Lrs(%rip), %rax\n mov %rax, Lpsd(%rip)\n' + made('CreateGraphicsPipelineState', '&Lpsd', '&Liid', '&Lpso')
CODE += lst('SetDescriptorHeaps', 1, '&Lviews') + lst('SetGraphicsRootSignature', 'Lrs') + lst('SetPipelineState', 'Lpso') + lst('RSSetViewports', 1, '&Lviewport') + lst('IASetPrimitiveTopology', 4)
CODE += lst('ClearRenderTargetView', 'Lrtv0', '&Lcolor0', 0, 0) + move('b0', 3) + lst('ClearRenderTargetView', 'Lrtv1', '&Lcolor1', 0, 0) + lst('ClearRenderTargetView', 'Lrtv2', '&Lcolor2', 0, 0)
CODE += lst('OMSetRenderTargets', 1, '&Lrtv1', 0, 0) + lst('SetGraphicsRootDescriptorTable', 0, 'Ltable0') + draw('left') + move('bother') + draw('corner') + move('b1')
CODE += lst('OMSetRenderTargets', 1, '&Lrtv2', 0, 0) + lst('SetGraphicsRootDescriptorTable', 0, 'Ltable1') + draw('left') + move('b1c', 2)
for k in (1, 2): CODE += place('Ldst', **buf('Lback', 16384 * (k - 1), R32F)) + place('Lsrc', **sub(f'Ltex{k}')) + lst('CopyTextureRegion', '&Ldst', 0, 0, 0, '&Lsrc', 0)
CODE += lst('Close') + call('ID3D12CommandQueue', 'ExecuteCommandLists', 'Lqueue', 1, '&Llist') + call('ID3D12CommandQueue', 'Signal', 'Lqueue', 'Lfence', 1)
CODE += '1: mov $1, %ecx\n call *LiSleep(%rip)\n' + call('ID3D12Fence', 'GetCompletedValue', 'Lfence') + ' cmp $1, %rax\n jb 1b\n' + call('ID3D12Resource', 'Map', 'Lback', 0, 0, '&Lbackp') + ' mov Lbackp(%rip), %rdx\n'
for bad, base, want in ((2, 0, ((8, 8, .75), (48, 8, 1), (48, 48, .75))), (3, 16384, ((8, 8, 1), (48, 48, 2)))):
    for x, y, v in want: CODE += f' mov ${bad}, %ebx\n cmpl ${struct.unpack("<I", struct.pack("<f", v))[0]}, {base + 256 * y + 4 * x}(%rdx)\n jne Lend\n'
CODE += ' mov $42, %ebx\nLend: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3\n'
LOOK = '''#import <Metal/Metal.h>
#import <objc/runtime.h>
__attribute__((constructor)) static void go(void) { Class c = object_getClass([[MTLCreateSystemDefaultDevice() newCommandQueue] commandBuffer]); SEL s = @selector(renderCommandEncoderWithDescriptor:); Method m = class_getInstanceMethod(c, s); id (*was)(id, SEL, id) = (void *)method_getImplementation(m);
    IMP n = imp_implementationWithBlock(^id(id b, id d) { fprintf(stderr, "one pass\\n"); return was(b, s, d); }); if (!class_addMethod(c, s, n, method_getTypeEncoding(m))) method_setImplementation(m, n); }
'''
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); out = w + '/learn/out'; os.makedirs(out, exist_ok=True); os.environ['W64_LEARN_DIR'] = w + '/learn'
    for k, code in CODES.items():
        name = f'{out}/{k}_{fnv(code):016x}_{fnv(RTS):016x}'; open(name + '.metal', 'w').write(METAL[k]); json.dump({'EntryPoint': 'main0', 'state': {'vertex_inputs': []}}, open(name + '.json', 'w'))
    open(w + '/look.m', 'w').write(LOOK); subprocess.run(['clang', '-arch', 'arm64', '-dynamiclib', '-w', '-framework', 'Foundation', '-framework', 'Metal', '-o', w + '/look.dylib', w + '/look.m'], check=True)
    ok = fibers.run(w, 'passes', fibers.program(CODE, data, IMPORTS), 'clears, draws and barriers give the right texels')
    r = subprocess.run([w + '/passes.out/passes.app/Contents/MacOS/passes'], env={**os.environ, 'W64_NOALERT': '1', 'DYLD_INSERT_LIBRARIES': w + '/look.dylib'}, capture_output=True, text=True, timeout=60)
    n = r.stderr.count('one pass\n'); print('ok  ' if n == 3 else 'FAIL', f'passes: three render passes do it (exit {r.returncode}, {n} passes)'); sys.exit(not ok or n != 3)
