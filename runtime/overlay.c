/* Drive C: in two layers. An installed app carries the program's own files in Contents/Resources/drive_c (pe2_base),
   which its signature seals: nothing there may change. What the program writes goes to its DAISY folder (pe2_root).
   The program sees one drive:
     - a name is looked up in pe2_root first, then in pe2_base;
     - a file that is written, renamed or linked is first copied from pe2_base to pe2_root (an APFS clone when both
       are on one disk: no time and no space);
     - a file of pe2_base that the program deletes or renames is recorded in <pe2_root>/.daisy-deleted;
     - a directory listing is both directories, each name once.
   Every path handed out is one of pe2_root's, except win2host's, which names the layer that holds the file. With no
   pe2_base (a program run outside an installed app) pe2_root is the whole drive and paths are mapped as they come. */
#include "pe2.h"
#include <copyfile.h>
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <unistd.h>

const char *pe2_base;
#define GONE_FILE ".daisy-deleted"
static char **g_gone; static int g_ngone, g_gone_read;   /* names below drive C:, as "/data/x.cfg" */
static pthread_mutex_t g_ol = PTHREAD_MUTEX_INITIALIZER;

static void gone_add(const char *rel) { g_gone = realloc(g_gone, (size_t)(g_ngone + 1) * sizeof *g_gone); g_gone[g_ngone++] = strdup(rel); }
static void gone_load(void) {
    if (g_gone_read) return; g_gone_read = 1;
    char p[1100], line[1100]; snprintf(p, sizeof p, "%s/" GONE_FILE, pe2_root);
    FILE *f = fopen(p, "r"); if (!f) return;
    while (fgets(line, sizeof line, f)) { line[strcspn(line, "\n")] = 0; if (line[0] == '/') gone_add(line); }
    fclose(f);
}
/* a name of pe2_base is gone when it, or a directory above it, was deleted */
static int is_gone(const char *rel) {
    int r = 0; pthread_mutex_lock(&g_ol); gone_load();
    for (int i = 0; i < g_ngone && !r; i++) { size_t n = strlen(g_gone[i]); r = !strncasecmp(rel, g_gone[i], n) && (!rel[n] || rel[n] == '/'); }
    pthread_mutex_unlock(&g_ol); return r;
}
static void set_gone(const char *rel) {
    if (is_gone(rel)) return;
    pthread_mutex_lock(&g_ol); gone_add(rel);
    char p[1100]; snprintf(p, sizeof p, "%s/" GONE_FILE, pe2_root);
    FILE *f = fopen(p, "a"); if (f) { fprintf(f, "%s\n", rel); fclose(f); }
    pthread_mutex_unlock(&g_ol);
}
static const char *rel_of(const char *host) {
    size_t n = strlen(pe2_root); return !strncmp(host, pe2_root, n) && (host[n] == '/' || !host[n]) ? host + n : 0;
}
static void strip(char *p) { size_t n = strlen(p); while (n > 1 && p[n - 1] == '/') p[--n] = 0; }

/* the file of pe2_base behind a pe2_root path (malloc'd), or 0 when there is none or it was deleted */
static char *base_of(const char *host) {
    const char *r; if (!pe2_base || !(r = rel_of(host))) return 0;
    char *rel = strdup(r), *b; strip(rel); if (!strcmp(rel, "/")) *rel = 0;
    asprintf(&b, "%s%s", pe2_base, rel); struct stat st;
    if (lstat(b, &st) || is_gone(rel)) { free(b); b = 0; }
    free(rel); return b;
}
/* drive C: with a base: the full name, "." and ".." resolved as Windows does it, before any layer is asked */
char *pe2_host_root(const char *w) {
    if (!pe2_base) return pe2_win2host_plain(w);
    size_t rn = strlen(pe2_root), bn = strlen(pe2_base);
    if (!strncmp(w, pe2_root, rn) && (w[rn] == '/' || !w[rn])) return strdup(w);   /* already a Mac path of ours */
    if (!strncmp(w, pe2_base, bn) && (w[bn] == '/' || !w[bn])) { char *o; asprintf(&o, "%s%s", pe2_root, w + bn); return o; }
    if (!strncmp(w, "\\\\?\\", 4)) w += 4;
    if (!*w) return pe2_win2host_plain(w);   /* no name: no file, not the current directory */
    char *full = pe2_full_win(w), *h = pe2_win2host_plain(full); free(full); return h;
}
char *win2host(const char *w) {
    char *h = pe2_host_root(w); struct stat st;
    if (!pe2_base || !lstat(h, &st)) return h;
    char *b = base_of(h); if (!b) return h;
    free(h); return b;
}
int pe2_visible(const char *host, struct stat *st) {
    struct stat s; if (!st) st = &s;
    if (!stat(host, st)) return 1;
    int e = errno; char *b = base_of(host); int ok = b && !stat(b, st); free(b); if (!ok) errno = e; return ok;
}
/* the directories above host that only pe2_base has */
static void make_parents(const char *host) {
    const char *r = rel_of(host); if (!r) return;
    char *d = strdup(host); size_t at = (size_t)(r - host);
    for (char *p = d + at + (d[at] == '/'); (p = strchr(p, '/')); p++) {
        *p = 0; struct stat st;
        if (stat(d, &st)) { char *b = base_of(d); int dir = b && !stat(b, &st) && S_ISDIR(st.st_mode); free(b); if (!dir) { free(d); return; } mkdir(d, 0755); }
        *p = '/';
    }
    free(d);
}
static void copy_up(const char *host, int whole) {
    struct stat st; if (!lstat(host, &st) && !(whole && S_ISDIR(st.st_mode))) return;
    char *b = base_of(host), *h = strdup(host); strip(h);
    if (!b || stat(b, &st)) { free(b); free(h); return; }
    if (S_ISDIR(st.st_mode)) {
        mkdir(h, 0755);
        DIR *d = whole ? opendir(b) : 0; struct dirent *e;
        while (d && (e = readdir(d))) {
            if (!strcmp(e->d_name, ".") || !strcmp(e->d_name, "..")) continue;
            char *c; asprintf(&c, "%s/%s", h, e->d_name); copy_up(c, 1); free(c);
        }
        if (d) closedir(d);
    } else {
        /* under another name first: a copy cut short must not stand for the file */
        char *t; asprintf(&t, "%s.daisy-%d-%x", h, getpid(), arc4random());
        if (!copyfile(b, t, 0, COPYFILE_CLONE | COPYFILE_DATA | COPYFILE_STAT)) {
            chmod(t, (st.st_mode & 0777) | 0600);
            if (link(t, h) && errno != EEXIST) rename(t, h);   /* another thread may have just made it: its copy stays */
        }
        unlink(t); free(t);
    }
    free(b); free(h);
}
char *win2host_w(const char *w) { char *h = pe2_host_root(w); if (pe2_base) { make_parents(h); copy_up(h, 0); } return h; }

typedef struct { char **v; int n; } names;
/* every name in a pe2_root directory of drive C: ("." and ".." first, as readdir gives them); -1: no such directory */
int pe2_listdir(const char *host, char ***out) {
    names l = {0}; struct dirent *e; DIR *d = opendir(host); int er = errno, up = d != 0;
    int top = pe2_base && !strcmp(host, pe2_root);
    while (d && (e = readdir(d))) if (!top || strcmp(e->d_name, GONE_FILE)) { l.v = realloc(l.v, (size_t)(l.n + 1) * sizeof *l.v); l.v[l.n++] = strdup(e->d_name); }
    if (d) closedir(d);
    char *b = base_of(host);
    if (b && (d = opendir(b))) {
        int had = l.n;   /* the base's own names differ from each other: only the upper ones need comparing */
        while ((e = readdir(d))) {
            char *c; asprintf(&c, "%s/%s", host, e->d_name); const char *r = rel_of(c); int dots = !strcmp(e->d_name, ".") || !strcmp(e->d_name, "..");
            if (dots ? !up : !is_gone(r)) {
                int dup = 0; for (int i = 0; i < had && !dup; i++) dup = !strcasecmp(l.v[i], e->d_name);
                if (!dup) { l.v = realloc(l.v, (size_t)(l.n + 1) * sizeof *l.v); l.v[l.n++] = strdup(e->d_name); }
            }
            free(c);
        }
        closedir(d); up = 1;
    }
    free(b); if (!up) { errno = er; return -1; }
    *out = l.v; return l.n;
}
void pe2_listdir_free(char **v, int n) { for (int i = 0; i < n; i++) free(v[i]); free(v); }

/* unlink, rmdir and rename on Windows names: 0, or -1 with errno */
int pe2_unlink(const char *w) {
    char *h = pe2_host_root(w); strip(h); char *b = base_of(h); struct stat st; int r = unlink(h), e = errno;
    if (b) {
        if (r && e == ENOENT) { if (!lstat(b, &st) && S_ISDIR(st.st_mode)) e = EPERM; else r = 0; }
        if (!r) set_gone(rel_of(h));
    }
    free(b); free(h); errno = e; return r;
}
int pe2_rmdir(const char *w) {
    char *h = pe2_host_root(w); strip(h); char *b = base_of(h); int r, e;
    if (!b) { r = rmdir(h); e = errno; free(h); errno = e; return r; }
    char **v; struct stat st; int n = pe2_visible(h, &st) && S_ISDIR(st.st_mode) ? pe2_listdir(h, &v) : (errno = ENOTDIR, -1); e = errno; r = -1;
    if (n >= 0) { pe2_listdir_free(v, n); if (n > 2) e = ENOTEMPTY; else { r = rmdir(h); e = errno; if (r && e == ENOENT) r = 0; if (!r) set_gone(rel_of(h)); } }
    free(b); free(h); errno = e; return r;
}
int pe2_rename(const char *from, const char *to) {
    char *x = pe2_host_root(from), *y = pe2_host_root(to); int r, e;
    if (pe2_base) {
        strip(x); strip(y); struct stat sx, sy; char *bx = base_of(x), *by = base_of(y);
        if (pe2_visible(x, &sx)) {
            make_parents(x); make_parents(y); if (bx) copy_up(x, 1);
            /* onto a directory of the base: rename(2) allows it only when that directory is empty */
            char **v; int n = by && S_ISDIR(sx.st_mode) && strcasecmp(x, y) && !stat(by, &sy) && S_ISDIR(sy.st_mode) ? pe2_listdir(y, &v) : 0;
            if (n > 0) pe2_listdir_free(v, n);
            if (n > 2) { r = -1; e = ENOTEMPTY; }
            else {
                /* what the base has under either name must not show again behind the moved file or directory */
                r = rename(x, y); e = errno;
                if (!r && by && S_ISDIR(sx.st_mode)) set_gone(rel_of(y));
                if (!r && bx) set_gone(rel_of(x));
            }
        } else { r = -1; e = ENOENT; }
        free(bx); free(by);
    } else { r = rename(x, y); e = errno; }
    free(x); free(y); errno = e; return r;
}
/* the C: name of a Mac path in either layer, or 0 */
const char *pe2_c_part(const char *host) {
    for (int i = 0; i < 2; i++) { const char *r = i ? pe2_base : pe2_root; size_t n; if (r && !strncmp(host, r, n = strlen(r)) && (host[n] == '/' || !host[n])) return host + n; }
    return 0;
}
/* a directory and the ones above it */
int pe2_mkdirs(const char *dir) {
    char *d = strdup(dir);
    for (char *p = d + 1; *p; p++) if (*p == '/') { *p = 0; mkdir(d, 0755); *p = '/'; }
    mkdir(d, 0755); free(d); struct stat st; return !stat(dir, &st) && S_ISDIR(st.st_mode);
}
