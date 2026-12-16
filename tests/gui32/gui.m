/* The window layer as 32-bit programs get it (w64/user32.m, w64/font.m), checked on this Mac with no Windows program: this
   file makes the calls a program makes, and its window procedures are plain functions. run.sh builds and runs it; it
   prints "gui32: N checks, 0 failed". A few windows show for an instant. */
#import <Cocoa/Cocoa.h>
#import <QuartzCore/QuartzCore.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <wctype.h>
#include <ctype.h>
#include <mach-o/getsect.h>
#include <mach-o/ldsyms.h>
#define DAISY_W32 1
#include "../../w64/user32.m"
/* what runtime/w32glue.m gives these files: here the program's code is this file's */
int64_t w32_wcall(void *p, void *h, uint32_t m, uint64_t wp, int64_t lp) { return ((wndproc)p)(h, m, wp, lp); }
uint64_t w32_gcall(void *f, int n, const uint64_t *a) { return ((uint64_t (*)(uint64_t, uint64_t, uint64_t, uint64_t))f)(a[0], n > 1 ? a[1] : 0, n > 2 ? a[2] : 0, n > 3 ? a[3] : 0); }
void *w32_proc(void *p) { return p; } static uint8_t lowbuf[64]; void *w32_low(const void *p, size_t n) { return memcpy(lowbuf, p, n); }   /* stands for memory a 32-bit program can read */ uint64_t w32_px(uint32_t v) { return v; }
static void *fnp(const char *dll, const char *name) {
    unsigned long z; w32_desc **t = (w32_desc **)getsectiondata(&_mh_execute_header, "__DATA", "w32desc", &z);
    for (unsigned long i = 0; i < z / sizeof *t; i += 2) if (!strcmp(t[i]->name, name) && !strcasecmp(t[i]->dll, dll)) return t[i]->fn;
    return 0; }
void *w64_native_fn(const char *dll, const char *name) { return fnp(dll, name); }
uint8_t *w64_teb(void) { static __thread uint8_t *b; if (!b) { uint64_t id; b = calloc(1, 4096); pthread_threadid_np(0, &id); *(uint32_t *)(b + DAISY_W32_TID) = (uint32_t)id; } return b; }
uint8_t *pe2_mem; const w64_mod *w64_main; void w64_wake(void) {}
static int checks, failed;
static void chk(int c, const char *what, long got) { checks++; if (!c) { failed++; printf("FAIL %s (%ld)\n", what, got); } }

static void *oedit;
static void reg(const char *n, void *p, const char *over) {   /* RegisterClassA, over a standard class or not */
    uint8_t c[80] = {0}; if (over) w_user32_GetClassInfoA(0, (void *)over, c); P64(c, 8) = p ? p : P64(c, 8); P64(c, 56) = 0; P64(c, 64) = (void *)n; w_user32_RegisterClassA(c); }
static WINAPI64 int64_t over_edit(void *h, uint32_t m, uint64_t wp, int64_t lp) { return w_user32_CallWindowProcA(oedit, h, m, wp, lp); }
static void *mk(const char *c, uint32_t st, int w, int h, void *p) { return w_user32_CreateWindowExA(0, c, "", st, 100, 200, w, h, p, 0, 0, 0); }

static int own = 1, moves; /* own: the frame is the program's; moves: the pointer goes on each time the window follows it */
static WINAPI64 int64_t framed(void *h, uint32_t m, uint64_t wp, int64_t lp) {
    if (m == 0x83) { int32_t *r = (int32_t *)lp; if (!own) w_user32_DefWindowProcA(h, m, wp, lp); r[0] += 6; r[1] += 32; r[2] -= 6; r[3] -= 6; return 0; }
    if (m == 0x84) { w64win *w = W(h); return (int16_t)(lp >> 16) - w->ry < 32 ? 2 : 1; }
    if (m == 0x231) { g_tcur[0] += 40; g_tcur[1] += 25; moves++; memset(g_key, 0, 256); }
    return w_user32_DefWindowProcA(h, m, wp, lp); }
static WINAPI64 int64_t red(void *h, uint32_t m, uint64_t wp, int64_t lp) {   /* paints its background red, all of it */
    if (m == 0x14) { gobj b = {2}; b.color = 0xff; w64_rop_fill((gdc *)wp, 0, 0, 1000, 1000, &b, 0xf00021); return 1; } return w_user32_DefWindowProcA(h, m, wp, lp); }
static WINAPI64 int64_t lazykid(void *h, uint32_t m, uint64_t wp, int64_t lp) { if (m == 0x14) return 1; return w_user32_DefWindowProcA(h, m, wp, lp); }
static NSRect content(void *h) { __block NSRect r; w64win *w = W(h); on_main(^{ r = [w->win contentRectForFrameRect:w->win.frame]; }); return r; }
static int titled(void *h) { __block int t; w64win *w = W(h); on_main(^{ t = (w->win.styleMask & NSWindowStyleMaskTitled) != 0; }); return t; }

static void text(void) {
    char b[64]; void *top = mk("framed", 0x80000000, 400, 300, 0);
    void *e = mk("OverEdit", 0x40000000, 120, 20, top);
    w_user32_SetWindowTextA(e, "15 c\x9cur\x85"); edt *x = W(e)->ctl;
    chk(x->n == 8 && x->t[0] == '1' && x->t[4] == 0x153 && x->t[7] == 0x2026, "ANSI text in a class made over EDIT", x->n);
    chk(w_user32_GetWindowTextA(e, b, 64) == 8 && !strcmp(b, "15 c\x9cur\x85"), "and read back", (uint8_t)b[0]);
    *(uint16_t *)b = 60; chk(w_user32_SendMessageA(e, 0xc4, 0, (int64_t)b) == 8 && !memcmp(b, "15 c", 4), "EM_GETLINE", b[0]);
    void *pe = mk("EDIT", 0x40000000, 120, 20, top); w_user32_SetWindowTextA(pe, "abc"); chk(w_user32_GetWindowTextA(pe, b, 64) == 3 && !strcmp(b, "abc"), "a plain EDIT as before", b[0]);
    void *l = mk("OverList", 0x40000000, 120, 90, top); w_user32_SendMessageA(l, 0x180, 0, (int64_t)"Trudy (1298)");
    memset(b, 0, 64); chk(w_user32_SendMessageA(l, 0x189, 0, (int64_t)b) == 12 && !strcmp(b, "Trudy (1298)"), "LB_GETTEXT", b[0]);
    void *pl = mk("LISTBOX", 0x40000010, 120, 90, top); w_user32_SendMessageA(pl, 0x180, 0, 0x7654321); chk(w_user32_SendMessageA(pl, 0x199, 0, 0) == 0x7654321, "a list's own values are not text", 0);
    /* lines broken at the spaces */
    const char *s = "Une des plus belles recompenses pour les joueurs d'echecs\r\n\r\nfin";
    void *w = mk("OverEdit", 0x40000004, 120, 200, top), *n = mk("OverEdit", 0x40000084, 120, 200, top); w_user32_SetWindowTextA(w, s); w_user32_SetWindowTextA(n, s);
    long k = w_user32_SendMessageA(w, 0xba, 0, 0); chk(k > 4 && k < 12, "a multi-line edit breaks its lines", k); chk(w_user32_SendMessageA(n, 0xba, 0, 0) == 3, "not with ES_AUTOHSCROLL", 0);
    x = W(w)->ctl; int bad = 0; for (int i = 0; i < x->nls; i++) { int a = x->ls[i]; if (a && x->t[a - 1] != ' ' && x->t[a - 1] != 10) bad++; if (tw(W(w), x->t + a, elen(x, a), 0) > 120 + 8) bad++; } chk(!bad, "at a space, and within the width", bad);
    long y0 = w_user32_SendMessageA(w, 0xd6, x->ls[0], 0) >> 16, y1 = w_user32_SendMessageA(w, 0xd6, x->ls[1], 0) >> 16; chk(y1 - y0 == lineh(W(w)), "EM_POSFROMCHAR", y1 - y0);
    chk(x->t[x->ls[k - 1]] == 'f' && elen(x, x->ls[k - 2]) == 0, "the empty line and the last", 0);
    w_user32_DestroyWindow(top);
}
static void pixels(void) {   /* text in a 24-bit picture */
    WINAPI64 void *(*ccd)(void *) = fnp("gdi32.dll", "CreateCompatibleDC"), *(*dib)(void *, const uint8_t *, uint32_t, void **, void *, uint32_t) = fnp("gdi32.dll", "CreateDIBSection"), *(*sel)(void *, void *) = fnp("gdi32.dll", "SelectObject");
    WINAPI64 int (*dt)(void *, const char *, int, int32_t *, uint32_t) = fnp("user32.dll", "DrawTextA");
    for (int k = 0; k < 2; k++) {
        int32_t bi[10] = {40, 100, 20, 24 << 16 | 1}; uint8_t *px = 0; gdc *d = ccd(0); gobj *b = dib(0, (uint8_t *)bi, 0, (void **)&px, 0, 0); sel(d, b); d->text = 0x00208040; d->bkmode = 1;   /* 0x00bbggrr */
        for (int y = 0; y < 20; y++) for (int x = 0; x < 100; x++) { px[300 * y + 3 * x] = px[300 * y + 3 * x + 2] = 255; px[300 * y + 3 * x + 1] = k ? 0 : 255; }
        int32_t r[4] = {0, 0, 100, 20}; dt(d, "Annuler", -1, r, 0x20); int ink = 0, mix = 0;
        for (int i = 0; i < 2000; i++) { uint8_t *p = px + 3 * i; int bg = p[0] == 255 && p[2] == 255 && p[1] == (k ? 0 : 255), in = p[0] == 0x20 && p[1] == 0x80 && p[2] == 0x40; ink += in; mix += !bg && !in; }
        chk(ink > 10, k ? "text on magenta" : "text in a 24-bit picture", ink); if (k) chk(!mix, "no mixed colours on magenta", mix);
    }
}
static void *late(void *w) { usleep(400000); post(w, 0x200, 1, 35 << 16 | 90); post(w, 0x202, 0, 35 << 16 | 90); return 0; }
static void frames(void) {
    own = 1; void *h = mk("framed", 0x80c80000, 300, 200, 0); int32_t r[4];
    w_user32_SetWindowPos(h, 0, 150, 260, 320, 120, 0x14); w_user32_ShowWindow(h, 5); NSRect c = content(h);
    chk(c.size.width == 320 && c.size.height == 120, "a window resized while hidden has its new size", (long)c.size.height);
    chk(!titled(h), "a program that draws its title bar gets no second one", 0); w_user32_GetClientRect(h, r); chk(r[2] == 308 && r[3] == 82, "its client area", r[3]);
    /* a press on what it calls its caption */
    msg64 m; w64win *w = W(h); g_tcur_on = 1; g_tcur[0] = 200; g_tcur[1] = 270; int x = w->rx, y = w->ry; while (w_user32_PeekMessageA(&m, 0, 0, 0, 1)) w_user32_DispatchMessageA(&m);
    on_main(^{ [NSApp activateIgnoringOtherApps:YES]; }); g_lbtn = 1; post(w, 0x201, 1, 10 << 16 | 50);
    pthread_t later; pthread_create(&later, 0, late, w);   /* the pointer moves a moment after the press, which made the window the key one and g_key empty */
    while (w_user32_PeekMessageA(&m, 0, 0, 0, 1)) w_user32_DispatchMessageA(&m); g_lbtn = 0; g_tcur_on = 0; pthread_join(later, 0);
    chk(moves == 1 && w->rx == x + 40 && w->ry == y + 25, "dragging it by its caption", w->rx - x); c = content(h); chk(c.origin.x == x + 40, "the Mac window follows", (long)c.origin.x); w_user32_DestroyWindow(h);
    own = 0; h = mk("framed", 0x80c80000, 300, 200, 0); w_user32_ShowWindow(h, 5); chk(titled(h), "one that asks DefWindowProc keeps the Mac's title bar", 0); w_user32_DestroyWindow(h);
    h = mk("plain", 0x80c80000, 300, 200, 0); w_user32_SetWindowLongA(h, -16, 0x80000000); w_user32_ShowWindow(h, 5); chk(!titled(h), "a caption taken off while hidden", 0); w_user32_DestroyWindow(h);
    own = 1; void *top = mk("framed", 0x80000000, 400, 300, 0), *k = mk("framed", 0x40200000, 200, 100, top); w_user32_GetClientRect(k, r); chk(r[2] == 188, "no room for a scroll bar the program does not ask for", r[2]); w_user32_DestroyWindow(top);
}
static void erase(void) {   /* what a child does not paint shows its parent's background, unless WS_CLIPCHILDREN */
    for (int clip = 0; clip < 2; clip++) {
        void *t = mk("red", 0x80000000 | (clip ? 0x02000000 : 0), 100, 100, 0), *k = w_user32_CreateWindowExA(0, "lazykid", "", 0x50000000, 20, 20, 40, 40, t, 0, 0, 0); (void)k;
        w_user32_ShowWindow(t, 5); w_user32_UpdateWindow(t); uint32_t *px; int W_, H_; w64_surface(t, &px, &W_, &H_); uint32_t in = px[40 * W_ + 40] & 0xffffff, out = px[5 * W_ + 5] & 0xffffff;
        chk(out == 0xff0000, "the parent's background", out); chk((in == 0xff0000) == !clip, clip ? "kept off a child with WS_CLIPCHILDREN" : "and under a child that does not paint", in); w_user32_DestroyWindow(t); }
}
static int64_t styles; static uint32_t was_, is_;
static WINAPI64 int64_t styled(void *h, uint32_t m, uint64_t wp, int64_t lp) { if (m == 0x7d) { styles = lp; was_ = ((uint32_t *)lp)[0]; is_ = ((uint32_t *)lp)[1]; } return w_user32_DefWindowProcA(h, m, wp, lp); }
static void messages(void) {
    reg("styled", styled, 0); void *h = mk("styled", 0x80c00000, 100, 100, 0); w_user32_SetWindowLongA(h, -16, 0x80000000);
    chk(styles == (int64_t)lowbuf && was_ == 0x80c00000 && is_ == 0x80000000, "WM_STYLECHANGED's styles where the program can read them", is_);
    msg64 m; while (w_user32_PeekMessageA(&m, 0, 0, 0, 1)) ; memset(&m, 0x55, sizeof m); msg64 k = m; w64win *w = W(h); post(w, 0x7fe1, (uint64_t)w->rx << 32 | w->ry, (uint64_t)w->rw << 32 | w->rh);
    chk(!w_user32_PeekMessageA(&m, 0, 0x400, 0x401, 1) && !memcmp(&m, &k, sizeof m), "PeekMessage with nothing to give leaves the MSG alone", m.m); w_user32_DestroyWindow(h);
}
static int hooked, seen;
static WINAPI64 int64_t hook(uint64_t code, uint64_t m, uint32_t *s, uint64_t z) { hooked++; return m == 0x202 && s[0] == 300 + 7 && s[1] == 400 + 9; }
static WINAPI64 int64_t sees(void *h, uint32_t m, uint64_t wp, int64_t lp) { if (m == 0x200 || m == 0x202) seen |= 1 << (m & 3); return w_user32_DefWindowProcA(h, m, wp, lp); }
static void mousehooks(void) {
    reg("sees", sees, 0); void *h = mk("sees", 0x80000000, 100, 100, 0); w_user32_SetWindowPos(h, 0, 300, 400, 0, 0, 0x15); w_user32_ShowWindow(h, 4); msg64 m; while (w_user32_PeekMessageA(&m, 0, 0, 0, 1)) w_user32_DispatchMessageA(&m);
    void *k = w_user32_SetWindowsHookExW(7, hook, 0, self()); hooked = seen = 0;
    for (int i = 0; i < 2; i++) { post(h, 0x200, 0, 9 << 16 | 7); post(h, 0x202, 0, 9 << 16 | 7); while (w_user32_PeekMessageA(&m, 0, 0, 0, 1)) w_user32_DispatchMessageA(&m); if (!i) { chk(hooked == 2, "a WH_MOUSE hook sees the mouse messages", hooked); chk(seen == 1, "and can keep one", seen); w_user32_UnhookWindowsHookEx(k); } }
    chk(hooked == 2 && seen == 5, "until it is taken off", seen); w_user32_DestroyWindow(h);
}
static void *run(void *a) { @autoreleasepool {
    uint8_t c[80]; w_user32_GetClassInfoA(0, (void *)"EDIT", c); oedit = P64(c, 8);
    reg("OverEdit", over_edit, "EDIT"); reg("OverList", 0, "LISTBOX"); reg("framed", framed, 0); reg("red", red, 0); reg("lazykid", lazykid, 0); reg("plain", (void *)w_user32_DefWindowProcA, 0);
    text(); pixels(); frames(); erase(); mousehooks(); messages(); printf("gui32: %d checks, %d failed\n", checks, failed); fflush(stdout); _exit(failed != 0); } return 0; }
int main(void) { [NSApplication sharedApplication]; pthread_t t; pthread_create(&t, 0, run, 0); for (;;) events_until(0.05); }
