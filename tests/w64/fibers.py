#!/usr/bin/env python3
"""fibers.py <work folder>: a fiber made on one thread and run on two others in turn (arm64). Each time it runs it has to
see the thread it is on, by its id at gs:[0x48] and the block itself at gs:[0x30], and still have the fiber-local value
it stored the first time, which the threads that run it do not see. The program ends with 42, or with the
number of a check that failed."""
import os, struct, subprocess, sys
HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
def program(code, data, imports):
    """the source of one section, its labels local to the assembler (L) so that nothing is left to relocate: the code at
    0, at 0x1000 the import table, a pointer Li<name> for each function, and the data; exe() cuts it in two there, and
    takes the entries at 0x1f00, when the data ends there and there are any, for the function table"""
    at = lambda l: f'{l} - LS + 0x1000'; t = tables = names = ''
    for k, (dll, fns) in enumerate(imports.items()):
        t += f'.long {at(f"La{k}")}, 0, 0, {at(f"Ld{k}")}, {at(f"Lt{k}")}\n'; names += f'Ld{k}: .asciz "{dll}"\n'
        tables += f'La{k}: ' + ''.join(f'.quad {at("Ln" + f)}\n' for f in fns) + f'.quad 0\nLt{k}: ' + ''.join(f'Li{f}: .quad {at("Ln" + f)}\n' for f in fns) + '.quad 0\n'
        names += ''.join(f'Ln{f}: .short 0\n .asciz "{f}"\n' for f in fns)
    return 'LS:\n' + code + ' .org 0x1000\n' + t + '.zero 20\n' + tables + data + names
IMPORTS = {'KERNEL32.dll': 'ConvertThreadToFiber CreateFiber SwitchToFiber CreateThread WaitForSingleObject GetCurrentThreadId ExitProcess FlsAlloc FlsSetValue FlsGetValue'.split()}
DATA = 'Ljob: .quad 0\nLback: .quad 0\nLbad: .long 0\nLruns: .long 0\nLslot: .quad 0\n'
CODE = '''
 sub $56, %rsp
 xor %ecx, %ecx\n call *LiConvertThreadToFiber(%rip)
 xor %ecx, %ecx\n lea Lfiber(%rip), %rdx\n xor %r8d, %r8d\n call *LiCreateFiber(%rip)\n mov %rax, Ljob(%rip)
 xor %ecx, %ecx\n call *LiFlsAlloc(%rip)\n mov %eax, Lslot(%rip)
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
 mov Lslot(%rip), %ecx\n call *LiFlsGetValue(%rip)\n test %rax, %rax\n je 1f\n movl $5, Lbad(%rip)
1: xor %eax, %eax\n add $32, %rsp\n pop %rbx\n ret
 .p2align 4
Lfiber: sub $40, %rsp
 mov Lslot(%rip), %ecx\n mov $77, %edx\n call *LiFlsSetValue(%rip)
1: mov Lslot(%rip), %ecx\n call *LiFlsGetValue(%rip)\n cmp $77, %rax\n je 2f\n movl $4, Lbad(%rip)
2: incl Lruns(%rip)
 call *LiGetCurrentThreadId(%rip)
 cmp %gs:0x48, %eax\n je 2f\n movl $1, Lbad(%rip)
2: mov %gs:0x30, %rcx\n cmp 0x48(%rcx), %eax\n je 3f\n movl $2, Lbad(%rip)
3: mov Lback(%rip), %rcx\n call *LiSwitchToFiber(%rip)\n jmp 1b
'''
def section(o):
    """the bytes of the first section of a Mach-O object"""
    b = open(o, 'rb').read(); q = 32
    while struct.unpack_from('<I', b, q)[0] != 0x19: q += struct.unpack_from('<I', b, q + 4)[0]
    size, off = struct.unpack_from('<QI', b, q + 72 + 40); return b[off:off + size]
def exe(path, code):
    text, data = code[:0x1000].ljust(0x1000, b'\0'), code[0x1000:]; size = max(len(data) + 0xfff & ~0xfff, 0x1000); data = data.ljust(size, b'\0'); base = 0x140000000
    h = bytearray(0x400); h[:2] = b'MZ'; struct.pack_into('<I', h, 60, 64); h[64:68] = b'PE\0\0'
    struct.pack_into('<HHIIIHH', h, 68, 0x8664, 2, 0, 0, 0, 240, 0x22)
    struct.pack_into('<HBBIIIIIQIIHHHHHHIIIIHHQQQQII', h, 88, 0x20b, 14, 0, 0x1000, size, 0, 0x1000, 0x1000, base, 0x1000, 0x200, 6, 0, 0, 0, 6, 0, 0, 0x2000 + size, 0x400, 0, 3, 0x100, 0x100000, 0x1000, 0x100000, 0x1000, 0, 16)
    struct.pack_into('<II', h, 88 + 112 + 8, 0x2000, 40)
    n = 0
    while size == 0x1000 and n < 20 and any(data[0xf00 + 12 * n:0xf0c + 12 * n]): n += 1
    if n: struct.pack_into('<II', h, 88 + 112 + 24, 0x2f00, 12 * n)
    for i, (n, va, sz, ro, fl) in enumerate(((b'.text', 0x1000, 0x1000, 0x400, 0x60000020), (b'.data', 0x2000, size, 0x1400, 0xc0000040))):
        struct.pack_into('<8sIIIIIIHHI', h, 88 + 240 + 40 * i, n, sz, va, sz, ro, 0, 0, 0, 0, fl)
    open(path, 'wb').write(h + text + data)
def build(w, name, asm):
    """assemble and convert a program: the conversion, and the program's path"""
    f, o = f'{w}/{name}', f'{w}/{name}.out'; os.makedirs(f, exist_ok=True); open(f'{w}/{name}.s', 'w').write(asm)
    subprocess.run(['clang', '-arch', 'x86_64', '-c', f'{w}/{name}.s', '-o', f'{w}/{name}.o'], check=True); exe(f'{f}/{name}.exe', section(f'{w}/{name}.o'))
    b = subprocess.run([sys.executable, '-I', '-B', HERE + '/tools/daisy64.py', f, name + '.exe', name, '--arch', 'arm64'], env={**os.environ, 'DAISY_OUT': o, 'DAISY_HOST': 'local'}, capture_output=True, text=True)
    return b, f'{o}/{name}.app/Contents/MacOS/{name}'
def run(w, name, asm, what):
    """assemble, convert and run a program, which ends with 42 when all is well"""
    b, app = build(w, name, asm)
    r = subprocess.run([app], env={**os.environ, 'W64_NOALERT': '1'}, capture_output=True, text=True, timeout=60) if b.returncode == 0 else b
    ok = b.returncode == 0 and r.returncode == 42
    print('ok  ' if ok else 'FAIL', f'{name}: {what} (exit {r.returncode})', '' if ok else (r.stdout + r.stderr)[-500:]); return ok
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    sys.exit(not run(os.path.abspath(sys.argv[1]), 'fibers', program(CODE, DATA, IMPORTS), 'a fiber sees the thread it runs on'))
