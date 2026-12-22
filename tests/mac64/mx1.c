/* mx1: MMX in a 64-bit program (tests/mac64/run.sh). The x86_64 build runs the instructions, the arm64 one works the
   same results out in plain C: both must print the same lines. cpuid must name MMX, as every x86-64 processor does. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint64_t u64;
#define N 6
static u64 A[N] = {0x7f01ff0010203040ull, 0x0807060504030201ull, 0x8000800080008000ull, 0xffffffffffffffffull, 0x00ff7fff8001fffeull, 0x0123456789abcdefull};
static u64 B[N] = {0x0101010101010101ull, 0x1817161514131211ull, 0x7fff8000ffff0001ull, 0x0000000100000001ull, 0x80ff017f7f80ff00ull, 0xfedcba9876543210ull};
#ifdef __x86_64__
/* through r9 and mm registers: movq both ways between a general register (r8-r15 too) and an mm one */
#define OP(name, ins) static u64 name(u64 a, u64 b) { u64 r; __asm__ volatile("movq %1, %%r9\n movq %%r9, %%mm3\n movq %2, %%mm6\n " ins " %%mm6, %%mm3\n movq %%mm3, %%r10\n movq %%r10, %0\n emms" \
    : "=r"(r) : "r"(a), "r"(b) : "r9", "r10", "mm3", "mm6"); return r; }
#define OPM(name, ins) static u64 name(u64 a, u64 b) { u64 r, m = b; __asm__ volatile("movq %1, %%mm0\n " ins " %2, %%mm0\n movq %%mm0, %0\n emms" : "=m"(r) : "m"(a), "m"(m) : "mm0"); return r; }
OP(paddb, "paddb") OP(paddsw, "paddsw") OP(pmullw, "pmullw") OP(packuswb, "packuswb") OPM(punpckhbw, "punpckhbw") OPM(pmaddwd, "pmaddwd")
static u64 shift(u64 a, u64 b) { u64 r; __asm__ volatile("movq %1, %%mm1\n movd %k2, %%mm2\n psrlq $8, %%mm1\n psllw %%mm2, %%mm1\n movntq %%mm1, %0\n emms" : "=m"(r) : "r"(a), "r"(b & 15) : "mm1", "mm2"); return r; }
/* a 32-bit result clears the upper half of its register */
static u64 masks(u64 a, u64 b) { u64 r = ~0ull, q = ~0ull; __asm__ volatile("movq %2, %%mm1\n movq %3, %%mm2\n pmovmskb %%mm1, %k0\n movd %%mm2, %k1\n emms" : "+r"(r), "+r"(q) : "r"(a), "r"(b) : "mm1", "mm2"); return r + q; }
static u64 lanes(u64 a, u64 b) { u64 r; __asm__ volatile("movq %1, %%mm1\n movq2dq %%mm1, %%xmm9\n paddb %%xmm9, %%xmm9\n movdq2q %%xmm9, %%mm4\n pinsrw $2, %k2, %%mm4\n pshufw $0x1b, %%mm4, %%mm5\n movq %%mm5, %0\n emms" : "=r"(r) : "r"(a), "r"(b) : "mm1", "mm4", "mm5", "xmm9"); return r; }
static int named(void) { uint32_t a = 1, b, c = 0, d; __asm__ volatile("cpuid" : "+a"(a), "=b"(b), "+c"(c), "=d"(d)); return d >> 23 & 1; }
#else
typedef union { u64 q; uint8_t b[8]; uint16_t w[4]; int16_t sw[4]; uint32_t d[2]; } mm;
static int clamp(int v, int lo, int hi) { return v < lo ? lo : v > hi ? hi : v; }
#define EACH(name, n, body) static u64 name(u64 a_, u64 b_) { mm a = {a_}, b = {b_}, r = {0}; for (int k = 0; k < n; k++) body; return r.q; }
EACH(paddb, 8, r.b[k] = (uint8_t)(a.b[k] + b.b[k])) EACH(paddsw, 4, r.sw[k] = (int16_t)clamp(a.sw[k] + b.sw[k], -32768, 32767))
EACH(pmullw, 4, r.w[k] = (uint16_t)(a.sw[k] * b.sw[k])) EACH(packuswb, 8, r.b[k] = (uint8_t)clamp(k < 4 ? a.sw[k] : b.sw[k - 4], 0, 255))
EACH(punpckhbw, 8, r.b[k] = k & 1 ? b.b[4 + k / 2] : a.b[4 + k / 2])
EACH(pmaddwd, 2, r.d[k] = (uint32_t)(a.sw[2 * k] * b.sw[2 * k]) + (uint32_t)(a.sw[2 * k + 1] * b.sw[2 * k + 1]))
static u64 shift(u64 a, u64 b) { mm r = {a >> 8}; for (int k = 0; k < 4; k++) r.w[k] = (uint16_t)(r.w[k] << (b & 15)); return r.q; }
static u64 masks(u64 a_, u64 b) { mm a = {a_}; u64 r = 0; for (int k = 0; k < 8; k++) r |= (u64)(a.b[k] >> 7) << k; return r + (uint32_t)b; }
static u64 lanes(u64 a, u64 b) { mm t = {paddb(a, a)}, r; t.w[2] = (uint16_t)b; for (int k = 0; k < 4; k++) r.w[k] = t.w[3 - k]; return r.q; }
static int named(void) { return 1; }
#endif
int main(void) {
    static const struct { const char *n; u64 (*f)(u64, u64); } t[] = {{"paddb", paddb}, {"paddsw", paddsw}, {"pmullw", pmullw}, {"packuswb", packuswb},
        {"punpckhbw", punpckhbw}, {"pmaddwd", pmaddwd}, {"psrlq/psllw/movntq", shift}, {"pmovmskb/movd", masks}, {"movq2dq/movdq2q/pinsrw/pshufw", lanes}};
    printf("cpuid names MMX: %d\n", named());
    for (unsigned k = 0; k < sizeof t / sizeof *t; k++) { printf("%s", t[k].n); for (int i = 0; i < N; i++) printf(" %016llx", (unsigned long long)t[k].f(A[i], B[i])); printf("\n"); }
    return 0;
}
