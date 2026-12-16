/* Handles, waitable objects, strings and path mapping shared by the native Windows functions. */
#include "pe2.h"
#include <errno.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <ctype.h>
#include <string.h>
#include <sys/stat.h>

typedef struct { int type; void *obj; } hslot;
static hslot g_h[65536]; static uint32_t g_hnext = 1;
static pthread_mutex_t g_hl = PTHREAD_MUTEX_INITIALIZER;

/* handle values are 4*index + 0x1000 so they never look like pseudo handles (-1, -2) or small ints */
uint32_t h_new(int type, void *obj) {
    pthread_mutex_lock(&g_hl);
    uint32_t i = 0;
    for (uint32_t k = 0; k < 65535; k++) { uint32_t c = (g_hnext + k) % 65536; if (c && !g_h[c].type) { i = c; break; } }
    if (i) { g_h[i].type = type; g_h[i].obj = obj; g_hnext = i + 1; }
    pthread_mutex_unlock(&g_hl);
    return i ? 0x1000 + 4 * i : 0;
}
static hslot *slot(uint32_t h) { if (h < 0x1000 || (h - 0x1000) % 4) return 0; uint32_t i = (h - 0x1000) / 4; return i < 65536 && g_h[i].type ? &g_h[i] : 0; }
void *h_get(uint32_t h, int type) { hslot *s = slot(h); return s && (!type || s->type == type) ? s->obj : 0; }
int h_type(uint32_t h) { hslot *s = slot(h); return s ? s->type : 0; }
int h_close(uint32_t h) { hslot *s = slot(h); if (!s) return 0; s->type = 0; s->obj = 0; return 1; }

/* ---- strings ---- */
uint32_t wlen(const uint16_t *w) { uint32_t n = 0; while (w[n]) n++; return n; }
char *w2u(const uint16_t *w) {
    if (!w) return 0;
    uint32_t n = wlen(w); char *o = malloc(n * 3 + 1), *p = o;
    for (uint32_t i = 0; i < n; i++) {
        uint32_t c = w[i];
        if (c >= 0xd800 && c < 0xdc00 && i + 1 < n) { c = 0x10000 + ((c - 0xd800) << 10) + (w[++i] - 0xdc00); }
        if (c < 0x80) *p++ = c;
        else if (c < 0x800) { *p++ = 0xc0 | c >> 6; *p++ = 0x80 | (c & 63); }
        else if (c < 0x10000) { *p++ = 0xe0 | c >> 12; *p++ = 0x80 | (c >> 6 & 63); *p++ = 0x80 | (c & 63); }
        else { o = realloc(o, n * 4 + 8); *p++ = 0xf0 | c >> 18; *p++ = 0x80 | (c >> 12 & 63); *p++ = 0x80 | (c >> 6 & 63); *p++ = 0x80 | (c & 63); }
    }
    *p = 0; return o;
}
uint32_t u2w(const char *s, uint16_t *out, uint32_t cap) {
    uint32_t n = 0; const uint8_t *p = (const uint8_t *)s;
    while (*p && n + 1 < cap) {
        uint32_t c = *p++;
        if (c >= 0xf0 && p[0] && p[1] && p[2]) { c = (c & 7) << 18 | (p[0] & 63) << 12 | (p[1] & 63) << 6 | (p[2] & 63); p += 3; }
        else if (c >= 0xe0 && p[0] && p[1]) { c = (c & 15) << 12 | (p[0] & 63) << 6 | (p[1] & 63); p += 2; }
        else if (c >= 0xc0 && p[0]) { c = (c & 31) << 6 | (p[0] & 63); p += 1; }
        if (c >= 0x10000) { if (n + 2 >= cap) break; c -= 0x10000; out[n++] = 0xd800 + (c >> 10); out[n++] = 0xdc00 + (c & 1023); }
        else out[n++] = c;
    }
    if (cap) out[n] = 0;
    return n;
}

/* A name from an ANSI function is in code page 1252, one from a wide function is already UTF-8 (w2u), and both come as
   bytes: a sequence that is UTF-8 stays, any other byte above 0x7f is a 1252 character. Without this a French game's
   "Personnalit\xe9s" folder was never found. */
static int u8seq(const char *s) {
    const uint8_t *b = (const uint8_t *)s; int n = b[0] >= 0xc2 && b[0] < 0xe0 ? 2 : b[0] >= 0xe0 && b[0] < 0xf0 ? 3 : b[0] >= 0xf0 && b[0] < 0xf5 ? 4 : 0;
    for (int i = 1; i < n; i++) if ((b[i] & 0xc0) != 0x80) return 0;
    return n;
}
static char *ansi_char(char *p, uint8_t c) {
    static const uint16_t hi[32] = {0x20ac,0x81,0x201a,0x192,0x201e,0x2026,0x2020,0x2021,0x2c6,0x2030,0x160,0x2039,0x152,0x8d,0x17d,0x8f,
                                    0x90,0x2018,0x2019,0x201c,0x201d,0x2022,0x2013,0x2014,0x2dc,0x2122,0x161,0x203a,0x153,0x9d,0x17e,0x178};
    uint32_t u = c < 0xa0 ? hi[c - 0x80] : c;
    if (u < 0x800) *p++ = (char)(0xc0 | u >> 6); else { *p++ = (char)(0xe0 | u >> 12); *p++ = (char)(0x80 | (u >> 6 & 63)); }
    *p++ = (char)(0x80 | (u & 63)); return p;
}

/* ---- paths: drive C: is pe2_root on the host; '\' becomes '/'; relative paths stay relative to the cwd ---- */
char *pe2_win2host_plain(const char *w) {   /* win2host itself, which knows the app's own files: overlay.c */
    char *o = malloc(3 * strlen(w) + strlen(pe2_root) + 16), *p = o;
    if (!strncmp(w, "\\\\?\\", 4)) w += 4;
    if (isalpha((unsigned char)w[0]) && w[1] == ':') {
        if (tolower((unsigned char)w[0]) == 'c') p += sprintf(p, "%s", pe2_root);
        else p += sprintf(p, "%s/drive_%c", pe2_root, tolower((unsigned char)w[0]));
        w += 2;
        if (*w != '\\' && *w != '/') *p++ = '/';
    } else if (w[0] == '\\' || (w[0] == '/' && strncmp(w, pe2_root, strlen(pe2_root)))) {
        p += sprintf(p, "%s", pe2_root);
    }
    while (*w) { int n = u8seq(w); if (n) { memcpy(p, w, (size_t)n); p += n; w += n; } else if ((uint8_t)*w < 0x80) { *p++ = *w == '\\' ? '/' : *w; w++; } else p = ansi_char(p, (uint8_t)*w++); }
    *p = 0;
    /* collapse "//" so "C:\" + "\x" does not matter */
    for (char *q = o; *q; q++) while (q[0] == '/' && q[1] == '/') memmove(q, q + 1, strlen(q));
    return o;
}

/* A name Windows cannot find is "file not found" (2) when its folder exists and "path not found" (3) when its folder
   does not: programs tell the two apart. Battle vs Chess opens its log, settings and profiles first and makes their
   folders only on 3; with 2 it never made them, wrote no log and kept no settings. */
void host_errno_to_win_path(const char *host) {
    host_errno_to_win();
    if (errno != ENOENT || !host) return;
    const char *sl = strrchr(host, '/');
    if (!sl || sl == host) return;
    char *dir = strndup(host, sl - host); struct stat st;
    if (!pe2_visible(dir, &st) || !S_ISDIR(st.st_mode)) set_last_error(3);
    free(dir);
}
void host_errno_to_win(void) {
    uint32_t e;
    switch (errno) {
    case ENOENT: e = 2; break; case ENOTDIR: e = 3; break; case EACCES: case EPERM: e = 5; break;
    case EEXIST: e = 80; break; case ENOSPC: e = 112; break; case EBADF: e = 6; break; case ENOTEMPTY: e = 145; break;
    default: e = 31;
    }
    set_last_error(e);
}
