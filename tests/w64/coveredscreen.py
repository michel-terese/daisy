#!/usr/bin/env python3
"""coveredscreen.py <work folder>: a window without a title bar as large as the screen, as UNCHARTED plays in (arm64).
Windows' taskbar goes behind such a window; the Mac's menu bar and Dock have to go away, and to come back when the
window gets smaller. A small library put in the program reads what the Mac was asked. Covers the screen for a second."""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
CODE = '''
 sub $104, %rsp
 mov LiDefWindowProcA(%rip), %rax\\n mov %rax, Lclass+8(%rip)\\n lea Lname(%rip), %rax\\n mov %rax, Lclass+64(%rip)
 lea Lclass(%rip), %rcx\\n call *LiRegisterClassA(%rip)
 xor %ecx, %ecx\\n call *LiGetSystemMetrics(%rip)\\n mov %eax, %ebx
 mov $1, %ecx\\n call *LiGetSystemMetrics(%rip)\\n mov %eax, %esi
 xor %ecx, %ecx\\n lea Lname(%rip), %rdx\\n mov %rdx, %r8\\n mov $0x90000000, %r9d
 movq $0, 32(%rsp)\\n movq $0, 40(%rsp)\\n mov %rbx, 48(%rsp)\\n mov %rsi, 56(%rsp)
 movq $0, 64(%rsp)\\n movq $0, 72(%rsp)\\n movq $0, 80(%rsp)\\n movq $0, 88(%rsp)\\n call *LiCreateWindowExA(%rip)
 mov %rax, %rdi\\n mov $1000, %ecx\\n call Lwait
 mov %rdi, %rcx\\n mov $100, %edx\\n mov $100, %r8d\\n mov $320, %r9d\\n movq $200, 32(%rsp)\\n movq $1, 40(%rsp)\\n call *LiMoveWindow(%rip)
 mov $1000, %ecx\\n call Lwait
 mov $42, %ecx\\n call *LiExitProcess(%rip)\\n int3
Lwait: push %rbp\\n sub $112, %rsp\\n mov %ecx, %ebp\\n call *LiGetTickCount(%rip)\\n add %eax, %ebp
1: lea 48(%rsp), %rcx\\n xor %edx, %edx\\n xor %r8d, %r8d\\n xor %r9d, %r9d\\n movq $1, 32(%rsp)\\n call *LiPeekMessageA(%rip)
 mov $5, %ecx\\n call *LiSleep(%rip)\\n call *LiGetTickCount(%rip)\\n cmp %ebp, %eax\\n jb 1b
 add $112, %rsp\\n pop %rbp\\n ret
'''.replace('\\n', '\n')
DATA = 'Lclass: .zero 72\nLname: .asciz "covers"\n'
IMPORTS = {'KERNEL32.dll': ['ExitProcess', 'Sleep', 'GetTickCount'], 'USER32.dll': ['RegisterClassA', 'CreateWindowExA', 'DefWindowProcA', 'GetSystemMetrics', 'MoveWindow', 'PeekMessageA']}
LOOK = '''#import <Cocoa/Cocoa.h>
__attribute__((constructor)) static void go(void) { for (int i = 0; i < 2; i++) dispatch_after(dispatch_time(0, (7 + 9 * i) * 100000000ll), dispatch_get_main_queue(), ^{ fprintf(stderr, "options %lu\\n", (unsigned long)NSApp.presentationOptions); }); }
'''
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); open(w + '/look.m', 'w').write(LOOK)
    subprocess.run(['clang', '-arch', 'arm64', '-dynamiclib', '-w', '-framework', 'Cocoa', '-o', w + '/look.dylib', w + '/look.m'], check=True)
    if not fibers.run(w, 'coveredscreen', fibers.program(CODE, DATA, IMPORTS), 'a window over the whole screen'): sys.exit(1)
    r = subprocess.run([w + '/coveredscreen.out/coveredscreen.app/Contents/MacOS/coveredscreen'], env={**os.environ, 'W64_NOALERT': '1', 'DYLD_INSERT_LIBRARIES': w + '/look.dylib'}, capture_output=True, text=True, timeout=60)
    p = [int(l.split()[1]) for l in r.stderr.splitlines() if l.startswith('options ')]; ok = r.returncode == 42 and p == [10, 0]   # HideDock 2 and HideMenuBar 8
    print('ok  ' if ok else 'FAIL', f'coveredscreen: no menu bar over a window that covers the screen (exit {r.returncode}, {p})', '' if ok else r.stderr[-500:]); sys.exit(not ok)
