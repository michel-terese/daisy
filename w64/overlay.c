/* C:\daisy in two layers, as drive C: is for a 32-bit program: the 64-bit build of runtime/overlay.c. An app that carries
   the program's files has them in Contents/Resources/drive_c/data (W64_BASE), which nothing may change; what the program
   writes goes to the data folder of its DAISY folder (W64_ROOT). Here the names given to overlay.c are Mac paths already:
   hpath (k32.c) makes them, and asks w64_drive which layer holds the file. With no W64_BASE nothing changes. */
#define DAISY_W64 1
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
const char *pe2_root;
char *pe2_full_win(const char *w) { return strdup(w); }
char *pe2_win2host_plain(const char *w) { return strdup(w); }
char *pe2_host_root(const char *w), *win2host(const char *w), *win2host_w(const char *w); int pe2_visible(const char *, struct stat *);
#include "d9/overlay.c"

static void start(void) {
    const char *b = getenv("W64_BASE"), *r = getenv("W64_ROOT"); char *rr;
    if (!b || !*b || !r || !(rr = realpath(r, 0))) return;
    char *rb = realpath(b, 0); if (!rb) { free(rr); return; }
    setenv("W64_ROOT", rr, 1); pe2_root = rr; pe2_base = rb; }
void w64_drive_init(void) { static pthread_once_t o = PTHREAD_ONCE_INIT; pthread_once(&o, start); }

/* what follows the folder d in the path p (in any case, as the disk compares names), or 0 */
static const char *below(const char *p, const char *d) { size_t n = strlen(d); return !strncasecmp(p, d, n) && (p[n] == '/' || !p[n]) ? p + n : 0; }
int w64_in_base(const char *p) { return pe2_base && below(p, pe2_base); }
/* "//", "." and ".." taken out of an absolute path, as Windows does before it looks for anything; a last "/" stays */
static void tidy(char *p) {
    char *o = p, *s = p; size_t l = strlen(p); int dir = l > 1 && p[l - 1] == '/';
    while (*s) {
        while (*s == '/') s++;
        size_t n = strcspn(s, "/"); if (!n) break;
        if (n == 2 && s[0] == '.' && s[1] == '.') { while (o > p && *--o != '/') {} }
        else if (n != 1 || *s != '.') { *o++ = '/'; memmove(o, s, n); o += n; }
        s += n; }
    if (dir || o == p) *o++ = '/';
    *o = 0; }
/* the Mac path o, made from a Windows name, in the layer that serves it. how: 0 to read, 1 to write or create (the file
   and the folders above it are first copied from the app), 2 the name below W64_ROOT, whether or not there is a file.
   0: the path is too long */
int w64_drive(char *o, int n, int how) {
    w64_drive_init(); if (!pe2_base || !*o) return 1;
    char t[4096], f[4096]; const char *r;
    if (*o == '/') snprintf(t, sizeof t, "%s", o); else { if (!getcwd(t, 2048)) return 1; strlcat(t, "/", sizeof t); strlcat(t, o, sizeof t); }
    tidy(t); if (!(r = below(t, pe2_root)) && !(r = below(t, pe2_base))) return 1;
    snprintf(f, sizeof f, "%s%s", pe2_root, r);
    char *h = how == 1 ? win2host_w(f) : how ? strdup(f) : win2host(f); int k = snprintf(o, (size_t)n, "%s", h); free(h);
    return k < n; }
