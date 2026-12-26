/* For the Galaxy64.dll of UNCHARTED: Legacy of Thieves Collection (u4.exe and tll.exe 1.4.21058) alone: no long
   wait for an absent GOG Galaxy. U4_GALAXY=0 leaves the game as it is.
   At its start the game asks Galaxy to sign in and waits for the answer. Galaxy looks for its client on 127.0.0.1:9977 and gives
   up after 15 s. When nothing listens there, the step that asks the client is given 1 s instead, with Galaxy's own function for
   that ("timeout was reset to %f s"); it then fails as it always does. A client that listens keeps the 15 s and can sign in. */
#include <errno.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <arpa/inet.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include "w64.h"
extern const w64_mod *const app_mods[]; const w64_mod *w64_mod_at(uint64_t);
#define STEP 0x9f2338 + 0x20      /* SignInWithGalaxyOperation's table: its next step, made and started */
#define STEP_FN 0xed90
#define RESET_FN 0x1b725          /* a step's own table, entry 5: its timeout set again */
#define DURATION 0x9bdb40         /* the table of a duration, which counts microseconds */
typedef WINAPI64 void *fn2(void *, void *);   /* both of Galaxy's functions, called on either processor */
static uint64_t b;
static int refused(void) {
    struct sockaddr_in a = {.sin_len = sizeof a, .sin_family = AF_INET, .sin_port = htons(9977), .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    int s = socket(AF_INET, SOCK_STREAM, 0), r; if (s < 0) return 0;
    r = connect(s, (void *)&a, sizeof a) && errno == ECONNREFUSED; close(s); return r; }
static WINAPI64 void *step(void *op, uint64_t **out) {
    void *r = GCALL(void *, (fn2 *)(b + STEP_FN), 2, op, out); uint64_t *s = *out;
    if (s && ((uint64_t *)s[0])[5] == b + RESET_FN && refused()) {
        uint64_t d[2] = {b + DURATION, 1000000}; GCALL(uint64_t, (fn2 *)(b + RESET_FN), 2, s, d); fprintf(stderr, "u4galaxy: no client, 1 s\n"); }
    return r; }
static void *wait_(void *x) {
    const w64_mod *m = 0; for (int i = 0; app_mods[i]; i++) if (!strcasecmp(app_mods[i]->name, "Galaxy64.dll")) m = app_mods[i];
    if (!m) return 0;
    for (int i = 0; i < 30000 && !w64_mod_at(m->base); i++) usleep(1000);
    if (!w64_mod_at(m->base)) return 0;
    b = m->base; volatile uint64_t *t = (void *)(b + STEP); uintptr_t p = (uintptr_t)t & ~0x3fffull;
    if (m->size < 0xd2c000 || *t != b + STEP_FN || memcmp((char *)b + 0xa1af78, "timeout was reset to %f s", 26) || memcmp((char *)b + 0x9f2388, "SignInWithGalaxyOperation", 26)) { fprintf(stderr, "u4galaxy: not the library it knows, nothing done\n"); return 0; }
    if (mprotect((void *)p, 0x4000, PROT_READ | PROT_WRITE)) { fprintf(stderr, "u4galaxy: table not writable, nothing done\n"); return 0; }
    *t = (uint64_t)step; fprintf(stderr, "u4galaxy: on\n"); return 0; }
void u4galaxy_start(void) { const char *e = getenv("U4_GALAXY"); pthread_t t; if (!(e && *e == '0') && !pthread_create(&t, 0, wait_, 0)) pthread_detach(t); }
