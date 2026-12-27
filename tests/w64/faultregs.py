#!/usr/bin/env python3
"""faultregs.py <work folder>: the registers an exception handler sees (arm64). A program gives every general register a
value of its own, changes some of them in the block that ends up touching memory that is not there, in ten ways: loads and
stores of each size, off their alignment, an addition to memory, a vector, a string load, a jump and an exchange. A
vectored handler finds all sixteen registers and the address of the instruction as Windows has them,
moves on past the instruction and changes a register, which the program then sees. The program ends with 42, or with the
number of the first case that went wrong plus 100 times the number of the register (16: rip, 17: the number of faults, 18: the handler's change)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
IMPORTS = {'KERNEL32.dll': 'AddVectoredExceptionHandler ExitProcess'.split()}
R = 'rax rcx rdx rbx rsp rbp rsi rdi r8 r9 r10 r11 r12 r13 r14 r15'.split()
# (the instruction, by the register that holds the bad address, what is changed before it in the same block)
CASES = [('mov (%rbx), %rax', 'rbx', ['r9', 'rcx']), ('mov 3(%rbp), %edx', 'rbp', ['rdx']), ('movzwl (%r12), %r12d', 'r12', ['r15', 'rax']),
         ('mov %cl, (%rdi)', 'rdi', ['rcx', 'r14']), ('mov %r10, 1(%r11)', 'r11', ['r10']), ('add %rsi, 8(%r13)', 'r13', ['rsi', 'rbx']),
         ('movups (%r8), %xmm3', 'r8', ['r11']), ('lodsq', 'rsi', ['rdx', 'rcx']), ('jmp *(%r14)', 'r14', ['r8', 'rbp']), ('lock xadd %rax, (%r9)', 'r9', ['rax', 'r10'])]
ROWS = []
def main_code():
    s = ' sub $40, %rsp\n mov $1, %ecx\n lea Lhandler(%rip), %rdx\n call *LiAddVectoredExceptionHandler(%rip)\n mov %rsp, Lrsp(%rip)\n'
    for n, (ins, bad, late) in enumerate(CASES):
        want = {r: 0x1111000000000000 * (k % 7 + 1) + 0x10101 * (k + 16 * n + 1) for k, r in enumerate(R)}
        want[bad] = 0x5000 + 16 * n
        ROWS.append(f'Lwant{n}: .quad ' + ', '.join(hex(want[r]) for r in R) + f'\nLhave{n}: .quad ' + ', '.join(hex(want[r] - 7 if r in late else want[r]) for r in R) + '\n')
        s += f' movl ${n + 1}, Lcase(%rip)\n lea Lat{n}(%rip), %rax\n mov %rax, Lrip(%rip)\n lea Lon{n}(%rip), %rax\n mov %rax, Lnext(%rip)\n'
        s += f' lea Lwant{n}(%rip), %rax\n mov %rax, Lrow(%rip)\n mov %rsp, 32(%rax)\n'
        s += ''.join(f' mov Lhave{n}+{8 * k}(%rip), %{r}\n' for k, r in enumerate(R) if r != 'rsp')
        s += f' jmp Lblock{n}\nLblock{n}:\n' + ''.join(f' lea 7(%{r}), %{r}\n' for r in late) + f'Lat{n}: {ins}\nLon{n}:\n'
        s += f' mov $18, %eax\n cmp $0x{0x7700 + n + 1:x}, %r15\n jne Lbad\n'
    return s + f''' mov $17, %eax\n cmpl ${len(CASES)}, Lcount(%rip)\n jne Lbad\n mov $42, %ecx\n jmp Lend
Lbad: imul $100, %eax, %ecx\n add Lcase(%rip), %ecx
Lend: mov Lrsp(%rip), %rsp\n call *LiExitProcess(%rip)\n int3
 .p2align 4
Lhandler: sub $40, %rsp
 incl Lcount(%rip)\n mov 8(%rcx), %rdx
 xor %eax, %eax\n mov Lrow(%rip), %r8
1: mov 0x78(%rdx,%rax,8), %r9\n cmp (%r8,%rax,8), %r9\n jne Lbad\n inc %eax\n cmp $16, %eax\n jne 1b
 mov 0xf8(%rdx), %r9\n cmp Lrip(%rip), %r9\n jne Lbad
 mov Lnext(%rip), %r9\n mov %r9, 0xf8(%rdx)\n mov Lcase(%rip), %r9d\n add $0x7700, %r9\n mov %r9, 0xf0(%rdx)
 mov $-1, %eax\n add $40, %rsp\n ret
'''
DATA = 'Lrsp: .quad 0\nLrip: .quad 0\nLnext: .quad 0\nLcase: .long 0\nLcount: .long 0\nLrow: .quad 0\n'
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    sys.exit(not fibers.run(os.path.abspath(sys.argv[1]), 'faultregs', fibers.program(main_code(), DATA + ''.join(ROWS), IMPORTS), 'a handler sees every register as it was at the fault'))
