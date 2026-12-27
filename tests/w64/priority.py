#!/usr/bin/env python3
"""priority.py <work folder>: the priorities a program gives its threads hold on the Mac (arm64). A program starts three
threads that never stop, gives the second THREAD_PRIORITY_TIME_CRITICAL and the third THREAD_PRIORITY_LOWEST. The test reads
the priorities of the threads at work from inside: they are in that order. Then all go back to normal and are equal. The
program ends with 42, or with the number of a check that failed: 1: a priority was refused; 2: GetThreadPriority does not
say what was asked for; 3: a level Windows does not have was taken."""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
LOOK = r"""
#include <mach/mach.h>
#include <pthread.h>
#include <stdio.h>
#include <unistd.h>
static void *look(void *u) { for (int k = 0; k < 2; k++) { usleep(k ? 1000000 : 700000); thread_act_array_t t; mach_msg_type_number_t n; task_threads(mach_task_self(), &t, &n); fprintf(stderr, "look:");
    for (unsigned i = 0; i < n; i++) { struct thread_extended_info x; mach_msg_type_number_t c = THREAD_EXTENDED_INFO_COUNT; if (!thread_info(t[i], THREAD_EXTENDED_INFO, (thread_info_t)&x, &c) && x.pth_run_state == TH_STATE_RUNNING && t[i] != mach_thread_self() && x.pth_cpu_usage > 300) fprintf(stderr, " %d", x.pth_priority); }
    fprintf(stderr, "\n"); } return 0; }
__attribute__((constructor)) static void go(void) { pthread_t t; pthread_create(&t, 0, look, 0); }
"""
START = ' xor %ecx, %ecx\n xor %edx, %edx\n lea Lspin(%rip), %r8\n xor %r9d, %r9d\n movq $0, 32(%rsp)\n movq $0, 40(%rsp)\n call *LiCreateThread(%rip)\n'
def ask(r, p): return f' mov {r}, %rcx\n mov ${p}, %edx\n call *LiSetThreadPriority(%rip)\n mov $1, %ecx\n test %eax, %eax\n jz 9f\n mov {r}, %rcx\n call *LiGetThreadPriority(%rip)\n mov $2, %ecx\n cmp ${p}, %eax\n jne 9f\n'
NAP = ' mov $1000, %ecx\n call *LiSleep(%rip)\n'
CODE = ' push %rbx\n push %rsi\n sub $56, %rsp\n' + START + START + ' mov %rax, %rbx\n' + START + ' mov %rax, %rsi\n' + ask('%rbx', 15) + ask('%rsi', -2) + \
    ' mov %rbx, %rcx\n mov $5, %edx\n call *LiSetThreadPriority(%rip)\n mov $3, %ecx\n test %eax, %eax\n jnz 9f\n' + NAP + ask('%rbx', 0) + ask('%rsi', 0) + NAP + ' mov $42, %ecx\n9: call *LiExitProcess(%rip)\n int3\nLspin: jmp Lspin\n'
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); os.makedirs(w, exist_ok=True); open(w + '/look.c', 'w').write(LOOK)
    subprocess.run(['clang', '-arch', 'arm64', '-dynamiclib', '-w', w + '/look.c', '-o', w + '/look.dylib'], check=True)
    real, err = subprocess.run, []
    def run(a, **k):   # the library goes into the converted program only
        mine = a[0].endswith('MacOS/priority'); r = real(a, **({**k, 'env': {**k['env'], 'DYLD_INSERT_LIBRARIES': w + '/look.dylib'}} if mine else k)); err.extend(r.stderr.splitlines() if mine else []); return r
    fibers.subprocess.run = run
    ok = fibers.run(w, 'priority', fibers.program(CODE, '', {'KERNEL32.dll': 'CreateThread SetThreadPriority GetThreadPriority Sleep ExitProcess'.split()}), 'a priority is kept')
    seen = [sorted(map(int, l.split()[1:])) for l in err if l.startswith('look:')]; good = len(seen) == 2 and all(len(x) == 3 for x in seen) and seen[0][0] < seen[0][1] < seen[0][2] and len(set(seen[1])) == 1
    print('ok  ' if good else 'FAIL', 'priority: the threads run in the order the program asked for', seen); sys.exit(not (ok and good))
