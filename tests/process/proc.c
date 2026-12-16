/* Starting a converted program and talking to it through pipes (runtime/k32_core.c, k32_files.c), on this Mac and with no
   Windows program. This file is both sides: the parent makes the calls a program makes, through the native functions; the
   child (-DCHILD) is a plain Mac program beside it, under the name a companion has. run.sh builds and runs them. */
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#ifdef CHILD
int main(void) {   /* its start-up facts, then each line back in capitals; "quit" ends it with 7, the end of its input with 9 */
    char b[256]; const char *e = getenv("PE2_STDERR_FD"); int leaks = 0;
    for (int i = 4; i < 64; i++) leaks += fcntl(i, F_GETFD) != -1;
    printf("[%s][%s][%s] %d\n", getenv("PE2_CMDLINE"), getenv("PE2_CWD"), getenv("W64_ARGS") ? "args" : "none", leaks); fflush(stdout);
    if (e) dprintf(atoi(e), "err\n");
    while (fgets(b, sizeof b, stdin)) { if (!strcmp(b, "quit\n")) return 7; for (char *p = b; *p; p++) if (*p >= 'a' && *p <= 'z') *p -= 32; fputs(b, stdout); fflush(stdout); }
    return 9;
}
#else
#include "pe2.h"
#include <mach-o/getsect.h>
#include <signal.h>
#include <mach-o/ldsyms.h>
#include <sys/mman.h>
/* what the loader gives these files; what is not here is never called (run.sh leaves it unresolved) */
const char *pe2_root, *pe2_base, *pe2_gamedir_win = "C:\\data"; uint8_t *pe2_mem; uint64_t pe2_img_lo, pe2_img_hi; __thread uint8_t *pe2_teb; uint32_t pe2_exe_base = 0x400000; const pe2_modreg pe2_modules[1];
uint32_t pe2_a32_bad(const void *p) { fprintf(stderr, "a pointer outside the window: %p\n", p); abort(); }
static pe2_fn fn(const char *name) {
    unsigned long z; const pe2_native *t = (const pe2_native *)getsectiondata(&_mh_execute_header, "__DATA", "pe2nat", &z);
    for (unsigned long i = 0; i < z / sizeof *t; i++) if (!strcmp(t[i].dll, "kernel32.dll") && !strcmp(t[i].name, name)) return t[i].fn;
    fprintf(stderr, "no %s\n", name); abort();
}
#define K(nm, ...) ((uint32_t)fn(nm)((uint32_t[]){__VA_ARGS__, 0}))
#define ERR (*teb32(TEB_LASTERR))
static int all, bad;
#define OK(c) do { all++; if (!(c)) { bad++; printf("FAIL line %d: %s (last error %u)\n", __LINE__, #c, ERR); } } while (0)
static uint32_t S_(const char *s) { return A32(lo_strdup(s)); }
static uint32_t *u32(int n) { return lo_alloc(4 * (uint32_t)n, 1); }
static const char *line(uint32_t h) {   /* one line from a pipe */
    static char b[512]; int n = 0; char *c = lo_alloc(1, 1); uint32_t *k = u32(1);
    while (n < 511 && K("ReadFile", h, A32(c), 1, A32(k), 0) && *k) { if (*c == '\n') break; b[n++] = *c; }
    b[n] = 0; return b;
}
static void say(uint32_t h, const char *s) { uint32_t *k = u32(1); OK(K("WriteFile", h, S_(s), (uint32_t)strlen(s), A32(k), 0) && *k == strlen(s)); }
static uint32_t in, out;   /* our ends: the child's input, its output */
static uint32_t *start(const char *cmd) {   /* as Chessmaster does it: inheritable pipes, our ends duplicated, the first ones closed */
    uint32_t *p = u32(4), *d = u32(2), *si = u32(17), *pi = u32(4), me = 0xffffffff;
    OK(K("CreatePipe", A32(p), A32(p + 1), 0, 0x1001)); OK(K("CreatePipe", A32(p + 2), A32(p + 3), 0, 0x1001));
    OK(K("DuplicateHandle", me, p[1], me, A32(d), 0, 0, 2)); OK(d[0] != p[1]); OK(K("CloseHandle", p[1])); OK(K("DuplicateHandle", me, p[2], me, A32(d + 1), 0, 0, 3)); OK(!K("CloseHandle", p[2]));
    si[0] = 68; si[11] = 0x100; si[14] = p[0]; si[15] = si[16] = p[3]; in = d[0]; out = d[1];
    int r = K("CreateProcessA", 0, S_(cmd), 0, 0, 1, 0x208, 0, 0, A32(si), A32(pi)); K("CloseHandle", p[0]); K("CloseHandle", p[3]);
    return r ? pi : 0;
}
int main(int argc, char **argv) {
    signal(SIGPIPE, SIG_IGN); pe2_root = realpath(argv[1], 0); pe2_teb = calloc(1, 0x4000);
    uint8_t *m = mmap(0, 2ull << 32, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE | MAP_NORESERVE, -1, 0); pe2_mem = (uint8_t *)(((uintptr_t)m + 0xffffffffull) & ~0xffffffffull);
    void pe2_set_cwd_win(const char *); pe2_set_cwd_win("C:\\data");
    setenv("W64_ARGS", "x", 1); uint32_t *av = u32(1), *rd = u32(1), *code = u32(1); char *pk = lo_alloc(16, 1);
    uint32_t *pi = start("C:\\data\\Echo.exe -t 5"); OK(pi); if (!pi) return 1;
    OK(!strcmp(line(out), "[C:\\data\\Echo.exe -t 5][C:\\data][none] 0")); OK(!strcmp(line(out), "err"));
    OK(K("GetExitCodeProcess", pi[0], A32(code)) && *code == 259); OK(K("WaitForSingleObject", pi[0], 0) == 0x102);
    OK(K("PeekNamedPipe", out, 0, 0, 0, A32(av), 0) && *av == 0);
    say(in, "move e2e4\n"); for (int i = 0; i < 200 && !(K("PeekNamedPipe", out, A32(pk), 4, A32(rd), A32(av), 0) && *av == 10); i++) usleep(10000);
    OK(*av == 10 && *rd == 4 && !memcmp(pk, "MOVE", 4)); OK(!strcmp(line(out), "MOVE E2E4"));   /* looking took nothing */
    OK(!K("GetConsoleMode", out, A32(av)) && ERR == 6);   /* a pipe is not a console */
    say(in, "quit\n"); OK(K("WaitForSingleObject", pi[0], 5000) == 0); OK(K("GetExitCodeProcess", pi[0], A32(code)) && *code == 7);
    OK(!K("ReadFile", out, A32(pk), 1, A32(rd), 0) && ERR == 109); OK(!K("PeekNamedPipe", out, 0, 0, 0, A32(av), 0) && ERR == 109);
    OK(!K("WriteFile", in, A32(pk), 1, A32(rd), 0) && ERR == 232); OK(!K("TerminateProcess", pi[0], 1) && ERR == 5);
    pi = start("\"C:\\data\\sub dir\\echo.exe\" x"); OK(pi); line(out); K("CloseHandle", in);   /* the child sees its input end */
    OK(K("WaitForSingleObject", pi[0], 5000) == 0); OK(K("GetExitCodeProcess", pi[0], A32(code)) && *code == 9);
    pi = start("C:\\data\\sub dir\\echo.exe x"); OK(pi);   /* a path with a space and no quotes */
    OK(K("TerminateProcess", pi[0], 3)); OK(K("WaitForSingleObject", pi[0], 5000) == 0); OK(K("GetExitCodeProcess", pi[0], A32(code)) && *code == 3);
    OK(!start("C:\\data\\other.exe") && ERR == 2);   /* control: not converted, so not started */
    OK(K("WinExec", S_("other.exe"), 1) == 2);
    printf("process: %d checks, %d failed\n", all, bad); return bad != 0;
}
#endif
