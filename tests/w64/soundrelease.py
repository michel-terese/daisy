#!/usr/bin/env python3
"""soundrelease.py <work folder>: a program that plays a stream for a moment, stops it, releases it and opens the next one
at once (arm64). On the Mac, to end an audio queue now and then takes seconds; here it always takes 2 s. The program must
not wait for it: Release has to be back, and the next stream playing, in less than 1 s. The queue has to be ended all the
same. The program ends with 42, or with the number of the call that failed (30: the release took too long)."""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers, spatialsound
from spatialsound import P, call, guid
LOOK = r'''
#include <AudioToolbox/AudioToolbox.h>
#include <stdio.h>
#include <unistd.h>
static OSStatus end(AudioQueueRef q, Boolean now) { sleep(2); OSStatus e = AudioQueueDispose(q, now); fprintf(stderr, "look: ended %d\n", (int)e); return e; }
__attribute__((used, section("__DATA,__interpose"))) static const struct { const void *a, *b; } ip[] = {{(void *)end, (void *)AudioQueueDispose}};
'''
def stream(l): return call('Ldev', 3, P('rdx', 'Liclient'), 'mov $23, %r8d', 'xor %r9d, %r9d', P('rax', l), 'mov %rax, 32(%rsp)') \
    + call(l, 3, 'xor %edx, %edx', 'xor %r8d, %r8d', 'mov $400000, %r9d', 'movq $0, 32(%rsp)', P('rax', 'Lfmt'), 'mov %rax, 40(%rsp)', 'movq $0, 48(%rsp)') + call(l, 10)
CODE = ''' push %rbx\n push %rsi\n push %rdi\n sub $96, %rsp
 xor %ecx, %ecx\n xor %edx, %edx\n call *LiCoInitializeEx(%rip)
 lea Lclsid(%rip), %rcx\n xor %edx, %edx\n mov $23, %r8d\n lea Lienum(%rip), %r9\n lea Lenum(%rip), %rax\n mov %rax, 32(%rsp)\n call *LiCoCreateInstance(%rip)\n mov $29, %ebx\n test %eax, %eax\n js 9f
''' + call('Lenum', 4, 'xor %edx, %edx', 'xor %r8d, %r8d', P('r9', 'Ldev')) + stream('Lfirst') + ' mov $100, %ecx\n call *LiSleep(%rip)\n call *LiGetTickCount64(%rip)\n mov %rax, %rsi\n' \
    + call('Lfirst', 11) + call('Lfirst', 12) + call('Lfirst', 2) + ' mov $28, %ebx\n test %eax, %eax\n jne 9f\n' + stream('Lnext') \
    + ''' call *LiGetTickCount64(%rip)\n sub %rsi, %rax\n mov $30, %ebx\n cmp $1000, %rax\n jae 9f
 mov $2500, %ecx\n call *LiSleep(%rip)\n mov $42, %ebx
9: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n'''
DATA = 'Lclsid: ' + guid('bcde0395-e52f-467c-8e3d-c4579291692e') + 'Lienum: ' + guid('a95664d2-9614-4f35-a746-de8db63617e6') + 'Liclient: ' + guid('1cb9ad4c-dbfa-4c32-b178-c2f568a703b2') \
    + ''.join(f'{l}: .quad 0\n' for l in 'Lenum Ldev Lfirst Lnext'.split()) + 'Lfmt: .short 3, 2\n.long 48000, 384000\n.short 8, 32, 0, 0, 0\n'
IMPORTS = {'KERNEL32.dll': ['ExitProcess', 'GetTickCount64', 'Sleep'], 'ole32.dll': ['CoInitializeEx', 'CoCreateInstance']}
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); os.makedirs(w, exist_ok=True); open(w + '/look.c', 'w').write(LOOK)
    subprocess.run(['clang', '-arch', 'arm64', '-dynamiclib', '-w', w + '/look.c', '-framework', 'AudioToolbox', '-o', w + '/look.dylib'], check=True)
    real, err = subprocess.run, []
    def run(a, **k):   # the library goes into the converted program only
        mine = a[0].endswith('MacOS/soundrelease'); r = real(a, **({**k, 'env': {**k['env'], 'DYLD_INSERT_LIBRARIES': w + '/look.dylib'}} if mine else k)); err.extend(r.stderr.splitlines() if mine else []); return r
    fibers.subprocess.run = run
    if not fibers.run(w, 'soundrelease', fibers.program(CODE, DATA, IMPORTS), 'a stream is released at once'): sys.exit(1)
    ok = [l for l in err if l.startswith('look:')] == ['look: ended 0']
    print('ok  ' if ok else 'FAIL', 'soundrelease: its queue is ended all the same', '' if ok else err[-3:]); sys.exit(not ok)
