/* U4_COEURS=<n>, for UNCHARTED 4 (u4.exe) alone: the game is told of n processors at most, 4 or more. It makes its worker
   threads by that number, and those without work keep asking for some: on a Mac with 16, 12 are enough and cost less.
   All that DAISY tells of the processors is read with sysctlbyname, which this one stands in for in the program. */
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/sysctl.h>
static int (*real)(const char *, void *, size_t *, void *, size_t); static int most;
void u4coeurs_start(void) {
    real = dlsym(RTLD_NEXT, "sysctlbyname"); const char *e = getenv("U4_COEURS"); int n = e ? atoi(e) : 0;
    if (n >= 4) { most = n; fprintf(stderr, "u4coeurs: %d at most\n", n); } else if (n) fprintf(stderr, "u4coeurs: 4 or more, nothing done\n"); }
int sysctlbyname(const char *n, void *o, size_t *z, void *w, size_t l) {
    if (!real) real = dlsym(RTLD_NEXT, "sysctlbyname");
    int r = real(n, o, z, w, l);
    if (!r && most && o && (!strcmp(n, "hw.logicalcpu") || !strcmp(n, "hw.physicalcpu")) && *(int *)o > most) *(int *)o = most;
    return r; }
