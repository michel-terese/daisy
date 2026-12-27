/* F16C over every input (tests/arm64/f16c.py runs it): prints a 64-bit FNV-1a hash of all results of one conversion.
     f16c ph2ps       every half precision value to single precision, hashed byte by byte
     f16c ps2ph <rc>  every single precision value to half precision, four at a time, hashed 64 bits at a time
   -DPORTABLE takes the C version of the helpers, which an x86_64 build of lifted code uses. */
#include <stdint.h>
#include <string.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#ifdef PORTABLE
#undef __aarch64__
#define __builtin_ia32_pause() ((void)0)   /* the x86 side of x86cpu.h, compiled for arm64 */
#endif
#include "x86cpu.h"
uint8_t *pe2_mem;
#define PRIME 1099511628211ull
int main(int argc, char **argv) {
    uint64_t h = 1469598103934665603ull;
    if (argc == 2 && !strcmp(argv[1], "ph2ps")) {
        for (uint32_t i = 0; i < 0x10000; i++) {
            xmm_t r = f16_to_f32(i | (uint64_t)(i ^ 0xffff) << 16 | (uint64_t)i << 48);
            if (r.d[3] != r.d[0] || r.d[2] != 0 || r.d[1] != (uint32_t)f16_to_f32(i ^ 0xffff).d[0]) { printf("lanes differ at %#x\n", i); return 1; }
            for (int k = 0; k < 4; k++) h = (h ^ r.b[k]) * PRIME;
        }
    } else if (argc == 3 && !strcmp(argv[1], "ps2ph")) {
        uint32_t rc = (uint32_t)atoi(argv[2]);
        for (uint64_t i = 0; i < 1ull << 32; i += 4) {
            xmm_t v; for (uint32_t k = 0; k < 4; k++) v.d[k] = (uint32_t)i + k;
            h = (h ^ f32_to_f16(v, rc)) * PRIME;
        }
    } else return 2;
    printf("%016llx\n", (unsigned long long)h);
    return 0;
}
