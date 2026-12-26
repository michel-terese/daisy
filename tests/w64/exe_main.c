#include "../../w64/w64.h"
#include <stdio.h>
#include <unistd.h>
#include <stdlib.h>
#include <string.h>
#include <mach-o/dyld.h>
extern const w64_mod *const app_mods[];
#include <pthread.h>
#include <CoreFoundation/CoreFoundation.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#include <libgen.h>
/* A converted program opened from the Finder (its parent is launchd) has nowhere to print: its messages go to
   ~/Library/Logs/DAISY/<program>.log, newest run only, where DAISY's Send logs button collects them. Started from a
   terminal or by the converter's own checks, it prints as before. */
static void daisy_log_to_file(const char *argv0) {
    const char *h = getenv("HOME"); if (getppid() != 1 || isatty(2) || !h || !argv0) return;
    char d[1024], p[1400], n[512]; snprintf(n, sizeof n, "%s", argv0); snprintf(d, sizeof d, "%s/Library/Logs", h); mkdir(d, 0755);
    snprintf(d, sizeof d, "%s/Library/Logs/DAISY", h); mkdir(d, 0755); snprintf(p, sizeof p, "%s/%s.log", d, basename(n));
    int fd = open(p, O_WRONLY | O_CREAT | O_TRUNC, 0644); if (fd >= 0) { dup2(fd, 2); close(fd); }
}
#ifdef EXE_OPTIONS
/* a program with options (games/): its launcher first, then the log, where the options are told, then the options, all
   before the rest of the program starts. The launcher comes before the log so that it can still show the last one */
void daisy_launcher(void); void daisy_options(void);
__attribute__((constructor(101))) static void first(int argc, char **argv) { daisy_launcher(); daisy_log_to_file(argv[0]); daisy_options(); }
#endif
__attribute__((weak)) void w64_main_loop(void);
void w64_prepare(const w64_mod *, int, char **); void w64_given(int *, char ***);   /* process.c: started by another converted program */
static int g_ac; static char **g_av;
static void *prog(void *x) { w64_init(); int i = 0; while (app_mods[i + 1]) i++; w64_prepare(app_mods[i], g_ac, g_av); i = 0; for (; app_mods[i + 1]; i++) if (w64_load(app_mods[i])) exit(1); int r = w64_run(app_mods[i], g_ac, g_av); fflush(0); exit(r); }
int main(int argc, char **argv) {
#ifndef EXE_OPTIONS
    daisy_log_to_file(argv[0]);
#endif
    /* a bundled app finds the program's files in the data folder next to it */
    char p[2048]; uint32_t n = sizeof p; char *a; if (!getenv("W64_ROOT") && !_NSGetExecutablePath(p, &n) && (a = strstr(p, ".app/Contents/MacOS/"))) {
        /* an installed app names the folder that holds its files in Contents/Resources/daisy-root */
        { char rf[2100], line[1500] = ""; snprintf(rf, sizeof rf, "%.*s.app/Contents/Resources/daisy-root", (int)(a - p), p); FILE *rfp = fopen(rf, "r");
          if (rfp) { if (!fgets(line, sizeof line, rfp)) line[0] = 0; fclose(rfp); } line[strcspn(line, "\n")] = 0;
          if (line[0]) { snprintf(p, sizeof p, "%s/z.app/Contents/MacOS/", line); a = strstr(p, ".app/Contents/MacOS/"); } }
        *a = 0; char *s = strrchr(p, '/'); if (s) { strcpy(s, "/data"); setenv("W64_ROOT", p, 1);
        strcpy(s, "/learn"); if (!getenv("W64_LEARN_DIR") && !access(p, W_OK)) setenv("W64_LEARN_DIR", p, 1); } }   /* where shaders met for the first time are recorded and their Metal source kept */
    
#ifdef EXE_SUB
    /* --fresh: a file the program's own launcher resets before every start (a benchmark's "finished" status file) */
    if (EXE_FRESH[0] && getenv("W64_ROOT")) { char fp[2300]; snprintf(fp, sizeof fp, "%s/%s", getenv("W64_ROOT"), EXE_FRESH); unlink(fp); }
    if (EXE_SUB[0]) setenv("W64_SUB", EXE_SUB, 0); if (EXE_ARGS[0]) setenv("W64_ARGS", EXE_ARGS, 0);
#endif
    static char *av[64]; const char *x = getenv("W64_ARGS"); if (x && *x) { const char *sep = *x == 0x1f ? "\x1f" : ","; char *c = strdup(x), *t; int k = 1; av[0] = argv[0]; for (t = strtok(c, sep); t && k < 63; t = strtok(0, sep)) av[k++] = t; argc = k; argv = av; }   /* intake.py winargs: commas, or 0x1f when an argument holds a comma */
    w64_given(&argc, &argv);
    /* the program gets a thread of its own; the Mac main thread serves windows */
    if (w64_main_loop) { g_ac = argc; g_av = argv; pthread_t t; pthread_attr_t at; pthread_attr_init(&at); pthread_attr_setstacksize(&at, 64 << 20); if (pthread_create(&t, &at, prog, 0)) return 1; w64_main_loop(); }
    w64_init(); int i = 0; while (app_mods[i + 1]) i++; w64_prepare(app_mods[i], argc, argv); i = 0; for (; app_mods[i + 1]; i++) if (w64_load(app_mods[i])) return 1; int r = w64_run(app_mods[i], argc, argv); fflush(0); return r; }
