/* For UNCHARTED 4 (u4.exe 1.4.21058) alone: shorter loadings. U4_CHARGE=0 leaves the game as it is.
   At the end of a level's loading the game waits for its navigation mesh queue to be empty, takes at most 10 items off it in a
   frame, and spins meanwhile until each frame has lasted 0.1 s. When the queue is not empty and has not moved for 40 ms, that
   wait is on: the limit goes up until the queue is empty, then comes back. At 60 frames a second it is never touched. */
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <time.h>
#include "w64.h"
extern const w64_mod *w64_main;
static void *charge(void *x) {
    while (!w64_main || !w64_main->base) usleep(100000);
    uint8_t *b = (uint8_t *)w64_main->base;
    if (w64_main->size < 0x69c4074 || memcmp(b + 0x1bb3e58, "\x3b\x05\x12\x02\xe1\x04", 6)) { fprintf(stderr, "u4charge: not the program it knows, nothing done\n"); return 0; }
    volatile uint32_t *max = (void *)(b + 0x69c4070); volatile uint64_t *q = (void *)(b + 0x6988600);
    int was = 0, up = 0; uint64_t since = 0; fprintf(stderr, "u4charge: on\n");
    for (;;) {
        usleep(4000); int n = 0; for (int i = 0; i < 64; i++) n += __builtin_popcountll(q[i]);
        uint64_t t = clock_gettime_nsec_np(CLOCK_UPTIME_RAW); if (n != was || !n) { was = n; since = t; }
        if (!up && *max == 10 && n > 10 && t - since > 40000000) { *max = 4096; up = n; }
        else if (up && !n) { *max = 10; fprintf(stderr, "u4charge: %d items at once\n", up); up = 0; }
    }
}
void u4charge_start(void) { const char *e = getenv("U4_CHARGE"); pthread_t t; if (!(e && *e == '0') && !pthread_create(&t, 0, charge, 0)) pthread_detach(t); }
