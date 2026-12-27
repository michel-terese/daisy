#!/usr/bin/env python3
"""startprogram.py <work folder>: a program that starts another one of its folder, converted with it (arm64). The converter
has to find it by its name, given as a pattern ("other%s.exe"). The other one gets the command line as it was written
and its arguments, runs without the options window, and the first one can wait for it and read how it ended. The other
then starts the first again, which has another name in the app. One that was not converted is not found (error 2).
Ends with 42; 1: the missing program was started, 2: another error than 2, 3: the other did not start, 4: the wait
failed, 5: the other did not end with 7 (it ends with 10 for a wrong command line, 11 when it cannot start the first)."""
import os, shutil, subprocess, sys
HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
K = 'KERNEL32.dll'
def start(app, cmd): return (f' lea Linfo(%rip), %rax\n mov %rax, 72(%rsp)\n lea Lsi(%rip), %rax\n mov %rax, 64(%rsp)\n xor %eax, %eax\n mov %rax, 56(%rsp)\n mov %rax, 48(%rsp)\n mov %rax, 40(%rsp)\n mov %rax, 32(%rsp)\n'
    f' lea L{app}(%rip), %rcx\n lea L{cmd}(%rip), %rdx\n xor %r8d, %r8d\n xor %r9d, %r9d\n call *LiCreateProcessA(%rip)\n')
def ended(code): return f' mov Linfo(%rip), %rcx\n mov $30000, %edx\n call *LiWaitForSingleObject(%rip)\n mov $4, %ebx\n test %eax, %eax\n jne 9f\n mov Linfo(%rip), %rcx\n lea Lcode(%rip), %rdx\n call *LiGetExitCodeProcess(%rip)\n mov $5, %ebx\n cmpl ${code}, Lcode(%rip)\n jne 9f\n'
END = '9: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3\n'
def same(other): return f' call *LiGetCommandLineA(%rip)\n lea {other}(%rip), %rcx\n1: mov (%rax), %dl\n cmp (%rcx), %dl\n jne 2f\n inc %rax\n inc %rcx\n test %dl, %dl\n jne 1b\n'
DATA = '.p2align 3\nLinfo: .zero 24\nLsi: .long 104\n .zero 100\nLcode: .long 0\nLpattern: .asciz "other%s.exe"\nLmissing: .asciz "C:\\\\daisy\\\\absent.exe"\nLother: .asciz "C:\\\\daisy/Other.exe"\nLfirst: .asciz "startprogram.exe"\nLargs: .asciz " \\"one two\\" \\"-three=\\\\\\"3\\\\\\"\\""\nLagain: .asciz "again"\n'
FNS = {K: ['CreateProcessA', 'GetLastError', 'WaitForSingleObject', 'GetExitCodeProcess', 'GetCommandLineA', 'ExitProcess']}
FIRST = ' sub $88, %rsp\n' + same('Lagain') + ' mov $9, %ebx\n jmp 9f\n2: mov $1, %ebx\n' + start('missing', 'args') + ' test %eax, %eax\n jne 9f\n mov $2, %ebx\n call *LiGetLastError(%rip)\n cmp $2, %eax\n jne 9f\n mov $3, %ebx\n' \
    + start('other', 'args') + ' test %eax, %eax\n je 9f\n' + ended(7) + ' mov $42, %ebx\n' + END
OTHER = ' sub $88, %rsp\n mov $10, %ebx\n' + same('Largs') + ' jmp 3f\n2: jmp 9f\n3: mov $11, %ebx\n' + start('first', 'again') + ' test %eax, %eax\n je 9f\n' + ended(9) + ' mov $7, %ebx\n' + END
def write(w, name, asm):
    open(f'{w}/{name}.s', 'w').write(asm); subprocess.run(['clang', '-arch', 'x86_64', '-c', f'{w}/{name}.s', '-o', f'{w}/{name}.o'], check=True); fibers.exe(f'{w}/startprogram/{name}.exe', fibers.section(f'{w}/{name}.o'))
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); shutil.rmtree(f'{w}/startprogram', ignore_errors=True); os.makedirs(f'{w}/startprogram')
    write(w, 'startprogram', fibers.program(FIRST, DATA, FNS)); write(w, 'other', fibers.program(OTHER, DATA, FNS))
    def convert(exe, out, *more): return subprocess.run([sys.executable, '-I', '-B', HERE + '/tools/daisy64.py', f'{w}/startprogram', exe, 'startprogram', '--arch', 'arm64', *more], env={**os.environ, 'DAISY_OUT': out, 'DAISY_HOST': 'local'}, capture_output=True, text=True)
    found = subprocess.run([sys.executable, '-I', '-B', HERE + '/tools/daisy64.py', '--companions', f'{w}/startprogram', 'startprogram.exe'], capture_output=True, text=True).stdout.split()
    a, b = convert('startprogram.exe', f'{w}/first'), convert('other.exe', f'{w}/with', '--companion')
    if a.returncode or b.returncode: sys.exit('did not convert: ' + (a.stdout + a.stderr + b.stdout + b.stderr)[-800:])
    m = f'{w}/first/startprogram.app/Contents/MacOS'; shutil.copy(f'{w}/with/bin', m + '/other.exe')
    r = subprocess.run([m + '/startprogram'], env={**os.environ, 'W64_NOALERT': '1'}, capture_output=True, text=True, timeout=90)
    good = found == ['other.exe'] and r.returncode == 42 and not os.path.exists(f'{w}/with/data/other.exe')
    print('ok  ' if good else 'FAIL', f'startprogram: one program starts another (found {found}, exit {r.returncode})', '' if good else r.stderr[-900:]); sys.exit(not good)
