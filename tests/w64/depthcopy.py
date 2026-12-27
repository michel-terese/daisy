#!/usr/bin/env python3
"""depthcopy.py <work folder>: Direct3D 12 copies between the planes of a depth and stencil texture and plain textures
(arm64). An R32_FLOAT texture goes into the depth plane and an R8_UINT one into the stencil plane, then both planes come
back out through two other plain textures. The program ends with 42; 1: Direct3D 12 did not start, 2: the depth differs,
3: the stencil differs."""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
VT = open(fibers.HERE + '/w64/d3d11_vtbl.h').read()
def method(face, name):
    """a method's place in its interface's table"""
    return re.findall(r'"(\w+)"', re.search(r'\{"%s", \(const char \*const\[\]\)\{(.*?)\}' % face, VT).group(1)).index(name)
def call(face, name, obj, *args):
    """a method call: an argument is a number, the value at a label, or (&) its address"""
    out = ''
    for k, a in enumerate(args, 1):
        r = ('', '%rdx', '%r8', '%r9')[k] if k < 4 else '%rax'
        out += f' lea {a[1:]}(%rip), {r}\n' if str(a)[0] == '&' else f' mov {a}(%rip), {r}\n' if str(a)[0] == 'L' else f' mov ${a}, {r}\n'
        if k >= 4: out += f' mov %rax, {8 * k}(%rsp)\n'
    return out + f' mov {obj}(%rip), %rcx\n mov (%rcx), %rax\n call *{8 * method(face, name)}(%rax)\n'
IMPORTS = {'KERNEL32.dll': ['ExitProcess', 'Sleep'], 'd3d12.dll': ['D3D12CreateDevice']}
D32S8, R32F, R8U = 19, 41, 62
TEX = {'Ldepth': (D32S8, 2), 'Lr32a': (R32F, 0), 'Lr32b': (R32F, 0), 'Lr8a': (R8U, 0), 'Lr8b': (R8U, 0)}   # 64 x 64: format, flags
data = 'Ldev: .quad 0\nLqueue: .quad 0\nLalloc: .quad 0\nLlist: .quad 0\nLfence: .quad 0\nLup: .quad 0\nLback: .quad 0\nLupp: .quad 0\nLbackp: .quad 0\nLiid: .zero 16\nLqdesc: .zero 16\nLscale: .float 0.0001220703125\n'
data += ''.join(f'Lheap{h}: .long {h}, 0, 0, 1, 1\n' for h in (1, 2, 3))
data += 'Lbufdesc: .long 1, 0\n .quad 0, 32768\n .long 1\n .short 1, 1\n .long 0, 1, 0, 1, 0, 0\n'
for n, (f, fl) in TEX.items(): data += f'{n}: .quad 0\n{n}desc: .long 3, 0\n .quad 0, 64\n .long 64\n .short 1, 1\n .long {f}, 1, 0, 0, {fl}, 0\n'
data += 'Ldst: .zero 48\nLsrc: .zero 48\n'
def place(at, res, sub=None, off=0, fmt=0):
    """fill a D3D12_TEXTURE_COPY_LOCATION: a subresource, or 64 x 64 texels in a buffer, 256 bytes a row"""
    v = [(8, 0), (16, sub)] if sub is not None else [(8, 1), (16, off), (20, 0), (24, fmt), (28, 64), (32, 64), (36, 1), (40, 256)]
    return f' mov {res}(%rip), %rax\n mov %rax, {at}(%rip)\n' + ''.join(f' movl ${x}, {at}+{o}(%rip)\n' for o, x in v)
def copy(dst, src): return place('Ldst', **dst) + place('Lsrc', **src) + call('ID3D12GraphicsCommandList', 'CopyTextureRegion', 'Llist', '&Ldst', 0, 0, 0, '&Lsrc', 0)
def sub(r, s=0): return {'res': r, 'sub': s}
def buf(r, off, fmt): return {'res': r, 'off': off, 'fmt': fmt}
D = 'ID3D12Device'
CODE = ' push %rbx\n sub $112, %rsp\n xor %ecx, %ecx\n mov $0xb000, %edx\n lea Liid(%rip), %r8\n lea Ldev(%rip), %r9\n call *LiD3D12CreateDevice(%rip)\n mov $1, %ebx\n test %eax, %eax\n jne Lend\n'
CODE += call(D, 'CreateCommandQueue', 'Ldev', '&Lqdesc', '&Liid', '&Lqueue') + call(D, 'CreateCommandAllocator', 'Ldev', 0, '&Liid', '&Lalloc')
CODE += call(D, 'CreateCommandList', 'Ldev', 0, 0, 'Lalloc', 0, '&Liid', '&Llist') + call(D, 'CreateFence', 'Ldev', 0, 0, '&Liid', '&Lfence')
CODE += call(D, 'CreateCommittedResource', 'Ldev', '&Lheap2', 0, '&Lbufdesc', 0, 0, '&Liid', '&Lup') + call(D, 'CreateCommittedResource', 'Ldev', '&Lheap3', 0, '&Lbufdesc', 0, 0, '&Liid', '&Lback')
for n in TEX: CODE += call(D, 'CreateCommittedResource', 'Ldev', '&Lheap1', 0, f'&{n}desc', 0, 0, '&Liid', f'&{n}')
CODE += call('ID3D12Resource', 'Map', 'Lup', 0, 0, '&Lupp') + call('ID3D12Resource', 'Map', 'Lback', 0, 0, '&Lbackp')
CODE += '''
 mov Lupp(%rip), %rdx\n xor %ecx, %ecx
1: cvtsi2ss %ecx, %xmm0\n mulss Lscale(%rip), %xmm0\n movss %xmm0, (%rdx,%rcx,4)\n inc %ecx\n cmp $4096, %ecx\n jne 1b
 xor %ecx, %ecx
1: imul $7, %ecx, %eax\n shr $3, %eax\n mov %al, 16384(%rdx,%rcx)\n inc %ecx\n cmp $16384, %ecx\n jne 1b
'''
CODE += copy(sub('Lr32a'), buf('Lup', 0, R32F)) + copy(sub('Lr8a'), buf('Lup', 16384, R8U))
CODE += copy(sub('Ldepth', 0), sub('Lr32a')) + copy(sub('Ldepth', 1), sub('Lr8a'))
CODE += copy(sub('Lr32b'), sub('Ldepth', 0)) + copy(sub('Lr8b'), sub('Ldepth', 1))
CODE += copy(buf('Lback', 0, R32F), sub('Lr32b')) + copy(buf('Lback', 16384, R8U), sub('Lr8b'))
CODE += call('ID3D12GraphicsCommandList', 'Close', 'Llist') + call('ID3D12CommandQueue', 'ExecuteCommandLists', 'Lqueue', 1, '&Llist') + call('ID3D12CommandQueue', 'Signal', 'Lqueue', 'Lfence', 1)
CODE += '1: mov $1, %ecx\n call *LiSleep(%rip)\n' + call('ID3D12Fence', 'GetCompletedValue', 'Lfence') + ''' cmp $1, %rax\n jb 1b
 mov Lupp(%rip), %rdx\n mov Lbackp(%rip), %r8\n xor %ecx, %ecx\n mov $2, %ebx
1: mov (%rdx,%rcx,4), %eax\n cmp (%r8,%rcx,4), %eax\n jne Lend\n inc %ecx\n cmp $4096, %ecx\n jne 1b
 xor %ecx, %ecx\n mov $3, %ebx
1: mov 16384(%rdx,%rcx), %al\n cmp 16384(%r8,%rcx), %al\n jne Lend\n inc %ecx\n test $64, %cl\n je 1b\n add $192, %ecx\n cmp $16384, %ecx\n jb 1b
 mov $42, %ebx
Lend: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3
'''
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    sys.exit(not fibers.run(os.path.abspath(sys.argv[1]), 'depthcopy', fibers.program(CODE, data, IMPORTS), 'depth and stencil planes copy to and from plain textures'))
