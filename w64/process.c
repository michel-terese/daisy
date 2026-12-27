/* the programs a program starts: those of its own folder that were converted with it (tools/daisy64.py --companions) are
   beside it in the app, Contents/MacOS/<name>.exe, and run as processes of their own in the same sandbox. Anything else
   is not there, as Windows answers for a file that is missing. The 32-bit side is runtime/k32_core.c start_process. */
#include "w64.h"
#include <ctype.h>
#include <errno.h>
#include <pthread.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
#include <fcntl.h>
#include <mach-o/dyld.h>
extern char **environ; extern const w64_mod *w64_main;
int w64_wide(const uint16_t *, char *, int); const char *w64_cwdwin(void); void *w64_native_fn(const char *, const char *);
void *w64_started_new(int pid); void w64_started_end(void *, uint32_t);   /* k32.c: a handle that is signaled when the process ends */
#define K(nm, ret, ...) W64(KERNEL32, nm, ret, __VA_ARGS__)
static void err(uint32_t e) { *(uint32_t *)(w64_teb() + 0x68) = e; }
/* The program the app was opened with has the app's name, not its own: the ones it starts are told both, W64_FIRST =
   "<name>.exe=<path>", so that they can start it again (two games that switch from one to the other). */
static char *self(void) { static char p[2048]; uint32_t n = sizeof p; return _NSGetExecutablePath(p, &n) ? 0 : p; }
static const char *base(const char *n) { const char *b = n; for (; *n; n++) if (*n == '\\' || *n == '/') b = n + 1; return b; }
static char *companion(const char *name) {
    const char *b = base(name), *me = self(), *s = me ? strrchr(me, '/') : 0, *first = getenv("W64_FIRST"), *eq = first ? strchr(first, '=') : 0; char f[300], *o;
    if (!s || !*b || strlen(b) > 250) return 0;
    snprintf(f, sizeof f, "%s%s", b, strchr(b, '.') ? "" : ".exe"); size_t k = strlen(f); for (char *p = f; *p; p++) *p = (char)tolower((unsigned char)*p);
    if (k < 5 || strcmp(f + k - 4, ".exe")) return 0;
    if (w64_main && !strcasecmp(f, w64_main->name)) o = strdup(me);   /* itself, once more */
    else if (eq && (size_t)(eq - first) == k && !strncasecmp(first, f, k)) o = strdup(eq + 1);
    else asprintf(&o, "%.*s/%s", (int)(s - me), me, f);
    if (access(o, X_OK)) { free(o); return 0; }
    return o; }
typedef struct { pid_t pid; void *h; } child;
static void *reap(void *p) { child c = *(child *)p; free(p); int st = 0; while (waitpid(c.pid, &st, 0) < 0 && errno == EINTR) {}
    w64_started_end(c.h, WIFEXITED(st) ? (uint32_t)WEXITSTATUS(st) : 0xc0000005u); return 0; }
static int ours(const char *e) { static const char *const v[] = {"W64_CMDLINE=", "W64_CWD=", "W64_ARGS=", "W64_FIRST=", "DAISY_LAUNCHER="};
    for (int i = 0; i < 5; i++) if (!strncmp(e, v[i], strlen(v[i]))) return 1; return 0; }
/* pi: PROCESS_INFORMATION (process, thread, their numbers), or 0 */
static int start(const char *app, const char *cmd, const char *dir, uint64_t *pi) {
    char name[1024] = "", *exe = 0;
    if (app && *app) exe = companion(app);
    else if (cmd) {
        const char *c = cmd; while (*c == ' ') c++;
        if (*c == '"') { snprintf(name, sizeof name, "%.*s", (int)strcspn(c + 1, "\""), c + 1); exe = companion(name); }
        else for (size_t n = strcspn(c, " ");; n += 1 + strcspn(c + n + 1, " ")) {   /* no quotes: "C:\A B\c.exe x" is tried at each space, as Windows does */
            snprintf(name, sizeof name, "%.*s", (int)n, c); if ((exe = companion(name)) || !c[n]) break; } }
    if (!exe) { fprintf(stderr, "w64: the program wants to start %s, which is not converted with it\n", app && *app ? app : cmd ? cmd : "?"); err(2); return 0; }
    int n = 0, k = 0; while (environ[n]) n++;
    char **env = calloc((size_t)n + 5, sizeof *env), *ev[4]; for (int i = 0; i < n; i++) if (!ours(environ[i])) env[k++] = environ[i];
    const char *first = getenv("W64_FIRST");
    asprintf(&ev[0], "W64_CMDLINE=%s", cmd && *cmd ? cmd : app); asprintf(&ev[1], "W64_CWD=%s", dir && *dir ? dir : w64_cwdwin());
    if (first) asprintf(&ev[2], "W64_FIRST=%s", first); else asprintf(&ev[2], "W64_FIRST=%s=%s", w64_main ? w64_main->name : "", self());
    ev[3] = strdup("DAISY_LAUNCHER=0"); for (int i = 0; i < 4; i++) env[k++] = ev[i];   /* the options are chosen: no window for them again */
    posix_spawn_file_actions_t fa; posix_spawn_file_actions_init(&fa); for (int i = 0; i < 3; i++) if (fcntl(i, F_GETFD) >= 0) posix_spawn_file_actions_addinherit_np(&fa, i);
    posix_spawnattr_t at; posix_spawnattr_init(&at); posix_spawnattr_setflags(&at, POSIX_SPAWN_CLOEXEC_DEFAULT | POSIX_SPAWN_SETSIGDEF | POSIX_SPAWN_SETSIGMASK);
    sigset_t sd, sm; sigemptyset(&sm); sigfillset(&sd); posix_spawnattr_setsigdefault(&at, &sd); posix_spawnattr_setsigmask(&at, &sm);
    char *argv[] = {exe, 0}; pid_t pid; int e = posix_spawn(&pid, exe, &fa, &at, argv, env);
    fprintf(stderr, e ? "w64: %s did not start: %s\n" : "w64: started %s\n", base(exe), strerror(e));
    posix_spawn_file_actions_destroy(&fa); posix_spawnattr_destroy(&at); for (int i = 0; i < 4; i++) free(ev[i]); free(env); free(exe);
    if (e) { err(193); return 0; }   /* ERROR_BAD_EXE_FORMAT */
    child *c = malloc(sizeof *c); c->pid = pid; c->h = w64_started_new(pid); void *h = c->h; pthread_t t; if (!pthread_create(&t, 0, reap, c)) pthread_detach(t);
    if (pi) { pi[0] = pi[1] = (uint64_t)h; ((uint32_t *)pi)[4] = ((uint32_t *)pi)[5] = (uint32_t)pid; }   /* the thread's handle waits for the same end */
    return 1; }
K(CreateProcessA, int, const char *a, char *c, void *pa, void *ta, int i, uint32_t f, void *e, const char *d, void *si, uint64_t *pi) { return start(a, c, d, pi); }
K(CreateProcessW, int, const uint16_t *a, uint16_t *c, void *pa, void *ta, int i, uint32_t f, void *e, const uint16_t *d, void *si, uint64_t *pi) {
    static const int z = 32768 * 3; char *b = calloc(3, z), *app = b, *cmd = b + z, *dir = b + 2 * z; if (a) w64_wide(a, app, z); if (c) w64_wide(c, cmd, z); if (d) w64_wide(d, dir, z);
    int r = start(app, cmd, dir, pi); free(b); return r; }
/* What a started program is given: its command line as it was written, and the folder it starts in. The arguments are
   cut from it by the rules of Microsoft's C runtime: the first ends at a space outside quotes and has no escapes; in the
   others a backslash counts only before a quote. */
static char *g_line;
const char *w64_given_cmdline(void) { return g_line; }
/* the words a program always gets (games/games.py, "arguments"), after those it was started with; one it has already is not said twice */
static void words(int *argc, char ***argv) {
    const char *e = getenv("W64_WORDS"); if (!e || !*e) return;
    char *c = strdup(e), *s, **v = calloc(*argc + strlen(e) + 2, sizeof *v); int n = *argc; memcpy(v, *argv, n * sizeof *v);
    for (char *t = strtok_r(c, " ", &s); t; t = strtok_r(0, " ", &s)) {
        int i = 1; while (i < n && strcmp(v[i], t)) i++; if (i < n) continue;
        v[n++] = t; if (g_line) { char *l; asprintf(&l, "%s %s", g_line, t); free(g_line); g_line = l; } }
    *argc = n; *argv = v; unsetenv("W64_WORDS"); }
static void given(int *argc, char ***argv) {
    const char *l = getenv("W64_CMDLINE"), *d = getenv("W64_CWD"); if (!l) return;
    g_line = strdup(l); char *o = malloc(strlen(l) + 2), **v = calloc(strlen(l) / 2 + 3, sizeof *v); const char *p = l; int n = 0, q = 0;
    v[n++] = o; for (; *p && (q || (*p != ' ' && *p != '\t')); p++) if (*p == '"') q = !q; else *o++ = *p;
    *o++ = 0;
    for (;;) {
        while (*p == ' ' || *p == '\t') p++;
        if (!*p) break;
        v[n++] = o; q = 0;
        for (; *p && (q || (*p != ' ' && *p != '\t'));) {
            int s = 0; while (*p == '\\') s++, p++;
            if (*p != '"') { while (s--) *o++ = '\\'; if (*p && (q || (*p != ' ' && *p != '\t'))) *o++ = *p++; continue; }
            for (int i = 0; i < s / 2; i++) *o++ = '\\';
            if (s & 1) *o++ = '"', p++; else if (q && p[1] == '"') *o++ = '"', p += 2; else q = !q, p++; }
        *o++ = 0; }
    *argc = n; *argv = v;
    if (d && *d) { WINAPI64 int (*cd)(const char *) = w64_native_fn("KERNEL32.dll", "SetCurrentDirectoryA"); if (cd) cd(d); }
    unsetenv("W64_CMDLINE"); unsetenv("W64_CWD"); }
void w64_given(int *argc, char ***argv) { given(argc, argv); words(argc, argv); }
