#!/usr/bin/env python3
"""bigbase.py <work folder>: a 64-bit program whose own address is inside the app made from it (arm64). Its 320 MB of
data make the app cover that address at every start, so the program has to be moved; it checks a relocated pointer
against the address it runs at, and ends with 42. A second one, small and at the usual address, stays there."""
import os, struct, subprocess, sys
HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
def exe(path, base, bss):
    """.text at 0x1000, .data (import table, a pointer, a value) at 0x2000, .reloc at 0x3000, .bss after it"""
    text, data, reloc, bs = 0x1000, 0x2000, 0x3000, 0x4000; ptr, val, iat = data + 0x100, data + 0x108, data + 0x60
    c = bytearray(b'\x48\x83\xec\x28')                                                         # sub rsp, 40
    def rip(op, to): c.extend(op); c.extend(struct.pack('<i', to - (text + len(c) + 4)))
    rip(b'\x48\x8b\x05', ptr); rip(b'\x48\x8d\x15', val)                                       # mov rax, [ptr]; lea rdx, [val]
    c.extend(b'\xb9\x01\0\0\0\x48\x39\xd0\x75\x02\x8b\x08'); rip(b'\xff\x15', iat); c.extend(b'\xcc')   # mov ecx, 1; cmp rax, rdx; jne +2; mov ecx, [rax]; call [ExitProcess]
    d = bytearray(0x200); struct.pack_into('<IIIII', d, 0, data + 0x40, 0, 0, data + 0x80, iat)
    struct.pack_into('<Q', d, 0x40, data + 0x90); struct.pack_into('<Q', d, 0x60, data + 0x90); d[0x80:0x8d] = b'KERNEL32.dll\0'; d[0x90:0x9e] = b'\0\0ExitProcess\0'
    struct.pack_into('<QI', d, 0x100, base + val, 42); r = struct.pack('<IIHH', data, 12, 0xa100, 0)
    h = bytearray(0x400); h[:2] = b'MZ'; struct.pack_into('<I', h, 60, 64); h[64:68] = b'PE\0\0'
    struct.pack_into('<HHIIIHH', h, 68, 0x8664, 4, 0, 0, 0, 240, 0x22)
    struct.pack_into('<HBBIIIIIQIIHHHHHHIIIIHHQQQQII', h, 88, 0x20b, 14, 0, 0x200, 0x400, 0, text, text, base, 0x1000, 0x200, 6, 0, 0, 0, 6, 0, 0, bs + bss, 0x400, 0, 3, 0x160, 0x100000, 0x1000, 0x100000, 0x1000, 0, 16)
    struct.pack_into('<II', h, 88 + 112 + 8, data, 40); struct.pack_into('<II', h, 88 + 112 + 40, reloc, 12)
    for i, (n, vs, va, rs, ro, fl) in enumerate(((b'.text', len(c), text, 0x200, 0x400, 0x60000020), (b'.data', 0x200, data, 0x200, 0x600, 0xc0000040),
                                                (b'.reloc', 12, reloc, 0x200, 0x800, 0x42000040), (b'.bss', bss, bs, 0, 0, 0xc0000080))):
        struct.pack_into('<8sIIIIIIHHI', h, 88 + 240 + 40 * i, n, vs, va, rs, ro, 0, 0, 0, 0, fl)
    open(path, 'wb').write(h + bytes(c).ljust(0x200, b'\0') + d + r.ljust(0x200, b'\0'))
def main(w):
    bad = 0
    for name, base, bss, moved in (('big', 0x10a000000, 320 << 20, True), ('small', 0x140000000, 0x1000, False)):
        f, o = f'{w}/{name}', f'{w}/{name}.out'; os.makedirs(f, exist_ok=True); exe(f'{f}/{name}.exe', base, bss)
        b = subprocess.run([sys.executable, '-I', '-B', HERE + '/tools/daisy64.py', f, name + '.exe', name, '--arch', 'arm64'], env={**os.environ, 'DAISY_OUT': o, 'DAISY_HOST': 'local'}, capture_output=True, text=True)
        at = [l for l in b.stdout.splitlines() if l.startswith(f'{name}.exe: base ')]; at = int(at[0].split()[2].rstrip(','), 16) if at else 0
        app = f'{o}/{name}.app/Contents/MacOS/{name}'; rc = [subprocess.run([app], env={**os.environ, 'W64_NOALERT': '1'}, capture_output=True, text=True, timeout=60) for _ in range(5)] if os.path.exists(app) else []
        ok = b.returncode == 0 and rc and all(r.returncode == 42 for r in rc) and (at != base) == moved; bad += not ok
        print('ok  ' if ok else 'FAIL', f'{name}: made for {base:#x}, runs at {at:#x}, exits {[r.returncode for r in rc]}', '' if ok else (b.stdout + b.stderr)[-600:] + (rc[0].stderr[-300:] if rc else ''))
    return bad
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    sys.exit(main(os.path.abspath(sys.argv[1])) != 0)
