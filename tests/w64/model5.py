#!/usr/bin/env python3
"""model5.py <work folder>: Direct3D 12 with shaders of model 5.1 (arm64), which hold no DXIL for Apple's converter. A
texture cleared to 1, 0.5, 2, 1 is drawn, times 1, 1, 0.5, 1, through a root constant, a constant buffer, a table whose
third descriptor is the texture and the second of two static samplers. The shaders go through tools/dxone.py, as the
program asks for them. The program ends with 42; 1: Direct3D 12 did not start, 2: nothing was drawn, or another color.
SHADERS is what vkd3d's HLSL compiler makes, as vs_5_1 VSMain and ps_5_1 PSMain, of
  cbuffer Tint : register(b0) { float4 tint; }; Texture2D tex : register(t2); SamplerState smp : register(s1);
  struct V { float4 pos : SV_Position; float2 uv : TEXCOORD0; };
  V VSMain(float3 p : POSITION, float2 uv : TEXCOORD0) { V o; o.pos = float4(p, 1); o.uv = uv; return o; }
  float4 PSMain(V i) : SV_Target { return tex.Sample(smp, i.uv) * tint; }"""
import os, struct, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
from depthcopy import D, call, place, sub, buf
L = 'ID3D12GraphicsCommandList'; RGBA16F = 10
IMPORTS = {'KERNEL32.dll': ['ExitProcess', 'Sleep'], 'd3d12.dll': ['D3D12CreateDevice']}
SHADERS = {'vs': """
44584243ac2dcb504cb845ca95bdd8d6c8a468de010000008c02000005000000340000008c000000e40000003c010000f00100004953474e50000000020000000800000038000000000000
0000000000030000000000000007070000440000000000000000000000030000000100000003030000504f534954494f4e00ababab544558434f4f524400ababab4f53474e500000000200
00000800000038000000000000000100000003000000000000000f0000004400000000000000000000000300000001000000030c000053565f506f736974696f6e00544558434f4f524400
ababab5244454650000000000000003c000000000000003c0000000105feff000000003c000000131344253c000000180000002800000028000000240000000c00000000000000766b6433
642d73686164657220312e313900abab53484452ac000000510001002b00000067000004f220100000000000010000006500000332201000010000005f00000372101000000000005f0000
03321010000100000068000002010000003600000572001000000000004612100000000000360000058200100000000000014000000000803f36000005f200100000000000460e10000000
000036000005f220100000000000460e10000000000036000005322010000100000046101000010000003e00000153544154940000000b0000000100000000000000000000000000000000
000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000500000000000000000000000000000000000000
00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000""", 'ps': """
44584243fd61295ac0cd5c1ac81701ffdfe7276001000000a003000005000000340000008c000000c00000001c020000040300004953474e50000000020000000800000038000000000000
000100000003000000000000000f0f000044000000000000000000000003000000010000000303000053565f506f736974696f6e00544558434f4f524400ababab4f53474e2c0000000100
00000800000020000000000000000000000003000000000000000f00000053565f54617267657400abab524445465401000001000000c4000000030000003c0000000105ffff0000000040
010000131344253c000000180000002800000028000000240000000c00000000000000b4000000030000000000000000000000000000000100000001000000000000000000000000000000
b8000000020000000500000004000000ffffffff02000000010000000c0000000000000000000000bc00000000000000000000000000000000000000000000000100000001000000000000
0000000000736d70007465780054696e7400abababdc00000001000000e400000010000000000000000000000054696e7400ababab0c0100000000000010000000020000001c0100000000
00000000000000000000000000000000000074696e7400ababab666c6f61743400ab010003000100040000000000010000000000000000000000000000000000000014010000766b643364
2d73686164657220312e313900abab53484452e00000005100000038000000680000020100000059000007468e300000000000000000000000000001000000000000005a00000600603000
000000000100000001000000000000005818000701703000000000000200000002000000555500000000000065000003f2201000000000006210000332101000010000004500000bf20010
00000000004610100001000000467e2000000000000200000000602000000000000100000038000009f200100000000000460e100000000000468e30000000000000000000000000003600
0005f220100000000000460e1000000000003e00000153544154940000000a0000000100000000000000000000000100000000000000000000000000000000000000000000000000000000
000000000000000000000001000000000000000000000000000000000000000100000000000000000000000000000000000000000000000000000000000000000000000000000000000000
00000000000000000000000000000000000000000000000000000000"""}
SHADERS = {k: bytes.fromhex(v) for k, v in SHADERS.items()}
def rootsig():
    """root constant b5, constant buffer b0, a table of textures t0 to t3 for the pixel shader, static samplers s0 and s1"""
    n = 24 + 36   # past the header and the three parameters: the constant, the buffer, the table and its range, the samplers
    body = struct.pack('<6I', 1, 3, 24, 2, n + 12 + 8 + 8 + 20, 1) + struct.pack('<9I', 1, 0, n, 2, 0, n + 12, 0, 5, n + 20)
    body += struct.pack('<3I', 5, 0, 1) + struct.pack('<2I', 0, 0) + struct.pack('<2I', 1, n + 28) + struct.pack('<5I', 0, 4, 0, 0, 0xffffffff)
    for r in (0, 1): body += struct.pack('<4If4I', 0, 3, 3, 3, 0, 0, 0, 0, 0) + struct.pack('<f3I', 1000, r, 0, 5)
    return struct.pack('<4s16sIIII', b'DXBC', b'', 1, 44 + len(body), 1, 36) + struct.pack('<4sI', b'RTS0', len(body)) + body
RTS = rootsig(); byt = lambda b: ', '.join(map(str, b))
data = ''.join(f'L{n}: .quad 0\n' for n in 'dev queue alloc list fence up back upp backp heap handle rs pso tex from views slot table view'.split()) + 'Lviewsize: .long 60, 20\n'
data += 'Liid: .zero 16\nLqdesc: .zero 16\nLhdesc: .long 2, 1, 0, 0\nLvdesc: .long 0, 4, 1, 0\nLclear: .float 1, 0.5, 2, 1\n' + ''.join(f'Lheap{h}: .long {h}, 0, 0, 1, 1\n' for h in (1, 2, 3))
data += 'Lbufdesc: .long 1, 0\n .quad 0, 65536\n .long 1\n .short 1, 1\n .long 0, 1, 0, 1, 0, 0\n'
data += f'Ltexdesc: .long 3, 0\n .quad 0, 64\n .long 64\n .short 1, 1\n .long {RGBA16F}, 1, 0, 0, 1, 0\nLdst: .zero 48\nLsrc: .zero 48\n'
data += 'Lviewport: .float 0, 0, 64, 64, 0, 1\nLscissor: .long 0, 0, 64, 64\nLverts: .float ' + ', '.join(f'{x}, {y}, 0.5, {u}, {v}' for x, y, u, v in ((-1, -1, 0, 1), (-1, 3, 0, -1), (3, -1, 2, 1))) + ', 0\nLtint: .float 1, 1, 0.5, 1\n'
data += 'Lpos: .asciz "POSITION"\nLuv: .asciz "TEXCOORD"\n .p2align 3\nLlayout: .quad 0\n .long 0, 6, 0, 0, 0, 0\n .quad 0\n .long 0, 16, 0, 12, 0, 0\n'
psd = {164: 15, 448: 0xffffffff, 452: 3, 456: 1, 560: 2, 572: 3, 576: 1, 580: RGBA16F, 616: 1}   # D3D12_GRAPHICS_PIPELINE_STATE_DESC: write mask, samples, fill, cull, inputs, triangles, targets
data += 'Lpsd: .long ' + ', '.join(str(psd.get(o, 0)) for o in range(0, 656, 4)) + f'\nLvs: .byte {byt(SHADERS["vs"])}\nLps: .byte {byt(SHADERS["ps"])}\nLrts: .byte {byt(RTS)}\n'
def put(at, label): return f' lea {label}(%rip), %rax\n mov %rax, {at}(%rip)\n'
def made(name, *a): return call(D, name, 'Ldev', *a)
def lst(name, *a): return call(L, name, 'Llist', *a)
CODE = ' push %rbx\n push %rsi\n push %rdi\n sub $112, %rsp\n xor %ecx, %ecx\n mov $0xb000, %edx\n lea Liid(%rip), %r8\n lea Ldev(%rip), %r9\n call *LiD3D12CreateDevice(%rip)\n mov $1, %ebx\n test %eax, %eax\n jne Lend\n'
CODE += made('CreateCommandQueue', '&Lqdesc', '&Liid', '&Lqueue') + made('CreateCommandAllocator', 0, '&Liid', '&Lalloc') + made('CreateCommandList', 0, 0, 'Lalloc', 0, '&Liid', '&Llist') + made('CreateFence', 0, 0, '&Liid', '&Lfence')
for h, d, o in ((2, 'Lbufdesc', 'Lup'), (3, 'Lbufdesc', 'Lback'), (1, 'Ltexdesc', 'Ltex'), (1, 'Ltexdesc', 'Lfrom')): CODE += made('CreateCommittedResource', f'&Lheap{h}', 0, f'&{d}', 0, 0, '&Liid', f'&{o}')
CODE += call('ID3D12Resource', 'Map', 'Lup', 0, 0, '&Lupp') + call('ID3D12Resource', 'Map', 'Lback', 0, 0, '&Lbackp') + ' mov Lupp(%rip), %rdi\n lea Lverts(%rip), %rsi\n mov $20, %ecx\n cld\n rep movsl\n'
CODE += made('CreateDescriptorHeap', '&Lhdesc', '&Liid', '&Lheap') + call('ID3D12DescriptorHeap', 'GetCPUDescriptorHandleForHeapStart', 'Lheap', '&Lhandle')
CODE += made('CreateDescriptorHeap', '&Lvdesc', '&Liid', '&Lviews') + call('ID3D12DescriptorHeap', 'GetCPUDescriptorHandleForHeapStart', 'Lviews', '&Lslot') + call('ID3D12DescriptorHeap', 'GetGPUDescriptorHandleForHeapStart', 'Lviews', '&Ltable')
CODE += made('GetDescriptorHandleIncrementSize', 0) + ' mov %eax, %eax\n add %rax, %rax\n add %rax, Lslot(%rip)\n' + made('CreateShaderResourceView', 'Lfrom', 0, 'Lslot')
CODE += made('CreateRenderTargetView', 'Lfrom', 0, 'Lhandle') + lst('ClearRenderTargetView', 'Lhandle', '&Lclear', 0, 0) + made('CreateRenderTargetView', 'Ltex', 0, 'Lhandle')
CODE += made('CreateRootSignature', 0, '&Lrts', len(RTS), '&Liid', '&Lrs') + put('Llayout', 'Lpos') + put('Llayout+32', 'Luv') + put('Lpsd+552', 'Llayout') + put('Lpsd+8', 'Lvs') + put('Lpsd+24', 'Lps')
CODE += f' movl ${len(SHADERS["vs"])}, Lpsd+16(%rip)\n movl ${len(SHADERS["ps"])}, Lpsd+32(%rip)\n mov Lrs(%rip), %rax\n mov %rax, Lpsd(%rip)\n' + made('CreateGraphicsPipelineState', '&Lpsd', '&Liid', '&Lpso')
CODE += call('ID3D12Resource', 'GetGPUVirtualAddress', 'Lup') + ' mov %rax, Lview(%rip)\n' + lst('SetDescriptorHeaps', 1, '&Lviews')
CODE += lst('SetGraphicsRootSignature', 'Lrs') + lst('SetPipelineState', 'Lpso') + lst('OMSetRenderTargets', 1, '&Lhandle', 0, 0) + lst('RSSetViewports', 1, '&Lviewport') + lst('RSSetScissorRects', 1, '&Lscissor')
CODE += lst('IASetPrimitiveTopology', 4) + lst('IASetVertexBuffers', 0, 1, '&Lview') + ' addq $64, Lview(%rip)\n' + lst('SetGraphicsRoot32BitConstant', 0, 7, 0) + lst('SetGraphicsRootConstantBufferView', 1, 'Lview') + lst('SetGraphicsRootDescriptorTable', 2, 'Ltable') + lst('DrawInstanced', 3, 1, 0, 0)
CODE += place('Ldst', **buf('Lback', 0, RGBA16F)).replace('$256', '$512') + place('Lsrc', **sub('Ltex')) + lst('CopyTextureRegion', '&Ldst', 0, 0, 0, '&Lsrc', 0)
CODE += lst('Close') + call('ID3D12CommandQueue', 'ExecuteCommandLists', 'Lqueue', 1, '&Llist') + call('ID3D12CommandQueue', 'Signal', 'Lqueue', 'Lfence', 1)
CODE += '1: mov $1, %ecx\n call *LiSleep(%rip)\n' + call('ID3D12Fence', 'GetCompletedValue', 'Lfence') + ''' cmp $1, %rax\n jb 1b
 mov Lbackp(%rip), %rdx\n mov $2, %ebx\n mov $0x3c003c0038003c00, %rax\n cmp %rax, 16640(%rdx)\n jne Lend\n mov $42, %ebx
Lend: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3
'''
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); learn = w + '/learn'; subprocess.run(['rm', '-rf', learn], check=True); os.makedirs(learn); os.environ['W64_LEARN_DIR'] = learn
    what = 'shaders of model 5.1 draw'; print('(first run: without the shader tool)'); fibers.run(w, 'model5', fibers.program(CODE, data, IMPORTS), what)
    app = w + '/model5.out/model5.app/Contents'; os.makedirs(app + '/Helpers', exist_ok=True); tool = app + '/Helpers/dxshader'
    open(tool, 'w').write(f'#!/bin/sh\nexec "{sys.executable}" -I -B "{fibers.HERE}/tools/dxone.py" "$@"\n'); os.chmod(tool, 0o755)
    r = subprocess.run([app + '/MacOS/model5'], env={**os.environ, 'W64_NOALERT': '1'}, capture_output=True, text=True, timeout=60)
    print('ok  ' if r.returncode == 42 else 'FAIL', f'model5: {what} (exit {r.returncode})', '' if r.returncode == 42 else (r.stdout + r.stderr)[-900:]); sys.exit(r.returncode != 42)
