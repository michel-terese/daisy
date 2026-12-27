/* The options of a converted Windows program (games/games.py), 64 or 32-bit: read from options.txt in the program's DAISY folder, checked
   against the table made from the game's description, and handed to the runtime as environment variables. A variable
   that is already set, by a Terminal for instance, wins. Without the file every option has its default.
   The launcher (launcher/) writes the file. The app starts as the game, which gives its place to the launcher first:
   the process, its sandbox and its place in the Dock stay the same, and the launcher gives them back the same way. */
#include <errno.h>
#include <pwd.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <mach-o/dyld.h>
#include <sys/sysctl.h>
#include <ApplicationServices/ApplicationServices.h>
#define CPUS -1            /* a maximum: the Mac's logical processors */
#define ALL (1 << 20)      /* a default: as many as there are */
#define GAME -1            /* a value: no variable, the program does as it would alone */
typedef struct { const char *id, *vars[5], *on, *off; int is_switch, min, max, unlimited, def; } option;
#include "options_table.h"
enum { NOPT = sizeof options / sizeof *options };
extern char **environ;
static int cpus(void) { int n = 1; size_t z = sizeof n; sysctlbyname("hw.logicalcpu", &n, &z, 0, 0); return n < 1 ? 1 : n; }
/* the folder that holds data: named by Contents/Resources/daisy-root ("~/" is the account's home, also in the
   sandbox, where $HOME is the container), else the one the app is in */
static int folder(char *o, size_t z, char *mac, size_t mz) {
    char p[2048], f[2200], l[1500] = ""; uint32_t n = sizeof p; if (_NSGetExecutablePath(p, &n)) return 0;
    char *a = strstr(p, ".app/Contents/MacOS/"); if (!a) return 0;
    snprintf(mac, mz, "%.*s", (int)(a + 20 - p), p); snprintf(f, sizeof f, "%.*s.app/Contents/Resources/daisy-root", (int)(a - p), p);
    FILE *h = fopen(f, "r"); if (h) { if (!fgets(l, sizeof l, h)) l[0] = 0; fclose(h); } l[strcspn(l, "\n")] = 0;
    if (!strncmp(l, "~/", 2)) { struct passwd *w = getpwuid(getuid()); if (!w) return 0; snprintf(o, z, "%s%s", w->pw_dir, l + 1); }
    else if (l[0]) snprintf(o, z, "%s", l);
    else { *a = 0; char *s = strrchr(p, '/'); if (!s) snprintf(o, z, "."); else { *s = 0; snprintf(o, z, "%s", p); } }
    return 1; }
/* the last line "<id>=<value>" of the file; 0 when there is none */
static int said(const char *file, const char *id, char *v, size_t z) {
    char l[300]; int r = 0; size_t k = strlen(id); FILE *h = fopen(file, "r"); if (!h) return 0;
    while (fgets(l, sizeof l, h)) { l[strcspn(l, "\r\n")] = 0; if (!strncmp(l, id, k) && l[k] == '=') { snprintf(v, z, "%s", l + k + 1); r = 1; } }
    fclose(h); return r; }
static int value(const option *o, const char *s, int *v) {   /* 0: not a value of this option */
    if (o->is_switch) { *v = !strcmp(s, "on"); return *v || !strcmp(s, "off"); }
    if (!strcmp(s, "game")) { *v = GAME; return o->def == GAME; }
    if (!*s || s[strspn(s, "0123456789")]) return 0;
    errno = 0; long n = strtol(s, 0, 10); if (errno) return 0;
    int most = o->max == CPUS ? cpus() : o->max;
    *v = !n && o->unlimited ? 0 : n > most ? most : n < o->min ? o->min : (int)n; return 1; }
static void launch(const char *mac, const char *file) {
    const char *e = getenv("DAISY_LAUNCHER"); char p[2200], v[40], ver[40] = ""; size_t z = sizeof ver;
    if (e && *e == '0') return;
    snprintf(p, sizeof p, "%slauncher", mac); if (access(p, X_OK)) return;
    if (sysctlbyname("kern.osproductversion", ver, &z, 0, 0) || atoi(ver) < 14) return;   /* what the launcher is built for */
    if (!e && said(file, "launcher", v, sizeof v) && !strcmp(v, "off") && !(CGEventSourceFlagsState(kCGEventSourceStateCombinedSessionState) & kCGEventFlagMaskAlternate)) return;
    fprintf(stderr, "options: the launcher's window opens, its Play button starts the program (DAISY_LAUNCHER=0 does without it)\n");
    char *av[] = {p, 0}; posix_spawnattr_t at; posix_spawnattr_init(&at); posix_spawnattr_setflags(&at, POSIX_SPAWN_SETEXEC);
    int r = posix_spawn(0, p, 0, &at, av, environ); fprintf(stderr, "options: the launcher did not start (%s)\n", strerror(r)); }
void daisy_launcher(void) { char d[2048], m[2100], f[2200]; if (!folder(d, sizeof d, m, sizeof m)) return; snprintf(f, sizeof f, "%s/options.txt", d); launch(m, f); }
void daisy_options(void) {
    char d[2048] = ".", m[2100], f[2200], s[40]; folder(d, sizeof d, m, sizeof m); snprintf(f, sizeof f, "%s/options.txt", d);
    fprintf(stderr, "options: %s%s\n", f, access(f, R_OK) ? " is not there, defaults" : "");
    for (int i = 0; i < NOPT; i++) {
        const option *o = options + i; int v, most = o->max == CPUS ? cpus() : o->max, def = !o->is_switch && o->def > most ? most : o->def; const char *how = "chosen";
        if (!said(f, o->id, s, sizeof s)) v = def, how = "default";
        else if (!value(o, s, &v)) { fprintf(stderr, "options: %s=%s is not a value\n", o->id, s); v = def; how = "default"; }
        char t[20]; snprintf(t, sizeof t, "%d", v); const char *x = o->is_switch ? v ? o->on : o->off : v == GAME ? 0 : t;
        for (int k = 0; o->vars[k]; k++) {
            const char *e = getenv(o->vars[k]);
            if (e) fprintf(stderr, "options: %s: %s=%s, from the environment\n", o->id, o->vars[k], e);
            else { if (x) setenv(o->vars[k], x, 1); fprintf(stderr, "options: %s: %s%s%s, %s\n", o->id, o->vars[k], x ? "=" : " not set", x ? x : "", how); } } }
    if (words[0]) setenv("W64_WORDS", words, 1);   /* for w64/process.c */
    for (int i = 0; starts[i]; i++) starts[i](); }
