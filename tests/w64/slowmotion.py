#!/usr/bin/env python3
"""slowmotion.py <work folder>: the slow motion key (W64_SLOW_KEY, W64_SLOW: a percentage) slows the clocks a program reads (arm64).
The program times half a second by the date, which stays the Mac's, three times: before the key, after it, and after it
again. QueryPerformanceCounter, GetTickCount64, timeGetTime and rdtsc have to count half a second, then half of that at
50 %, then half a second again, and the first of them never goes back, also while the key is pressed. It ends with 42, or
with 10 times the measure (1 to 3) and the clock that is wrong (1 to 4; 5: it went back). Without the variables the same key changes nothing. The window says for 2.5 seconds that
slow motion is on; with W64_SLOW_STAYS=1, for as long as it is. A small library put in the program reads that. Shows a small window for five seconds, five times."""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
IMPORTS = {'KERNEL32.dll': 'QueryPerformanceCounter GetTickCount64 GetSystemTimeAsFileTime ExitProcess'.split(), 'WINMM.dll': ['timeGetTime'], 'USER32.dll': ['RegisterClassA', 'CreateWindowExA', 'DefWindowProcA']}
DATA = 'Lqpc: .quad 0\nLlast: .quad 0\nLdate: .quad 0\nLend: .quad 0\nLcount: .quad 0\nLtick: .quad 0\nLtime: .quad 0\nLcycles: .quad 0\nLref: .quad 0\nLclass: .zero 72\nLname: .asciz "slow motion"\n'
def spin(ms):
    """wait by the date, and see that the counter never goes back; the measure's number is in ebx"""
    return f''' lea Ldate(%rip), %rcx\n call *LiGetSystemTimeAsFileTime(%rip)\n mov Ldate(%rip), %rax\n add ${ms * 10000}, %rax\n mov %rax, Lend(%rip)
2: lea Lqpc(%rip), %rcx\n call *LiQueryPerformanceCounter(%rip)\n mov Lqpc(%rip), %rax\n lea 5(%rbx), %ecx\n cmp Llast(%rip), %rax\n jl Lquit\n mov %rax, Llast(%rip)
 lea Ldate(%rip), %rcx\n call *LiGetSystemTimeAsFileTime(%rip)\n mov Ldate(%rip), %rax\n cmp Lend(%rip), %rax\n jl 2b
'''
RDTSC = ' rdtsc\n shl $32, %rdx\n or %rdx, %rax\n'
def between(low, high, clock): return f' lea {clock}(%rbx), %ecx\n cmp ${low}, %rax\n jl Lquit\n cmp ${high}, %rax\n jg Lquit\n'
def measure(n, low, high):
    """the four clocks over 500 ms, in ms; rdtsc, whose unit is the processor's, as a percentage of the first measure"""
    ref = ' mov %rax, Lref(%rip)\n' if n == 1 else ''
    return f' mov ${10 * n}, %ebx\n mov Llast(%rip), %rax\n mov %rax, Lcount(%rip)\n call *LiGetTickCount64(%rip)\n mov %rax, Ltick(%rip)\n call *LitimeGetTime(%rip)\n mov %eax, Ltime(%rip)\n{RDTSC} mov %rax, Lcycles(%rip)\n' + spin(500) + \
        f'{RDTSC} sub Lcycles(%rip), %rax\n{ref} imul $500, %rax, %rax\n xor %edx, %edx\n divq Lref(%rip)\n' + between(low, high, 4) + \
        ' mov Llast(%rip), %rax\n sub Lcount(%rip), %rax\n xor %edx, %edx\n mov $10000, %ecx\n div %rcx\n' + between(low, high, 1) + \
        ' call *LiGetTickCount64(%rip)\n sub Ltick(%rip), %rax\n' + between(low, high, 2) + ' call *LitimeGetTime(%rip)\n sub Ltime(%rip), %eax\n' + between(low, high, 3)
WINDOW = ''' sub $104, %rsp
 mov LiDefWindowProcA(%rip), %rax\n mov %rax, Lclass+8(%rip)\n lea Lname(%rip), %rax\n mov %rax, Lclass+64(%rip)
 lea Lclass(%rip), %rcx\n call *LiRegisterClassA(%rip)
 xor %ecx, %ecx\n lea Lname(%rip), %rdx\n mov %rdx, %r8\n mov $0x90000000, %r9d
 movq $100, 32(%rsp)\n movq $100, 40(%rsp)\n movq $320, 48(%rsp)\n movq $200, 56(%rsp)
 movq $0, 64(%rsp)\n movq $0, 72(%rsp)\n movq $0, 80(%rsp)\n movq $0, 88(%rsp)\n call *LiCreateWindowExA(%rip)
 xor %ebx, %ebx
'''
CODE = WINDOW + spin(1) + measure(1, 470, 560) + spin(1500) + measure(2, 230, 290) + spin(1500) + measure(3, 470, 560) + \
    ' mov $42, %ecx\nLquit: call *LiExitProcess(%rip)\n int3\n'
LOOK = '''#import <Cocoa/Cocoa.h>
#import <QuartzCore/QuartzCore.h>
__attribute__((constructor)) static void go(void) { for (int i = 0; i < 3; i++) dispatch_after(dispatch_time(0, (int[]){10, 25, 43}[i] * 100000000ll), dispatch_get_main_queue(), ^{ const char *s = "nothing";
    for (NSWindow *w in NSApp.windows) for (CALayer *l in w.contentView.layer.sublayers) if ([l.name isEqual:@"slow motion"] && l.opacity > 0) s = [[((CATextLayer *)l.sublayers.firstObject).string string] UTF8String]; fprintf(stderr, "message: %s\\n", s); }); }
'''
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); keys = {'W64_TEST_KEYS': '1500:k100,w1500,k100'}; os.makedirs(w, exist_ok=True)
    os.environ.update(keys, W64_SLOW_KEY='100', W64_SLOW='50')
    if not fibers.run(w, 'slowmotion', fibers.program(CODE, DATA, IMPORTS), 'the key slows every clock of the program, then gives it its time back'): sys.exit(1)
    def alone(**more): return subprocess.run([w + '/slowmotion.out/slowmotion.app/Contents/MacOS/slowmotion'], env={**{k: v for k, v in os.environ.items() if not k.startswith('W64_SLOW')}, 'W64_NOALERT': '1', **more}, capture_output=True, timeout=60).returncode
    none, other = alone(), alone(W64_SLOW_KEY='101', W64_SLOW='50'); ok = none == other == 24
    print('ok  ' if ok else 'FAIL', f'slowmotion: without the option, or with another key, nothing slows (exits {none} and {other})'); 
    if not ok: sys.exit(1)
    open(w + '/look.m', 'w').write(LOOK); subprocess.run(['clang', '-arch', 'arm64', '-dynamiclib', '-framework', 'Cocoa', '-framework', 'QuartzCore', w + '/look.m', '-o', w + '/look.dylib'], check=True)
    def says(**more):
        r = subprocess.run([w + '/slowmotion.out/slowmotion.app/Contents/MacOS/slowmotion'], env={**os.environ, 'W64_NOALERT': '1', 'W64_TEST_KEYS': '1500:k100', 'DYLD_INSERT_LIBRARIES': w + '/look.dylib', **more}, capture_output=True, text=True, timeout=60)
        return [l[9:] for l in r.stderr.splitlines() if l.startswith('message: ')]
    # before the key, one second after it, and later than the message lasts
    on = ('Slow Motion ON', 'Ralenti activé'); a, b = says(), says(W64_SLOW_STAYS='1'); ok = len(a) == len(b) == 3 and a[0] == b[0] == a[2] == 'nothing' and a[1] in on and b[1] == b[2] == a[1]
    print('ok  ' if ok else 'FAIL', f'slowmotion: the message comes and goes, or stays when asked to ({a}, {b})'); sys.exit(not ok)
