#!/usr/bin/env python3
"""widetokens.py <work folder>: a path cut at its separators with wcstok, each folder on the way made with CreateDirectoryW
(arm64), as games make the folder of their saved games. First with the universal C runtime, whose wcstok takes three
arguments, then with msvcrt.dll, whose takes two: the third register then holds anything. Each program ends with 42 when
it has made three folders, cut another string without losing its place (the first one only), and _wcslwr has made its
text small; 1: a folder was not made, 2: not three of them, 3: the other string, 4: _wcslwr."""
import os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
def code(third, inner): return f'''
 push %rbx\n push %rsi\n push %rdi\n sub $32, %rsp\n lea Lmade(%rip), %rdi\n xor %esi, %esi
 lea Lpath(%rip), %rcx\n lea Lsep(%rip), %rdx\n {third}\n call *Liwcstok(%rip)
1: test %rax, %rax\n je 4f
2: movzwl (%rax), %ecx\n add $2, %rax\n test %ecx, %ecx\n je 3f\n mov %cx, (%rdi)\n add $2, %rdi\n jmp 2b
3: movw $0, (%rdi)\n inc %esi
 lea Lmade(%rip), %rcx\n xor %edx, %edx\n call *LiCreateDirectoryW(%rip)\n mov $1, %ebx\n test %eax, %eax\n je 9f
 movw $47, (%rdi)\n add $2, %rdi\n {inner}
 xor %ecx, %ecx\n lea Lsep(%rip), %rdx\n {third}\n call *Liwcstok(%rip)\n jmp 1b
4: mov $2, %ebx\n cmp $3, %esi\n jne 9f
 lea Lbig(%rip), %rcx\n call *Li_wcslwr(%rip)\n mov $4, %ebx\n mov Lsmall(%rip), %rcx\n cmp %rcx, (%rax)\n jne 9f\n mov $42, %ebx
9: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3
'''
THIRD = 'lea Lctx(%rip), %r8'; INNER = '''mov $3, %ebx\n lea Lother(%rip), %rcx\n lea Lsep(%rip), %rdx\n lea Lctx2(%rip), %r8\n call *Liwcstok(%rip)\n test %rax, %rax\n je 9f\n cmpw $120, (%rax)\n jne 9f'''
wide = lambda s: '.short ' + ', '.join(str(ord(c)) for c in s + '\0') + '\n'
DATA = 'Lctx: .quad 0\nLctx2: .quad 0\nLsep: ' + wide('/') + 'Lpath: ' + wide('C:\\daisy\\tokens//users/1//') + 'Lother: ' + wide('x/y') + '.p2align 3\nLbig: ' + wide('HeAd') + '.p2align 3\nLsmall: ' + wide('head') + 'Lmade: .zero 256\n'
FN = lambda dll: {'KERNEL32.dll': ['CreateDirectoryW', 'ExitProcess'], dll: ['wcstok', '_wcslwr']}
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); ok = 1
    for name, dll, c in (('widetokens', 'api-ms-win-crt-string-l1-1-0.dll', code(THIRD, INNER)), ('widetokens2', 'msvcrt.dll', code('mov $1, %r8d', ''))):
        for d, _, _ in os.walk(w):   # the folders an earlier run made
            if os.path.basename(d) == 'tokens' and name + '.' in d: shutil.rmtree(d)
        ok &= fibers.run(w, name, fibers.program(c, DATA, FN(dll)), 'a path is cut with wcstok of ' + dll)
    sys.exit(not ok)
