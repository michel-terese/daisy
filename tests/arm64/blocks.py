#!/usr/bin/env python3
"""blocks.py <work folder>: what the arm64 lifter (pe2mac/lift_a64.py) does across the instructions of a block and from
one block to the next: registers and flags kept in locals, stored when they changed, left out when nothing reads them.
Random programs of the certifier's instructions (tests/arm64/certify.py), with branches between them, are lifted as they
are, and once more with a block for each instruction and everything stored after it; both run from the same states here,
and every register, flag, vector half and byte of memory has to come out the same. Where a program faults, the registers
an exception handler would see have to be the same too, and the address (the flags only where something still reads
them). Then what small blocks store is counted in the compiled code.
certify.py proves each instruction against x86; it needs Rosetta, this does not."""
import sys; sys.dont_write_bytecode = True
import os, random, re, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import certify as C
from pe2mac import lift_a64 as L
HERE = C.HERE; BASE = 0x7100100000; SLOT = 512
HARNESS = r'''
#include <setjmp.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#define BUF 0x7100000000ull
static sigjmp_buf jb; static int fault; static uint64_t R = 88172645463325252ull;
static uint64_t rnd(void) { R ^= R << 13; R ^= R >> 7; R ^= R << 17; return R; }
void a64_go(cpu_t *c) { (void)c; }
void a64_unimpl(cpu_t *c, greg_t a, const char *w) { fault = 9; siglongjmp(jb, 1); }
void a64_trap(cpu_t *c, greg_t a, int k) { fault = 100 + k; siglongjmp(jb, 1); }
void a64_fx(cpu_t *c, int op) { a64_unimpl(c, 0, ""); }
void a64_cpuid(cpu_t *c) { a64_unimpl(c, 0, ""); }
uint64_t a64_rdtsc(void) { return 0; }
static void on(int s, siginfo_t *i, void *u) { fault = 1; siglongjmp(jb, 1); }
static float edge(void) { static const float e[] = {0, -0.0f, 1, -1, 1e38f, -3.5f, 1e-40f, 65536}; uint64_t v = rnd(); if (v & 15) return e[v >> 4 & 7]; uint32_t n = 0x7fc00001; float f; memcpy(&f, &n, 4); return f; }
static void start(cpu_t *c, uint8_t *mem) { memset(c, 0, sizeof *c); for (int i = 0; i < 16; i++) { uint64_t v = rnd(); c->r[i] = v & 1 ? rnd() : v & 2 ? rnd() & 0xff : v >> 32; }
    c->r[3] = BUF + 1024; c->r[4] = BUF + 2048; c->r[5] = BUF + 1536; c->r[6] = BUF + 1200; c->r[7] = BUF + 1700; c->fop = FOP(F_RAW, 2); c->fres = rnd() & FL_ARITH; c->mxcsr = 0x1f80;
    for (int i = 0; i < 16; i++) for (int k = 0; k < 4; k++) { c->x[i].f[k] = edge(); c->yh[i].f[k] = edge(); if (i & 1) { c->x[i].d[k] = rnd(); c->yh[i].d[k] = rnd() & 0x3f; } }
    for (int k = 0; k < 8; k++) { c->ftag[k] = k < 5; c->st[k] = k; } c->fcw = 0x27f; for (int i = 0; i < 4096; i++) mem[i] = rnd(); }
int main(void) { uint8_t *mem = mmap((void *)BUF, 16384, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0); if (mem != (void *)BUF) return 2; static uint8_t m0[4096], m1[4096];
    stack_t ss = {malloc(1 << 16), 1 << 16, 0}; sigaltstack(&ss, 0); struct sigaction a = {0}; a.sa_sigaction = on; a.sa_flags = SA_SIGINFO | SA_ONSTACK; sigaction(SIGSEGV, &a, 0); sigaction(SIGBUS, &a, 0);
    int bad = 0, ends = 0, faults = 0, stops = 0;
    for (int k = 0; k < N; k++) for (int s = 0; s < 24; s++) { static cpu_t in, c[2]; int f[2]; start(&in, m0);
        for (int w = 0; w < 2; w++) { c[w] = in; memcpy(mem, m0, 4096); fault = 0; if (!sigsetjmp(jb, 1)) (w ? one : many)[k](&c[w]); f[w] = fault; if (!w) memcpy(m1, mem, 4096); }
        const char *d = 0; if (f[0] != f[1]) d = "how it ends"; else if (memcmp(c[0].r, c[1].r, sizeof c[0].r)) d = "a register"; else if (memcmp(c[0].x, c[1].x, sizeof c[0].x)) d = "a vector register"; else if (memcmp(c[0].yh, c[1].yh, sizeof c[0].yh)) d = "an upper half";
        else if (f[0] < 2 && c[0].eip != c[1].eip) d = "the address"; else if (memcmp(m1, mem, 4096)) d = "memory"; else if (memcmp(c[0].st, c[1].st, sizeof c[0].st) || c[0].top != c[1].top || c[0].df != c[1].df) d = "x87 or the direction";
        else if (!f[0] && f_all(c[0].fop, c[0].fres, c[0].fa, c[0].fb, c[0].fcf) != f_all(c[1].fop, c[1].fres, c[1].fa, c[1].fb, c[1].fcf)) d = "the flags";
        if (!f[0]) ends++; else if (f[0] == 1) faults++; else stops++; if (d && bad++ < 12) printf("program %d, state %d (%d): %s differs\n", k, s, f[0], d); }
    printf("%d runs to the end, %d to a fault, %d to a stop, %d differ\n", ends, faults, stops, bad); return bad != 0; }
'''
class RW:
    """a module the lifter reads: one program per slot"""
    def __init__(s, code, starts):
        s.cs = C.capstone.Cs(C.capstone.CS_ARCH_X86, C.capstone.CS_MODE_64); s.cs.detail = True; s.pe = C._PE(BASE, code); s.insns, s.entries, s.import_targets = {}, set(), ()
        for a, z in starts:
            s.entries.add(a)
            while a < z: i = next(s.cs.disasm(code[a:a + 16], BASE + a, 1)); s.insns[a] = i; a += i.size
class Plain(L.Lifter):
    """every instruction a block of its own, and all flags live"""
    def leaders(s): return set(s.rw.insns)
    def flags_after(s, start): return {}, 3
def programs(work, n, rnd):
    pool = [c[0] for c in C.cases(64) if c[2] != 'fpinv' and not re.match(r'(f|cpuid|rdtsc|xgetbv|popf|std|emms|ldmxcsr|xsave|xrstor|hlt|int|ud2|syscall)', c[0])]
    pool, code = C.assemble(pool, 64, work, 'pool'); d = C.capstone.Cs(C.capstone.CS_ARCH_X86, C.capstone.CS_MODE_64); d.detail = True; safe, all_ = [], []
    for k in range(len(pool)):
        i = next(d.disasm(code[64 * k:64 * k + 16], 0, 1)); wr = {L.reg_family(i.reg_name(r)) for r in i.regs_access()[1]}; b = code[64 * k:64 * k + i.size]
        all_.append((b, pool[k])); wr & {'rbx', 'rsp', 'rbp', 'rsi', 'rdi'} or safe.append((b, pool[k]))
    fl = [x for x in safe if re.match(r'(add|sub|cmp|test|inc|dec|bt|sh|sar|and|xor|adc|sbb|set|cmov|neg)', x[1])]; out = bytearray(); starts, texts = [], []
    for p in range(n):
        body, t = [], []
        for _ in range(rnd.randrange(2, 28)): b, x = rnd.choice(all_ if rnd.random() < .06 else fl if rnd.random() < .5 else safe); body.append(b); t.append(x)
        for j in reversed(range(len(body) - 1)):   # a branch over the next few instructions, now and then
            over = sum(len(b) for b in body[j + 1:j + 1 + rnd.randrange(1, 5)])
            if rnd.random() < .25 and over < 128: cc = rnd.randrange(16); body[j] += bytes([0x70 | cc, over]); t[j] += f'; j{"o no b ae e ne be a s ns p np l ge le g".split()[cc]} +{over}'
        raw = b''.join(body) + b'\x90'
        assert len(raw) <= SLOT - 32
        a = len(out); out += raw.ljust(SLOT, b'\xcc'); starts.append((a, a + len(raw))); texts.append(t)
    return bytes(out), starts, texts
def lift(kind, code, starts, prefix, out):
    lf = kind(RW(code, starts), 64); files = lf.emit(prefix, out); return lf, [f for f in files if not f.endswith('_map.c')]
def touched(w, asm, at):
    """(stored, loaded): the bytes of cpu_t the compiled code of the block at instruction number `at` of asm stores and loads"""
    d = w + '/small'; os.makedirs(d, exist_ok=True); open(d + '/a.s', 'w').write('.intel_syntax noprefix\n' + asm); subprocess.run(['clang', '-arch', 'x86_64', '-c', d + '/a.s', '-o', d + '/a.o'], check=True)
    raw = subprocess.run(['otool', '-X', '-t', d + '/a.o'], capture_output=True, text=True, check=True).stdout.split('\n'); code = bytes(int(x, 16) for l in raw for x in l.split()[1:]) + b'\x90'
    lf, files = lift(L.Lifter, code.ljust(SLOT, b'\xcc'), [(0, len(code))], 'small', d); start = sorted(lf.rw.insns)[at]
    src = open(files[0]).read(); f = src.index(f'void {lf.B(start)}(cpu_t *restrict'); open(d + '/one.c', 'w').write(src[:src.index('cpu_t *restrict')].rsplit('\n', 1)[0] + '\n' + src[f:src.index('\n}\n', f) + 3])   # alone: the compiler puts the next one in it
    s = subprocess.run(['clang', '-arch', 'arm64', '-O2', '-w', '-S', '-fno-strict-aliasing', '-I', HERE + '/runtime/arm64', d + '/one.c', '-o', '-'], capture_output=True, text=True, check=True).stdout
    s = s[s.index('_' + lf.B(start) + ':'):]; s = s[:s.index('.cfi_endproc')]; got = (set(), set())
    for op, regs, off in re.findall(r'\t((?:st|ld)\w+)\t([^\[]*), \[x0(?:, #(\d+))?\]', s):
        z = {'w': 4, 's': 4, 'x': 8, 'd': 8, 'q': 16}[regs[0]] * (regs.count(',') + 1); got[op[0] == 'l'].update(range(int(off or 0), int(off or 0) + z))
    return got
def small(w):
    """what a few blocks store and load"""
    bad = []; REGS = range(128)
    st, _ = touched(w, 'mov rax, [rcx]\ncmp rax, rdx\njne 1f\nnop\n1: nop\n', 0)
    if st & set(REGS) != set(range(8)): bad.append(f'a block that changes rax stores {len(st & set(REGS)) // 8} registers')
    st, _ = touched(w, 'add rax, rcx\njmp 1f\nnop\n1: mov rdx, rax\ncmp rax, rcx\nje 2f\nnop\n2: nop\n', 0)
    if st & set(range(136, 168)): bad.append('a block stores flags that the next one sets again')
    _, ld = touched(w, 'vmulps ymm0, ymm4, [r8]\nvaddps ymm0, ymm0, [r9]\nvmovups [r9], ymm0\ncmp rdx, rax\njne 1f\nnop\n1: nop\n', 0)
    if len(ld & set(range(608, 864))) != 16: bad.append(f'a block that needs one upper half loads {len(ld & set(range(608, 864))) // 16}')
    return bad
def main():
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); os.makedirs(w, exist_ok=True); n = 3000
    code, starts, texts = programs(w, n, random.Random(5)); src = []; head = '#include "many.h"\n'
    for kind, prefix, name in ((L.Lifter, 'many', 'many'), (Plain, 'one', 'one')):
        lf, files = lift(kind, code, starts, prefix, w); src += files; head += ''.join(f'void {lf.B(a)}(cpu_t *c);\n' for a, _ in starts) + f'static void (*const {name}[])(cpu_t *) = {{' + ', '.join(lf.B(a) for a, _ in starts) + '};\n'
    open(w + '/run.c', 'w').write(head + f'#define N {n}\n' + HARNESS)
    subprocess.run(['clang', '-arch', 'arm64', '-O2', '-w', '-fno-strict-aliasing', '-I', w, '-I', HERE + '/runtime/arm64', w + '/run.c', *src, '-o', w + '/run'], check=True)
    r = subprocess.run([w + '/run'], capture_output=True, text=True); print(r.stdout, end='')
    for k in sorted({int(m) for m in re.findall(r'program (\d+)', r.stdout)})[:3]: print(k, texts[k])
    ok = r.returncode == 0; bad = small(w); print('FAIL blocks: ' + '; '.join(bad) if bad else 'ok   blocks: only what changed is stored'); print('ok  ' if ok else 'FAIL', 'blocks: the same as one instruction at a time'); sys.exit(not ok or bool(bad))
if __name__ == '__main__': main()
