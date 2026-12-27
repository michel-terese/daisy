#!/usr/bin/env python3
"""stencilread11.py <work folder>: a Direct3D 11 compute shader reads the stencil of a depth texture (arm64), which Direct3D
puts in the green channel and Metal in the red one. The stencil is cleared to 0xa5 and one texel, read through a view of
format X32_TYPELESS_G8X24_UINT, goes into a buffer. The shader is METAL below, under the name the program's stand-in for it
asks for, bound as the shader tool describes one; the tool itself is not needed, only its place in the app. The program ends
with 42; 1: Direct3D 11 did not start, 2: the texel is not 0, 0xa5, 0, 1."""
import json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
from depthcopy import call
from stencilread import byt, fnv
CS = b'the same shader for Direct3D 11.'; NAME = f'cs_{fnv(CS):016x}'
METAL = f"""#include <metal_stdlib>
using namespace metal;
kernel void {NAME}(texture2d<uint> t [[texture(0)]], device uint4 *o [[buffer(0)]]) {{ o[0] = t.read(uint2(3, 3)); }}
"""
def dev(name, *a): return call('ID3D11Device', name, 'Ldev', *a)
def ctx(name, *a): return call('ID3D11DeviceContext', name, 'Lctx', *a)
DATA = ''.join(f'L{n}: .quad 0\n' for n in 'dev ctx level depth dsv srv out uav back cs map map2'.split())
DATA += 'Lone: .float 1\nLdepthdesc: .long 64, 64, 1, 1, 19, 1, 0, 0, 0x48, 0, 0\nLdsvdesc: .long 20, 3, 0, 0, 0, 0\nLsrvdesc: .long 22, 4, 0, 1, 0, 0\nLoutdesc: .long 16, 0, 0x80, 0, 0x40, 16\nLbackdesc: .long 16, 3, 0, 0x20000, 0, 0\n' + f'Lcode: .byte {byt(CS)}\n'
CODE = ' push %rbx\n sub $112, %rsp\n xor %ecx, %ecx\n mov $1, %edx\n xor %r8d, %r8d\n xor %r9d, %r9d\n mov %r9, 32(%rsp)\n mov %r9, 40(%rsp)\n movq $7, 48(%rsp)\n lea Ldev(%rip), %rax\n mov %rax, 56(%rsp)\n lea Llevel(%rip), %rax\n mov %rax, 64(%rsp)\n lea Lctx(%rip), %rax\n mov %rax, 72(%rsp)\n call *LiD3D11CreateDevice(%rip)\n mov $1, %ebx\n test %eax, %eax\n jne Lend\n'
CODE += dev('CreateTexture2D', '&Ldepthdesc', 0, '&Ldepth') + dev('CreateDepthStencilView', 'Ldepth', '&Ldsvdesc', '&Ldsv') + dev('CreateShaderResourceView', 'Ldepth', '&Lsrvdesc', '&Lsrv')
CODE += dev('CreateBuffer', '&Loutdesc', 0, '&Lout') + dev('CreateUnorderedAccessView', 'Lout', 0, '&Luav') + dev('CreateBuffer', '&Lbackdesc', 0, '&Lback') + dev('CreateComputeShader', '&Lcode', len(CS), 0, '&Lcs')
CODE += ' movss Lone(%rip), %xmm3\n' + ctx('ClearDepthStencilView', 'Ldsv', 3, 0, 0xa5) + ctx('CSSetShader', 'Lcs', 0, 0) + ctx('CSSetShaderResources', 0, 1, '&Lsrv') + ctx('CSSetUnorderedAccessViews', 0, 1, '&Luav', 0) + ctx('Dispatch', 1, 1, 1)
CODE += ctx('CopyResource', 'Lback', 'Lout') + ctx('Map', 'Lback', 0, 1, 0, '&Lmap') + '''
 mov Lmap(%rip), %rdx\n mov $2, %ebx\n mov $0xa500000000, %rax\n cmp %rax, (%rdx)\n jne Lend\n mov $0x100000000, %rax\n cmp %rax, 8(%rdx)\n jne Lend\n mov $42, %ebx
Lend: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3
'''
IMPORTS = {'KERNEL32.dll': ['ExitProcess'], 'd3d11.dll': ['D3D11CreateDevice']}
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); learn = w + '/learn11'; os.makedirs(learn, exist_ok=True); os.environ['W64_LEARN_DIR'] = learn
    open(f'{learn}/{NAME}.metal', 'w').write(METAL); json.dump({'cb': [], 'srv': [[0, 0, 'tex']], 'uav': [[0, 0, 'buf', 16]], 'samp': [], 'lens': -1, 'threads': [1, 1, 1], 'tgsm': []}, open(f'{learn}/{NAME}.json', 'w'))
    plain = subprocess.run
    def built(argv, **k):
        """once the app is there, put something where its shader tool goes"""
        r = plain(argv, **k)
        if 'daisy64.py' in ' '.join(argv): h = f'{w}/stencilread11.out/stencilread11.app/Contents/Helpers'; os.makedirs(h, exist_ok=True); open(h + '/dxshader', 'w').write('#!/bin/sh\n'); os.chmod(h + '/dxshader', 0o755)
        return r
    subprocess.run = built
    sys.exit(not fibers.run(w, 'stencilread11', fibers.program(CODE, DATA, IMPORTS), 'a Direct3D 11 shader finds the stencil in green'))
