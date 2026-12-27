#!/usr/bin/env python3
"""hiddenwin.py <work folder>: a window made hidden on a second thread, given its Direct3D 11 swap chain there and shown
after, as UNCHARTED does (arm64). Its frames have to reach the window: the runtime says on which Mac view it put them.
The program ends with 42, or with 1 when it got no swap chain. Shows a small window for half a second."""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
CODE = '''
 sub $56, %rsp
 xor %ecx, %ecx\n xor %edx, %edx\n lea Lthread(%rip), %r8\n xor %r9d, %r9d\n mov %r9, 32(%rsp)\n mov %r9, 40(%rsp)\n call *LiCreateThread(%rip)
 mov %rax, %rcx\n mov $-1, %edx\n call *LiWaitForSingleObject(%rip)
 mov Lcode(%rip), %ecx\n call *LiExitProcess(%rip)\n int3
 .p2align 4
Lthread: sub $104, %rsp
 mov LiDefWindowProcA(%rip), %rax\n mov %rax, Lclass+8(%rip)\n lea Lname(%rip), %rax\n mov %rax, Lclass+64(%rip)
 lea Lclass(%rip), %rcx\n call *LiRegisterClassA(%rip)
 xor %ecx, %ecx\n lea Lname(%rip), %rdx\n mov %rdx, %r8\n mov $0x80000000, %r9d
 movq $100, 32(%rsp)\n movq $100, 40(%rsp)\n movq $320, 48(%rsp)\n movq $200, 56(%rsp)
 movq $0, 64(%rsp)\n movq $0, 72(%rsp)\n movq $0, 80(%rsp)\n movq $0, 88(%rsp)\n call *LiCreateWindowExA(%rip)
 mov %rax, Lwin(%rip)\n mov %rax, Ldesc+48(%rip)
 xor %ecx, %ecx\n mov $1, %edx\n xor %r8d, %r8d\n xor %r9d, %r9d
 mov %r9, 32(%rsp)\n mov %r9, 40(%rsp)\n movq $7, 48(%rsp)\n lea Ldesc(%rip), %rax\n mov %rax, 56(%rsp)
 lea Lswap(%rip), %rax\n mov %rax, 64(%rsp)\n lea Ldev(%rip), %rax\n mov %rax, 72(%rsp)\n mov %r9, 80(%rsp)\n lea Lctx(%rip), %rax\n mov %rax, 88(%rsp)
 call *LiD3D11CreateDeviceAndSwapChain(%rip)\n test %eax, %eax\n jne 1f
 mov Lwin(%rip), %rcx\n mov $5, %edx\n call *LiShowWindow(%rip)
 mov $500, %ecx\n call *LiSleep(%rip)
 movl $42, Lcode(%rip)
1: xor %eax, %eax\n add $104, %rsp\n ret
'''
DATA = 'Lcode: .long 1, 0\nLwin: .quad 0\nLswap: .quad 0\nLdev: .quad 0\nLctx: .quad 0\nLdesc: .long 320, 200, 60, 1, 28, 0, 0, 1, 0, 0x20, 1, 0\n .quad 0\n .long 1, 0, 0, 0\nLclass: .zero 72\nLname: .asciz "hidden first"\n'
IMPORTS = {'KERNEL32.dll': ['ExitProcess', 'CreateThread', 'WaitForSingleObject', 'Sleep'], 'USER32.dll': ['RegisterClassA', 'CreateWindowExA', 'ShowWindow', 'DefWindowProcA'], 'd3d11.dll': ['D3D11CreateDeviceAndSwapChain']}
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); what = 'frames reach a window made hidden'
    if not fibers.run(w, 'hiddenwin', fibers.program(CODE, DATA, IMPORTS), 'a swap chain for a hidden window'): sys.exit(1)
    r = subprocess.run([w + '/hiddenwin.out/hiddenwin.app/Contents/MacOS/hiddenwin'], env={**os.environ, 'W64_NOALERT': '1'}, capture_output=True, text=True, timeout=60)
    ok = r.returncode == 42 and 'swap chain layer on W64View 320x200' in r.stderr
    print('ok  ' if ok else 'FAIL', f'hiddenwin: {what} (exit {r.returncode})', '' if ok else r.stderr[-500:]); sys.exit(not ok)
