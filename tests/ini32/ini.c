/* The .ini reader and writer of 32-bit programs (runtime/ini32.h), checked on this Mac with no Windows program:
   cc -w -I runtime -o /tmp/ini tests/ini32/ini.c && /tmp/ini        prints "ini32: 0 failed" and exits 0 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <unistd.h>
static char dir[] = "/tmp/daisy-ini.XXXXXX", asked[700]; static uint32_t last_error;
static char *win2host(const char *w) { snprintf(asked, sizeof asked, "%s", w); char *h; const char *b = strrchr(w, '\\'); asprintf(&h, "%s/%s", dir, b ? b + 1 : w); return h; }
static char *win2host_w(const char *w) { return win2host(w); }
static void set_last_error(uint32_t e) { last_error = e; }
static void host_errno_to_win(void) { last_error = 5; }
#include "ini32.h"

static int failed;
static void check(const char *what, int ok) { printf("%s %s\n", ok ? "ok" : "FAILED", what); failed += !ok; }
#define F "C:\\game\\t.ini"
static void put(const char *s) { char *h = win2host(F); FILE *f = fopen(h, "w"); fputs(s, f); fclose(f); free(h); }
static int is(const char *want) { char b[9000] = ""; char *h = win2host(F); FILE *f = fopen(h, "r"); size_t n = f ? fread(b, 1, sizeof b - 1, f) : 0; if (f) fclose(f); free(h); b[n] = 0; return !strcmp(b, want); }
static int reads(const char *sec, const char *key, const char *want) { char o[256] = ""; return prof_lookup(sec, key, F, o, sizeof o) && !strcmp(o, want); }

int main(void) {
    if (!mkdtemp(dir)) return 1;
    char o[64];
    check("a new file gets its section and key", prof_write("settings", "Config", "OpenGL", F) && is("[settings]\r\nConfig=OpenGL\r\n") && reads("settings", "Config", "OpenGL"));
    { struct stat u, v; char *h = win2host(F); stat(h, &u); int r = prof_write("SETTINGS", "Config", "OpenGL", F); stat(h, &v); free(h);
      check("a file that would stay as it is is not written", r && u.st_ino == v.st_ino); }
    put("; a note\r\n[a]\r\nx=1\r\ny=2\r\n[b]\r\nx=3\r\n");
    check("a value is replaced in its own section only", prof_write("A", "X", "9", F) && is("; a note\r\n[a]\r\nX=9\r\ny=2\r\n[b]\r\nx=3\r\n"));
    check("a new key goes at the end of its section", prof_write("a", "z", "5", F) && is("; a note\r\n[a]\r\nX=9\r\ny=2\r\nz=5\r\n[b]\r\nx=3\r\n"));
    check("a null value removes the key", prof_write("a", "y", 0, F) && is("; a note\r\n[a]\r\nX=9\r\nz=5\r\n[b]\r\nx=3\r\n"));
    check("a null key removes the section", prof_write("a", 0, 0, F) && is("; a note\r\n[b]\r\nx=3\r\n"));
    put("[a]\r\nx=1");
    check("a last line without its line end is kept", prof_write("b", "y", "2", F) && reads("a", "x", "1") && reads("b", "y", "2"));
    check("ANSI bytes come back as they were written", prof_write("a", "nom", "\xe9l\xe8ve", F) && reads("a", "nom", "\xe9l\xe8ve"));
    put("[one]\r\na=1\r\n [two]\r\n"); memset(o, 'x', sizeof o);
    check("the section names are listed", prof_sections(F, o, sizeof o) == 8 && !memcmp(o, "one\0two\0", 9));
    check("a small buffer gets what fits", prof_sections(F, o, 7) == 5 && !memcmp(o, "one\0t\0", 7));
    last_error = 0; check("no section, or no file, is refused", !prof_write(0, "x", "1", F) && last_error == 87 && !prof_write("a", "x", "1", 0));
    prof_write("a", "x", "1", "bare.ini"); check("a bare name is in the Windows folder", !strcmp(asked, "C:\\WINDOWS\\bare.ini"));
    check("control: a missing key is not found", !prof_lookup("a", "none", F, o, sizeof o));
    char cmd[64]; snprintf(cmd, sizeof cmd, "rm -rf %s", dir); system(cmd);
    printf("ini32: %d failed\n", failed); return failed != 0;
}
