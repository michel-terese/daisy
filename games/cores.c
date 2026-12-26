/* DAISY_CPUS=<n>: the program is told of n processors at most. A game makes its worker threads by that number: fewer can
   cost less power, and some old programs only run well with one. All that DAISY tells of the processors is read with
   sysctlbyname, which this one stands in for in the program. */
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/sysctl.h>
static int (*real)(const char *, void *, size_t *, void *, size_t); static int most;
void cores_start(void) {
    real = dlsym(RTLD_NEXT, "sysctlbyname"); const char *e = getenv("DAISY_CPUS"); int n = e ? atoi(e) : 0;
    if (n > 0) { most = n; fprintf(stderr, "cores: %d at most\n", n); } }
int sysctlbyname(const char *n, void *o, size_t *z, void *w, size_t l) {
    if (!real) real = dlsym(RTLD_NEXT, "sysctlbyname");
    int r = real(n, o, z, w, l);
    if (!r && most && o && (!strcmp(n, "hw.logicalcpu") || !strcmp(n, "hw.physicalcpu")) && *(int *)o > most) *(int *)o = most;
    return r; }
