#!/usr/bin/env python3
"""tests/arm64/f16c.py: F16C (vcvtph2ps, vcvtps2ph) in the arm64 lifter, on a Mac without Rosetta.

  helpers   f16_to_f32 and f32_to_f16 (runtime/arm64/x86cpu.h), the NEON and the portable C version, over every half and
            every single precision value in the four rounding modes (tests/arm64/f16c.c). The hashes to match were made
            by an x86 processor's own instructions.
  lifted    each instruction form through pe2mac/lift_a64.py: xmm and ymm, register and memory, the destination also the
            source, the rounding of the immediate and of MXCSR. The whole ymm registers and the memory around a store are
            compared with the manual's definition written out in Python.
  refused   the AVX-512 encodings of the same names (a mask, zmm, xmm16 and up) must not be lifted as F16C.

    f16c.py [work dir]      about a minute; needs an Apple silicon Mac and capstone. Exit 0 only when all pass."""
import sys; sys.dont_write_bytecode = True
import os
import random
import struct
import subprocess
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [HERE, os.path.join(HERE, 'tests', 'arm64')]
from certify import _RW, assemble  # noqa: E402
from pe2mac.lift_a64 import Lifter  # noqa: E402

PH2PS = 'f7a0d51a51de0ca3'
PS2PH = ('c354b51352cb8383', '049d6ca76fcabf83', '56429802d085bf83', '78219001d3400383')
RT = os.path.join(HERE, 'runtime', 'arm64')
Y, X, Q = 'ymmword ptr [rbx + 8]', 'xmmword ptr [rbx + 8]', 'qword ptr [rbx + 8]'
# (text, destination: a register number or 'mem', source: the same, ymm, imm)
FORMS = [('vcvtph2ps xmm1, xmm2', 1, 2, 0, None), ('vcvtph2ps xmm2, xmm2', 2, 2, 0, None), ('vcvtph2ps xmm1, ' + Q, 1, 'mem', 0, None),
         ('vcvtph2ps ymm1, xmm2', 1, 2, 1, None), ('vcvtph2ps ymm2, xmm2', 2, 2, 1, None), ('vcvtph2ps ymm1, ' + X, 1, 'mem', 1, None),
         ('vcvtph2ps ymm9, xmm12', 9, 12, 1, None)]
for _im in (0, 1, 2, 3, 4, 7):
    FORMS += [(f'vcvtps2ph xmm1, xmm2, {_im}', 1, 2, 0, _im), (f'vcvtps2ph xmm2, xmm2, {_im}', 2, 2, 0, _im), (f'vcvtps2ph {Q}, xmm2, {_im}', 'mem', 2, 0, _im),
              (f'vcvtps2ph xmm1, ymm2, {_im}', 1, 2, 1, _im), (f'vcvtps2ph xmm2, ymm2, {_im}', 2, 2, 1, _im), (f'vcvtps2ph {X}, ymm2, {_im}', 'mem', 2, 1, _im)]
REFUSED = ['vcvtph2ps zmm1, ymm2', 'vcvtph2ps ymm1 {k1}, xmm2', 'vcvtph2ps xmm17, xmm2', 'vcvtps2ph ymm1, zmm2, 0', 'vcvtps2ph xmm1 {k1}, ymm2, 0', 'vcvtps2ph xmm1, xmm18, 0']


def build(src, out, *flags):
    r = subprocess.run(['clang', '-arch', 'arm64', '-O2', '-w', '-fno-strict-aliasing', '-I', RT, *flags, *src, '-o', out], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f'{os.path.basename(out)} did not compile: {r.stderr[-2000:]}')
    return out


def helpers(work):
    """[(name, passed, detail)] for the exhaustive runs, all started together"""
    src, runs = [os.path.join(HERE, 'tests', 'arm64', 'f16c.c')], []
    for name, flags in (('NEON', ()), ('portable C', ('-DPORTABLE',))):
        exe = build(src, os.path.join(work, 'f16c_' + name.split()[0].lower()), *flags)
        for args, want in [(['ph2ps'], PH2PS)] + [(['ps2ph', str(rc)], PS2PH[rc]) for rc in range(4)]:
            runs.append((f'{name} {" ".join(args)}', subprocess.Popen([exe, *args], stdout=subprocess.PIPE, text=True), want))
    out = []
    for name, p, want in runs:
        got = p.communicate()[0].strip()
        out.append((name, p.returncode == 0 and got == want, f'{got}, the processor gives {want}'))
    return out


def ph2ps(h):
    s, e, m = h >> 15, h >> 10 & 31, h & 0x3ff
    if e == 31: return s << 31 | 0x7f800000 | m << 13 | (0x400000 if m else 0)
    v = m * 2.0 ** -24 if e == 0 else (1024 + m) * 2.0 ** (e - 25)
    return struct.unpack('<I', struct.pack('<f', -v if s else v))[0]


def ps2ph(x, rc):
    s, a = x >> 31, x & 0x7fffffff
    if a > 0x7f800000: return s << 15 | 0x7e00 | a >> 13 & 0x3ff
    if a == 0x7f800000: return s << 15 | 0x7c00
    v = struct.unpack('<f', struct.pack('<I', a))[0]
    # the largest half not above v, found by its value; the next one up is the next bit pattern
    lo, hi = 0, 0x7c00
    val = lambda h: 65536.0 if h == 0x7c00 else struct.unpack('<f', struct.pack('<I', ph2ps(h)))[0]   # noqa: E731
    if v >= 65536.0: lo = 0x7bff; near = 0x7c00
    else:
        while hi - lo > 1:
            mid = (lo + hi) // 2
            lo, hi = (mid, hi) if val(mid) <= v else (lo, mid)
        d, u = v - val(lo), val(lo + 1) - v
        near = lo if d < u or (d == u and not lo & 1) else lo + 1
        if d == 0: return s << 15 | lo
    return s << 15 | (near if rc == 0 else lo + 1 if rc == (1 if s else 2) else lo)


def expect(form, rc, regs, mem):
    """(registers, memory) after a form, from the manual's definition"""
    _, d, s, wide, im = form
    regs, mem = list(regs), bytearray(mem)
    src = bytes(mem[8:40]) if s == 'mem' else regs[s]
    n = 8 if wide else 4
    if im is None:
        res = struct.pack(f'<{n}I', *(ph2ps(h) for h in struct.unpack(f'<{n}H', src[:2 * n])))
    else:
        res = struct.pack(f'<{n}H', *(ps2ph(v, rc if im & 4 else im & 3) for v in struct.unpack(f'<{n}I', src[:4 * n])))
    if d == 'mem': mem[8:8 + len(res)] = res
    else: regs[d] = res.ljust(32, b'\0')
    return regs, bytes(mem)


def inputs(n):
    r = random.Random(16)
    f = [0, 1, 0x7fffff, 0x33000000, 0x33000001, 0x33800000, 0x387fffff, 0x387fe000, 0x38800000, 0x477fefff, 0x477ff000, 0x47800000,
         0x7f7fffff, 0x7f800000, 0x7f800001, 0x7fffffff, 0x3f801000, 0x3f803000]
    def single():
        k = r.randrange(3)
        x = r.choice(f) if k == 0 else r.randrange(0x32800000, 0x47900000) if k == 1 else r.getrandbits(31)
        return x | r.getrandbits(1) << 31
    vec = lambda: struct.pack('<8I', *(single() for _ in range(8))) if r.random() < .5 else r.randbytes(32)   # noqa: E731
    return [(j % 4, [vec() for _ in range(16)], vec() + vec()) for j in range(n)]


def lifted(work, nst=64):
    """(states compared, differences, forms refused by mistake)"""
    texts, code = assemble([f[0] for f in FORMS], 64, work, 'f16c')
    assert len(texts) == len(FORMS), 'the assembler dropped a form'
    lf = Lifter(_RW(64, code.ljust(64 * len(texts), b'\xcc'), [[0]] * len(texts), 0x7100000000), 64)
    out = os.path.join(work, 'lifted'); files = lf.emit('f16', out)
    if lf.unimpl or lf.vexmiss:
        return 0, [], sorted(lf.unimpl)
    names = [lf.B(64 * k) for k in range(len(texts))]
    main = os.path.join(out, 'main.c')
    with open(main, 'w') as f:
        f.write('#include "f16.h"\n#include <stdio.h>\nuint8_t *pe2_mem;\nvoid a64_go(cpu_t *c) { (void)c; }\n' + ''.join(f'void {n}(cpu_t *c);\n' for n in names))
        f.write('void a64_unimpl(cpu_t *c, greg_t a, const char *w) { (void)c; (void)a; (void)w; __builtin_trap(); }\nvoid a64_trap(cpu_t *c, greg_t a, int k) { (void)c; (void)a; (void)k; __builtin_trap(); }\n')
        f.write('static void (*const fn[])(cpu_t *) = {' + ', '.join(names) + '};\n')
        f.write('''int main(void) {
    struct { uint32_t rc; uint8_t y[16][32], mem[64]; } in;
    while (fread(&in, sizeof in, 1, stdin) == 1) for (unsigned k = 0; k < sizeof fn / sizeof *fn; k++) {
        static cpu_t c; uint8_t mem[64]; memset(&c, 0, sizeof c); memcpy(mem, in.mem, 64);
        c.mxcsr = 0x1f80 | in.rc << 13; c.r[EBX] = (uintptr_t)mem;
        for (int i = 0; i < 16; i++) { memcpy(&c.x[i], in.y[i], 16); memcpy(&c.yh[i], in.y[i] + 16, 16); }
        fn[k](&c);
        for (int i = 0; i < 16; i++) { fwrite(&c.x[i], 16, 1, stdout); fwrite(&c.yh[i], 16, 1, stdout); }
        fwrite(mem, 64, 1, stdout);
    }
    return 0;
}
''')
    exe = build([main] + [p for p in files if p.endswith('.c') and not p.endswith('_map.c')], os.path.join(work, 'f16c_lifted'), '-I', out)
    sts = inputs(nst)
    r = subprocess.run([exe], input=b''.join(struct.pack('<I', rc) + b''.join(y) + m for rc, y, m in sts), capture_output=True, timeout=60)
    size = 16 * 32 + 64
    if r.returncode or len(r.stdout) != size * nst * len(FORMS):
        raise SystemExit(f'f16c_lifted exited with {r.returncode}, {len(r.stdout)} bytes')
    bad, caught = [], 0
    for j, (rc, y, m) in enumerate(sts):
        for k, form in enumerate(FORMS):
            b = r.stdout[(j * len(FORMS) + k) * size:][:size]
            regs, mem = expect(form, rc, y, m)
            if b != b''.join(regs) + mem: bad.append(f'{form[0]}, state {j}, MXCSR.RC {rc}')
            if form[4] == 1: caught += b != b''.join(expect(form[:4] + (2,), rc, y, m)[0]) + expect(form[:4] + (2,), rc, y, m)[1]
    assert caught, 'control: rounding down compared as rounding up was not caught'
    return nst * len(FORMS), bad, []


def refused(work):
    """the AVX-512 encodings that were lifted (none should be)"""
    texts, code = assemble(REFUSED, 64, work, 'evex')
    assert len(texts) == len(REFUSED), 'the assembler dropped a form'
    rw = _RW(64, code.ljust(64 * len(texts), b'\xcc'), [[0]] * len(texts), 0x7100000000)
    lf = Lifter(rw, 64); lf.emit('evex', os.path.join(work, 'evex'))
    stopped = {a for v in lf.unimpl.values() for a in v}
    return [t for k, t in enumerate(texts) if 0x7100000000 + 64 * k not in stopped]


def main():
    work = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else tempfile.mkdtemp(prefix='f16c-')
    os.makedirs(work, exist_ok=True)
    fails = 0

    def say(ok, text):
        nonlocal fails
        fails += not ok; print(('PASS ' if ok else 'FAIL ') + text, flush=True)
    n, bad, not_lifted = lifted(work)
    say(not bad and not not_lifted, f'lifted: {len(FORMS)} forms, {n} runs, {len(bad)} differ' + (f'; first: {bad[0]}' if bad else '') + (f'; not lifted: {not_lifted}' if not_lifted else ''))
    took = refused(work)
    say(not took, f'refused: {len(REFUSED)} AVX-512 encodings' + (f'; lifted by mistake: {took}' if took else ''))
    for name, ok, detail in helpers(work):
        say(ok, f'{name}: {"every input" if ok else detail}')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
