#!/usr/bin/env python3
"""filecalls.py <work folder>: a file written with WriteFileEx and read back with ReadFileEx (arm64), as UNCHARTED writes
and loads its saves. Each callback waits for an alertable sleep, which it ends, and gets the error, the count of bytes and
the OVERLAPPED. The program ends with 42; 1: no file, 2: the write was refused, 3: its callback did not run in the sleep, or
ran before, 4: it got other arguments, 5: the read was refused, 6: its callback failed, 7: other bytes came back, 8: a read
past the end was not refused as one."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
def rw(name, size, bad): return f' mov Lfile(%rip), %rcx\n lea {bad[0]}(%rip), %rdx\n mov ${size}, %r8d\n lea Lov(%rip), %r9\n lea Ldone(%rip), %rax\n mov %rax, 32(%rsp)\n movl $0, Lruns(%rip)\n call *Li{name}(%rip)\n mov ${bad[1]}, %ebx\n'
def slept(bad, args): return f' mov ${bad}, %ebx\n cmpl $0, Lruns(%rip)\n jne 1f\n mov $1000, %ecx\n mov $1, %edx\n call *LiSleepEx(%rip)\n cmp $0xc0, %eax\n jne 1f\n cmpl $1, Lruns(%rip)\n jne 1f\n mov ${args}, %ebx\n cmpl $0, Lerr(%rip)\n jne 1f\n cmpl $8, Lbytes(%rip)\n jne 1f\n lea Lov(%rip), %rax\n cmp %rax, Lgot(%rip)\n jne 1f\n'
CODE = '''
 push %rbx\n sub $64, %rsp\n mov $260, %ecx\n lea Lfolder(%rip), %rdx\n call *LiGetTempPathA(%rip)
 lea Lfolder(%rip), %rcx\n lea Lname(%rip), %rdx\n call *LilstrcatA(%rip)
 lea Lfolder(%rip), %rcx\n mov $0xc0000000, %edx\n xor %r8d, %r8d\n xor %r9d, %r9d\n movq $2, 32(%rsp)\n movq $0x44000000, 40(%rsp)\n mov %r9, 48(%rsp)\n call *LiCreateFileA(%rip)
 mov $1, %ebx\n cmp $-1, %rax\n je 1f\n mov %rax, Lfile(%rip)
''' + rw('WriteFileEx', 8, ('Lout', 2)) + ' test %eax, %eax\n je 1f\n' + slept(3, 4) + rw('ReadFileEx', 8, ('Lin', 5)) + ' test %eax, %eax\n je 1f\n' + slept(6, 6) + '''
 mov $7, %ebx\n mov Lout(%rip), %rax\n cmp %rax, Lin(%rip)\n jne 1f\n movl $4096, Lov+16(%rip)
''' + rw('ReadFileEx', 8, ('Lin', 8)) + ''' test %eax, %eax\n jne 1f\n call *LiGetLastError(%rip)\n cmp $38, %eax\n jne 1f\n mov $42, %ebx
1: mov Lfile(%rip), %rcx\n call *LiCloseHandle(%rip)\n mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3
 .p2align 4
Ldone: incl Lruns(%rip)\n mov %ecx, Lerr(%rip)\n mov %edx, Lbytes(%rip)\n mov %r8, Lgot(%rip)\n ret
'''
DATA = 'Lfile: .quad 0\nLov: .quad 0, 0\n .long 4, 0\n .quad 0\nLout: .ascii "saved it"\nLin: .quad 0\nLgot: .quad 0\nLruns: .long 0\nLerr: .long 9\nLbytes: .long 0\nLname: .asciz "daisy-filecalls.tmp"\nLfolder: .zero 300\n'
IMPORTS = {'KERNEL32.dll': 'GetTempPathA lstrcatA CreateFileA WriteFileEx ReadFileEx SleepEx GetLastError CloseHandle ExitProcess'.split()}
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    sys.exit(not fibers.run(os.path.abspath(sys.argv[1]), 'filecalls', fibers.program(CODE, DATA, IMPORTS), 'a file is written and read with callbacks'))
