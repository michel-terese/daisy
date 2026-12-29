/* C:\daisy in two layers (w64/overlay.c), through the native 64-bit functions a program calls: kernel32's, the C
   runtime's and the .ini and registry ones, on an app's files that may not change (W64_BASE) and a folder that takes every
   write (W64_ROOT). With no W64_BASE the same calls run on a plain folder. overlay.sh runs both. */
#include "w64/w64.h"
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <unistd.h>
void a64lift_begin(void) {} void a64lift_end(void) {} const void *app_a64[1];   /* no converted program here */
void *w64_native_fn(const char *, const char *);   /* as a program finds them */
#define KF(ret, nm, ...) static ret (*k_##nm)(__VA_ARGS__); __attribute__((constructor)) static void kf_##nm(void) { k_##nm = w64_native_fn("KERNEL32.dll", #nm); }
#define CF(ret, nm, ...) static ret (*c_##nm)(__VA_ARGS__); __attribute__((constructor)) static void cf_##nm(void) { c_##nm = w64_native_fn("msvcrt.dll", #nm); }
typedef uint16_t W; typedef uint64_t H;
KF(H, CreateFileA, const char *, uint32_t, uint32_t, void *, uint32_t, uint32_t, void *) KF(H, CreateFileW, const W *, uint32_t, uint32_t, void *, uint32_t, uint32_t, void *) KF(int, CloseHandle, H)
KF(int, ReadFile, H, void *, uint32_t, uint32_t *, uint64_t *) KF(int, WriteFile, H, const void *, uint32_t, uint32_t *, uint64_t *) KF(uint32_t, SetFilePointer, H, int32_t, int32_t *, uint32_t)
KF(H, FindFirstFileA, const char *, uint8_t *) KF(int, FindNextFileA, H, uint8_t *) KF(int, FindClose, H) KF(int, DeleteFileA, const char *) KF(int, DeleteFileW, const W *)
KF(uint32_t, GetFileAttributesA, const char *) KF(int, GetFileAttributesExW, const W *, int, uint8_t *) KF(int, SetFileAttributesW, const W *, uint32_t) KF(int, CreateDirectoryA, const char *, void *) KF(int, RemoveDirectoryA, const char *)
KF(int, MoveFileW, const W *, const W *) KF(int, MoveFileExW, const W *, const W *, uint32_t) KF(int, CopyFileW, const W *, const W *, int) KF(int, ReplaceFileW, const W *, const W *, const W *, uint32_t, void *, void *)
KF(int, SetCurrentDirectoryW, const W *) KF(int, SetFileInformationByHandle, H, int, void *, uint32_t) KF(uint32_t, GetFinalPathNameByHandleW, H, W *, uint32_t, uint32_t)
KF(int, WritePrivateProfileStringW, const W *, const W *, const W *, const W *) KF(uint32_t, GetPrivateProfileStringW, const W *, const W *, const W *, W *, uint32_t, const W *)
CF(void *, fopen, const char *, const char *) CF(void *, _wfopen, const W *, const W *) CF(int, fclose, void *) CF(int, fputs, const char *, void *) CF(int, _open, const char *, int, int) CF(int, _close, int)
CF(int, _access, const char *, int) CF(int, _mkdir, const char *) CF(int, remove, const char *) CF(int, rename, const char *, const char *) CF(int, _unlink, const char *) CF(int, _stat64, const char *, uint8_t *)
CF(int64_t, _findfirst64, const char *, void *) CF(int, _findnext64, int64_t, void *) CF(int, _findclose, int64_t)
#define K(nm, ...) k_##nm(__VA_ARGS__)
#define C(nm, ...) c_##nm(__VA_ARGS__)
const char *w64_cwdwin(void), *w64_mod_realcase(const char *); int w64_hpath(const char *, char *, int); void w64_drive_init(void); extern const char *pe2_base;
#define ERR (*(uint32_t *)(w64_teb() + 0x68))
static int bad, all;
#define OK(c) do { all++; if (!(c)) { bad++; printf("FAIL line %d: %s (last error %u, errno %d)\n", __LINE__, #c, ERR, errno); } } while (0)
#define IS(a, b) do { const char *v_ = (a); all++; if (strcmp(v_, b)) { bad++; printf("FAIL line %d: %s is \"%s\", not \"%s\"\n", __LINE__, #a, v_, b); } } while (0)
enum { RD = (int)0x80000000u, WR = 0x40000000, NEW = 1, CREATE = 2, OPEN = 3, ALWAYS = 4 }; static const H NONE = ~0ull;
static const W *w(const char *s) { static W b[8][600]; static int k; W *o = b[k++ & 7]; int i = 0; for (; s[i]; i++) o[i] = (uint8_t)s[i]; o[i] = 0; return o; }
static H open_(const char *n, uint32_t acc, uint32_t disp) { return K(CreateFileA, n, acc, 7, 0, disp, 0, 0); }
static const char *text(const char *n) {   /* a file's bytes, read as a program does */
    static char b[8][64]; static int k; char *o = b[k++ & 7]; uint32_t c = 0; H h = open_(n, RD, OPEN); if (h == NONE) return "(none)";
    K(ReadFile, h, o, 63, &c, 0); K(CloseHandle, h); o[c] = 0; return o; }
static void put(H h, const char *s) { uint32_t c; if (h == NONE) { printf("FAIL no file to write \"%s\" to (last error %u)\n", s, ERR); bad++; return; } K(WriteFile, h, s, (uint32_t)strlen(s), &c, 0); K(CloseHandle, h); }
static const char *join(char **v, int n) { static char b[4][2048]; static int k; char *o = b[k++ & 3]; o[0] = 0; for (int i = 0; i < n; i++) for (int j = i + 1; j < n; j++) if (strcasecmp(v[i], v[j]) > 0) { char *t = v[i]; v[i] = v[j]; v[j] = t; }
    for (int i = 0; i < n; i++) { if (i) strcat(o, " "); strcat(o, v[i]); free(v[i]); } return o; }
static int shown(const char *n) { return n[0] != '.' || strstr(n, "deleted"); }
static const char *list(const char *pat) {   /* a listing, sorted: "a b c" */
    uint8_t d[600]; char *v[200]; int n = 0; H h = K(FindFirstFileA, pat, d); if (h == NONE) return "(none)";
    do if (shown((char *)d + 44)) v[n++] = strdup((char *)d + 44); while (K(FindNextFileA, h, d)); K(FindClose, h); return join(v, n); }
static const char *clist(const char *pat) {   /* the same through the C runtime */
    uint8_t d[400]; char *v[200]; int n = 0; int64_t h = C(_findfirst64, pat, d); if (h == -1) return "(none)";
    do if (shown((char *)d + 40)) v[n++] = strdup((char *)d + 40); while (!C(_findnext64, h, d)); C(_findclose, h); return join(v, n); }
static int in_root(const char *rel) { char p[2048]; struct stat st; snprintf(p, sizeof p, "%s/%s", getenv("W64_ROOT"), rel); return !lstat(p, &st); }
static const char *ini(const char *key) { static char o[64]; W b[64] = {0}; K(GetPrivateProfileStringW, w("S"), w(key), w("?"), b, 64, w("C:\\daisy\\set.ini")); int i = 0; for (; b[i]; i++) o[i] = (char)b[i]; o[i] = 0; return o; }
static void *racer(void *x) { w64_teb(); put(open_("C:\\daisy\\race.txt", RD | WR, OPEN), ""); return 0; }
int main(void) {
    void w64_init(void); w64_init(); w64_drive_init(); int two = pe2_base != 0; if (two != (getenv("W64_BASE") != 0)) { puts("FAIL the layers are not the ones asked for"); return 1; }
    chdir(getenv("W64_ROOT"));
    if (getenv("SECOND")) {   /* a second start: what the first left is still so */
        IS(text("C:\\daisy\\a.txt"), "base-X"); IS(text("C:\\daisy\\c.txt"), "(none)"); IS(list("C:\\daisy\\*"), "a.txt b.txt empty end.txt moved race.txt rep.txt set.ini sub tree"); IS(ini("k"), "new"); printf("a second start: %d checks, %d failed\n", all, bad); return bad != 0; }
    /* reading leaves nothing behind, in any spelling */
    IS(text("a.txt"), "base-a"); IS(text("C:\\DAISY\\sub\\..\\a.txt"), "base-a"); IS(text("c:/daisy/sub/deep/d.txt"), "base-d"); IS(text("\\\\?\\C:\\daisy\\a.txt"), "base-a"); IS(text("C:\\daisy\\\\sub\\.\\log.txt"), "base-l"); IS(text("SUB\\Log.TXT"), "base-l");
    { uint8_t s[64], x[36]; OK(!C(_stat64, "a.txt", s) && *(int64_t *)(s + 24) == 6); OK(K(GetFileAttributesExW, w("C:\\daisy\\a.txt"), 0, x) && *(uint32_t *)(x + 32) == 6); }
    IS(ini("k"), "base"); OK(!two || (!in_root("a.txt") && !in_root("sub") && !in_root("set.ini")));
    IS(list("*"), "a.txt b.txt c.txt empty end.txt race.txt ren.txt rep.txt set.ini sub tree"); IS(list("C:\\daisy\\*.TXT"), "a.txt b.txt c.txt end.txt race.txt ren.txt rep.txt"); IS(clist("C:\\daisy\\sub\\*"), "deep log.txt only ro"); IS(list("C:\\daisy\\a.txt"), "a.txt"); IS(list("C:\\daisy\\sub\\"), "(none)");
    IS(w64_mod_realcase("A.TXT"), "a.txt"); IS(w64_mod_realcase("tree.exe"), "tree.exe");
    /* errors: 2 in a folder that only the app has, 3 without the folder */
    OK(open_("sub\\none", RD, OPEN) == NONE && ERR == 2); OK(K(GetFileAttributesA, "sub\\none") == ~0u && ERR == 2); OK(open_("nodir\\none", RD, OPEN) == NONE && ERR == 3); OK(open_("nodir\\x", WR, CREATE) == NONE && ERR == 3); OK(open_("a.txt", WR, NEW) == NONE && ERR == 80); OK(open_("", RD, OPEN) == NONE);
    /* writing in the middle keeps the rest; a new file goes in a folder only the app has */
    { H h = open_("a.txt", RD | WR, OPEN); K(SetFilePointer, h, 5, 0, 0); put(h, "X"); } IS(text("a.txt"), "base-X"); IS(list("C:\\daisy\\a.txt"), "a.txt");
    put(open_("b.txt", WR, CREATE), "new"); IS(text("b.txt"), "new"); put(open_("sub\\deep\\n.txt", WR, CREATE), "n"); IS(text("sub\\deep\\n.txt"), "n"); IS(list("sub\\deep\\*"), "d.txt n.txt"); IS(clist("sub\\deep\\*"), "d.txt n.txt");
    /* delete, see it gone, make it again, delete it again */
    OK(K(DeleteFileA, "c.txt")); IS(text("c.txt"), "(none)"); OK(ERR == 2); OK(K(GetFileAttributesA, "C.TXT") == ~0u); OK(!K(DeleteFileA, "c.txt") && ERR == 2); OK(!strstr(list("*"), "c.txt"));
    put(open_("c.txt", WR, NEW), "c2"); IS(text("c.txt"), "c2"); OK(!C(_unlink, "c.txt")); IS(text("c.txt"), "(none)"); OK(!K(DeleteFileW, w("sub")));
    { H h = K(CreateFileW, w("C:\\daisy\\sub\\ro\\tmp"), WR, 7, 0, CREATE, 0x04000000, 0); OK(h != NONE); IS(text("sub\\ro\\tmp"), ""); K(CloseHandle, h); IS(text("sub\\ro\\tmp"), "(none)"); }
    /* directories */
    OK(!K(CreateDirectoryA, "sub", 0) && ERR == 183); OK(K(CreateDirectoryA, "sub\\mk", 0)); OK(!K(RemoveDirectoryA, "sub") && ERR == 145); OK(K(RemoveDirectoryA, "empty")); OK(K(GetFileAttributesA, "empty") == ~0u); OK(K(CreateDirectoryA, "empty", 0)); OK(K(GetFileAttributesA, "empty") & 0x10);
    /* rename: not over a file unless asked to; the old names stay gone, what a folder held comes along */
    OK(!K(MoveFileW, w("ren.txt"), w("sub\\log.txt")) && ERR == 183); OK(!K(MoveFileW, w("none"), w("x")) && ERR == 2); OK(K(MoveFileW, w("ren.txt"), w("sub\\to.txt"))); IS(text("ren.txt"), "(none)"); IS(text("sub\\to.txt"), "base-r");
    OK(!C(remove, "tree\\t2.txt")); OK(!C(rename, "tree", "moved")); IS(text("moved\\in\\t1.txt"), "base-t1"); IS(text("moved\\t2.txt"), "(none)"); IS(list("tree\\*"), "(none)"); OK(K(CreateDirectoryA, "tree", 0)); IS(list("tree\\*"), "");
    /* "save to a new name, then replace", as games save: by MoveFileEx, by ReplaceFile and by the handle (Qt) */
    put(open_("rep.new", WR, CREATE), "r1"); OK(K(MoveFileExW, w("rep.new"), w("rep.txt"), 1)); IS(text("rep.txt"), "r1"); put(open_("rep.new", WR, CREATE), "r2"); OK(K(ReplaceFileW, w("rep.txt"), w("rep.new"), w("sub\\bak"), 0, 0, 0)); IS(text("rep.txt"), "r2"); IS(text("sub\\bak"), "r1");
    { struct { uint32_t fl, pad; uint64_t root; uint32_t len; W n[40]; } r = {1}; const W *n = w("C:\\daisy\\end.txt"); while (n[r.len]) r.n[r.len] = n[r.len], r.len++; r.len *= 2; H h = open_("end.new", WR, CREATE); OK(K(SetFileInformationByHandle, h, 3, &r, sizeof r)); put(h, "e1"); IS(text("end.txt"), "e1"); IS(text("end.new"), "(none)");
      uint32_t del = 1; h = open_("sub\\ro\\gone.txt", RD, OPEN); OK(h != NONE); OK(K(SetFileInformationByHandle, h, 4, &del, 4)); K(CloseHandle, h); IS(text("sub\\ro\\gone.txt"), "(none)"); }
    /* the current folder may be one only the app has */
    OK(K(SetCurrentDirectoryW, w("C:\\daisy\\sub\\only"))); IS(w64_cwdwin(), "C:\\daisy\\sub\\only"); IS(text("o.txt"), "base-o"); put(open_("w.txt", WR, CREATE), "w"); IS(text("..\\only\\w.txt"), "w"); IS(text("..\\..\\a.txt"), "base-X"); OK(K(SetCurrentDirectoryW, w("C:\\daisy"))); OK(!K(SetCurrentDirectoryW, w("nodir")));
    /* the C runtime */
    { void *f = C(fopen, "sub\\deep\\d.txt", "rb"); OK(f); C(fclose, f); OK(!two || !in_root("sub/deep/d.txt")); f = C(fopen, "sub\\deep\\d.txt", "r+b"); OK(f); C(fclose, f); OK(in_root("sub/deep/d.txt")); IS(text("sub\\deep\\d.txt"), "base-d"); }
    { void *f = C(_wfopen, w("sub\\log.txt"), w("a")); OK(f); C(fputs, "+more", f); C(fclose, f); IS(text("sub\\log.txt"), "base-l+more"); }
    { int d = C(_open, "sub\\only\\o.txt", 0x8000, 0); OK(d >= 0); C(_close, d); OK(!two || !in_root("sub/only/o.txt")); d = C(_open, "sub\\only\\o.txt", 0x8302, 0x180); OK(d >= 0); C(_close, d); IS(text("sub\\only\\o.txt"), ""); }
    OK(!C(_access, "sub\\ro\\x.txt", 2)); OK(C(_access, "sub\\zz", 0)); OK(!C(_mkdir, "sub\\ro\\m")); OK(C(_mkdir, "sub\\ro")); OK(K(CopyFileW, w("sub\\ro\\x.txt"), w("sub\\ro\\y.txt"), 0)); IS(text("sub\\ro\\y.txt"), "base-x"); OK(!two || !in_root("sub/ro/x.txt"));
    OK(K(SetFileAttributesW, w("sub\\ro\\x.txt"), 1)); OK(K(GetFileAttributesA, "sub\\ro\\x.txt") & 1); OK(K(SetFileAttributesW, w("sub\\ro\\x.txt"), 0x80));
    OK(K(WritePrivateProfileStringW, w("S"), w("k"), w("new"), w("C:\\daisy\\set.ini"))); IS(ini("k"), "new"); IS(ini("l"), "other");
    /* the name of an open file names it again, whichever layer it is in; a file elsewhere is left alone */
    { W b[1100]; char n[1100]; H h = open_("sub\\ro\\y2.txt", RD, OPEN); OK(h != NONE); K(GetFinalPathNameByHandleW, h, b, 1100, 0); K(CloseHandle, h); int i = 0; for (; b[i]; i++) n[i] = (char)b[i]; n[i] = 0; IS(text(n), "base-y"); put(open_(n, WR, CREATE), "y3"); IS(text("sub\\ro\\y2.txt"), "y3"); }
    { char p[1024]; OK(w64_hpath("C:\\etc\\hosts", p, 1024)); IS(p, "/etc/hosts"); OK(open_("C:\\etc\\hosts", RD, OPEN) != NONE); OK(open_("NUL", WR, OPEN) != NONE); }
    /* many threads take the same file at once: one whole copy */
    { pthread_t t[16]; for (int i = 0; i < 16; i++) pthread_create(&t[i], 0, racer, 0); for (int i = 0; i < 16; i++) pthread_join(t[i], 0); IS(text("race.txt"), "base-race"); }
    IS(list("*"), "a.txt b.txt empty end.txt moved race.txt rep.txt set.ini sub tree"); OK(!strstr(list("C:\\daisy\\*"), "deleted"));
    printf("%s: %d checks, %d failed\n", two ? "two layers" : "plain folder", all, bad); return bad != 0;
}
