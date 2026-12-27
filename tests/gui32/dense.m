/* Text at a Retina screen's density (w64/draw.h, the twins of bitmaps), on this Mac with no Windows program and no window.
   dense.sh runs it twice, with DAISY_DENSE=1 and 0: what a program can read must be the same, bit for bit. */
#import <Cocoa/Cocoa.h>
#import <CoreText/CoreText.h>
#import <QuartzCore/QuartzCore.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#define DAISY_W32 1
#include "../../w64/font.m"
static NSView *g_v; NSView *w64_view(void *w) { return w ? g_v : nil; } void *w64_top(void *w) { return w; } void w64_client_size(void *w, int *a, int *b) { *a = 200; *b = 100; } void w64_caret_box(void *w, int32_t *r) {}
int w64_plugin_mode; void *w64_plug_root; uint32_t *w64_plug_fb; volatile uint32_t *w64_plug_seq;
static int checks, failed; static uint64_t H = 0xcbf29ce484222325ull;
static void chk(int c, const char *what, long got) { checks++; if (!c) { failed++; printf("FAIL %s (%ld)\n", what, got); } }
static gdc *mem(gobj *b) { gdc *d = w_gdi32_CreateCompatibleDC(0); w_gdi32_SelectObject(d, b); return d; }
static gobj *dibs(int w, int h, int bpp, void **bits) { uint32_t bi[10] = {40, w, h, 1 | bpp << 16}; return w_gdi32_CreateDIBSection(0, (void *)bi, 0, bits, 0, 0); }
static void hash(gdc *d) { for (int y = 0; y < abs(d->bmp->h); y++) for (int x = 0; x < d->bmp->w; x++) H = (H ^ w_gdi32_GetPixel(d, x, y)) * 0x100000001b3ull; }   /* as the program reads it */
static int twins(const gobj *b) { int n = 0; for (int y = 0; y < abs(b->h); y++) for (int x = 0; x < b->w; x++) n += hi_ok(b, x, y, pix(b, x, y)); return n; }
static int fine(const gobj *b) { int n = 0; for (int y = 0; y < abs(b->h); y++) for (int x = 0; x < b->w; x++) { uint32_t v = pix(b, x, y), q[4]; if (!hi_ok(b, x, y, v)) continue; hi_get(b, x, y, v, q); n += (q[0] & 0xffffff) != (q[1] & 0xffffff) || (q[0] & 0xffffff) != (q[2] & 0xffffff); } return n; }   /* pixels with detail finer than they are */
static int coloured(const gobj *b, uint32_t c) { int n = 0; for (int y = 0; y < abs(b->h); y++) for (int x = 0; x < b->w; x++) { uint32_t v = pix(b, x, y), q[4]; hi_get(b, x, y, v, q); for (int k = 0; k < 4; k++) n += (q[k] & 0xffffff) == c; } return n; }
static void fill(gdc *d, int x, int y, int w, int h, uint32_t c) { gobj *b = w64_brush(c); w64_rop_fill(d, x, y, w, h, b, 0xf00021); w_gdi32_DeleteObject(b); }
int main(void) { @autoreleasepool {
    int on = w64_dense(); chk(on == atoi(getenv("DAISY_DENSE")), "DAISY_DENSE is obeyed", on);
    /* text in a 32-bit bitmap */
    gobj *a = w_gdi32_CreateBitmap(200, 100, 1, 32, 0); gdc *da = mem(a); fill(da, 0, 0, 200, 100, 0xffffff); da->bkmode = 1; da->text = 0x000080;
    w_gdi32_TextOutA(da, 10, 10, "Entraineur 0123", 15); hash(da); int t = twins(a), f = fine(a); chk(on ? t > 200 && f > 100 : !a->hi, "text has a twin with finer detail", f);
    if (on) { double err = 0; for (int y = 0; y < 100; y++) for (int x = 0; x < 200; x++) { uint32_t v = pix(a, x, y), q[4]; if (!hi_ok(a, x, y, v)) continue; hi_get(a, x, y, v, q); err += abs((int)((q[0] & 255) + (q[1] & 255) + (q[2] & 255) + (q[3] & 255)) / 4 - (int)(v & 255)); } chk(err / t < 24, "which is the same picture", err / t); }
    w_gdi32_Ellipse(da, 20, 40, 60, 70); hash(da); chk(!on || fine(a) > f + 20, "shapes too", fine(a)); t = twins(a);
    /* copies: to a 24-bit picture, scrolled over itself, and out of it with a colour left out */
    void *bits; gobj *b = dibs(200, 100, 24, &bits); gdc *db = mem(b); w_gdi32_BitBlt(db, 0, 0, 200, 100, da, 0, 0, 0xcc0020); hash(db); chk(!on || twins(b) == t, "a copy takes the twin along", twins(b));
    w_gdi32_BitBlt(da, 0, 5, 200, 90, da, 0, 0, 0xcc0020); hash(da); chk(!on || twins(a) > t / 2, "so does a scroll", twins(a)); w_gdi32_PatBlt(db, 0, 0, 200, 100, 0x550009); hash(db); chk(!on || (twins(b) == t && fine(b) > 100), "inverted, it stays", twins(b));
    gobj *m = dibs(200, 40, 24, &bits); gdc *dm = mem(m); fill(dm, 0, 0, 200, 40, 0xff00ff); dm->bkmode = 1; dm->text = 0x00ffff; w_gdi32_TextOutA(dm, 5, 5, "Partie en cours", 15); hash(dm); int pink = 0; for (int y = 0; y < 40; y++) for (int x = 0; x < 200; x++) { uint32_t v = pix(m, x, y), q[4]; hi_get(m, x, y, v, q); for (int k = 0; k < 4; k++) pink += (q[k] & 0xffffff) != 0xff00ff && (q[k] & 0xffffff) != 0xffff00; } chk(!pink, "on magenta, the ink or nothing", pink);
    gobj *c = w_gdi32_CreateBitmap(200, 40, 1, 32, 0); gdc *dc = mem(c); fill(dc, 0, 0, 200, 40, 0x336699); w_msimg32_TransparentBlt(dc, 0, 0, 200, 40, dm, 0, 0, 200, 40, 0xff00ff); hash(dc); chk(!coloured(c, 0xff00ff), "no magenta comes with it", coloured(c, 0xff00ff)); chk(!on || fine(c) > 100, "the letters keep their detail", fine(c));
    w_msimg32_AlphaBlend(dc, 0, 0, 200, 40, da, 0, 10, 200, 40, 0x800000); hash(dc); chk(!on || fine(c) > 100, "blended", fine(c));
    /* a label written on magenta, put over a button by the program's own loop and shown with StretchDIBits */
    gobj *lb = dibs(120, 24, 24, &bits); gdc *dl = mem(lb); fill(dl, 0, 0, 120, 24, 0xff00ff); dl->bkmode = 1; dl->text = 0x0b1391; w_gdi32_TextOutA(dl, 4, 4, "Annuler", 7); hash(dl);
    static uint8_t pic[160 * 40 * 3]; for (int y = 0; y < 40; y++) for (int x = 0; x < 160; x++) { uint32_t v = 0xf0b040 + (y > 20 ? 0x000808 : 0); if (x >= 20 && x < 140 && y >= 8 && y < 32) { uint32_t l = pix(lb, x - 20, y - 8) & 0xffffff; if (l != 0xff00ff) v = l; } uint8_t *p = pic + ((39 - y) * 160 + x) * 3; p[0] = v; p[1] = v >> 8; p[2] = v >> 16; }
    gobj *sc = w_gdi32_CreateBitmap(200, 60, 1, 32, 0); gdc *ds = mem(sc); uint32_t pi[10] = {40, 160, 40, 1 | 24 << 16}; w_gdi32_StretchDIBits(ds, 10, 10, 160, 40, 0, 0, 160, 40, pic, (void *)pi, 0, 0xcc0020); hash(ds); chk(on ? fine(sc) > 60 : !sc->hi, "a label the program copied itself is sharp", fine(sc)); chk(!coloured(sc, 0xff00ff), "without magenta", 0);
    if (on) { double err = 0; int n = 0, off = 0; for (int y = 0; y < 60; y++) for (int x = 0; x < 200; x++) { uint32_t v = pix(sc, x, y), q[4]; if (!hi_ok(sc, x, y, v)) continue; hi_get(sc, x, y, v, q); n++; int k = ((q[0] >> 8 & 255) + (q[1] >> 8 & 255) + (q[2] >> 8 & 255) + (q[3] >> 8 & 255)) / 4; off += (v & 0xffffff) == 0x91130b ? k > 0xb0 : k < 0x20; } chk(n > 60 && off < n / 10, "and where it was", off); }
    pic[(39 - 14) * 160 * 3 + 60 * 3] ^= 0x55; int k0 = 0; for (int x = 24; x < 80 && !k0; x++) { uint8_t *p = pic + ((39 - 18) * 160 + x) * 3; if (p[0] == 0x0b) { p[0] = 0x77; k0 = 1; } } gobj *s2 = w_gdi32_CreateBitmap(200, 60, 1, 32, 0); gdc *d2 = mem(s2); w_gdi32_StretchDIBits(d2, 10, 10, 160, 40, 0, 0, 160, 40, pic, (void *)pi, 0, 0xcc0020); hash(d2); chk(!s2->hi, "a picture that holds almost that text is left alone", k0);
    /* what the program writes itself shows as it is; what is erased is gone */
    memset(b->bits, 0x40, (size_t)b->stride * 100); hash(db); chk(coloured(b, 0x404040) == 80000, "bits the program wrote are what shows", coloured(b, 0x404040));
    fill(da, 0, 0, 200, 100, 0xffffff); hash(da); chk(coloured(a, 0xffffff) == 80000 && !twins(a), "erased, nothing is left", twins(a));
    w_gdi32_TextOutA(da, 10, 10, "Mike", 4); w_gdi32_StretchBlt(da, 0, 50, 100, 25, da, 0, 0, 50, 12, 0xcc0020); hash(da); w_gdi32_SetPixel(da, 12, 14, 0xff00); hash(da); { uint32_t v = pix(a, 12, 14), q[4]; hi_get(a, 12, 14, v, q); chk((q[0] & 0xffffff) == 0xff00 && (q[3] & 0xffffff) == 0xff00, "a single pixel set is that colour", q[0]); }
    uint32_t got[200]; uint32_t bi[10] = {40, 200, (uint32_t)-100, 1 | 32 << 16}; w_gdi32_GetDIBits(0, a, 0, 1, (void *)got, (void *)bi, 0); for (int i = 0; i < 200; i++) H = (H ^ got[i]) * 0x100000001b3ull;
    /* a window: shown at twice the size, and only when it has a twin */
    g_v = [[NSView alloc] initWithFrame:NSMakeRect(0, 0, 200, 100)]; g_v.wantsLayer = YES; void *win = &g_v; gdc *w = w64_dc(win, 0, 0, 0); fill(w, 0, 0, 200, 100, 0x4060a0); fill(w, 100, 0, 1, 100, 0xffffff); w64_surface_show(win); CGImageRef im = (__bridge CGImageRef)g_v.layer.contents; chk(im && CGImageGetWidth(im) == 200 && g_v.layer.contentsScale == 1, "a window without text: as before", im ? CGImageGetWidth(im) : 0);
    w->bkmode = 1; w_gdi32_TextOutA(w, 10, 10, "Fichier", 7); w64_surface_show(win); im = (__bridge CGImageRef)g_v.layer.contents; chk(CGImageGetWidth(im) == (on ? 400 : 200) && g_v.layer.contentsScale == 1 + on, "with text: at the screen's density", CGImageGetWidth(im));
    if (on) { CFDataRef d = CGDataProviderCopyData(CGImageGetDataProvider(im)); const uint32_t *p = (const void *)CFDataGetBytePtr(d); chk((p[150 * 400 + 40] & 0xffffff) == 0xa06040, "the rest is its colour", p[150 * 400 + 40] & 0xffffff); int dark = 0; for (int y = 20; y < 50; y++) for (int x = 20; x < 100; x++) dark += (p[y * 400 + x] & 0xffffff) == 0; chk(dark > 40, "the letters are there", dark); CFRelease(d); }
    /* pictures in it: a drawing of three colours, and one with a grain as a photograph has */
    for (int y = 0; y < 40; y++) for (int x = 0; x < 40; x++) { w_gdi32_SetPixelV(w, 110 + x, 50 + y, x > y + 1 ? 0x0000ff : x > y - 2 ? 0xffffff : 0); w_gdi32_SetPixelV(w, 155 + x, 50 + y, 0x010101 * ((x * 37 + y * 91) % 200)); }
    if (on) { w64_surface_show(win); im = (__bridge CGImageRef)g_v.layer.contents; CFDataRef d = CGDataProviderCopyData(CGImageGetDataProvider(im)); const uint32_t *p = (const void *)CFDataGetBytePtr(d); int odd = 0, soft = 0, pure = 0, grain = 0;
        #define AT(x, y) (p[(y) * 400 + (x)] & 0xffffff)
        for (int y = 104; y < 176; y++) for (int x = 224; x < 296; x++) { uint32_t v = AT(x, y), r = v >> 16, g = v >> 8 & 255, b = v & 255; odd += g != b || r < g; if (v == 0 || v == 0xffffff || v == 0xff0000) pure++; else soft++; } chk(!odd && soft > 40 && pure > 4600, "an icon: its colours, with smooth outlines", soft);
        for (int y = 104; y < 176; y++) for (int x = 314; x < 386; x++) grain += AT(x, y) != (pix(&(gobj){.w = 200, .h = -100, .bpp = 32, .stride = 800, .bits = (uint8_t *)g_srf[0].px}, x / 2, y / 2) & 0xffffff); chk(grain > 4000, "a photograph is smoothed", grain); CFRelease(d);
        int W = 1280, Hh = 1000; uint32_t *big = calloc(W * Hh, 4), *tw = hi_new(W, Hh); for (int i = 0; i < W * Hh; i++) big[i] = (i % 7 == 0) * 0xffffff; uint64_t t0 = clock_gettime_nsec_np(CLOCK_UPTIME_RAW); CGImageRef bi2 = srf_image(big, tw, W, Hh); fprintf(stderr, "a window of 1280 x 1000 full of drawings: %.0f ms\n", (clock_gettime_nsec_np(CLOCK_UPTIME_RAW) - t0) / 1e6); CGImageRelease(bi2); }
    for (int y = 0; y < 100; y++) for (int x = 0; x < 200; x++) H = (H ^ w_gdi32_GetPixel(w, x, y)) * 0x100000001b3ull;
    w_gdi32_DeleteObject(m); printf("read %016llx\n", H); fprintf(stderr, "dense: %d checks, %d failed\n", checks, failed); return failed != 0; } }
