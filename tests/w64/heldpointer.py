#!/usr/bin/env python3
"""heldpointer.py <work folder>: a window that keeps the pointer in it (ClipCursor) and turns its view by how far the
pointer goes from the middle, where it puts it back each time, as UNCHARTED does (arm64). The test posts the mouse's
motion itself: it says the program is the active one and keeps the Mac's own pointer out of it. The program ends with
42; 1: no motion was seen, 2: the pointer is not where it was put, 3: a motion of the wrong length, 4: the pointer left
the rectangle, 5: WM_MOUSEMOVE tells another place than GetCursorPos. Shows a small window for a second or two."""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
POST = r'''
#import <Cocoa/Cocoa.h>
#include <objc/runtime.h>
static CGError warp(CGPoint p) { (void)p; return 0; }
static CGError tie(boolean_t on) { (void)on; return 0; }
__attribute__((used, section("__DATA,__interpose"))) static const struct { const void *a, *b; } ip[] = {{(void *)warp, (void *)CGWarpMouseCursorPosition}, {(void *)tie, (void *)CGAssociateMouseAndMouseCursorPosition}};
static BOOL yes(id s, SEL c) { (void)s; (void)c; return YES; }
__attribute__((constructor)) static void go(void) {
    method_setImplementation(class_getInstanceMethod([NSApplication class], @selector(isActive)), (IMP)yes);
    dispatch_source_t t = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, dispatch_get_main_queue()); dispatch_source_set_timer(t, dispatch_time(0, 500000000), 200000000, 0); static dispatch_source_t keep; keep = t;
    dispatch_source_set_event_handler(t, ^{ static int n; CGEventRef e = CGEventCreateMouseEvent(NULL, kCGEventMouseMoved, CGPointMake(200, 200), 0); int far = n++ >= 5;
        CGEventSetIntegerValueField(e, kCGMouseEventDeltaX, far ? 5000 : 30); CGEventSetIntegerValueField(e, kCGMouseEventDeltaY, far ? 5000 : -20); [NSApp postEvent:[NSEvent eventWithCGEvent:e] atStart:NO]; CFRelease(e); });
    dispatch_resume(t); }
'''
# the window's client area is 320x200 at 100,100 of the screen; its middle 260,200
PUT = ' mov $260, %ecx\n mov $200, %edx\n call *LiSetCursorPos(%rip)\n'
AT = ' lea Lpt(%rip), %rcx\n call *LiGetCursorPos(%rip)\n'
PUMP = '''9: lea Lmsg(%rip), %rcx\n xor %edx, %edx\n xor %r8d, %r8d\n xor %r9d, %r9d\n movq $1, 32(%rsp)\n call *LiPeekMessageA(%rip)\n test %eax, %eax\n je 8f
 cmpl $0x200, Lmsg+8(%rip)\n jne 6f\n mov Lmsg+24(%rip), %rax\n mov %rax, Lmove(%rip)\n6: lea Lmsg(%rip), %rcx\n call *LiDispatchMessageA(%rip)\n jmp 9b\n8:
'''
CODE = '''
 push %rbx\n push %rsi\n sub $104, %rsp
 mov LiDefWindowProcA(%rip), %rax\n mov %rax, Lclass+8(%rip)\n lea Lname(%rip), %rax\n mov %rax, Lclass+64(%rip)
 lea Lclass(%rip), %rcx\n call *LiRegisterClassA(%rip)
 xor %ecx, %ecx\n lea Lname(%rip), %rdx\n mov %rdx, %r8\n mov $0x90000000, %r9d
 movq $100, 32(%rsp)\n movq $100, 40(%rsp)\n movq $320, 48(%rsp)\n movq $200, 56(%rsp)
 movq $0, 64(%rsp)\n movq $0, 72(%rsp)\n movq $0, 80(%rsp)\n movq $0, 88(%rsp)\n call *LiCreateWindowExA(%rip)
 lea Lrect(%rip), %rcx\n call *LiClipCursor(%rip)\n mov $300, %ecx\n call *LiSleep(%rip)
''' + PUT + '''
 mov $400, %ebx\n mov $3, %esi
1: mov $5, %ecx\n call *LiSleep(%rip)\n''' + PUMP + AT + ''' mov $1, %ecx\n dec %ebx\n je 7f
 mov Lpt(%rip), %eax\n mov Lpt+4(%rip), %edx\n cmp $260, %eax\n jne 2f\n cmp $200, %edx\n je 1b
2: mov $3, %ecx\n cmp $290, %eax\n jne 7f\n cmp $180, %edx\n jne 7f
 mov $20, %ecx\n call *LiSleep(%rip)\n''' + PUMP + ''' mov $5, %ecx\n cmpw $190, Lmove(%rip)\n jne 7f\n cmpw $80, Lmove+2(%rip)\n jne 7f
''' + PUT + AT + ''' mov $2, %ecx\n cmpl $260, Lpt(%rip)\n jne 7f\n cmpl $200, Lpt+4(%rip)\n jne 7f
 dec %esi\n jne 1b
 mov $1500, %ecx\n call *LiSleep(%rip)\n''' + PUMP + AT + ''' mov $4, %ecx\n cmpl $419, Lpt(%rip)\n jne 7f\n cmpl $299, Lpt+4(%rip)\n jne 7f
 mov $42, %ecx
7: call *LiExitProcess(%rip)\n int3
'''
DATA = 'Lpt: .quad 0\nLmove: .quad 0\nLrect: .long 100, 100, 420, 300\nLmsg: .zero 48\nLclass: .zero 72\nLname: .asciz "held pointer"\n'
IMPORTS = {'KERNEL32.dll': ['ExitProcess', 'Sleep'], 'USER32.dll': ['RegisterClassA', 'CreateWindowExA', 'DefWindowProcA', 'PeekMessageA', 'DispatchMessageA', 'ClipCursor', 'SetCursorPos', 'GetCursorPos']}
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); os.makedirs(w, exist_ok=True); open(w + '/post.m', 'w').write(POST)
    subprocess.run(['clang', '-arch', 'arm64', '-dynamiclib', '-w', w + '/post.m', '-framework', 'Cocoa', '-o', w + '/post.dylib'], check=True)
    real = subprocess.run
    def run(a, **k):   # the library goes into the converted program only, not into the tools that make it
        if a[0].endswith('MacOS/heldpointer'): k['env'] = {**k['env'], 'DYLD_INSERT_LIBRARIES': w + '/post.dylib'}
        return real(a, **k)
    fibers.subprocess.run = run
    sys.exit(not fibers.run(w, 'heldpointer', fibers.program(CODE, DATA, IMPORTS), 'the pointer a program holds moves with the mouse'))
