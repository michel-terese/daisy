#!/usr/bin/env python3
"""blocks.py <work folder>: what the arm64 lifter (pe2mac/lift_a64.py) does across the instructions of a block and from
one block to the next: registers and flags kept in locals, stored when they changed, left out when nothing reads them.
Random programs of the certifier's instructions (tests/arm64/certify.py), with branches between them, are lifted three
times: with the general registers kept in cpu_t between blocks, with them handed on as arguments (regs_in_place: 64-bit
Windows programs), and with a block for each instruction and everything stored after it. All run from the same states
here, and every register, flag, vector half and byte of memory has to come out the same. Where a program faults, the
registers an exception handler would see have to be the same too (after a repeated string instruction, as far as it got),
and the address (the flags only where something still reads them). Then what small blocks store is counted in the
compiled code. certify.py proves each instruction against x86; it needs Rosetta, this does not."""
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
#include <sys/ucontext.h>
#include "a64place.h"
#define BUF 0x7100000000ull
static sigjmp_buf jb; static int fault; static uint64_t R = 88172645463325252ull;
static uint64_t rnd(void) { R ^= R << 13; R ^= R >> 7; R ^= R << 17; return R; }
/* the blocks that hand the registers on are compiled with this file's a64_go, the others call classic_go */
void classic_go(cpu_t *c) { (void)c; }
A64_BLK void a64_go(A64_P) { A64_KEEP if (a64to) c->eip = a64to; }
static void handed(A64_BLK void (*f)(A64_P), cpu_t *c) {
    f(c, c->r[0], c->r[1], c->r[2], c->r[3], c->r[4], c->r[5], c->r[6], c->r[7], c->r[8], c->r[9], c->r[10], c->r[11], c->r[12], c->r[13], c->r[14], c->r[15], 0); }
static cpu_t *now;
void a64_unimpl(cpu_t *c, greg_t a, const char *w) { fault = 9; siglongjmp(jb, 1); }
void a64_trap(cpu_t *c, greg_t a, int k) { fault = 100 + k; siglongjmp(jb, 1); }
void a64_fx(cpu_t *c, int op) { a64_unimpl(c, 0, ""); }
void a64_cpuid(cpu_t *c) { a64_unimpl(c, 0, ""); }
uint64_t a64_rdtsc(void) { return 0; }
static void on(int s, siginfo_t *i, void *u) { if (now) placed(now, &((ucontext_t *)u)->uc_mcontext->__ss, ~0ull); a64_ulock_drop_mine(); fault = 1; siglongjmp(jb, 1); }
static float edge(void) { static const float e[] = {0, -0.0f, 1, -1, 1e38f, -3.5f, 1e-40f, 65536}; uint64_t v = rnd(); if (v & 15) return e[v >> 4 & 7]; uint32_t n = 0x7fc00001; float f; memcpy(&f, &n, 4); return f; }
static void start(cpu_t *c, uint8_t *mem) { memset(c, 0, sizeof *c); for (int i = 0; i < 16; i++) { uint64_t v = rnd(); c->r[i] = v & 1 ? rnd() : v & 2 ? rnd() & 0xff : v >> 32; }
    c->r[3] = BUF + 1024; c->r[4] = BUF + 2048; c->r[5] = BUF + 1536; c->r[6] = BUF + 1200; c->r[7] = BUF + 1700; c->fop = FOP(F_RAW, 2); c->fres = rnd() & FL_ARITH; c->mxcsr = 0x1f80;
    for (int i = 0; i < 16; i++) for (int k = 0; k < 4; k++) { c->x[i].f[k] = edge(); c->yh[i].f[k] = edge(); if (i & 1) { c->x[i].d[k] = rnd(); c->yh[i].d[k] = rnd() & 0x3f; } }
    for (int k = 0; k < 8; k++) { c->ftag[k] = k < 5; c->st[k] = k; } c->fcw = 0x27f; for (int i = 0; i < 4096; i++) mem[i] = rnd(); }
/* a repeated string instruction that faults has counted down and moved on as far as it got, as the processor has; the reference is where it began */
static int midway(const cpu_t *a, const cpu_t *b) { uint64_t n = b->r[1] - a->r[1]; int moved = 0;
    for (int k = 0; k < 16; k++) { if (k == 1 || a->r[k] == b->r[k]) continue; if (k != 6 && k != 7) return 0;
        uint64_t by = a->r[k] - b->r[k]; if (a->df) by = -by; if (by != n && by != 2 * n && by != 4 * n && by != 8 * n) return 0; moved = 1; }
    return n && n <= 16384 && moved; }
int main(int argc, char **argv) { uint8_t *mem = mmap((void *)BUF, 16384, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0); if (mem != (void *)BUF) return 2; static uint8_t m0[16384], m1[16384];
    stack_t ss = {malloc(1 << 16), 1 << 16, 0}; sigaltstack(&ss, 0); struct sigaction a = {0}; a.sa_sigaction = on; a.sa_flags = SA_SIGINFO | SA_ONSTACK; sigaction(SIGSEGV, &a, 0); sigaction(SIGBUS, &a, 0);
    int bad = 0, ends = 0, faults = 0, stops = 0; const int hand = argc > 1;
    for (int k = 0; k < N; k++) for (int s = 0; s < 24; s++) { static cpu_t in, c[2]; int f[2]; start(&in, m0); const int gone = hand && s % 4 == 3; if (gone) in.r[3] = s & 4 ? 0x6000 : BUF + 16384 - 8 - (s & 8 ? 4 : 16);   /* memory that is not there, or ends within the operand: a load that nothing uses may be left out, so either of the other two will do */
        const char *d = 0; for (int ref = !gone; ref < 2; ref++) {
        for (int w = 0; w < 2; w++) { c[w] = in; memcpy(mem, m0, 16384); fault = 0; if (!sigsetjmp(jb, 1)) { now = !w && hand ? &c[w] : 0; if (now) handed(hands[k], &c[w]); else (w && ref ? one : many)[k](&c[w]); } f[w] = fault; if (!w) memcpy(m1, mem, 16384); }
        d = 0; if (f[0] != f[1]) d = "how it ends"; else if (memcmp(c[0].r, c[1].r, sizeof c[0].r) && !(hand && f[0] == 1 && midway(&c[0], &c[1]))) d = "a register"; else if (memcmp(c[0].x, c[1].x, sizeof c[0].x)) d = "a vector register"; else if (memcmp(c[0].yh, c[1].yh, sizeof c[0].yh)) d = "an upper half";
        else if (f[0] < 2 && c[0].eip != c[1].eip) d = "the address"; else if (memcmp(m1, mem, 16384)) d = "memory"; else if (memcmp(c[0].st, c[1].st, sizeof c[0].st) || c[0].top != c[1].top || c[0].df != c[1].df) d = "x87 or the direction";
        else if (!f[0] && f_all(c[0].fop, c[0].fres, c[0].fa, c[0].fb, c[0].fcf) != f_all(c[1].fop, c[1].fres, c[1].fa, c[1].fb, c[1].fcf)) d = "the flags";
        if (!d) break; }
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
class Hands(L.Lifter):
    """the general registers handed from block to block"""
    def __init__(s, *a): super().__init__(*a); s.regs_in_place()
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
def compiled(w, asm, at):
    """the compiled code of the block at instruction number `at` of asm"""
    d = w + '/small'; os.makedirs(d, exist_ok=True); open(d + '/a.s', 'w').write('.intel_syntax noprefix\n' + asm); subprocess.run(['clang', '-arch', 'x86_64', '-c', d + '/a.s', '-o', d + '/a.o'], check=True)
    raw = subprocess.run(['otool', '-X', '-t', d + '/a.o'], capture_output=True, text=True, check=True).stdout.split('\n'); code = bytes(int(x, 16) for l in raw for x in l.split()[1:]) + b'\x90'
    lf, files = lift(L.Lifter, code.ljust(SLOT, b'\xcc'), [(0, len(code))], 'small', d); start = sorted(lf.rw.insns)[at]
    src = open(files[0]).read(); f = src.index(f'void {lf.B(start)}(cpu_t *restrict'); open(d + '/one.c', 'w').write(src[:src.index('cpu_t *restrict')].rsplit('\n', 1)[0] + '\n' + src[f:src.index('\n}\n', f) + 3])   # alone: the compiler puts the next one in it
    s = subprocess.run(['clang', '-arch', 'arm64', '-O2', '-w', '-S', '-fno-strict-aliasing', '-I', HERE + '/runtime/arm64', d + '/one.c', '-o', '-'], capture_output=True, text=True, check=True).stdout
    s = s[s.index('_' + lf.B(start) + ':'):]; s = s[:s.index('.cfi_endproc')]
    return s
def cpu_bytes(s, every=False):
    """(stored, loaded): the bytes of cpu_t that code stores and loads, each as often as it does with every"""
    got = ([], [])
    base = {'x0': 0}   # and the registers that hold cpu_t plus a number
    for op, args in re.findall(r'\t([a-z]\w*(?:\.\w+)?)\t([^;\n]*)', s):
        m = re.fullmatch(r'([^\[]*), \[(x\d+)(?:, #(\d+))?\]\s*', args); regs = m[1].split(', ') if m else []
        if m and op[:3] in ('str', 'stu', 'stp', 'ldr', 'ldu', 'ldp') and m[2] in base:
            z = {'w': 4, 's': 4, 'x': 8, 'd': 8, 'q': 16}[regs[0][0]] * len(regs); a = base[m[2]] + int(m[3] or 0); got[op[0] == 'l'].extend(range(a, a + z))
        if op[:2] != 'st':
            for r in regs or [args.split(', ')[0].strip()]: base.pop(r.replace('w', 'x'), None)
        m = re.fullmatch(r'(x\d+), x0, #(\d+)\s*', args)
        if op == 'add' and m: base[m[1]] = int(m[2])
    return got if every else (set(got[0]), set(got[1]))
def touched(w, asm, at): return cpu_bytes(compiled(w, asm, at))
def small(w):
    """what a few blocks store and load"""
    bad = []; REGS = range(128)
    st, _ = touched(w, 'mov rax, [rcx]\ncmp rax, rdx\njne 1f\nnop\n1: nop\n', 0)
    if st & set(REGS) != set(range(8)): bad.append(f'a block that changes rax stores {len(st & set(REGS)) // 8} registers')
    st, _ = touched(w, 'add rax, rcx\njmp 1f\nnop\n1: mov rdx, rax\ncmp rax, rcx\nje 2f\nnop\n2: nop\n', 0)
    if st & set(range(136, 168)): bad.append('a block stores flags that the next one sets again')
    _, ld = touched(w, 'vmulps ymm0, ymm4, [r8]\nvaddps ymm0, ymm0, [r9]\nvmovups [r9], ymm0\ncmp rdx, rax\njne 1f\nnop\n1: nop\n', 0)
    if len(ld & set(range(608, 864))) != 16: bad.append(f'a block that needs one upper half loads {len(ld & set(range(608, 864))) // 16}')
    # a load for one lane is an access like any other: ordered, and there even when nothing uses it, for its fault
    s = compiled(w, 'minss xmm1, [rcx]\nmovaps xmm1, xmm2\nminsd xmm1, [rdx]\nmovaps xmm1, xmm2\nnop\n', 0)
    if len(re.findall(r'\tldapr\t', s)) != 2 or 'dmb\tish\n' in s: bad.append('a load for one lane is left out, or has fences around it')
    # a VEX.128 instruction zeroes an upper half: that one is neither read nor copied, and cpu_t gets each zero and each value once
    s = compiled(w, 'vmovups xmm0, [rcx]\nvmovups xmm1, [rdx]\nvaddps xmm0, xmm0, xmm1\nvmovups [r8], xmm0\nvmovups xmm0, [r9]\nvmovups [r8], xmm0\ncmp rdx, rax\njne 1f\nnop\n1: nop\n', 0)
    st, ld = cpu_bytes(s, True)
    if [b for b in ld if 608 <= b < 864]: bad.append(f'a block that zeroes two upper halves loads {len([b for b in ld if 608 <= b < 864])} bytes of them')
    if max(map(st.count, range(608, 640))) != 1: bad.append(f'the zero of an upper half is stored {max(map(st.count, range(608, 640)))} times')
    if st.count(280) != 3 or st.count(296) != 1: bad.append(f'xmm0 changes three times and is stored {st.count(280)}, xmm1 once and is stored {st.count(296)}')
    if '[sp' in s: bad.append('a block that zeroes upper halves copies them through the stack')
    return bad
def main():
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); os.makedirs(w, exist_ok=True); n = 3000
    code, starts, texts = programs(w, n, random.Random(5)); objs = []; head = '#define GUEST64 1\n#define A64_INREGS 1\n#include "x86cpu.h"\n'
    cc = ['clang', '-arch', 'arm64', '-O2', '-w', '-fno-strict-aliasing', '-I', w, '-I', HERE + '/runtime/arm64', '-I', HERE + '/w64']; jobs = []
    for kind, name in ((L.Lifter, 'many'), (Hands, 'hands'), (Plain, 'one')):
        lf, files = lift(kind, code, starts, name, w); blk = ('A64_BLK ', 'A64_P') if kind is Hands else ('', 'cpu_t *c')
        head += ''.join(f'{blk[0]}void {lf.B(a)}({blk[1]});\n' for a, _ in starts) + f'static {blk[0]}void (*const {name}[])({blk[1]}) = {{' + ', '.join(lf.B(a) for a, _ in starts) + '};\n'
        for f in files: objs.append(f + '.o'); jobs.append(subprocess.Popen(cc + ([] if kind is Hands else ['-Da64_go=classic_go']) + ['-c', f, '-o', f + '.o']))
    assert not any([p.wait() for p in jobs])
    open(w + '/run.c', 'w').write(head + f'#define N {n}\n' + HARNESS)
    subprocess.run([*cc, w + '/run.c', *objs, '-o', w + '/run'], check=True); ok = True
    for hand, what in (((), 'kept in cpu_t'), (('hand',), 'handed on')):
        r = subprocess.run([w + '/run', *hand], capture_output=True, text=True); print(f'registers {what}: {r.stdout}', end='')
        for k in sorted({int(m) for m in re.findall(r'program (\d+)', r.stdout)})[:3]: print(k, texts[k])
        ok = ok and r.returncode == 0
    bad = small(w); print('FAIL blocks: ' + '; '.join(bad) if bad else 'ok   blocks: only what changed is stored'); print('ok  ' if ok else 'FAIL', 'blocks: the same as one instruction at a time'); sys.exit(not ok or bool(bad))
if __name__ == '__main__': main()
