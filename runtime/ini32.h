/* Windows .ini files for 32-bit programs (GetPrivateProfileString, WritePrivateProfileString and their kin, sys_more.c).
   Apart from the natives, so tests/ini32/ini.c can check it without a converted program. The text is the bytes the
   caller gives; a name without a folder is in C:\WINDOWS. */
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
/* WritePrivateProfileString: a plain INI file rewritten whole (sections and keys kept in order) */
static int prof_write(const char *sec, const char *key, const char *val, const char *fn) {
    if (!sec || !fn) { set_last_error(87); return 0; }
    char win[700]; snprintf(win, sizeof win, "%s%s", strchr(fn, '\\') || strchr(fn, ':') ? "" : "C:\\WINDOWS\\", fn); char *h = win2host_w(win);
    FILE *f = fopen(h, "r"); size_t cap = 1 << 16, len = 0; char *out = malloc(cap); out[0] = 0;
#define EMIT(...) do { int k_ = snprintf(0, 0, __VA_ARGS__); while (len + k_ + 1 > cap) out = realloc(out, cap *= 2); snprintf(out + len, cap - len, __VA_ARGS__); len += k_; } while (0)
    int in = 0, done = 0, seen = 0; char line[4096];
    while (f && fgets(line, sizeof line, f)) {
        char t[4096]; snprintf(t, sizeof t, "%s", line); t[strcspn(t, "\r\n")] = 0; char *l = t; while (*l == ' ' || *l == '\t') l++;
        if (*l == '[') { if (in && !done && key && val) { EMIT("%s=%s\r\n", key, val); done = 1; } char *e = strchr(l, ']'); if (e) *e = 0; in = !strcasecmp(l + 1, sec); seen |= in; if (in && !key) continue; EMIT("%s", line); continue; }
        if (in) { if (!key) continue; char *eq = strchr(l, '='); if (eq) { char k[4096]; snprintf(k, sizeof k, "%.*s", (int)(eq - l), l); size_t kl = strlen(k); while (kl && (k[kl - 1] == ' ' || k[kl - 1] == '\t')) k[--kl] = 0;
            if (!strcasecmp(k, key)) { if (val && !done) { EMIT("%s=%s\r\n", key, val); done = 1; } continue; } } }
        EMIT("%s", line);
    }
    if (f) fclose(f);
    if (key && val && !done && len && out[len - 1] != '\n') EMIT("\r\n");   /* a last line without its line end */
    if (key && val && !done) { if (!seen || !in) EMIT("[%s]\r\n", sec); EMIT("%s=%s\r\n", key, val); }
#undef EMIT
    char tmp[1100]; snprintf(tmp, sizeof tmp, "%s.tmp", h); FILE *o = fopen(tmp, "w"); int ok = o && fwrite(out, 1, len, o) == len; if (o) fclose(o);
    if (ok) ok = rename(tmp, h) == 0; if (!ok) host_errno_to_win();
    free(out); free(h); return ok;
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
