/* where a program's registers are at an access to memory that faults, in lifted code of a 64-bit Windows program. The
   section __pc says for nearly every access which instruction of the program it is and which of the Mac's registers hold
   the program's (lift_a64.py PLACE_HELPERS); before any other the lifter stored them in cpu_t. Either way cpu_t then has
   what Windows gives the handler of an access violation. The section is in the order of the code */
#pragma once
#include <mach-o/getsect.h>
#include <mach-o/ldsyms.h>
typedef struct __attribute__((packed)) { uint64_t ip; int32_t pc; uint32_t w[4]; } a64_place;
static uint64_t place_pc(const a64_place *p) { return (uint64_t)(uintptr_t)&p->pc + (uint64_t)(int64_t)p->pc; }
/* the record of the access at pc, or 0. The linker puts the blocks that always end in a trap apart, from `end` on: their
   records are passed over */
static const a64_place *place_of(const a64_place *t, unsigned long n, uint64_t pc, uint64_t end) {
    unsigned long lo = 0, hi = n;
    while (lo < hi) { unsigned long m = (lo + hi) / 2, q = m; while (q < hi && place_pc(&t[q]) >= end) q++; if (q < hi && place_pc(&t[q]) < pc) lo = q + 1; else hi = m; }
    while (lo < n && place_pc(&t[lo]) >= end) lo++;
    return lo < n && place_pc(&t[lo]) == pc ? &t[lo] : 0;
}
static void placed(cpu_t *c, const __typeof__(((ucontext_t *)0)->uc_mcontext->__ss) *ss, uint64_t end) {
    unsigned long n = 0; const a64_place *t = (const void *)getsectiondata(&_mh_execute_header, "__A64PC", "__pc", &n), *p = place_of(t, n / sizeof *t, ss->__pc, end);
    if (!p) return;
    for (int k = 0; k < 16; k++) {
        static const int at[] = {0, 5, 16, 10}; uint32_t r = p->w[k / 4] >> at[k % 4] & 31;   /* madd Rd, Rn, Rm, Ra */
        c->r[k] = r < 29 ? ss->__x[r] : r == 29 ? ss->__fp : r == 30 ? ss->__lr : 0; }
    c->eip = p->ip;
}
