/* sw1: switches whose case address is computed once, before a loop, and jumped through inside it (tests/mac64/run.sh).
   clang writes them for a switch on a value the loop does not change (SDL2's blitters); the address waits in a register
   or in a stack slot. The x86_64 build holds them as written there, the arm64 one is plain C: both print the same lines.
   No branch leads to the cases, so a table that was not found stops the program ("no lifted code at").
   switches.py reads the same tables: tab<N> has N cases and then an entry that is none; not<N> is read with the same
   instructions and never jumped through (its entries are the offsets of data that sits in the code). */
#include <stdio.h>
#ifdef __x86_64__
long sw_reg(long i, long n); long sw_slot(long i, long n); long sw_range(long i, long n); long sw_data(long i); long sw_other(long i, long (*f)(long)); long sw_near(long i, long (*f)(long)); long sw_late(long i);
#define BODY(n, next) \
    "L" n "0: leaq 1(%rax,%rax,2), %rax\n" "L" n "3: leaq 2(%rax,%rax,2), %rax\n" "L" n "2: leaq 3(%rax,%rax,2), %rax\n" "L" n "1: leaq 4(%rax,%rax,2), %rax\n" \
    "decq %rsi\n jne " next "\n"
#define TABLE(n) ".section __TEXT,__const\n .p2align 2\n .globl _tab4_" n "\n_tab4_" n ": .long L" n "0-_tab4_" n ", L" n "1-_tab4_" n ", L" n "2-_tab4_" n ", L" n "3-_tab4_" n ", L" n "1+1-_tab4_" n "\n .text\n"
__asm__(".text\n"
    /* in a register, the index masked */
    ".globl _sw_reg\n_sw_reg: pushq %rbp\n movq %rsp, %rbp\n andl $3, %edi\n xorl %eax, %eax\n movl %edi, %r10d\n leaq _tab4_reg(%rip), %rcx\n"
    "movslq (%rcx,%r10,4), %r10\n addq %rcx, %r10\n jmp Lreg_in\n .p2align 4\nLreg_again: xorq $5, %rax\nLreg_in: movl %edi, %ecx\n jmpq *%r10\n"
    BODY("reg", "Lreg_again") "popq %rbp\n retq\n" TABLE("reg")
    /* in a stack slot, with a call in the loop and an entry loaded some instructions before its sum */
    ".globl _sw_slot\n_sw_slot: pushq %rbp\n movq %rsp, %rbp\n subq $32, %rsp\n andl $3, %edi\n movl %edi, %edi\n leaq _tab4_slot(%rip), %rcx\n"
    "movslq (%rcx,%rdi,4), %rdx\n xorl %eax, %eax\n addq %rcx, %rdx\n movq %rdx, -16(%rbp)\nLslot_again: xorq $5, %rax\n callq Lclobber\n jmpq *-16(%rbp)\n"
    BODY("slot", "Lslot_again") "addq $32, %rsp\n popq %rbp\n retq\nLclobber: xorl %ecx, %ecx\n xorl %edx, %edx\n xorl %r10d, %r10d\n retq\n" TABLE("slot")
    /* the index kept in memory too and compared there, another switch between the sum and the jump */
    ".globl _sw_range\n_sw_range: pushq %rbp\n movq %rsp, %rbp\n subq $32, %rsp\n movq %rdi, -24(%rbp)\n xorl %eax, %eax\n cmpl $3, -24(%rbp)\n ja Lrange_out\n"
    "movq -24(%rbp), %rdi\n leaq _tab4_range(%rip), %rcx\n movslq (%rcx,%rdi,4), %rdx\n addq %rcx, %rdx\n movq %rdx, %r11\nLrange_again: movq %rsi, %rdi\n andl $3, %edi\n"
    "leaq _tab4_inner(%rip), %rcx\n movslq (%rcx,%rdi,4), %rdx\n addq %rcx, %rdx\n jmpq *%rdx\nLinner0: incq %rax\nLinner3: xorq $9, %rax\nLinner2: incq %rax\nLinner1: movq %r11, %r8\n jmpq *%r8\n"
    BODY("range", "Lrange_again") "Lrange_out: addq $32, %rsp\n popq %rbp\n retq\n" TABLE("range") TABLE("inner")
    /* the same reads for data: the sum is an address to load from; the register is written again before a jump, far
       from the read (sw_other) or right after it (sw_near) */
    ".globl _sw_data\n_sw_data: andl $3, %edi\n leaq _not4_data(%rip), %rcx\n movslq (%rcx,%rdi,4), %rax\n addq %rcx, %rax\n movzbl (%rax), %eax\n retq\n"
    "Ldata0: .byte 0x11\nLdata1: .byte 0x0f\nLdata2: .byte 0x0b\nLdata3: .byte 0x66\n .p2align 4, 0x90\n"
    ".globl _sw_other\n_sw_other: andl $3, %edi\n leaq _not4_data(%rip), %rcx\n movslq (%rcx,%rdi,4), %rax\n addq %rcx, %rax\n movzbl (%rax), %edi\n .rept 6\n incq %rdi\n decq %rdi\n .endr\n movq %rsi, %rax\n jmpq *%rax\n"
    ".globl _sw_near\n_sw_near: andl $3, %edi\n leaq _not4_data(%rip), %rcx\n movslq (%rcx,%rdi,4), %rax\n addq %rcx, %rax\n movzbl (%rax), %edi\n"
    "movq %rsi, %rax\n jmpq *%rax\n"
    /* a switch whose base register already holds another table when it jumps */
    ".globl _sw_late\n_sw_late: andl $3, %edi\n leaq _tab4_late(%rip), %rcx\n movslq (%rcx,%rdi,4), %rdx\n addq %rcx, %rdx\n leaq _not4_data(%rip), %rcx\n"
    "xorl %eax, %eax\n jmpq *%rdx\nLlate0: incq %rax\nLlate3: incq %rax\nLlate2: incq %rax\nLlate1: movslq (%rcx,%rax,4), %rax\n movzbl (%rcx,%rax), %eax\n retq\n" TABLE("late")
    ".section __TEXT,__const\n .p2align 2\n .globl _not4_data\n_not4_data: .long Ldata0-_not4_data, Ldata1-_not4_data, Ldata2-_not4_data, Ldata3-_not4_data\n .text\n");
#else
static long body(long i, long a) {
    switch (i) { case 0: a = a * 3 + 1; case 3: a = a * 3 + 2; case 2: a = a * 3 + 3; case 1: a = a * 3 + 4; }
    return a;
}
static long sw_reg(long i, long n) { long a = 0; for (long k = 0; k < n; k++) a = body(i & 3, k ? a ^ 5 : a); return a; }
static long sw_slot(long i, long n) { long a = 0; for (long k = 0; k < n; k++) a = body(i & 3, a ^ 5); return a; }
static long sw_range(long i, long n) {
    long a = 0; if ((unsigned)i > 3) return 0;
    for (; n; n--) { switch (n & 3) { case 0: a++; case 3: a ^= 9; case 2: a++; case 1:; } a = body(i, a); }
    return a;
}
static long sw_data(long i) { static const unsigned char d[] = {0x11, 0x0f, 0x0b, 0x66}; return d[i & 3]; }
static long sw_other(long i, long (*f)(long)) { return f(sw_data(i)); }
static long sw_near(long i, long (*f)(long)) { return f(sw_data(i)); }
static long sw_late(long i) { return sw_data((i + 3) & 3); }
#endif
static long twice(long x) { return 2 * x; }
int main(void) {
    for (long i = 0; i < 6; i++)
        for (long n = 1; n < 10; n += 4) printf("%ld x%ld: %ld %ld %ld\n", i, n, sw_reg(i, n), sw_slot(i, n), sw_range(i, n));
    for (long i = 0; i < 4; i++) printf("data %ld: %ld %ld %ld %ld\n", i, sw_data(i), sw_other(i, twice), sw_near(i, twice), sw_late(i));
    return 0;
}
