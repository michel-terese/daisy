/* Windows .ini files for 32-bit programs (GetPrivateProfileString, WritePrivateProfileString and their kin, sys_more.c).
   Apart from the natives, so tests/ini32/ini.c can check it without a converted program. The text is the bytes the
   caller gives; a name without a folder is in C:\WINDOWS. */
#include <sys/stat.h>
/* a plain INI file: [section] then key=value lines */
static int prof_lookup(const char *sec, const char *key, const char *fn, char *out, size_t cap) {
    int found = 0;
    if (fn && sec && key) { char win[700]; snprintf(win, sizeof win, "%s%s", strchr(fn, '\\') || strchr(fn, ':') ? "" : "C:\\WINDOWS\\", fn); char *h = win2host(win); FILE *f = fopen(h, "r"); free(h);
        if (f) { char line[4096]; int in = 0; while (fgets(line, sizeof line, f)) { char *l = line; while (*l == ' ' || *l == '\t') l++; l[strcspn(l, "\r\n")] = 0;
            if (*l == '[') { char *e = strchr(l, ']'); if (e) *e = 0; in = !strcasecmp(l + 1, sec); continue; }
            char *eq = strchr(l, '='); if (!in || !eq) continue; *eq = 0; char *k = l, *ke = eq; while (ke > k && (ke[-1] == ' ' || ke[-1] == '\t')) *--ke = 0;
            if (!strcasecmp(k, key)) { char *v = eq + 1; while (*v == ' ') v++; snprintf(out, cap, "%s", v); found = 1; break; } } fclose(f); } }
    return found;
}
/* WritePrivateProfileString: a plain INI file rewritten whole (sections and keys kept in order). A file that would stay as
   it is is left alone: Chessmaster writes every place and size of its windows each time one room makes way for another. */
static int prof_write(const char *sec, const char *key, const char *val, const char *fn) {
    if (!sec || !fn) { set_last_error(87); return 0; }
    char win[700]; snprintf(win, sizeof win, "%s%s", strchr(fn, '\\') || strchr(fn, ':') ? "" : "C:\\WINDOWS\\", fn);
    char *was = 0; size_t wl = 0; { char *r = win2host(win); FILE *f = fopen(r, "r"); free(r); struct stat st;
        if (f) { if (!fstat(fileno(f), &st) && (was = malloc((size_t)st.st_size + 1))) { wl = fread(was, 1, (size_t)st.st_size, f); was[wl] = 0; } fclose(f); } }
    size_t kl = key ? strlen(key) : 0, vl = val ? strlen(val) : 0, sl = strlen(sec), len = 0; char *out = malloc(wl + kl + vl + sl + 16); if (!out) { free(was); set_last_error(8); return 0; }
#define RAW(p, n) (memcpy(out + len, p, n), len += (n))
#define PAIR() (RAW(key, kl), RAW("=", 1), RAW(val, vl), RAW("\r\n", 2), done = 1)
    int in = 0, done = 0, seen = 0;
    for (const char *p = was, *end = was + wl, *nl; p && p < end; p = nl) {
        nl = memchr(p, '\n', (size_t)(end - p)); nl = nl ? nl + 1 : end;
        const char *l = p, *e = nl; while (e > l && (e[-1] == '\n' || e[-1] == '\r')) e--; while (l < e && (*l == ' ' || *l == '\t')) l++;
        if (l < e && *l == '[') {
            if (in && !done && key && val) PAIR();
            const char *b = memchr(l, ']', (size_t)(e - l)); if (!b) b = e; in = (size_t)(b - l - 1) == sl && !strncasecmp(l + 1, sec, sl); seen |= in; if (in && !key) continue;
        } else if (in) {
            if (!key) continue;
            const char *q = memchr(l, '=', (size_t)(e - l));
            if (q) { while (q > l && (q[-1] == ' ' || q[-1] == '\t')) q--; if ((size_t)(q - l) == kl && !strncasecmp(l, key, kl)) { if (val && !done) PAIR(); continue; } }
        }
        RAW(p, (size_t)(nl - p));
    }
    if (key && val && !done && len && out[len - 1] != '\n') RAW("\r\n", 2);   /* a last line without its line end */
    if (key && val && !done) { if (!seen || !in) { RAW("[", 1); RAW(sec, sl); RAW("]\r\n", 3); } PAIR(); }
#undef PAIR
#undef RAW
    int ok = was && len == wl && !memcmp(out, was, len); free(was);
    if (!ok) { char *h = win2host_w(win), tmp[1100]; snprintf(tmp, sizeof tmp, "%s.tmp", h); FILE *o = fopen(tmp, "w"); ok = o && fwrite(out, 1, len, o) == len; if (o) fclose(o);
        if (ok) ok = rename(tmp, h) == 0; if (!ok) host_errno_to_win(); free(h); }
    free(out); return ok;
}
/* GetPrivateProfileSectionNames: each name and its NUL, then one more; cut short, the size less 2 is the answer */
static uint32_t prof_sections(const char *fn, char *out, uint32_t cap) {
    uint32_t k = 0; if (cap < 2) { if (cap) *out = 0; return 0; }
    char win[700]; snprintf(win, sizeof win, "%s%s", fn && (strchr(fn, '\\') || strchr(fn, ':')) ? "" : "C:\\WINDOWS\\", fn ? fn : "win.ini");
    char *h = win2host(win); FILE *f = fopen(h, "r"); free(h); char line[4096]; int cut = 0;
    while (f && !cut && fgets(line, sizeof line, f)) {
        char *l = line + strspn(line, " \t"), *e; if (*l != '[' || !(e = strchr(l, ']'))) continue;
        uint32_t n = (uint32_t)(e - l - 1); if (k + n + 2 > cap) { n = cap - 2 - k; cut = 1; }
        memcpy(out + k, l + 1, n); k += n; if (!cut) out[k++] = 0;
    }
    if (f) fclose(f);
    if (cut) { out[cap - 2] = out[cap - 1] = 0; return cap - 2; }
    out[k] = 0; if (!k) out[1] = 0; return k;
}
