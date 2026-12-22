#!/usr/bin/env python3
"""fibers.py <work folder>: a fiber made on one thread and run on two others in turn (arm64). Each time it runs it has to
see the thread it is on: its id at gs:[0x48], and the block itself at gs:[0x30]. The program ends with 42, or with the
number of a check that failed."""
import os, struct, subprocess, sys
HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FNS = 'ConvertThreadToFiber CreateFiber SwitchToFiber CreateThread WaitForSingleObject GetCurrentThreadId ExitProcess'.split()
# one section, its labels local to the assembler (L), so nothing is left to relocate: the code at 0, the data at 0x1000, cut in two below (.text at 0x1000, .data at 0x2000)
ASM = '''
LS: sub $56, %rsp
 xor %ecx, %ecx\n call *LiConvertThreadToFiber(%rip)
 xor %ecx, %ecx\n lea Lfiber(%rip), %rdx\n xor %r8d, %r8d\n call *LiCreateFiber(%rip)\n mov %rax, Ljob(%rip)
 mov $2, %ebx
1: xor %ecx, %ecx\n xor %edx, %edx\n lea Lworker(%rip), %r8\n xor %r9d, %r9d\n mov %r9, 32(%rsp)\n mov %r9, 40(%rsp)\n call *LiCreateThread(%rip)
 mov %rax, %rcx\n mov $-1, %edx\n call *LiWaitForSingleObject(%rip)
 dec %ebx\n jnz 1b
 mov Lbad(%rip), %ecx\n test %ecx, %ecx\n jnz 2f\n mov $3, %ecx\n cmpl $4, Lruns(%rip)\n jne 2f\n mov $42, %ecx
2: call *LiExitProcess(%rip)\n int3
 .p2align 4
Lworker: push %rbx\n sub $32, %rsp
 xor %ecx, %ecx\n call *LiConvertThreadToFiber(%rip)\n mov %rax, Lback(%rip)
 mov Ljob(%rip), %rcx\n call *LiSwitchToFiber(%rip)
 mov Ljob(%rip), %rcx\n call *LiSwitchToFiber(%rip)
 xor %eax, %eax\n add $32, %rsp\n pop %rbx\n ret
 .p2align 4
Lfiber: sub $40, %rsp
1: incl Lruns(%rip)
 call *LiGetCurrentThreadId(%rip)
 cmp %gs:0x48, %eax\n je 2f\n movl $1, Lbad(%rip)
2: mov %gs:0x30, %rcx\n cmp 0x48(%rcx), %eax\n je 3f\n movl $2, Lbad(%rip)
3: mov Lback(%rip), %rcx\n call *LiSwitchToFiber(%rip)\n jmp 1b
 .org 0x1000
LD: .long Lnames - LS + 0x1000, 0, 0, Ldll - LS + 0x1000, Liat - LS + 0x1000, 0, 0, 0, 0, 0
Lnames: ''' + ''.join(f'.quad Ln{f} - LS + 0x1000\n' for f in FNS) + '.quad 0\nLiat:\n' + ''.join(f'Li{f}: .quad Ln{f} - LS + 0x1000\n' for f in FNS) + '''.quad 0
Ljob: .quad 0\nLback: .quad 0\nLbad: .long 0\nLruns: .long 0\nLdll: .asciz "KERNEL32.dll"\n''' + ''.join(f'Ln{f}: .short 0\n .asciz "{f}"\n' for f in FNS)
def section(o):
    """the bytes of the first section of a Mach-O object"""
    b = open(o, 'rb').read(); q = 32
    while struct.unpack_from('<I', b, q)[0] != 0x19: q += struct.unpack_from('<I', b, q + 4)[0]
    size, off = struct.unpack_from('<QI', b, q + 72 + 40); return b[off:off + size]
def exe(path, code):
    text, data = code[:0x1000].ljust(0x1000, b'\0'), code[0x1000:].ljust(0x1000, b'\0'); base = 0x140000000
    h = bytearray(0x400); h[:2] = b'MZ'; struct.pack_into('<I', h, 60, 64); h[64:68] = b'PE\0\0'
    struct.pack_into('<HHIIIHH', h, 68, 0x8664, 2, 0, 0, 0, 240, 0x22)
    struct.pack_into('<HBBIIIIIQIIHHHHHHIIIIHHQQQQII', h, 88, 0x20b, 14, 0, 0x1000, 0x1000, 0, 0x1000, 0x1000, base, 0x1000, 0x200, 6, 0, 0, 0, 6, 0, 0, 0x3000, 0x400, 0, 3, 0x100, 0x100000, 0x1000, 0x100000, 0x1000, 0, 16)
    struct.pack_into('<II', h, 88 + 112 + 8, 0x2000, 40)
    for i, (n, va, ro, fl) in enumerate(((b'.text', 0x1000, 0x400, 0x60000020), (b'.data', 0x2000, 0x1400, 0xc0000040))):
        struct.pack_into('<8sIIIIIIHHI', h, 88 + 240 + 40 * i, n, 0x1000, va, 0x1000, ro, 0, 0, 0, 0, fl)
    open(path, 'wb').write(h + text + data)
def main(w):
    f, o = w + '/fibers', w + '/fibers.out'; os.makedirs(f, exist_ok=True); open(w + '/f.s', 'w').write(ASM)
    subprocess.run(['clang', '-arch', 'x86_64', '-c', w + '/f.s', '-o', w + '/f.o'], check=True); exe(f + '/fibers.exe', section(w + '/f.o'))
    b = subprocess.run([sys.executable, '-I', '-B', HERE + '/tools/daisy64.py', f, 'fibers.exe', 'fibers', '--arch', 'arm64'], env={**os.environ, 'DAISY_OUT': o, 'DAISY_HOST': 'local'}, capture_output=True, text=True)
    r = subprocess.run([f'{o}/fibers.app/Contents/MacOS/fibers'], env={**os.environ, 'W64_NOALERT': '1'}, capture_output=True, text=True, timeout=60) if b.returncode == 0 else b
    ok = b.returncode == 0 and r.returncode == 42
    print('ok  ' if ok else 'FAIL', f'fibers: a fiber sees the thread it runs on (exit {r.returncode})', '' if ok else (r.stdout + r.stderr)[-500:]); return ok
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    sys.exit(not main(os.path.abspath(sys.argv[1])))
