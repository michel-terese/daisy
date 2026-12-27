#!/usr/bin/env python3
"""tests/arm64/mmxdiff.py: the lifter's MMX (pe2mac/lift_a64.py Lifter.mmx, which every x86 route shares) against the
processor's own MMX, instruction by instruction, as 32-bit and as 64-bit code (there with movq to and from rax too).

Each form below is lifted by the real lifter into C, compiled for arm64 with runtime/arm64/x86cpu.h and run on a set of
inputs (mm0, mm1, xmm0, xmm1, eax); the same instruction is run by the processor (an x86_64 build with the instruction
in inline assembly: natively on an Intel Mac, under Rosetta on Apple silicon) on the same inputs. Every register the
instruction can change is printed by both and the two texts must be equal. A deliberately wrong lift (paddb lifted as
paddw) must be caught: the negative control.

  mmxdiff.py [work dir]      prints PASS n forms x m inputs, or the first differences; exit 0 / 1, 2 = could not run
Without an x86_64 runner the lifted code still runs: the 64-bit lift must give what the 32-bit one gives, and movq to and
from rax the whole register. The exit is then 2, as nothing was compared with a processor.
Needs clang with both arches and an x86_64 runner (Rosetta on Apple silicon). Capstone is not needed: the operands are
made by hand (lift_a64.Reg / Imm), and a stand-in capstone module is used when the real one is not installed."""
import sys; sys.dont_write_bytecode = True
import os, random, subprocess, tempfile, types

H = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    import capstone  # noqa: F401
except ImportError:                     # only the X86_OP_* constants are read here: stable stand-ins do
    cs = types.ModuleType('capstone'); xc = types.ModuleType('capstone.x86_const'); _k = {}
    def _ga(n): return _k.setdefault(n, len(_k) + 1)
    xc.__getattr__ = _ga; cs.__getattr__ = _ga; cs.x86_const = xc
    sys.modules['capstone'] = cs; sys.modules['capstone.x86_const'] = xc
sys.path.insert(0, H)
from pe2mac import lift_a64 as L  # noqa: E402

BIN = '''paddb paddw paddd paddq paddsb paddsw paddusb paddusw psubb psubw psubd psubq psubsb psubsw psubusb psubusw
pmullw pmulhw pmulhuw pmuludq pmaddwd pmaddubsw pmulhrsw psadbw pavgb pavgw pminub pmaxub pminsw pmaxsw
pand pandn por pxor pcmpeqb pcmpeqw pcmpeqd pcmpgtb pcmpgtw pcmpgtd psllw pslld psllq psrlw psrld psrlq psraw psrad
packsswb packssdw packuswb punpcklbw punpcklwd punpckldq punpckhbw punpckhwd punpckhdq
phaddw phaddd phaddsw phsubw phsubd phsubsw pshufb psignb psignw psignd pabsb pabsw pabsd movq'''.split()
FORMS = [(m, 'mm0', 'mm1') for m in BIN]
FORMS += [(m, 'mm0', n) for m in ('psllw', 'pslld', 'psllq', 'psrlw', 'psrld', 'psrlq', 'psraw', 'psrad') for n in (0, 1, 7, 15, 16, 31, 33, 64)]
FORMS += [('palignr', 'mm0', 'mm1', n) for n in (0, 1, 3, 7, 8, 9, 15, 16, 20)]
FORMS += [('pshufw', 'mm0', 'mm1', n) for n in (0x1b, 0xe4, 0x00, 0xff)]
FORMS += [('pextrw', 'eax', 'mm1', n) for n in range(4)] + [('pinsrw', 'mm0', 'eax', n) for n in range(4)]
FORMS += [('pmovmskb', 'eax', 'mm1'), ('movd', 'eax', 'mm1'), ('movd', 'mm0', 'eax'), ('movq2dq', 'xmm0', 'mm1'),
          ('movdq2q', 'mm0', 'xmm1'), ('cvtps2pi', 'mm0', 'xmm1'), ('cvttps2pi', 'mm0', 'xmm1'), ('cvtpd2pi', 'mm0', 'xmm1'),
          ('cvttpd2pi', 'mm0', 'xmm1'), ('cvtpi2pd', 'xmm0', 'mm1'), ('cvtpi2ps', 'xmm0', 'mm1'),
          ('cvtpi2pd', 'xmm0', 'mem'), ('cvtpi2ps', 'xmm0', 'mem')]   # mem: mm1's value in memory (no mm operand)
FORMS64 = FORMS + [('movq', 'mm0', 'rax'), ('movq', 'rax', 'mm1')]
def forms_of(bits): return FORMS64 if bits == 64 else FORMS


class Mem:
    """qword ptr at guest address 8, which holds mm1's value"""
    type = L.X.X86_OP_MEM; size = 8
    mem = types.SimpleNamespace(base=0, index=0, scale=1, disp=8, segment=0)


SIZE = {'mm0': 8, 'mm1': 8, 'xmm0': 16, 'xmm1': 16, 'eax': 4, 'rax': 8}


def lift(form, lf, wrong=False):
    m, *ops = form
    o = [L.Imm(x) if isinstance(x, int) else Mem() if x == 'mem' else L.Reg(x, SIZE[x]) for x in ops]
    if wrong and m == 'paddb': m = 'paddw'
    i = types.SimpleNamespace(mnemonic=m, operands=o, prefix=[0, 0, 0, 0], address=0, size=3, op_str='')
    lf.cur = i
    return lf.mmx(i, o) if any(lf.is_mm(x) for x in o) else getattr(lf, 'i_' + m)(i, o)   # as Lifter.insn chooses


def inputs(n):
    r = random.Random(1208); out = []
    def fl(): return int.from_bytes(__import__('struct').pack('<f', r.uniform(-3e9, 3e9) if r.random() < .8 else r.uniform(-9, 9)), 'little')
    def db(): return int.from_bytes(__import__('struct').pack('<d', r.uniform(-3e9, 3e9) if r.random() < .8 else r.uniform(-9, 9)), 'little')
    edge = [0, 0xffffffffffffffff, 0x8000000080000000, 0x7fff7fff7fff7fff, 0x8080808080808080, 0x0001000100010001]
    for k in range(n):
        mm0 = edge[k] if k < len(edge) else r.getrandbits(64)
        mm1 = edge[-1 - k] if k < len(edge) else r.getrandbits(64)
        if k % 3 == 0: x1 = (fl() | fl() << 32, fl() | fl() << 32)             # floats (cvtps2pi)
        elif k % 3 == 1: x1 = (db(), db())                                       # doubles (cvtpd2pi)
        else: x1 = (r.getrandbits(64), r.getrandbits(64))                         # any bits (NaN, out of range)
        out.append((mm0, mm1, (r.getrandbits(64), r.getrandbits(64)), x1, r.getrandbits(32)))
    return out


def asm_text(form):
    m, *ops = form
    return f'{m} ' + ', '.join('qword ptr [%0+8]' if x == 'mem' else str(x) for x in ops)


def lifter(bits=32):
    lf = object.__new__(L.Lifter); lf.bits = bits; lf.xloc = (); lf.nolock = False
    # the attributes Lifter.__init__ sets that these handlers read (an empty rw: the operands are made by hand)
    r32 = ['eax', 'ecx', 'edx', 'ebx', 'esp', 'ebp', 'esi', 'edi']
    lf.W, lf.T = bits // 8, f'uint{bits}_t'; lf.A = lf.T
    lf.gpr = r32 if bits == 32 else ['r' + r_[1:] for r_ in r32]
    names = {}
    if bits == 64:
        for w_, n_ in zip(lf.gpr, r32): names[w_] = (w_, 8, False); names[n_] = (w_, 4, False)
        lf.ea = lambda op, lea=False, insn=None: '((uint64_t)(uintptr_t)pe2_mem + 8)'   # Mem in a flat address space
    for r_ in lf.gpr if bits == 32 else ():
        names[r_] = (r_, 4, False); names[r_[1:]] = (r_, 2, False)
    for r_ in ('eax', 'ecx', 'edx', 'ebx') if bits == 32 else ():
        names[r_[1] + 'l'] = (r_, 1, False); names[r_[1] + 'h'] = (r_, 1, True)
    lf.names = names; lf.reg_index = {r_: k for k, r_ in enumerate(lf.gpr)}
    lf.AX, lf.CX, lf.DX, lf.SP, lf.SI, lf.DI, lf.BP, lf.BX = (lf.gpr[k] for k in (0, 1, 2, 4, 6, 7, 5, 3))
    lf.order, lf.unaligned, lf.precise = 'none', False, False
    lf.pe = types.SimpleNamespace(base=0); lf.rw = types.SimpleNamespace()
    return lf


def build(work, forms, ins, wrong=False, bits=32):
    """(arm64 C source, x86_64 C source); a 64-bit build starts from, and prints, the whole of rax"""
    lf = lifter(bits); T = f'uint{bits}_t'
    if bits == 64: ins = [(m0, m1, x0, x1, eax | (m0 ^ m1 >> 7) << 32 & 0xffffffff00000000) for m0, m1, x0, x1, eax in ins]
    ax = 'rax %016llx' if bits == 64 else 'eax %08llx'; M = '0' if bits == 64 else 'pe2_mem'
    load = ' '.join(f'{T} {r_} = c->r[{k}];' for k, r_ in enumerate(lf.gpr)) + f' uint8_t *const M = {M}; (void)M;'
    sync = ' '.join(f'c->r[{k}] = {r_};' for k, r_ in enumerate(lf.gpr))
    a = ['#include "x86cpu.h"', '#include <stdio.h>', '#include <inttypes.h>', 'uint8_t *pe2_mem;',
         'static void show(const char *n, cpu_t *c) { printf("%s mm0 %016" PRIx64 " mm1 %016" PRIx64 " x0 %016" PRIx64 " %016" PRIx64 " AX\\n", n, c->mm[0], c->mm[1], c->x[0].q[0], c->x[0].q[1], (unsigned long long)c->r[0]); }'.replace('AX', ax)]
    for k, f in enumerate(forms):
        body = lift(f, lf, wrong)
        a.append(f'static void t{k}(cpu_t *c) {{ {load} {" ".join(body)} {sync} }}')
    a.append('int main(void) { static const uint64_t in[][7] = {')
    for mm0, mm1, x0, x1, eax in ins: a.append(f'  {{{mm0:#x}ull, {mm1:#x}ull, {x0[0]:#x}ull, {x0[1]:#x}ull, {x1[0]:#x}ull, {x1[1]:#x}ull, {eax:#x}ull}},')
    a.append('}; cpu_t c; static uint64_t mem[2]; pe2_mem = (uint8_t *)mem;')
    a.append(f'  for (unsigned j = 0; j < {len(ins)}; j++) {{')
    for k, f in enumerate(forms):
        a.append(f'    memset(&c, 0, sizeof c); c.mxcsr = 0x1f80; c.mm[0] = in[j][0]; c.mm[1] = in[j][1]; c.x[0].q[0] = in[j][2]; c.x[0].q[1] = in[j][3]; '
                 f'c.x[1].q[0] = in[j][4]; c.x[1].q[1] = in[j][5]; c.r[0] = ({T})in[j][6]; mem[1] = in[j][1]; t{k}(&c); show("{asm_text(f)[:24]}", &c);')
    a.append('  } return 0; }')
    x = ['#include <stdio.h>', '#include <inttypes.h>', '#include <string.h>',
         'typedef struct { uint64_t mm0, mm1, x0[2], x1[2], rax; } st_t;',
         'static void show(const char *n, st_t *s) { printf("%s mm0 %016" PRIx64 " mm1 %016" PRIx64 " x0 %016" PRIx64 " %016" PRIx64 " AX\\n", n, s->mm0, s->mm1, s->x0[0], s->x0[1], (unsigned long long)s->rax); }'.replace('AX', ax)]
    for k, f in enumerate(forms):
        x.append(f'static void t{k}(st_t *s) {{ __asm__ volatile("movq mm0, [%0]\\n movq mm1, [%0+8]\\n movdqu xmm0, [%0+16]\\n '
                 f'movdqu xmm1, [%0+32]\\n mov rax, [%0+48]\\n {asm_text(f)}\\n movq [%0], mm0\\n movq [%0+8], mm1\\n movdqu [%0+16], xmm0\\n '
                 f'mov [%0+48], rax\\n emms\\n" :: "r"(s) : "rax", "xmm0", "xmm1", "mm0", "mm1", "memory"); }}')
    x.append('int main(void) { static const uint64_t in[][7] = {')
    for mm0, mm1, x0, x1, eax in ins: x.append(f'  {{{mm0:#x}ull, {mm1:#x}ull, {x0[0]:#x}ull, {x0[1]:#x}ull, {x1[0]:#x}ull, {x1[1]:#x}ull, {eax:#x}ull}},')
    x.append('}; st_t s;')
    x.append(f'  for (unsigned j = 0; j < {len(ins)}; j++) {{')
    for k, f in enumerate(forms):
        x.append(f'    s.mm0 = in[j][0]; s.mm1 = in[j][1]; s.x0[0] = in[j][2]; s.x0[1] = in[j][3]; s.x1[0] = in[j][4]; s.x1[1] = in[j][5]; '
                 f's.rax = ({T})in[j][6]; t{k}(&s); show("{asm_text(f)[:24]}", &s);')
    x.append('  } return 0; }')
    return '\n'.join(a) + '\n', '\n'.join(x) + '\n'


def threednow_stops(bits):
    """3DNow! is stopped by name, never lifted as something else"""
    lf = lifter(bits); o = [L.Reg('mm0', 8), L.Reg('mm1', 8)]
    i = types.SimpleNamespace(mnemonic='pfadd', operands=o, prefix=[0, 0, 0, 0], address=0, size=3, op_str='')
    try: lf.insn(0, i); return False
    except L.Unlifted as ex: return str(ex) == '3DNow! pfadd'


def run(work, ins_n=24):
    """(status, message): status 0 pass, 1 differences, 2 could not run"""
    if os.uname().machine == 'x86_64': return 2, 'an Intel Mac runs the x86 side but not the arm64 lifted side: run this on Apple silicon'
    ins, outs = inputs(ins_n), {}
    inc = ['-I', os.path.join(H, 'runtime', 'arm64')]
    for bits in (32, 64):
        if not threednow_stops(bits): return 1, f'3DNow! pfadd was not stopped by name ({bits}-bit)'
        try: arm_c, x86_c = build(work, forms_of(bits), ins, bits=bits)
        except L.Unlifted as ex: return 1, f'the {bits}-bit lifter refused an MMX form: {ex}'
        wrong_c, _ = build(work, forms_of(bits), ins, wrong=True, bits=bits)
        arm = ['-arch', 'arm64', '-O1', '-w'] + inc + (['-DGUEST64'] if bits == 64 else [])
        for what, src, flags in (('lifted', arm_c, arm), ('wrong', wrong_c, arm), ('cpu', x86_c, ['-arch', 'x86_64', '-O1', '-w', '-mssse3', '-masm=intel'])):
            exe = os.path.join(work, f'{what}{bits}'); open(exe + '.c', 'w').write(src)
            r = subprocess.run(['clang'] + flags + [exe + '.c', '-o', exe], capture_output=True, text=True)
            if r.returncode: return (1 if what != 'cpu' else 2), f'{what}{bits}.c did not compile: {r.stderr[-800:]}'
            try: r = subprocess.run((['arch', '-x86_64'] if what == 'cpu' else []) + [exe], capture_output=True, text=True, timeout=120)
            except OSError as ex: r = types.SimpleNamespace(returncode=1, stderr=str(ex), stdout='')
            if r.returncode and what != 'cpu': return 1, f'{what}{bits} exited with {r.returncode}: {r.stderr[-300:]}'
            outs[what, bits] = r.stdout.splitlines() if not r.returncode else None
    for bits in (32, 64):
        cpu, lifted = outs['cpu', bits], outs['lifted', bits]
        if cpu is None: continue
        diffs = [(a, b) for a, b in zip(cpu, lifted) if a != b]
        if len(cpu) != len(lifted) or diffs:
            return 1, f'{bits}-bit: {len(diffs)} of {len(cpu)} differ; first: cpu    {diffs[0][0] if diffs else "?"}\n                         lifted {diffs[0][1] if diffs else "?"}'
        if not any(a != b for a, b in zip(cpu, outs['wrong', bits])): return 1, f'the control (paddb lifted as paddw) was not caught ({bits}-bit)'
    if None in (outs['cpu', 32], outs['cpu', 64]):
        bad = widths_differ(outs['lifted', 32], outs['lifted', 64])
        if bad: return 1, 'the 64-bit lift is not the 32-bit one: ' + bad
        if not widths_differ(outs['lifted', 32], outs['wrong', 64]): return 1, 'the control (paddb lifted as paddw) was not caught between the widths'
        return 2, f'no x86_64 runner (Rosetta), so nothing was compared with a processor. The {len(FORMS64)} forms lifted as 64-bit code agree with the 32-bit lift (control caught)'
    return 0, f'PASS {len(FORMS)} MMX forms as 32-bit and {len(FORMS64)} as 64-bit code x {ins_n} inputs: the lifted code gives the processor\'s results (control caught); 3DNow! stops by name'


def widths_differ(o32, o64):
    """the first line where the 64-bit lift disagrees with the 32-bit one, or with what movq to and from rax does; ''"""
    n, m, j = len(FORMS), len(FORMS64), 0
    if len(o32) // n != len(o64) // m: return 'a different number of results'
    for k, b in enumerate(o64):
        f = FORMS64[k % m]; w = b.split()   # ... mm0 V mm1 V x0 V V rax V
        mm0, mm1, rax = w[-8], w[-6], w[-1]
        if k % m < n:
            a = o32[j]; j += 1
            # a form that writes eax clears the upper half of rax; any other leaves all of it
            if a.rsplit(' ', 2)[0] != b.rsplit(' ', 2)[0] or a.split()[-1] != rax[8:] or (f[1] == 'eax' and rax[:8] != '0' * 8): return b
        elif (mm0 if f[1] == 'mm0' else mm1) != rax: return b
    return ''


if __name__ == '__main__':
    w = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix='mmxdiff-')
    os.makedirs(w, exist_ok=True)
    st, msg = run(w)
    print(msg)
    sys.exit(st)
