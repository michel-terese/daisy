#!/usr/bin/env python3
"""spatialsound.py <work folder>: a program that plays by ISpatialAudioClient, as UNCHARTED does (arm64). It writes the
left and the right speaker's sound apart, as static objects, and counts only the frames the stream took: first it asks
each time for more than the stream has room for, then once each time the stream asks. A second stream plays nothing, and the program waits for the events of both at once;
they have to come evenly, 5 times at most less than 6 ms after the last ones. What goes to the Mac's speakers has to be all of it, in order, each on its side and
with no silence in between (a busy Mac may be late once or twice, so three are let through); the test looks at it there and plays silence instead. Then the session of a plain stream (IAudioSessionControl). The
program ends with 42, or with the number of the call that failed."""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
LOOK = r'''
#include <AudioToolbox/AudioToolbox.h>
#include <stdio.h>
#include <string.h>
#include <pthread.h>
/* the left sound counts its frames up, a 1/65536 each from 1/65536 on; the right one is half of it, below 0 */
static OSStatus enqueue(AudioQueueRef q, AudioQueueBufferRef b, UInt32 n, const AudioStreamPacketDescription *d) {
    static pthread_mutex_t m = PTHREAD_MUTEX_INITIALIZER; static long at, lost, side, holes, quiet; static AudioQueueRef mine; pthread_mutex_lock(&m); float *f = b->mAudioData; UInt32 c = b->mAudioDataByteSize / 8, was = at;
    for (UInt32 i = 0; i < c && !mine; i++) if (f[2 * i]) mine = q;
    if (q != mine) c = 0;   /* the other stream is silent */
    for (UInt32 i = 0; i < c; i++) { long l = f[2 * i] * 65536; if (!l) { quiet++; continue; } holes += quiet && at; quiet = 0; if (l != at + 1) lost++; if (f[2 * i + 1] != -f[2 * i] / 2) side++; at = l; }
    if (at / 9600 != was / 9600) fprintf(stderr, "look: %ld frames, %ld gaps, %ld on the wrong side, %ld holes\n", at / 9600 * 9600, lost, side, holes);
    pthread_mutex_unlock(&m); memset(f, 0, b->mAudioDataByteSize); return AudioQueueEnqueueBuffer(q, b, n, d); }
__attribute__((used, section("__DATA,__interpose"))) static const struct { const void *a, *b; } ip[] = {{(void *)enqueue, (void *)AudioQueueEnqueueBuffer}};
'''
N = [0]
def call(obj, slot, *args):
    """a method of an object: the arguments after it are instructions that set rdx, r8, r9 and the stack; a failure ends the program"""
    N[0] += 1; return ''.join(f' {a}\n' for a in args) + f' mov {obj}(%rip), %rcx\n mov (%rcx), %rax\n call *{8 * slot}(%rax)\n mov ${N[0]}, %ebx\n test %eax, %eax\n js 9f\n'
P = lambda reg, l: f'lea {l}(%rip), %{reg}'
CODE = ''' push %rbx\n push %rsi\n push %rdi\n sub $96, %rsp
 xor %ecx, %ecx\n xor %edx, %edx\n call *LiCoInitializeEx(%rip)
 lea Lclsid(%rip), %rcx\n xor %edx, %edx\n mov $23, %r8d\n lea Lienum(%rip), %r9\n lea Lenum(%rip), %rax\n mov %rax, 32(%rsp)\n call *LiCoCreateInstance(%rip)\n mov $30, %ebx\n test %eax, %eax\n js 9f
''' + call('Lenum', 4, 'xor %edx, %edx', 'xor %r8d, %r8d', P('r9', 'Ldev')) \
    + call('Ldev', 3, P('rdx', 'Lispatial'), 'mov $23, %r8d', 'xor %r9d, %r9d', P('rax', 'Lspatial'), 'mov %rax, 32(%rsp)') \
    + call('Lspatial', 4, P('rdx', 'Lmask')) + ' mov $31, %ebx\n cmpl $6, Lmask(%rip)\n jne 9f\n' \
    + ' lea Lfmt(%rip), %rax\n mov %rax, Lparams(%rip)\n lea Lparams(%rip), %rax\n mov %rax, Lvar+16(%rip)\n xor %ecx, %ecx\n xor %edx, %edx\n xor %r8d, %r8d\n xor %r9d, %r9d\n call *LiCreateEventA(%rip)\n mov %rax, Lparams+24(%rip)\n mov %rax, Lboth(%rip)\n' \
    + ' lea Lfmt(%rip), %rax\n mov %rax, Lother2(%rip)\n lea Lother2(%rip), %rax\n mov %rax, Lvar2+16(%rip)\n xor %ecx, %ecx\n xor %edx, %edx\n xor %r8d, %r8d\n xor %r9d, %r9d\n call *LiCreateEventA(%rip)\n mov %rax, Lother2+24(%rip)\n mov %rax, Lboth+8(%rip)\n' \
    + call('Lspatial', 10, P('rdx', 'Lvar'), P('r8', 'Listream'), P('r9', 'Lstream')) \
    + call('Lstream', 10, 'mov $2, %edx', P('r8', 'Lleft')) + call('Lstream', 10, 'mov $4, %edx', P('r8', 'Lright')) \
    + call('Lspatial', 10, P('rdx', 'Lvar2'), P('r8', 'Listream'), P('r9', 'Lother')) + call('Lother', 5) + call('Lstream', 5) + '''
 xor %edi, %edi
1: mov $2, %ecx\n lea Lboth(%rip), %rdx\n mov $1, %r8d\n mov $2000, %r9d\n call *LiWaitForMultipleObjects(%rip)\n mov $32, %ebx\n cmp $2, %eax\n jae 9f\n call *LiGetTickCount64(%rip)\n mov %rax, %rcx\n sub Llast(%rip), %rcx\n mov %rax, Llast(%rip)\n cmp $43200, %edi\n jb 5f\n cmp $6, %rcx\n jae 5f\n incl Lnear(%rip)\n5:\n mov $1, %esi\n mov $3, %eax\n cmp $43200, %edi\n cmovb %eax, %esi
2: ''' + call('Lstream', 8, P('rdx', 'Ldyn'), P('r8', 'Lframes')) + call('Lleft', 3, P('rdx', 'Lpl'), P('r8', 'Lbytes')) + call('Lright', 3, P('rdx', 'Lpr'), P('r8', 'Lbytes')) + '''
 mov Lframes(%rip), %ecx\n mov $33, %ebx\n lea (,%rcx,4), %eax\n cmp Lbytes(%rip), %eax\n jne 9f\n mov Lpl(%rip), %rdx\n mov Lpr(%rip), %r8\n jecxz 4f
3: inc %edi\n cvtsi2ss %edi, %xmm0\n mulss Lstep(%rip), %xmm0\n movss %xmm0, (%rdx)\n mulss Lhalf(%rip), %xmm0\n movss %xmm0, (%r8)\n add $4, %rdx\n add $4, %r8\n dec %ecx\n jne 3b
4: ''' + call('Lstream', 9) + ''' dec %esi\n jne 2b\n cmp $129600, %edi\n jb 1b
''' + call('Lstream', 6) + call('Ldev', 3, P('rdx', 'Liclient'), 'mov $23, %r8d', 'xor %r9d, %r9d', P('rax', 'Lclient'), 'mov %rax, 32(%rsp)') \
    + call('Lclient', 14, P('rdx', 'Lisession'), P('r8', 'Lsession')) + call('Lsession', 3, P('rdx', 'Lstate')) + ' mov $34, %ebx\n cmpl $0, Lstate(%rip)\n jne 9f\n' + call('Lsession', 10, 'xor %edx, %edx') + ' mov $35, %ebx\n cmpl $5, Lnear(%rip)\n ja 9f\n mov $42, %ebx\n9: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3\n'
def guid(s): a = s.split('-'); t = a[3] + a[4]; return f'.long 0x{a[0]}\n.short 0x{a[1]}, 0x{a[2]}\n.byte ' + ', '.join('0x' + t[i:i + 2] for i in range(0, 16, 2)) + '\n'
DATA = 'Lclsid: ' + guid('bcde0395-e52f-467c-8e3d-c4579291692e') + 'Lienum: ' + guid('a95664d2-9614-4f35-a746-de8db63617e6') + 'Lispatial: ' + guid('bbf8e066-aaaa-49be-9a4d-fd2a858ea27f') + 'Listream: ' + guid('bab5f473-b423-477b-85f5-b5a332a04153') \
    + 'Liclient: ' + guid('1cb9ad4c-dbfa-4c32-b178-c2f568a703b2') + 'Lisession: ' + guid('f4b1a599-7266-4319-a8ca-e70acb11e8cd') \
    + ''.join(f'{l}: .quad 0\n' for l in 'Lenum Ldev Lspatial Lstream Lother Lleft Lright Lclient Lsession Lmask Ldyn Lframes Lbytes Lpl Lpr Lstate Llast Lnear'.split()) \
    + 'Lfmt: .short 3, 1\n.long 48000, 192000\n.short 4, 32, 0, 0, 0\nLparams: .quad 0\n.long 6, 0, 0, 3\n.quad 0, 0\nLvar: .quad 65, 40, 0\nLother2: .quad 0\n.long 6, 0, 0, 3\n.quad 0, 0\nLvar2: .quad 65, 40, 0\nLboth: .quad 0, 0\nLstep: .float 1.52587890625e-05\nLhalf: .float -0.5\n'
IMPORTS = {'KERNEL32.dll': ['ExitProcess', 'CreateEventA', 'GetTickCount64', 'WaitForMultipleObjects'], 'ole32.dll': ['CoInitializeEx', 'CoCreateInstance']}
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); os.makedirs(w, exist_ok=True); open(w + '/look.c', 'w').write(LOOK); what = 'the sound of each speaker is played whole, on its side'
    subprocess.run(['clang', '-arch', 'arm64', '-dynamiclib', '-w', w + '/look.c', '-framework', 'AudioToolbox', '-o', w + '/look.dylib'], check=True)
    real, err = subprocess.run, []
    def run(a, **k):   # the library goes into the converted program only
        mine = a[0].endswith('MacOS/spatialsound'); r = real(a, **({**k, 'env': {**k['env'], 'DYLD_INSERT_LIBRARIES': w + '/look.dylib'}} if mine else k)); err.extend(r.stderr.splitlines() if mine else []); return r
    fibers.subprocess.run = run
    if not fibers.run(w, 'spatialsound', fibers.program(CODE, DATA, IMPORTS), 'a stream of static objects, and a session'): sys.exit(1)
    seen = [l for l in err if l.startswith('look:')]; ok = bool(seen) and seen[-1].startswith('look: 124800 frames, 0 gaps, 0 on the wrong side, ') and int(seen[-1].split()[-2]) <= 3
    print('ok  ' if ok else 'FAIL', 'spatialsound: ' + what, '' if ok else seen[-3:] or err[-3:]); sys.exit(not ok)
