#!/usr/bin/env python3
"""switches.py <sw1's x86_64 build>: the jump tables code discovery reads (Disc64.carried_tables), against the ones
sw1.c names: every case of a tab<N>, not the entry after its last one, and nothing from a not<N>. Then msvc's form,
whose entries are relative to the image and which clang cannot write for a Mac, as hand-made code."""
import sys; sys.dont_write_bytecode = True
import os, re, struct, subprocess, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import capstone  # noqa: E402
from pe2mac.lift_a64 import Disc64  # noqa: E402
from pe2mac.macho64 import Disc, MachO64  # noqa: E402

failed = 0


def arm(what, ok, got=''):
    global failed
    failed += not ok
    print(('ok    ' if ok else 'FAIL  ') + what + ('' if ok else f': {got}'))


def program(path):
    d = Disc(MachO64(path)); d.discover()
    names = re.findall(r'^([0-9a-f]+) \S _((tab|not)(\d)_\w+)$', subprocess.run(['/usr/bin/nm', path], capture_output=True, text=True, check=True).stdout, re.M)
    arm('sw1 has its tables', len(names) == 6, names)
    for at, name, kind, n in names:
        T, n = int(at, 16) - d.base, int(n)
        to = [T + v for v in struct.unpack_from(f'<{n + 1}i', d.img, T)]
        found = [t in d.cases for t in to]
        if kind == 'tab': arm(f'{name}: its {n} cases and no more', found == [True] * n + [False], found)
        else: arm(f'{name} (negative control): offsets of data give no case', not any(found[:n]), found)


ADD = b'\x49\x01\xd1' + b'\x48\x8d\x15\0\1\0\0'   # add r9, rdx; lea rdx, [other]


def msvc(end, add=ADD):
    """lea rdx, [image]; mov r9d, [rdx + rax*4 + table]; add; then end"""
    img = bytearray(0x1200)
    code = b'\x48\x8d\x15' + struct.pack('<i', -0x1007) + b'\x44\x8b\x8c\x82' + struct.pack('<i', 0x1100) + add + end
    img[0x1000:0x1030] = code.ljust(0x20, b'\x90') + b'\xc3' * 0x10
    struct.pack_into('<4I', img, 0x1100, 0x1020, 0x1024, 0x1028, 0x0a0a0a00)   # three cases, then other data
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64); md.detail = True
    insns = {i.address: i for i in md.disasm(bytes(img[0x1000:0x1030]), 0x1000)}
    d = types.SimpleNamespace(insns=insns, pe=types.SimpleNamespace(base=0, img=bytes(img)), cases=set(), jump_cases={}, table_loads=set(),
                              first_entries=[0x1000], in_code=lambda a: 0x1000 <= a < 0x1030)
    return Disc64.carried_tables(d, sorted(insns))


program(sys.argv[1])
got = msvc(b'\x41\xff\xe1'); arm('msvc: its register used again before jmp r9, three cases', got == {0x1020, 0x1024, 0x1028}, got)
got = msvc(b'\x4c\x89\xc8\xc3'); arm('msvc (negative control): the sum returned, not jumped to, no case', not got, got)
def again(to): return b'\x48\x8d\x05' + struct.pack('<i', to - 0x1016) + b'\x49\x01\xc1'   # lea rax, [to]; add r9, rax
got = msvc(b'\x41\xff\xe1', again(0)); arm('msvc: the image loaded again into another register for the sum, three cases', got == {0x1020, 0x1024, 0x1028}, got)
got = msvc(b'\x41\xff\xe1', again(0x40)); arm('msvc (negative control): another address added, no case', not got, got)
print(f'switches: {failed} failed'); sys.exit(failed != 0)
