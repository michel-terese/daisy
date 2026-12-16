/* Drive C: in two layers (runtime/overlay.c), through the native functions a program calls: kernel32's and the C
   runtime's file calls on a pe2_base that may not change and a pe2_root that takes every write. With no argument for
   the base the same calls run on a plain folder. Usage: overlay <root> [<base>] */
#include "pe2.h"
#include <errno.h>
#include <fcntl.h>
#include <mach-o/getsect.h>
#include <mach-o/ldsyms.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

/* what the loader and the kernel objects give these files */
const char *pe2_root, *pe2_gamedir_win = "C:\\data"; uint8_t *pe2_mem; uint64_t pe2_img_lo, pe2_img_hi; __thread uint8_t *pe2_teb;
uint32_t pe2_a32_bad(const void *p) { fprintf(stderr, "a pointer outside the window: %p\n", p); abort(); }
int pe2_apc_queue(uint32_t f, const uint32_t *a, uint32_t n) { return 0; }
uint64_t pe2_set_event_native(uint32_t h) { return 1; }
uint64_t pe2_callback(uint32_t f, const uint32_t *a, uint32_t n) { return 0; }
void pe2_cs_init(void *p) {} void pe2_describe_code(uint64_t h, char *o, size_t n) { *o = 0; } void pe2_exit_named(const char *s) { abort(); } uint32_t pe2_native_addr(const char *d, const char *n) { return 0; }
pe2_fn pe2_native_fn(const char *dll, const char *name) {
    unsigned long z; const pe2_native *t = (const pe2_native *)getsectiondata(&_mh_execute_header, "__DATA", "pe2nat", &z);
    for (unsigned long i = 0; i < z / sizeof *t; i++) if (!strcmp(t[i].dll, dll) && !strcmp(t[i].name, name)) return t[i].fn;
    fprintf(stderr, "no %s %s\n", dll, name); abort();
}
static uint32_t S_(const char *s) { char *p = lo_alloc((uint32_t)strlen(s) + 1, 1); strcpy(p, s); return A32(p); }
static uint32_t W_(const char *s) { uint16_t *p = lo_alloc(2 * (uint32_t)strlen(s) + 2, 1); u2w(s, p, (uint32_t)strlen(s) + 1); return A32(p); }
#define K(nm, ...) ((uint32_t)pe2_native_fn("kernel32.dll", #nm)((uint32_t[]){__VA_ARGS__, 0}))
#define C(nm, ...) ((uint32_t)pe2_native_fn("msvcrt.dll", #nm)((uint32_t[]){__VA_ARGS__, 0}))
#define ERR (*teb32(TEB_LASTERR))
static int bad, all; void file_close(uint32_t h);
#define OK(c) do { all++; if (!(c)) { bad++; printf("FAIL line %d: %s (last error %u)\n", __LINE__, #c, ERR); } } while (0)
enum { RD = 0x80000000u, WR = 0x40000000u, NEW = 1, CREATE = 2, OPEN = 3, ALWAYS = 4, TRUNC = 5 }; enum { NONE = 0xffffffffu };
static uint32_t open_(const char *n, uint32_t acc, uint32_t disp) { return K(CreateFileA, S_(n), acc, 0, 0, disp, 0, 0); }
static const char *text(const char *n) {   /* a file's bytes, read as a program does */
    static char b[8][64]; static int k; char *o = b[k++ & 7]; uint32_t h = open_(n, RD, OPEN); if (h == NONE) return "(none)";
    char *p = lo_alloc(64, 1); uint32_t *c = lo_alloc(4, 1); K(ReadFile, h, A32(p), 63, A32(c), 0); K(CloseHandle_, h); snprintf(o, 64, "%s", p); return o;
}
static void put(uint32_t h, const char *s) { uint32_t *c = lo_alloc(4, 1); K(WriteFile, h, S_(s), (uint32_t)strlen(s), A32(c), 0); K(CloseHandle_, h); }
NATIVE(kernel32, CloseHandle_, 1) { if (h_type(a[0]) == H_FILE) file_close(a[0]); return h_close(a[0]); }
static const char *list(const char *pat) {   /* a listing, sorted: "a b c" */
    static char o[2048]; uint8_t *d = lo_alloc(320, 1); char *v[200]; int n = 0; uint32_t h = K(FindFirstFileA, S_(pat), A32(d));
    if (h == NONE) return "(none)";
    do { if (d[44] != '.' || !strcmp((char *)d + 44, GONE)) v[n++] = strdup((char *)d + 44); } while (K(FindNextFileA, h, A32(d)));
    K(FindClose, h); o[0] = 0;
    for (int i = 0; i < n; i++) for (int j = i + 1; j < n; j++) if (strcasecmp(v[i], v[j]) > 0) { char *t = v[i]; v[i] = v[j]; v[j] = t; }
    for (int i = 0; i < n; i++) { if (i) strcat(o, " "); strcat(o, v[i]); } return o;
}
static int in_root(const char *rel) { char p[2048]; struct stat st; snprintf(p, sizeof p, "%s/%s", pe2_root, rel); return !lstat(p, &st); }
static void *racer(void *x) { pe2_teb = calloc(1, 0x4000); put(open_("C:\\data\\race.txt", RD | WR, OPEN), ""); return 0; }
int main(int argc, char **argv) {
    pe2_root = realpath(argv[1], 0); pe2_base = argc > 2 ? realpath(argv[2], 0) : 0; pe2_teb = calloc(1, 0x4000);
    uint8_t *m = mmap(0, 2ull << 32, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE | MAP_NORESERVE, -1, 0); pe2_mem = (uint8_t *)(((uintptr_t)m + 0xffffffffull) & ~0xffffffffull);
    void pe2_set_cwd_win(const char *); pe2_set_cwd_win("C:\\data"); int two = pe2_base != 0;
    /* reading leaves nothing behind, in any spelling */
    OK(!strcmp(text("a.txt"), "base-a")); OK(!strcmp(text("C:\\DATA\\sub\\..\\a.txt"), "base-a")); OK(!strcmp(text("c:/data/sub/deep/d.txt"), "base-d")); OK(!strcmp(text("\\\\?\\C:\\data\\a.txt"), "base-a"));
    OK(!two || !in_root("data/a.txt")); OK(!two || !in_root("data/sub"));
    OK(!strcmp(list("*"), "a.txt b.txt c.txt empty race.txt ren.txt sub tree")); OK(!strcmp(list("C:\\data\\*.TXT"), "a.txt b.txt c.txt race.txt ren.txt"));
    /* errors: 2 in a folder that only the app has, 3 without the folder */
    OK(open_("sub\\none", RD, OPEN) == NONE && ERR == 2); OK(open_("nodir\\none", RD, OPEN) == NONE && ERR == 3); OK(open_("nodir\\x", WR, CREATE) == NONE && ERR == 3); OK(open_("a.txt", WR, NEW) == NONE && ERR == 80);
    OK(open_("", RD, OPEN) == NONE);
    /* opening to read with OPEN_ALWAYS copies nothing; writing in the middle keeps the rest */
    K(CloseHandle_, open_("a.txt", RD, ALWAYS)); OK(!two || !in_root("data/a.txt"));
    { uint32_t h = open_("a.txt", RD | WR, OPEN); K(SetFilePointer, h, 5, 0, 0); put(h, "X"); } OK(!strcmp(text("a.txt"), "base-X"));
    put(open_("b.txt", WR, CREATE), "new"); OK(!strcmp(text("b.txt"), "new")); put(open_("sub\\deep\\n.txt", WR, CREATE), "n"); OK(!strcmp(text("sub\\deep\\n.txt"), "n"));
    OK(!strcmp(list("sub\\deep\\*"), "d.txt n.txt"));
    /* delete, see it gone, make it again, delete it again */
    OK(K(DeleteFileA, S_("c.txt"))); OK(!strcmp(text("c.txt"), "(none)") && ERR == 2); OK(K(GetFileAttributesA, S_("C.TXT")) == NONE); OK(!K(DeleteFileA, S_("c.txt")) && ERR == 2);
    OK(!strstr(list("*"), "c.txt")); put(open_("c.txt", WR, NEW), "c2"); OK(!strcmp(text("c.txt"), "c2")); OK(C(_unlink, S_("c.txt")) == 0); OK(!strcmp(text("c.txt"), "(none)"));
    OK(!K(DeleteFileA, S_("sub")));
    /* directories */
    OK(!K(CreateDirectoryA, S_("sub"), 0) && ERR == 183); OK(K(CreateDirectoryA, S_("sub\\mk"), 0)); OK(!K(RemoveDirectoryA, S_("sub")) && ERR == 145);
    OK(K(RemoveDirectoryA, S_("empty"))); OK(K(GetFileAttributesA, S_("empty")) == NONE); OK(K(CreateDirectoryA, S_("empty"), 0)); OK(K(GetFileAttributesA, S_("empty")) == 0x10);
    /* rename a file, then a whole folder; the old names stay gone, what the folder held comes along */
    OK(K(MoveFileA, S_("ren.txt"), S_("sub\\to.txt"))); OK(!strcmp(text("ren.txt"), "(none)")); OK(!strcmp(text("sub\\to.txt"), "base-r"));
    OK(C(remove, S_("tree\\t2.txt")) == 0); OK(C(rename, S_("tree"), S_("moved")) == 0); OK(!strcmp(text("moved\\in\\t1.txt"), "base-t1")); OK(!strcmp(text("moved\\t2.txt"), "(none)")); OK(!strcmp(list("tree\\*"), "(none)"));
    OK(K(CreateDirectoryA, S_("tree"), 0)); OK(!strcmp(list("tree\\*"), ""));
    /* the current folder may be one only the app has */
    OK(K(SetCurrentDirectoryA, S_("C:\\data\\sub\\only"))); OK(!strcmp(text("o.txt"), "base-o")); put(open_("w.txt", WR, CREATE), "w"); OK(!strcmp(text("..\\only\\w.txt"), "w")); OK(!strcmp(text("..\\..\\a.txt"), "base-X")); K(SetCurrentDirectoryA, S_("C:\\data"));
    OK(!K(SetCurrentDirectoryA, S_("nodir")));
    /* the C runtime */
    { uint32_t f = C(fopen, S_("sub\\deep\\d.txt"), S_("rb")); OK(f); C(fclose, f); OK(!two || !in_root("data/sub/deep/d.txt")); f = C(fopen, S_("sub\\deep\\d.txt"), S_("r+b")); OK(f); C(fclose, f); OK(in_root("data/sub/deep/d.txt")); OK(!strcmp(text("sub\\deep\\d.txt"), "base-d")); }
    { uint32_t f = C(_wfopen, W_("sub\\log.txt"), W_("a")); OK(f); C(fputs, S_("+more"), f); C(fclose, f); OK(!strcmp(text("sub\\log.txt"), "base-l+more")); }
    { int d = (int)C(_open, S_("sub\\only\\o.txt"), 0x8000); OK(d >= 0); C(_close, d); OK(!two || !in_root("data/sub/only/o.txt")); d = (int)C(_open, S_("sub\\only\\o.txt"), 0x8302, 0x180); OK(d >= 0); C(_close, d); OK(!strcmp(text("sub\\only\\o.txt"), "")); }
    OK(C(_access, S_("sub\\ro\\x.txt"), 2) == 0); OK(C(_access, S_("sub\\zz"), 0) == NONE); OK(C(_mkdir, S_("sub\\ro\\m")) == 0); OK(C(_mkdir, S_("sub\\ro")) == NONE);
    OK(K(CopyFileW, W_("sub\\ro\\x.txt"), W_("sub\\ro\\y.txt"), 0)); OK(!strcmp(text("sub\\ro\\y.txt"), "base-x")); OK(!two || !in_root("data/sub/ro/x.txt"));
    /* only a root is a drive: a file dialog tells the files it lists from the drives by this */
    OK(K(GetDriveTypeA, S_("C:\\")) == 3); OK(K(GetDriveTypeA, S_("C:")) == 3); OK(K(GetDriveTypeA, 0) == 3); OK(K(GetDriveTypeA, S_("a.txt")) == 1); OK(K(GetDriveTypeA, S_("sub")) == 1);
    OK(K(GetDriveTypeA, S_("C:\\data\\sub\\")) == 3); OK(K(GetDriveTypeA, S_("C:\\data\\none\\")) == 1); OK(K(GetDriveTypeW, W_("b.txt")) == 1); OK(K(GetDriveTypeW, W_("C:\\")) == 3);
    /* many threads take the same file at once: one whole copy */
    { pthread_t t[16]; for (int i = 0; i < 16; i++) pthread_create(&t[i], 0, racer, 0); for (int i = 0; i < 16; i++) pthread_join(t[i], 0); OK(!strcmp(text("race.txt"), "base-race")); }
    OK(!strcmp(list("*"), "a.txt b.txt empty moved race.txt sub tree")); OK(strstr(list("C:\\*"), GONE) == 0);
    OK(!pe2_c_part("/elsewhere")); { char p[2048]; snprintf(p, sizeof p, "%s/data", two ? pe2_base : pe2_root); OK(!strcmp(pe2_c_part(p), "/data")); }
    /* names from ANSI functions are in code page 1252, from wide ones UTF-8: the same file */
    { uint32_t h = open_("C:\\data\\Gar\xe7on \x9cuvre.txt", WR, CREATE); OK(h != NONE); K(CloseHandle_, h); }
    OK(K(GetFileAttributesW, W_("C:\\data\\Gar\xc3\xa7on \xc5\x93uvre.txt")) != NONE); OK(K(GetFileAttributesA, S_("C:\\data\\Gar\xc3\xa7on \xc5\x93uvre.txt")) != NONE);
    OK(K(GetFileAttributesA, S_("C:\\data\\Gar\xe8on.txt")) == NONE); OK(K(DeleteFileA, S_("C:\\data\\Gar\xe7on \x9cuvre.txt")));
    /* a folder opens only with FILE_FLAG_BACKUP_SEMANTICS */
    OK(open_("C:\\data\\", RD, OPEN) == NONE && ERR == 3); OK(open_("C:\\data", RD, OPEN) == NONE && ERR == 5);
    { uint32_t h = K(CreateFileA, S_("C:\\data"), RD, 0, 0, OPEN, 0x02000000, 0); OK(h != NONE); K(CloseHandle_, h); }
    printf("%s: %d checks, %d failed\n", two ? "two layers" : "plain folder", all, bad); return bad != 0;
}
