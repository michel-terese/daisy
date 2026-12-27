#!/usr/bin/env python3
"""packed.py <work folder>: the lifter's packed instructions (pe2mac/lift_a64.py) as vector operations against the same
instructions written lane by lane, on edge values and random ones: every register has to come out the same, the bits of a
NaN too. Then the time of such instructions in a converted program: a loop of colour conversion like those of video
decoders, and one of floats like those of sound mixers and of games' matrices, each against a loop whose time does not
depend on the lifter."""
import sys; sys.dont_write_bytecode = True
import os, platform, subprocess
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(1, os.path.dirname(os.path.abspath(__file__)))
import fibers
from pe2mac import lift_a64 as L
TWO = '''paddb paddw paddd paddq psubb psubw psubd psubq paddusb paddusw psubusb psubusw paddsb paddsw psubsb psubsw pavgb pavgw
pminub pmaxub pminsw pmaxsw pminsb pmaxsb pminuw pmaxuw pminsd pmaxsd pminud pmaxud pcmpeqb pcmpeqw pcmpeqd pcmpeqq pcmpgtb pcmpgtw pcmpgtd pcmpgtq
pmullw pmulhw pmulhuw pmulld pmuludq pmaddwd andps andnps orps xorps pand pandn por pxor packuswb packsswb packssdw packusdw
punpcklbw punpckhbw punpcklwd punpckhwd punpckldq punpckhdq punpcklqdq punpckhqdq unpcklps unpckhps unpcklpd unpckhpd'''.split()
TWO += [n + t for n in 'add sub mul div min max sqrt hadd hsub addsub'.split() + ['cmp' + p for p in L.AVX_PRED] for t in ('ps', 'pd')] + ['cvtdq2ps']
SHIFT = 'psllw pslld psllq psrlw psrld psrlq psraw psrad'.split(); SHUF = 'shufps shufpd pshufd pshuflw pshufhw'.split()
FORMS = [(m, 1) for m in TWO] + [(m, 0) for m in TWO] + [(m, 1) for m in SHIFT] + [(m, n) for m in SHIFT for n in ('0', '1', '7', '15', '16', '31', '32', '63', '64', '255')]
FORMS += [(m, n) for m in ('pslldq', 'psrldq') for n in ('0', '1', '2', '8', '15', '16', '200')] + [(m, 1, n) for m in SHUF for n in (0, 0x1b, 0xe4, 0x4e, 0xb1, 0xff)]
class R:   # an operand: a register, or a number
    def __init__(s, k): s.type, s.reg, s.imm, s.size = (L.X.X86_OP_IMM, 0, int(k), 1) if isinstance(k, str) else (L.X.X86_OP_REG, k, 0, 16)
class I: pass
def lifted(form, vector):
    l = object.__new__(type('T', (L.Lifter,), {'vector': vector, 'rname': lambda s, op: f'xmm{op.reg}'})); l.xloc = {'xmm0', 'xmm1'}; i = I(); i.mnemonic = form[0]
    o = [R(0), R(form[1])] + [R(str(n)) for n in form[2:]]; i.operands = o
    return ' '.join(getattr(l, 'i_' + form[0])(i, o))
START = """ push %rbx\n push %rsi\n push %rdi\n sub $64, %rsp
 lea Lbytes(%rip), %rsi\n xor %ecx, %ecx\n1: imul $151, %ecx, %eax\n shr $3, %eax\n mov %al, (%rsi,%rcx)\n inc %ecx\n cmp $1024, %ecx\n jne 1b
 lea Lticks(%rip), %rcx\n call *LiQueryPerformanceCounter(%rip)
 mov $400000, %r8d\n mov $3, %eax
1: imul %rax, %rax\n imul %rax, %rax\n imul %rax, %rax\n imul %rax, %rax\n imul %rax, %rax\n imul %rax, %rax\n imul %rax, %rax\n imul %rax, %rax\n dec %r8d\n jne 1b
 mov %rax, Lkeep(%rip)\n lea Lticks+8(%rip), %rcx\n call *LiQueryPerformanceCounter(%rip)
"""
END = """ lea Lticks+16(%rip), %rcx\n call *LiQueryPerformanceCounter(%rip)
 mov Lticks+16(%rip), %rax\n sub Lticks+8(%rip), %rax\n imul $100, %rax\n mov Lticks+8(%rip), %rcx\n sub Lticks(%rip), %rcx\n xor %edx, %edx\n div %rcx\n mov %eax, %ecx\n call *LiExitProcess(%rip)\n int3
"""
COLOUR = """ mov $1000, %r8d\n lea Lout(%rip), %rdi\n pxor %xmm9, %xmm9\n movdqa Lk(%rip), %xmm10\n movdqa Lk+16(%rip), %xmm11\n movdqa Lk+32(%rip), %xmm12
2: xor %ecx, %ecx
1: movq (%rsi,%rcx), %xmm0\n movq 256(%rsi,%rcx), %xmm1\n movq 512(%rsi,%rcx), %xmm2\n punpcklbw %xmm9, %xmm0\n punpcklbw %xmm9, %xmm1\n movdqa %xmm1, %xmm4\n psubw %xmm1, %xmm0\n psllw $2, %xmm4
 punpcklbw %xmm9, %xmm2\n movdqa %xmm2, %xmm3\n paddw %xmm0, %xmm4\n psllw $2, %xmm3\n movdqa %xmm4, %xmm7\n pslldq $2, %xmm7\n movzbl 8(%rsi,%rcx), %eax\n pinsrw $0, %eax, %xmm7\n paddw %xmm1, %xmm3
 movdqa %xmm4, %xmm5\n psrldq $2, %xmm4\n pinsrw $7, %eax, %xmm4\n paddw %xmm5, %xmm7\n paddw %xmm5, %xmm4\n movdqa %xmm7, %xmm1\n punpckhwd %xmm4, %xmm7\n punpcklwd %xmm4, %xmm1\n psllw $3, %xmm1\n psllw $3, %xmm7
 movdqa %xmm1, %xmm6\n pmulhw %xmm10, %xmm1\n pmulhw %xmm11, %xmm6\n movdqa %xmm7, %xmm8\n pmulhw %xmm10, %xmm7\n pmulhw %xmm11, %xmm8\n paddw %xmm3, %xmm1\n paddw %xmm3, %xmm7\n paddw %xmm12, %xmm6\n paddw %xmm12, %xmm8
 psraw $3, %xmm1\n psraw $3, %xmm7\n psraw $3, %xmm6\n psraw $3, %xmm8\n packuswb %xmm7, %xmm1\n packuswb %xmm8, %xmm6\n movdqa %xmm1, %xmm2\n punpcklbw %xmm6, %xmm1\n punpckhbw %xmm6, %xmm2
 movdqu %xmm1, (%rdi,%rcx,4)\n movdqu %xmm2, 16(%rdi,%rcx,4)\n add $8, %ecx\n cmp $256, %ecx\n jne 1b\n dec %r8d\n jne 2b
"""
FLOATS = """ mov $2000, %r8d\n lea Lout(%rip), %rdi\n movups Lf(%rip), %xmm4\n movups Lf+16(%rip), %xmm5\n cvtdq2ps (%rsi), %xmm6\n mulps Lf+32(%rip), %xmm6
2: xor %ecx, %ecx
1: movups (%rdi,%rcx), %xmm0\n movups 16(%rdi,%rcx), %xmm1\n movaps %xmm0, %xmm2\n shufps $0x00, %xmm2, %xmm2\n mulps %xmm4, %xmm2\n movaps %xmm0, %xmm3\n shufps $0x55, %xmm3, %xmm3\n mulps %xmm5, %xmm3\n addps %xmm3, %xmm2
 movaps %xmm0, %xmm3\n shufps $0xaa, %xmm3, %xmm3\n mulps %xmm6, %xmm3\n addps %xmm3, %xmm2\n mulps %xmm4, %xmm1\n addps %xmm1, %xmm2\n subps %xmm5, %xmm1\n minps %xmm4, %xmm2\n maxps %xmm5, %xmm1\n movups %xmm2, (%rdi,%rcx)\n movups %xmm1, 16(%rdi,%rcx)
 add $32, %ecx\n cmp $1024, %ecx\n jne 1b\n dec %r8d\n jne 2b
"""
DATA = '.p2align 4\nLk: ' + ''.join(f'.short {", ".join([str(k)] * 8)}\n' for k in (13075, -6660, 200)) + 'Lf: .float 0.5, 0.25, 0.125, 0.5, 0.25, 0.5, 0.5, 0.125, 1e-10, 1e-10, 1e-10, 1e-10\nLticks: .zero 24\nLkeep: .quad 0\nLbytes: .zero 1040\nLout: .zero 1024\n'
LOOPS = (('colour conversion', COLOUR, 24), ('floats', FLOATS, 13))
def speed(w, body):
    """the time of a loop, in hundredths of a loop of multiplications that wait for one another"""
    f, o = w + '/loop', w + '/loop.out'; os.makedirs(f, exist_ok=True); open(w + '/loop.s', 'w').write(fibers.program(START + body + END, DATA, {'KERNEL32.dll': ['ExitProcess', 'QueryPerformanceCounter']}))
    subprocess.run(['clang', '-arch', 'x86_64', '-c', w + '/loop.s', '-o', w + '/loop.o'], check=True); fibers.exe(f + '/loop.exe', fibers.section(w + '/loop.o'))
    b = subprocess.run([sys.executable, '-I', '-B', fibers.HERE + '/tools/daisy64.py', f, 'loop.exe', 'loop', '--arch', 'arm64'], env={**os.environ, 'DAISY_OUT': o, 'DAISY_HOST': 'local'}, capture_output=True, text=True)
    if b.returncode: print((b.stdout + b.stderr)[-500:]); return 0
    return min(subprocess.run([o + '/loop.app/Contents/MacOS/loop'], env={**os.environ, 'W64_NOALERT': '1'}, capture_output=True, timeout=60).returncode for _ in range(5))
def main(w):
    names = [' '.join(map(str, f)) for f in FORMS]; body = ''
    for v in (0, 1):
        body += ''.join(f'static xmm_t f{v}_{k}(xmm_t a64x0, xmm_t a64x1) {{ {lifted(f, bool(v))} return a64x0; }}\n' for k, f in enumerate(FORMS))
        body += f'static fn T{v}[] = {{{", ".join(f"f{v}_{k}" for k in range(len(FORMS)))}}};\n'
    src = '#include <stdio.h>\n#include "x86cpu.h"\ntypedef xmm_t (*fn)(xmm_t, xmm_t);\n' + body + 'static const char *N[] = {' + ', '.join(f'"{n}"' for n in names) + '''};
static uint64_t seed = 1; static uint64_t rnd(void) { seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17; return seed; }
int main(void) { static const uint16_t E[8] = {0, 1, 0x7f, 0x80, 0xff, 0x7fff, 0x8000, 0xffff}; static const uint32_t F[12] = {0, 0x80000000, 0x3f800000, 0xbf800000, 0x7f800000, 0xff800000, 0x7fc00001, 0xffc00002, 0x7f800003, 0xff800004, 1, 0x7f7fffff};
    static const uint64_t G[12] = {0, 1ull << 63, 0x3ffull << 52, 0xbffull << 52, 0x7ffull << 52, 0xfffull << 52, 0x7ff8ull << 48 | 1, 0xfff8ull << 48 | 2, 0x7ffull << 52 | 3, 0xfffull << 52 | 4, 1, 0x7fefull << 48}; int bad = 0, n = sizeof T0 / sizeof *T0;
    for (int k = 0; k < n; k++) for (int j = 0; j < 4000; j++) { xmm_t a, b; for (int q = 0; q < 8; q++) { a.w[q] = j & 1 ? rnd() : E[rnd() & 7]; b.w[q] = j & 2 ? rnd() : E[rnd() & 7]; } if (j % 3 == 0) for (int q = 0; q < 4; q++) { if (rnd() & 1) a.d[q] = F[rnd() % 12]; if (rnd() & 1) b.d[q] = F[rnd() % 12]; } if (j % 3 == 1) for (int q = 0; q < 2; q++) { if (rnd() & 1) a.q[q] = G[rnd() % 12]; if (rnd() & 1) b.q[q] = G[rnd() % 12]; }
        if (j % 5 == 0) b.q[0] = rnd() % 70; if (j % 7 == 0) b = a;
        xmm_t x = T0[k](a, b), y = T1[k](a, b); if (memcmp(&x, &y, 16)) { printf("FAIL %s\\n", N[k]); bad++; break; } }
    printf("%s %d forms x 4000 inputs, %d differ\\n", bad ? "FAIL" : "ok  ", n, bad); return bad; }
'''
    open(w + '/packed.c', 'w').write(src)
    subprocess.run(['clang', '-arch', platform.machine(), '-O2', '-w', '-fno-strict-aliasing', '-I', L.__file__.rsplit('/pe2mac/', 1)[0] + '/runtime/arm64', '-o', w + '/packed', w + '/packed.c'], check=True)
    bad = subprocess.run([w + '/packed']).returncode
    for name, body, limit in LOOPS: t = speed(w, body); ok = 0 < t < limit; bad += not ok; print('ok  ' if ok else 'FAIL', f'packed: a loop of {name} takes {t} (limit {limit})')
    return bad
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    sys.exit(main(os.path.abspath(sys.argv[1])))
