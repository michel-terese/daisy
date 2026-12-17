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
static int sets, setc, vpos = -1; static void *obtn;
static WINAPI64 int64_t over_button(void *h, uint32_t m, uint64_t wp, int64_t lp) { if (m == 0xf3) sets++; if (m == 0xf1) setc += 1 + 10 * (int)wp; return w_user32_CallWindowProcA(obtn, h, m, wp, lp); }
static void click(void *h) { w_user32_SendMessageA(h, 0x201, 1, 5 << 16 | 5); w_user32_SendMessageA(h, 0x202, 0, 5 << 16 | 5); }
static void controls(void) {
    void *top = mk("framed", 0x80000000, 400, 300, 0); reg("OverButton", over_button, "BUTTON");
    /* what a click does to a button is told to the class made over it */
    void *c = mk("OverButton", 0x50000003, 100, 20, top); click(c); chk(sets == 2 && setc == 11, "a check box sends itself BM_SETSTATE and BM_SETCHECK", setc);
    setc = 0; click(c); chk(setc == 1 && w_user32_SendMessageA(c, 0xf0, 0, 0) == 0, "and is unchecked by the next click", setc);
    void *a = mk("OverButton", 0x50020009, 100, 20, top), *b = mk("OverButton", 0x50000009, 100, 20, top); click(a); setc = 0; click(b);
    chk(setc == 12 && !w_user32_SendMessageA(a, 0xf0, 0, 0) && w_user32_SendMessageA(b, 0xf0, 0, 0) == 1, "one radio button of a group", setc);
    /* a trackbar says where its parts are */
    int32_t r[4], q[4]; void *t = mk("msctls_trackbar32", 0x50000001, 216, 20, top); w_user32_SendMessageA(t, 0x406, 0, 10 << 16); w_user32_SendMessageA(t, 0x405, 1, 5); memset(r, 0x55, 16); memset(q, 0x55, 16);
    w_user32_SendMessageA(t, 0x419, 0, (int64_t)r); w_user32_SendMessageA(t, 0x41a, 0, (int64_t)q); chk(r[0] == 101 && r[2] == 116 && r[1] >= 0 && r[3] <= 20, "TBM_GETTHUMBRECT", r[0]); chk(q[0] == 8 && q[2] == 208 && q[3] > q[1], "TBM_GETCHANNELRECT", q[2]);
    chk(w_user32_SendMessageA(t, 0x410, 0, 0) == 11, "TBM_GETNUMTICS", w_user32_SendMessageA(t, 0x410, 0, 0));
    /* a child's place is its parent's, read and put back */
    void *k = w_user32_CreateWindowExA(0, "lazykid", "", 0x50000000, 20, 30, 40, 50, top, 0, 0, 0); uint8_t wp[44] = {44}; w_user32_GetWindowPlacement(k, wp); memcpy(r, wp + 28, 16); chk(r[0] == 20 && r[1] == 30 && r[2] == 60 && r[3] == 80, "GetWindowPlacement of a child", r[0]);
    w_user32_SetWindowPlacement(k, wp); chk(W(k)->rx == 20 && W(k)->ry == 30, "put back where it was", W(k)->rx);
    /* the place in WM_VSCROLL is 16 bits, whatever is above */
    void *e = mk("OverEdit", 0x50000004, 120, 100, top); char s[400] = ""; for (int i = 0; i < 40; i++) strcat(s, "ligne\r\n"); w_user32_SetWindowTextA(e, s); w_user32_SendMessageA(e, 0x115, 0x7000030004, 0); chk(((edt *)W(e)->ctl)->topl == 3, "SB_THUMBPOSITION", ((edt *)W(e)->ctl)->topl);
    w_user32_SendMessageA(e, 0x115, 0x270004, 0); edt *x = W(e)->ctl; int32_t cr[4]; chk(x->topl == ecount(x) - crect(W(e), cr)[3] / lineh(W(e)), "the last page is full", x->topl);
    w_user32_DestroyWindow(top);
}
static char said[256];   /* what the two windows are told, as it comes */
static WINAPI64 int64_t told(void *h, uint32_t m, uint64_t wp, int64_t lp) {
    const char *t = m == 0x1c ? (wp ? "P" : "p") : m == 6 ? (wp & 0xffff ? "A" : "a") : m == 0x46 && W(h)->owner && ((uint32_t *)lp)[8] == 0x13 ? "z" : m == 0x201 ? "!" : 0;
    if (t) { strcat(said, t); if (m == 6 || m == 0x46) strcat(said, W(h)->owner ? "2" : "1"); } return w_user32_DefWindowProcA(h, m, wp, lp); }
static void pumpfor(int ms) { msg64 m; uint64_t t = nowms() + ms; while (nowms() < t) { while (w_user32_PeekMessageA(&m, 0, 0, 0, 1)) w_user32_DispatchMessageA(&m); usleep(5000); } }
static void activation(void) {
    reg("told", told, 0); void *a = mk("told", 0x80000000, 200, 100, 0); w_user32_ShowWindow(a, 5); pumpfor(200); said[0] = 0;
    void *b = mk("told", 0x80000000, 100, 50, a); w_user32_ShowWindow(b, 5); pumpfor(300); chk(!strcmp(said, "a1A2"), "another window of the program: no WM_ACTIVATEAPP, each told once", said[0]); if (strcmp(said, "a1A2")) printf("  %s\n", said);
    said[0] = 0; w_user32_ShowWindow(b, 5); w_user32_SetWindowPos(b, 0, 0, 0, 0, 0, 0x43); pumpfor(100); chk(!said[0], "shown again: nothing to say", said[0]);
    post(W(a), 0x201, 1, 5 << 16 | 5); pumpfor(100); chk(!strncmp(said, "a2z2A1!", 7), "a press: the owned window is left behind, then the press", said[0]); if (strncmp(said, "a2z2A1!", 7)) printf("  %s\n", said);
    said[0] = 0; w_user32_SetWindowPos(b, (void *)-1, 0, 0, 0, 0, 0x113); pumpfor(50); chk(!said[0], "SWP_NOACTIVATE", said[0]); w_user32_SetWindowPos(b, (void *)-1, 0, 0, 0, 0, 3); pumpfor(50); chk(!strcmp(said, "a1A2"), "put in front without it: active", said[0]);
    said[0] = 0; w_user32_ShowWindow(b, 0); pumpfor(100); chk(strstr(said, "A1") && !strchr(said, 'P'), "hidden: its owner is active again", said[0]);
    /* moves that wait are one move */
    for (int i = 1; i < 4; i++) { post(W(a), 0x200, 0, i); post(W(a), 0x8001, 0, 0); } msg64 m; int n = 0, l = 0; while (w_user32_PeekMessageA(&m, 0, 0, 0, 1)) if (m.m == 0x200 && m.h == a) { n++; l = (int)m.l; } chk(n == 1 && l == 3, "a mouse move takes the place of the one that waits", n);
    w_user32_DestroyWindow(a);
}
static void unseen(void) {   /* a window is see-through until it is drawn */
    void *h = mk("red", 0x80000000, 120, 90, 0); __block int o; w64win *w = W(h); w_user32_ShowWindow(h, 5); on_main(^{ o = w->win.opaque; }); chk(!o, "shown before it is drawn: see-through", o);
    w_user32_UpdateWindow(h); usleep(900000); on_main(^{ o = w->win.opaque; }); chk(o, "its picture comes though the program takes no message", o); w_user32_DestroyWindow(h);
}
static int drawn_;
static WINAPI64 int64_t counted(void *h, uint32_t m, uint64_t wp, int64_t lp) { if (m == 0xf) { uint8_t ps[72]; w_user32_BeginPaint(h, ps); w_user32_EndPaint(h, ps); drawn_++; return 0; } return w_user32_DefWindowProcA(h, m, wp, lp); }
static void *shownpic(void *h) { __block void *p; w64win *w = W(h); on_main(^{ p = (void *)[w->win.contentView.layer.contents retain]; }); return p; }   /* kept, so that the next one has another address */
static void repaints(void) {   /* a program that takes one message, then works for a while, as Chessmaster does */
    reg("counted", counted, 0); void *t = mk("red", 0x80000000, 200, 120, 0), *k[6]; for (int i = 0; i < 6; i++) k[i] = w_user32_CreateWindowExA(0, "counted", "", 0x50000000, 10 + 30 * i, 10, 20, 20, t, 0, 0, 0);
    w_user32_ShowWindow(t, 5); pumpfor(300); void *was = shownpic(t); msg64 m; int got = 0, first = 0; drawn_ = 0; w_user32_InvalidateRect(t, 0, 1);
    while (w_user32_PeekMessageA(&m, 0, 0, 0, 1)) { w_user32_DispatchMessageA(&m); if (m.m != 0xf) continue; if (!got++) { first = drawn_; usleep(400000); chk(was && shownpic(t) == was, "half a repaint does not take the place of a whole picture", 0); } }
    chk(first == 0 && drawn_ == 6 && got == 1, "the controls are painted together, one WM_PAINT taken", got); pumpfor(100); chk(shownpic(t) != was, "and then the new picture comes", 0);
    drawn_ = 0; w_user32_InvalidateRect(t, 0, 1); w_user32_PeekMessageA(&m, 0, 0, 0, 1); w_user32_DispatchMessageA(&m); w_user32_PeekMessageA(&m, 0, 0x100, 0x109, 1); chk(drawn_ == 0, "not when it asks for keys only", drawn_); pumpfor(50); chk(drawn_ == 6, "but at the next turn", drawn_);
    /* one with nothing else to paint is shown as it is drawn */
    for (int i = 0; i < 6; i++) w_user32_ShowWindow(k[i], 0); pumpfor(100); was = shownpic(t); w_user32_InvalidateRect(t, 0, 1); w_user32_PeekMessageA(&m, 0, 0, 0, 1); w_user32_DispatchMessageA(&m); usleep(300000); chk(shownpic(t) != was, "a window without waiting controls does not wait", 0); for (int i = 0; i < 6; i++) w_user32_ShowWindow(k[i], 5); pumpfor(100);
    /* a window that is disabled is not painted again, a control is */
    drawn_ = 0; w_user32_EnableWindow(t, 0); pumpfor(50); w_user32_EnableWindow(t, 1); pumpfor(50); chk(drawn_ == 0 && !W(t)->dirty, "EnableWindow of a window with controls", drawn_); w_user32_EnableWindow(k[0], 0); pumpfor(50); chk(drawn_ == 1, "of a control", drawn_); void *in = w_user32_CreateWindowExA(0, "counted", "", 0x50000000, 2, 2, 5, 5, k[1], 0, 0, 0); (void)in; pumpfor(50); drawn_ = 0; w_user32_EnableWindow(k[1], 0); pumpfor(50); chk(drawn_ == 1, "of a control with one in it", drawn_);
    w_user32_DestroyWindow(t);
}
static void pointer(void) {
    void *t = mk("framed", 0x80000000, 300, 200, 0), *s = w_user32_CreateWindowExA(0, "STATIC", "", 0x50000000, 10, 10, 200, 100, t, 0, 0, 0), *d = w_user32_CreateWindowExA(0, "lazykid", "", 0x50000000, 0, 0, 200, 60, s, 0, 0, 0), *e = w_user32_CreateWindowExA(0, "OverEdit", "", 0x50000004, 10, 10, 100, 40, d, 0, 0, 0); int x, y;
    wo(W(e), &x, &y); chk(kidat(W(t), x + 5, y + 5) == W(e), "a control in a STATIC gets the mouse", 0); wo(W(s), &x, &y); chk(kidat(W(t), x + 150, y + 90) == W(t), "the STATIC itself does not", 0); chk(kidat(W(t), x + 150, y + 20) == W(d), "a window in it does", 0);
    /* a release at a new place */
    w_user32_ShowWindow(t, 5); pumpfor(100); msg64 m; char got[16] = ""; g_mx = 40; g_my = 150; mouse(W(t), 0x200, 0, 0, 0, 0); mouse(W(t), 0x201, 1, 1, 0, 0); g_my = 165; mouse(W(t), 0x202, 1, 0, 0, 0);
    while (w_user32_PeekMessageA(&m, 0, 0, 0, 1)) if (m.m >= 0x200 && m.m <= 0x202) strcat(got, m.m == 0x200 ? "m" : m.m == 0x201 ? "d" : "u"); chk(!strcmp(got, "mdmu"), "a move comes before a button at a place not told yet", got[2]); w_user32_DestroyWindow(t);
}
/* Control-Command-F for a program that runs in a window with a title bar of its own */
static int bigtop = 32, sizes, fkeys, lastw, lasth;
static WINAPI64 int64_t sized_(void *h, uint32_t m, uint64_t wp, int64_t lp) {
    if (m == 0x83) { int32_t *r = (int32_t *)lp; r[0] += 4; r[1] += bigtop; r[2] -= 4; r[3] -= 4; return 0; } if (m == 0x84) return (int16_t)(lp >> 16) - W(h)->ry < 32 ? 2 : 1;
    if (m == 5) { sizes++; lastw = (uint16_t)lp; lasth = (uint16_t)(lp >> 16); } if (m == 0x100 && wp == 'F') fkeys++; return w_user32_DefWindowProcA(h, m, wp, lp); }
static void shortcut(void *h) { w64win *w = W(h); on_main(^{ for (int d = 1; d >= 0; d--) [NSApp postEvent:[NSEvent keyEventWithType:d ? NSEventTypeKeyDown : NSEventTypeKeyUp location:NSZeroPoint modifierFlags:NSEventModifierFlagCommand | NSEventModifierFlagControl timestamp:0 windowNumber:w->win.windowNumber context:nil characters:@"\x06" charactersIgnoringModifiers:@"f" isARepeat:NO keyCode:3] atStart:NO]; }); pumpfor(250); }
static int hidden_(void) { __block int o; on_main(^{ o = NSApp.presentationOptions != 0; }); return o; }
static int at(void *h, int x, int y, int cx, int cy) { w64win *w = W(h); NSRect r = content(h); double H = w64_screen().height; return w->rx == x && w->ry == y && w->rw == cx && w->rh == cy && r.origin.x == x && r.origin.y == H - y - cy && r.size.width == cx && r.size.height == cy; }
static void fills(void) {
    NSUserDefaults *u = [NSUserDefaults standardUserDefaults]; [u removeObjectForKey:@"DAISYFormerPlace"]; reg("sized", sized_, 0); int sw = w64_screen().width, sh = w64_screen().height; const uint32_t st = 0x20f0000;
    void *t = mk("sized", st, 408, 336, 0), *k = w_user32_CreateWindowExA(0, "plain", "", 0x50000000, 0, 0, 20, 20, t, 0, 0, 0); w_user32_ShowWindow(t, 5);
    void *l = w_user32_CreateWindowExA(0, "framed", "", 0x80000000, 110, 240, 60, 50, t, 0, 0, 0), *r = w_user32_CreateWindowExA(0, "framed", "", 0x80000000, 438, 470, 60, 50, t, 0, 0, 0), *c = w_user32_CreateWindowExA(0, "framed", "", 0x80000000, 254, 343, 100, 50, t, 0, 0, 0); w_user32_ShowWindow(l, 4); w_user32_ShowWindow(r, 4); w_user32_ShowWindow(c, 4); pumpfor(200);
    sizes = 0; shortcut(l); w64win *w = W(t); int x = w->rx, y = w->ry, cx = w->rw, cy = w->rh;   /* the client area is 400 x 300 */
    chk(sizes == 1 && (cx == sw || cy == sh) && cx <= sw && cy <= sh && lastw == cx - 8 && lasth == cy - 36, "the main window fills the screen, its WM_SIZE comes once", sizes); chk(abs(lastw * 3 - lasth * 4) < 5, "in proportion", lastw); chk(abs(2 * x + cx - sw) < 2 && abs(2 * y + cy - sh) < 2 && at(t, x, y, cx, cy), "in the middle", x); chk(hidden_(), "the menu bar and the Dock are away", 0);
    chk(at(l, x + 10, y + 40, 60, 50) && at(r, x + cx - 70, y + cy - 66, 60, 50), "panels stay at their edges", W(r)->rx); chk(abs(2 * W(c)->rx + 100 - 2 * x - cx) < 3, "one in the middle stays there", W(c)->rx);
    int32_t was[2] = {g_tcur[0], g_tcur[1]}; g_tcur_on = 1; g_lbtn = 1; dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC / 5), dispatch_get_main_queue(), ^{ g_lbtn = 0; }); w_user32_SendMessageA(t, 0xa1, 2, 0); g_lbtn = 0; g_tcur_on = 0; memcpy(g_tcur, was, 8); chk(at(t, x, y, cx, cy), "its title bar does not move it", w->rx);
    w_user32_EnableWindow(t, 0); shortcut(l); chk(at(t, x, y, cx, cy), "nothing under a dialog", w->rw); w_user32_EnableWindow(t, 1);
    shortcut(t); chk(at(t, 100, 200, 408, 336) && at(l, 110, 240, 60, 50) && at(r, 438, 470, 60, 50) && at(c, 254, 343, 100, 50), "again: each at its former place", w->rx); chk(!hidden_(), "and the menu bar is back", 0);
    /* the button the program draws: SC_MAXIMIZE, then SC_RESTORE because IsZoomed says so */
    chk(!w_user32_IsZoomed(t), "a window: not maximized", 0); w_user32_SendMessageA(t, 0x112, 0xf030, 0); pumpfor(250); chk(at(t, x, y, cx, cy) && hidden_() && w_user32_IsZoomed(t), "SC_MAXIMIZE: it fills the screen, and is maximized", w->rw); w_user32_SendMessageA(t, 0x112, 0xf030, 0); pumpfor(100); chk(at(t, x, y, cx, cy), "a second one changes nothing", w->rw);
    w_user32_SendMessageA(t, 0x112, 0xf120, 0); pumpfor(250); chk(at(t, 100, 200, 408, 336) && at(r, 438, 470, 60, 50) && !hidden_() && !w_user32_IsZoomed(t), "SC_RESTORE: its former place", w->rx); w_user32_SendMessageA(t, 0x112, 0xf120, 0); pumpfor(100); chk(at(t, 100, 200, 408, 336), "a second one changes nothing either", w->rx);
    /* the program gives its window another place, then asks for the one it had */
    shortcut(t); w_user32_SetWindowPos(t, 0, 300, 250, 200, 180, 4); pumpfor(100); chk(at(t, 300, 250, 200, 180) && !hidden_(), "placed by the program: a window again", w->rx); w_user32_SetWindowPos(t, 0, x, y, cx, cy, 4); pumpfor(100); chk(hidden_() && at(t, x, y, cx, cy), "put back by it: it fills the screen", w->rw);
    shortcut(t); chk(at(t, 100, 200, 408, 336) && !hidden_(), "and its former place is known", w->rw); shortcut(t); w_user32_ShowWindow(t, 0); pumpfor(50); chk(!hidden_(), "hidden: the menu bar is back", 0); w_user32_ShowWindow(t, 5); pumpfor(50); chk(hidden_(), "shown", 0); w_user32_DestroyWindow(t); pumpfor(50); chk(!hidden_(), "destroyed", 0);
    /* not for these */
    bigtop = 0; t = mk("sized", st, 408, 336, 0); w_user32_CreateWindowExA(0, "plain", "", 0x50000000, 0, 0, 20, 20, t, 0, 0, 0); w_user32_ShowWindow(t, 5); pumpfor(150); fkeys = 0; shortcut(t); chk(at(t, 100, 200, 408, 336) && !fkeys, "no title bar at the moment: nothing", fkeys); w_user32_SendMessageA(t, 0x112, 0xf030, 0); pumpfor(100); chk(at(t, 100, 200, 408, 336) && !w_user32_IsZoomed(t), "nor by SC_MAXIMIZE", 0); w_user32_DestroyWindow(t); bigtop = 32;
    uint32_t no[3] = {0xcf0000, 0x20b0000, 0x20e0000}; const char *cl[3] = {"plain", "sized", "sized"}, *why[3] = {"a window with the Mac's title bar", "one that has one size", "one that cannot be maximized"};
    for (int i = 0; i < 3; i++) { t = mk(cl[i], no[i], 408, 336, 0); k = w_user32_CreateWindowExA(0, "sized", "", 0x50000000, 0, 0, 20, 20, t, 0, 0, 0); w_user32_ShowWindow(t, 5); w_user32_SetFocus(k); pumpfor(150); NSRect b = content(t); fkeys = 0; shortcut(t); chk(NSEqualRects(b, content(t)) && !hidden_() && fkeys == 1, why[i], fkeys); w_user32_DestroyWindow(t); }
    [u removeObjectForKey:@"DAISYFormerPlace"];
}
static void *run(void *a) { @autoreleasepool {
    uint8_t c[80]; w_user32_GetClassInfoA(0, (void *)"EDIT", c); oedit = P64(c, 8); w_user32_GetClassInfoA(0, (void *)"BUTTON", c); obtn = P64(c, 8);
    reg("OverEdit", over_edit, "EDIT"); reg("OverList", 0, "LISTBOX"); reg("framed", framed, 0); reg("red", red, 0); reg("lazykid", lazykid, 0); reg("plain", (void *)w_user32_DefWindowProcA, 0);
    text(); pixels(); frames(); erase(); mousehooks(); messages(); controls(); activation(); unseen(); repaints(); pointer(); fills(); printf("gui32: %d checks, %d failed\n", checks, failed); fflush(stdout); _exit(failed != 0); } return 0; }
int main(void) { [NSApplication sharedApplication]; pthread_t t; pthread_create(&t, 0, run, 0); for (;;) events_until(0.05); }
