#!/usr/bin/env python3
"""cores32.py <work folder>: a 32-bit program is told of the number of processors its option says, and of the Mac's without
it, whichever way it asks: GetSystemInfo, GetLogicalProcessorInformation, and GetProcessAffinityMask, which knows 8 at
most. The program ends with that number, or with 100 and more when the three do not agree. It is converted in full, so
its options and the table of its launcher are the ones a conversion gives it."""
import json, os, struct, subprocess, sys
HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, HERE + '/tests/w64'); import fibers
FNS = 'GetSystemInfo GetLogicalProcessorInformation GetProcessAffinityMask ExitProcess'.split()
A = lambda l: f'({l} - LS + 0x400000)'   # the section starts at the image's own start, so an address is an offset
CODE = f'''.text
LS: .zero 0x1000
 push ${A('Linfo')}\n call *{A('LiGetSystemInfo')}\n mov {A('Linfo')}+20, %ebx
 push ${A('Llen')}\n push $0\n call *{A('LiGetLogicalProcessorInformation')}
 mov ${100}, %esi\n imul $24, %ebx, %eax\n cmp %eax, {A('Llen')}\n jne 9f
 push ${A('Lsystem')}\n push ${A('Lmask')}\n push $-1\n call *{A('LiGetProcessAffinityMask')}
 mov $101, %esi\n mov $255, %eax\n cmp $8, %ebx\n jae 1f\n mov %ebx, %ecx\n mov $1, %eax\n shl %cl, %eax\n dec %eax
1: cmp %eax, {A('Lmask')}\n jne 9f\n cmp %eax, {A('Lsystem')}\n jne 9f\n mov %ebx, %esi
9: push %esi\n call *{A('LiExitProcess')}\n int3
.org 0x2000
.long Lnames - LS, 0, 0, Ldll - LS, Ltable - LS\n.zero 20
Lnames: {''.join(f'.long Ln{f} - LS{chr(10)}' for f in FNS)}.long 0
Ltable: {''.join(f'Li{f}: .long Ln{f} - LS{chr(10)}' for f in FNS)}.long 0
Ldll: .asciz "KERNEL32.dll"
{''.join(f'Ln{f}: .short 0{chr(10)}.asciz "{f}"{chr(10)}' for f in FNS)}
.p2align 4
Linfo: .zero 64\nLlen: .long 0\nLmask: .long 0\nLsystem: .long 0
.org 0x3000
'''
def exe(path, image):
    h = bytearray(0x400); h[:2] = b'MZ'; struct.pack_into('<I', h, 60, 64); h[64:68] = b'PE\0\0'
    struct.pack_into('<HHIIIHH', h, 68, 0x14c, 2, 0, 0, 0, 224, 0x103)
    struct.pack_into('<HBBIIIIIIIIIHHHHHHIIIIHHIIIIII', h, 88, 0x10b, 14, 0, 0x1000, 0x1000, 0, 0x1000, 0x1000, 0x2000, 0x400000, 0x1000, 0x200, 5, 0, 0, 0, 5, 0, 0, 0x3000, 0x400, 0, 2, 0, 0x100000, 0x1000, 0x100000, 0x1000, 0, 16)
    struct.pack_into('<II', h, 88 + 96 + 8, 0x2000, 40)
    for i, (n, fl) in enumerate(((b'.text', 0x60000020), (b'.data', 0xc0000040))): struct.pack_into('<8sIIIIIIHHI', h, 88 + 224 + 40 * i, n, 0x1000, 0x1000 * (i + 1), 0x1000, 0x400 + 0x1000 * i, 0, 0, 0, 0, fl)
    open(path, 'wb').write(h + image[0x1000:0x3000])
def section(o):
    b = open(o, 'rb').read(); q = 28   # a 32-bit Mach-O object: its first segment, its first section
    while struct.unpack_from('<I', b, q)[0] != 1: q += struct.unpack_from('<I', b, q + 4)[0]
    size, off = struct.unpack_from('<II', b, q + 56 + 36); return b[off:off + size]
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); a = w + '/x/Cores.app/Contents'; bad = 0
    for d in (w + '/data', w + '/x/data', a + '/MacOS'): os.makedirs(d, exist_ok=True)
    open(w + '/c.s', 'w').write(CODE); subprocess.run(['clang', '-target', 'i386-apple-macos10.13', '-c', w + '/c.s', '-o', w + '/c.o'], check=True)
    for d in (w + '/data', w + '/x/data'): exe(d + '/cores.exe', section(w + '/c.o'))
    b = subprocess.run([sys.executable, '-I', '-B', HERE + '/tools/build.py', w + '/data', w + '/o', 'cores.exe', '--auto', '--arch', 'arm64' if os.uname().machine == 'arm64' else 'x86_64'], capture_output=True, text=True)
    if b.returncode: sys.exit('FAIL the conversion: ' + (b.stdout + b.stderr)[-1500:])
    os.replace(w + '/o/cores', a + '/MacOS/Cores'); ids = [o['id'] for o in json.load(open(w + '/o/options/daisy-game.json'))['options']]
    env = {k: v for k, v in os.environ.items() if k not in ('DAISY_CPUS', 'PE2_TRACE', 'W64_TRACE')}; f = w + '/x/options.txt'
    def check(text, want, what, **more):
        global bad
        if os.path.exists(f): os.unlink(f)
        if text: open(f, 'w').write(text)
        r = subprocess.run([a + '/MacOS/Cores'], env={**env, **more}, capture_output=True, text=True, timeout=60); ok = r.returncode == want; bad += not ok
        print('ok  ' if ok else 'FAIL', f'cores32: {what} (exit {r.returncode})', '' if ok else r.stderr[-800:])
    if ids != ['cores', 'fps', 'log']: bad += 1; print('FAIL its options:', ids)
    check('', min(os.cpu_count(), 32), 'without a choice, the Mac\'s processors')
    for n in (1, 6): check(f'cores={n}\n', n, f'{n} chosen')
    check('cores=6\n', 2, 'the environment wins', DAISY_CPUS='2')
    sys.exit(bool(bad))
