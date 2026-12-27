/* Antialiasing (multisampling) in the Direct3D 9 runtime, checked on this Mac with no Windows program: the runtime's own
   sources, built as for a 64-bit program, are called method by method, with a layer that is on no screen.
   sh tests/d3d9/msaa.sh   prints "msaa: N checks, 0 failed" */
#import <Cocoa/Cocoa.h>
#import <Metal/Metal.h>
#import <QuartzCore/QuartzCore.h>
#include <mach-o/getsect.h>
#include <mach-o/ldsyms.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include "d9compat.h"
/* ---- what w64/d9glue.m gives the shared code, without windows ---- */
uint64_t d9_lobase; static uint32_t lop = 0x10000;
void *lo_alloc(uint32_t n, int z) {
    if (!d9_lobase) { uint8_t *r = mmap(0, 2ull << 32, PROT_NONE, MAP_ANON | MAP_PRIVATE, -1, 0); d9_lobase = ((uint64_t)r + 0xffffffffull) & ~0xffffffffull; mprotect((void *)(d9_lobase + 0x10000), 64 << 20, PROT_READ | PROT_WRITE); }
    void *p = (void *)(d9_lobase + lop); lop += (n + 15) & ~15u; return p; }
uint32_t d9_lo32(const void *p) { if (p && (uint64_t)p - d9_lobase >= 0x100000000ull) abort(); return (uint32_t)(uint64_t)p; }
gp pages_alloc(uint32_t n) { return (gp)mmap(0, n, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE, -1, 0); }
void pages_free(gp a, uint32_t n) { munmap((void *)a, n); }
static pe2_fn find(const char *dll, const char *m) { unsigned long n; const d9_body *r = (void *)getsectiondata((void *)&_mh_execute_header, "__DATA", "d9body", &n);
    for (unsigned long i = 0; i < n / sizeof *r; i++) if (!strcmp(r[i].dll, dll) && !strcmp(r[i].name, m)) return r[i].fn; return 0; }
uint32_t com_vtable(const char *f, const char *const *m, uint32_t n) { char d[96]; snprintf(d, 96, "%s.dll", f); uint64_t *v = lo_alloc(8 * n, 1); for (uint32_t i = 0; i < n; i++) v[i] = (uint64_t)find(d, m[i]); return d9_lo32(v); }
void *com_new(uint32_t v, uint32_t n) { uint32_t *o = lo_alloc(n + 24, 1); o[0] = v; o[CO_REF] = 1; o[1] = (uint32_t)(d9_p(v) >> 32); return o; }
CAMetalLayer *pe2_window_layer(gp h) { return [CAMetalLayer layer]; }
void pe2_window_size(gp h, int *w, int *hh) { *w = *hh = 128; }
void pe2_set_mode(gp h, int w, int hh) {} void pe2_pump_events(void) {} void pe2_autoclick_frame(uint64_t f) {}
int d9_callback4(gp f, gp a, gp b, gp c, gp d) { return 0; }
/* ---- the program ---- */
#define N 128
#define CALL(i, m, ...) ({ static pe2_fn f_; if (!f_ && !(f_ = find(i ".dll", m))) { printf("no %s %s\n", i, m); exit(1); } uint64_t a_[] = {__VA_ARGS__}; (uint32_t)f_(a_); })
#define DEV(m, ...) CALL("IDirect3DDevice9", m, dev, ##__VA_ARGS__)
#define PV(x) (uint64_t)(uintptr_t)(x)
static uint64_t d3, dev, sys; static int checks, failed; static uint32_t px[N * N];
static void check(const char *n, int ok, uint32_t got) { checks++; failed += !ok; printf("%s %s (%#x)\n", ok ? "ok  " : "FAIL", n, got); }
static uint32_t f2u(float f) { uint32_t u; memcpy(&u, &f, 4); return u; }
static void grab(uint64_t s) { struct { int32_t pitch, pad; uint64_t p; } l; DEV("GetRenderTargetData", s, sys); CALL("D3DSurface", "LockRect", sys, PV(&l), 0, 16);
    for (int y = 0; y < N; y++) for (int x = 0; x < N; x++) px[y * N + x] = *(uint32_t *)(l.p + y * l.pitch + 4 * x) & 0xffffff; CALL("D3DSurface", "UnlockRect", sys); }
static int mixed(uint32_t a, uint32_t b) { int n = 0; for (int i = 0; i < N * N; i++) n += px[i] != a && px[i] != b; return n; }   /* pixels that are neither colour: a smoothed edge */
static void tri(uint32_t c, float z, float x0) { struct { float x, y, z, w; uint32_t c; } v[3] = {{x0 + 7, 4, z, 1, c}, {x0 + 60, 120, z, 1, c}, {x0, 120, z, 1, c}}; DEV("DrawPrimitiveUP", 4, 1, PV(v), 20); }
static void clear(uint32_t fl, uint32_t c) { DEV("Clear", 0, 0, fl, c, f2u(1), 0); }
static void present_params(uint32_t *p, uint32_t ms) { memset(p, 0, 64); p[0] = p[1] = N; p[2] = 22; p[3] = 1; p[4] = ms; p[6] = 1; *(uint64_t *)(p + 8) = 1; p[10] = 1; p[11] = 1; p[12] = 75; p[15] = 0x80000000u; }
static uint64_t hash(void) { uint64_t h = 0xcbf29ce484222325ull; for (int i = 0; i < N * N; i++) h = (h ^ px[i]) * 0x100000001b3ull; return h; }
static void states(void) { DEV("SetRenderState", 137, 0); DEV("SetRenderState", 22, 1); DEV("SetFVF", 0x44); }
int main(int argc, char **argv) { @autoreleasepool {
    setvbuf(stdout, 0, _IONBF, 0);
    int off = argc > 1 && !strcmp(argv[1], "off"); uint32_t want = argc > 1 && !strcmp(argv[1], "none") ? 0 : 4;   /* off: with PE2_NO_MSAA; none: the program asks for none */
    d3 = find("d3d9.dll", "Direct3DCreate9")((uint64_t[]){32}); uint32_t q = 9;
    #define CAN(f, t) CALL("IDirect3D9", "CheckDeviceMultiSampleType", d3, 0, 1, f, 1, t, PV(&q))
    if (want) {
        check("4 samples are offered, unless turned off", (CAN(21, 4) == 0) == !off, q); check("for depth too", (CAN(75, 4) == 0) == !off, q);
        check("3 samples, which no Mac has, are not", CAN(21, 3) != 0, q); check("nor 32-bit float colours", CAN(116, 4) != 0, q); check("no antialiasing always is", CAN(21, 0) == 0 && q == 1, q);
    }
    uint32_t pp[16]; present_params(pp, want); uint32_t r = CALL("IDirect3D9", "CreateDevice", d3, 0, 1, 1, 0x40, PV(pp), PV(&dev)); if (r || !dev) { printf("FAIL no device\n"); return 1; }
    uint64_t bb, tex, ts, ds; DEV("GetRenderTarget", 0, PV(&bb)); DEV("GetDepthStencilSurface", PV(&ds)); DEV("CreateOffscreenPlainSurface", N, N, 21, 2, PV(&sys), 0);
    DEV("CreateTexture", N, N, 1, 1, 21, 0, PV(&tex), 0); CALL("D3DTexture", "GetSurfaceLevel", tex, 0, PV(&ts)); states();
    int aa = want && !off;
    if (argc > 1 && (!strcmp(argv[1], "target") || !strcmp(argv[1], "plain"))) {   /* PE2_AA_TARGETS=36:4, or not set: a shadow map the program asked no samples for, with its plain depth buffer */
        int on = argv[1][0] == 't'; uint64_t t5, s5, d5; DEV("CreateTexture", 512, 512, 1, 1, 36, 0, PV(&t5), 0); CALL("D3DTexture", "GetSurfaceLevel", t5, 0, PV(&s5)); DEV("CreateDepthStencilSurface", 512, 512, 80, 0, 0, 1, PV(&d5), 0);
        for (int round = 0; round < 2; round++) {   /* the second time as the next frame: drawn again after it was read */
            DEV("SetRenderTarget", 0, s5); DEV("SetDepthStencilSurface", d5); states(); clear(3, 0); tri(0xffffffff, .5, 10); tri(0xff808080, .8, 25);
            DEV("SetRenderTarget", 0, ts); DEV("SetDepthStencilSurface", 0); clear(1, 0xff0000); DEV("SetTexture", 0, t5); struct { float x, y, z, w; uint32_t c; float u, v; } q5[4] = {{-.5, -.5, 0, 1, ~0u, 0, 0}, {N - .5, -.5, 0, 1, ~0u, .25, 0}, {-.5, N - .5, 0, 1, ~0u, 0, .25}, {N - .5, N - .5, 0, 1, ~0u, .25, .25}};
            DEV("SetFVF", 0x144); DEV("DrawPrimitiveUP", 5, 2, PV(q5), 28); DEV("SetTexture", 0, 0); grab(ts); int n = 0; for (int i = 0; i < N * N; i++) n += px[i] != 0 && px[i] != 0xffffff && px[i] != 0x808080;
            check(on ? "a shadow map is smoothed on request" : "and not without it", on ? n > 100 : n == 0, n); check("what is nearer hides what is behind in it", px[100 * N + 40] == 0xffffff && px[116 * N + 80] == 0x808080, px[100 * N + 40]);
        }
        /* drawn over without a clear, as a blur is: the last picture is what is read, and the next frame's map after it */
        DEV("SetRenderTarget", 0, s5); states(); struct { float x, y, z, w; uint32_t c; } o5[4] = {{0, 0, 0, 1, 0xff00ff00}, {512, 0, 0, 1, 0xff00ff00}, {0, 512, 0, 1, 0xff00ff00}, {512, 512, 0, 1, 0xff00ff00}}; DEV("DrawPrimitiveUP", 5, 2, PV(o5), 20);
        #define SHOW() do { DEV("SetRenderTarget", 0, ts); DEV("SetDepthStencilSurface", 0); clear(1, 0xff0000); DEV("SetTexture", 0, t5); DEV("SetFVF", 0x144); DEV("DrawPrimitiveUP", 5, 2, PV(q6), 28); DEV("SetTexture", 0, 0); grab(ts); } while (0)
        struct { float x, y, z, w; uint32_t c; float u, v; } q6[4] = {{-.5, -.5, 0, 1, ~0u, 0, 0}, {N - .5, -.5, 0, 1, ~0u, .25, 0}, {-.5, N - .5, 0, 1, ~0u, 0, .25}, {N - .5, N - .5, 0, 1, ~0u, .25, .25}};
        SHOW(); check("a picture drawn over a shadow map is what is read", px[64 * N + 64] == 0x00ff00 && !mixed(0x00ff00, 0x00ff00), px[64 * N + 64]);
        DEV("SetRenderTarget", 0, s5); DEV("SetDepthStencilSurface", d5); states(); clear(3, 0); tri(0xffffffff, .5, 10); SHOW(); check("then the next frame's map", px[100 * N + 30] == 0xffffff && px[2] == 0, px[100 * N + 30]);
        /* a blur that leaves the edge of the map alone: there it is as the map was cleared, which is what lies outside the light */
        uint64_t t6, s6; DEV("CreateTexture", 512, 512, 1, 1, 36, 0, PV(&t6), 0); CALL("D3DTexture", "GetSurfaceLevel", t6, 0, PV(&s6)); struct { float x, y, z, w; uint32_t c; } i5[4] = {{8, 8, 0, 1, 0xff00ff00}, {504, 8, 0, 1, 0xff00ff00}, {8, 504, 0, 1, 0xff00ff00}, {504, 504, 0, 1, 0xff00ff00}};
        DEV("SetRenderTarget", 0, s5); DEV("SetDepthStencilSurface", d5); states(); clear(3, 0x0000ff); tri(0xffffffff, .5, 10); DEV("SetRenderTarget", 0, s6); DEV("SetDepthStencilSurface", 0); DEV("DrawPrimitiveUP", 5, 2, PV(i5), 20);
        DEV("SetRenderTarget", 0, s5); states(); DEV("DrawPrimitiveUP", 5, 2, PV(i5), 20); SHOW(); check("the edge a blur leaves alone is as it was cleared", px[2 * N + 2] == 0x0000ff && px[64 * N + 64] == 0x00ff00, px[2 * N + 2]);
        uint64_t was = t5; t5 = t6; SHOW(); t5 = was; check("in a target never cleared it is empty", px[2 * N + 2] == 0 && px[64 * N + 64] == 0x00ff00, px[2 * N + 2]);
        printf("msaa: %d checks, %d failed\n", checks, failed); return failed != 0;
    }
    if (argc > 1 && !strcmp(argv[1], "none") && getenv("PE2_BACKBUFFER")) {   /* a back buffer twice as large, antialiased, of which the program knows nothing */
        uint32_t ds8[8]; CALL("D3DSurface", "GetDesc", bb, PV(ds8)); check("the program is told what it asked for", ds8[4] == 0 && ds8[6] == N && ds8[7] == N, ds8[6]);
        clear(3, 0x0000ff); tri(0xffff0000, .5, 10); tri(0xff00ff00, .8, 40); grab(bb); uint64_t h2 = hash(); int n = mixed(0x0000ff, 0xff0000); check("read back it has its size, smoothed", px[100 * N + 30] == 0xff0000 && px[2] == 0x0000ff && n > 100, n); check("what is behind stays hidden", px[116 * N + 60] == 0xff0000 && px[100 * N + 90] == 0x00ff00, px[116 * N + 60]);
        DEV("StretchRect", bb, 0, ts, 0, 0); grab(ts); check("copied to a texture it is the same picture", hash() == h2, px[2]);
        int32_t a[4] = {64, 64, 128, 128}, b[4] = {0, 0, 64, 64}; uint32_t was = px[100 * N + 90]; DEV("StretchRect", ts, PV(a), bb, PV(b), 0); grab(bb); check("a part copied in goes to its place, the rest stays", px[36 * N + 26] == was && px[100 * N + 30] == 0xff0000 && px[100 * N + 90] == 0x00ff00, px[36 * N + 26]);
        int32_t sc[4] = {32, 32, 64, 64}; clear(3, 0); DEV("SetRenderState", 174, 1); DEV("SetScissorRect", PV(sc)); struct { float x, y, z, w; uint32_t c; } q[4] = {{0, 0, 0, 1, ~0u}, {N, 0, 0, 1, ~0u}, {0, N, 0, 1, ~0u}, {N, N, 0, 1, ~0u}}; DEV("DrawPrimitiveUP", 5, 2, PV(q), 20); DEV("SetRenderState", 174, 0); grab(bb); n = 0; for (int i = 0; i < N * N; i++) n += px[i] == 0xffffff; check("a scissor rectangle is in the program's pixels", n == 32 * 32 && px[32 * N + 32] == 0xffffff && px[31 * N + 32] == 0, n);
        struct { int32_t pitch, pad; uint64_t p; } l; CALL("D3DSurface", "LockRect", bb, PV(&l), 0, 0); for (int y = 0; y < N; y++) for (int x = 0; x < N; x++) *(uint32_t *)(l.p + y * l.pitch + 4 * x) = x < 64 ? 0xff123456 : 0xff654321; CALL("D3DSurface", "UnlockRect", bb); grab(bb); check("bits written into it are there", px[60 * N + 10] == 0x123456 && px[60 * N + 100] == 0x654321, px[60 * N + 10]);
        uint64_t d7; DEV("CreateDepthStencilSurface", N, N, 75, 0, 0, 1, PV(&d7), 0); DEV("SetDepthStencilSurface", d7); clear(3, 0x0000ff); tri(0xffff0000, .5, 10); tri(0xff00ff00, .8, 40); grab(bb); check("with a depth buffer of the program's own", hash() == h2, px[100 * N + 30]);
        DEV("SetRenderTarget", 0, ts); clear(3, 0x0000ff); tri(0xffff0000, .5, 10); tri(0xff00ff00, .8, 40); grab(ts); check("that one serves a plain target too", px[100 * N + 30] == 0xff0000 && px[100 * N + 90] == 0x00ff00 && px[2] == 0x0000ff, px[100 * N + 30]); DEV("SetRenderTarget", 0, bb); DEV("SetDepthStencilSurface", ds);
        /* ps_3_0: white where vPos.x is below 64 */
        uint32_t code[] = {0xffff0300, 0x0200001f, 0x80000000, 0x90031000, 0x05000051, 0xa00f0000, f2u(-64), f2u(1), 0, 0, 0x03000002, 0x800f0000, 0x90001000, 0xa0000000, 0x04000058, 0x800f0800, 0x80e40000, 0xa0aa0000, 0xa0550000, 0x0000ffff}; uint64_t ps;
        DEV("CreatePixelShader", PV(code), PV(&ps)); clear(3, 0x0000ff); DEV("SetPixelShader", ps); DEV("DrawPrimitiveUP", 5, 2, PV(q), 20); DEV("SetPixelShader", 0); grab(bb); check("a shader's vPos counts the program's pixels", px[64 * N + 63] == 0xffffff && px[64 * N + 64] == 0, px[64 * N + 40]);
        for (int lv = 0; lv < 4; lv++) {   /* 2: the same in 32 bits; 3: with a grain, as a photograph has: left as it is. a slanted white shape of 16 bits, 64 x 64, shown twice as large: with and without smaller levels, which are red here */
            uint64_t at; DEV("CreateTexture", 64, 64, lv ? 0 : 1, 0, lv > 1 ? 21 : 26, 1, PV(&at), 0); struct { int32_t pitch, pad; uint64_t p; } k; for (int i = 0; i < (lv ? 7 : 1); i++) { CALL("D3DTexture", "LockRect", at, i, PV(&k), 0, 0); int m = 64 >> i; for (int y = 0; y < m; y++) for (int x = 0; x < m; x++) if (lv > 1) *(uint32_t *)(k.p + y * k.pitch + 4 * x) = i ? 0xffff0000 : x * 3 < y ? 0xffffffff - (lv == 3 ? (x * 7 + y * 5) % 8 * 0x040404 : 0) : x > 58 ? 0 : 0xff000000 + (lv == 3 ? (x * 7 + y * 5) % 8 * 0x040404 : 0); else *(uint16_t *)(k.p + y * k.pitch + 2 * x) = i ? 0xff00 : x * 3 < y ? 0xffff : 0xf000; CALL("D3DTexture", "UnlockRect", at, i); }
            struct { float x, y, z, w; uint32_t c; float u, v; } r[4] = {{-.5, -.5, 0, 1, ~0u, 0, 0}, {N - .5, -.5, 0, 1, ~0u, 1, 0}, {-.5, N - .5, 0, 1, ~0u, 0, 1}, {N - .5, N - .5, 0, 1, ~0u, 1, 1}}; clear(3, 0x0000ff); DEV("SetTexture", 0, at); DEV("SetRenderState", 27, 0); DEV("SetSamplerState", 0, 5, 2); DEV("SetSamplerState", 0, 6, 2); DEV("SetSamplerState", 0, 7, lv ? 2 : 0); DEV("SetFVF", 0x144); DEV("DrawPrimitiveUP", 5, 2, PV(r), 28); DEV("SetTexture", 0, 0); DEV("SetFVF", 0x44); grab(bb);
            int soft = 0; for (int i = 0; i < N * N; i++) { uint32_t g = px[i] & 255; soft += g > 24 && g < 231; } int art = lv < 3 && strstr(getenv("PE2_BACKBUFFER"), ":4:4") != 0; check(art ? "a flat drawing gets sharp edges" : "a flat drawing is enlarged softly", (lv == 3 || (px[100 * N + 10] == 0xffffff && px[100 * N + 90] == 0)) && (art ? soft < 200 : soft > 200), soft); }
        if (strstr(getenv("PE2_BACKBUFFER"), ":0.7")) for (int big = 0; big < 2; big++) {   /* a disc of 47 pixels in the lower left corner of 64, of which 44.8 are shown; then a smaller one, left as it is */
            uint64_t at; DEV("CreateTexture", 64, 64, 1, 0, 26, 1, PV(&at), 0); struct { int32_t pitch, pad; uint64_t p; } k; CALL("D3DTexture", "LockRect", at, 0, PV(&k), 0, 0); float rr = big ? 15 : 23.5; for (int y = 0; y < 64; y++) for (int x = 0; x < 64; x++) { float dx = x + .5 - rr, dy = y + .5 - (64 - rr); *(uint16_t *)(k.p + y * k.pitch + 2 * x) = dx * dx + dy * dy < rr * rr ? 0xffff : 0; } CALL("D3DTexture", "UnlockRect", at, 0);
            struct { float x, y, z, w; uint32_t c; float u, v; } r[4] = {{-.5, -.5, 0, 1, ~0u, 0, .3}, {N - .5, -.5, 0, 1, ~0u, .7, .3}, {-.5, N - .5, 0, 1, ~0u, 0, 1}, {N - .5, N - .5, 0, 1, ~0u, .7, 1}}; clear(3, 0); DEV("SetTexture", 0, at); DEV("SetRenderState", 27, 1); DEV("SetRenderState", 19, 5); DEV("SetRenderState", 20, 6); DEV("SetFVF", 0x144); DEV("DrawPrimitiveUP", 5, 2, PV(r), 28); DEV("SetTexture", 0, 0); DEV("SetFVF", 0x44); DEV("SetRenderState", 27, 0); grab(bb);
            int top = 0, right = 0, area = 0; for (int i = 0; i < N; i++) { top += (px[i] & 255) > 128; right += (px[i * N + N - 1] & 255) > 128; } for (int i = 0; i < N * N; i++) area += (px[i] & 255) > 128;
            check(big ? "one that is shown whole keeps its size" : "a round icon is not cut off", big ? abs(area - (int)(3.1416 * 15 * 15 * N * N / 44.8 / 44.8)) < 250 : top < 24 && right < 24 && area > .74 * N * N, big ? area : top * 1000 + right); }
        DEV("Present", 0, 0, 0, 0); clear(3, 0xff00ff); grab(bb); check("and the next frame", !mixed(0xff00ff, 0xff00ff), px[0]);
        uint32_t p2[16]; present_params(p2, 0); DEV("Reset", PV(p2)); DEV("GetRenderTarget", 0, PV(&bb)); states(); clear(3, 0x0000ff); tri(0xffff0000, .5, 10); tri(0xff00ff00, .8, 40); grab(bb); check("after a Reset the same", hash() == h2, px[2]);
        printf("msaa: %d checks, %d failed\n", checks, failed); return failed != 0; }
    clear(3, 0x0000ff); tri(0xffff0000, .5, 10); grab(bb); int m = mixed(0x0000ff, 0xff0000); check(aa ? "a slanted edge is smoothed" : "a slanted edge has two colours only", aa ? m > 100 : m == 0, m);
    printf("picture %016llx\n", hash()); if (!aa) { DEV("Present", 0, 0, 0, 0); printf("msaa: %d checks, %d failed\n", checks, failed); return failed != 0; }
    uint32_t desc[8]; CALL("D3DSurface", "GetDesc", bb, PV(desc)); check("the surface says it has 4 samples", desc[4] == 4, desc[4]);
    uint32_t mid = px[100 * N + 30]; uint64_t h = hash();
    DEV("StretchRect", bb, 0, ts, 0, 0); grab(ts); check("copied to a texture it is the same smoothed picture", hash() == h && mid == 0xff0000, mid);
    tri(0xff00ff00, .8, 40); grab(bb); check("drawing goes on after a copy; what is behind stays hidden", px[100 * N + 30] == 0xff0000 && px[100 * N + 90] == 0x00ff00, px[100 * N + 90]);
    /* a picture made elsewhere is copied in, and the program goes on drawing over it: the depth buffer still counts */
    DEV("SetRenderTarget", 0, ts); DEV("SetDepthStencilSurface", 0); clear(1, 0x808080); DEV("SetRenderTarget", 0, bb); DEV("SetDepthStencilSurface", ds);
    DEV("StretchRect", ts, 0, bb, 0, 0); tri(0xffffffff, .6, 25); grab(bb);
    check("a picture copied in is there", px[5 * N + 2] == 0x808080, px[5 * N + 2]); check("what is drawn over it too", px[110 * N + 76] == 0xffffff, px[110 * N + 76]); check("behind the depth drawn before the copy it is hidden", px[110 * N + 40] == 0x808080, px[110 * N + 40]);
    clear(3, 0x0000ff); tri(0xffff0000, .5, 10); grab(bb); check("after the next clear edges are smoothed again, the same picture", hash() == h, mixed(0x0000ff, 0xff0000));
    /* the same with the stencil used in between: it is kept (drawing where it is 1), smoothed or not */
    DEV("StretchRect", ts, 0, bb, 0, 0); DEV("SetRenderState", 52, 1); DEV("SetRenderState", 57, 1); DEV("SetRenderState", 55, 3); tri(0xff00ff00, .1, 10); DEV("SetRenderState", 55, 1);
    clear(3, 0x0000ff); DEV("SetRenderState", 56, 3); tri(0xffffffff, .5, 25); DEV("SetRenderState", 56, 8); DEV("SetRenderState", 52, 0); grab(bb);
    check("a stencil drawn after a copy outlives a clear that leaves it out", px[110 * N + 40] == 0xffffff && px[110 * N + 78] == 0x0000ff, px[110 * N + 40]);
    DEV("Clear", 0, 0, 7, 0x0000ff, f2u(1), 0); tri(0xffff0000, .5, 10); grab(bb); check("and a clear of all three smooths again", hash() == h, mixed(0x0000ff, 0xff0000));
    /* a part copied in leaves the rest as drawn */
    int32_t part[4] = {0, 0, 16, 16}; DEV("StretchRect", ts, PV(part), bb, PV(part), 0); grab(bb); check("a part copied in leaves the rest", px[0] == 0x808080 && px[100 * N + 30] == 0xff0000 && mixed(0x0000ff, 0xff0000) > 300, mixed(0x0000ff, 0xff0000));
    DEV("ColorFill", bb, 0, 0xff00ffff); grab(bb); check("ColorFill fills it", px[5] == 0x00ffff && !mixed(0x00ffff, 0x00ffff), px[5]);
    tri(0xff000000, 0, 10); grab(bb); check("and drawing on it is smoothed", mixed(0x00ffff, 0) > 100, mixed(0x00ffff, 0));
    /* a target of its own with the back buffer's depth, and one without samples with an antialiased depth buffer */
    uint64_t own; DEV("CreateRenderTarget", N, N, 113, 4, 0, 0, PV(&own), 0); DEV("SetRenderTarget", 0, own); clear(3, 0); tri(0xffffffff, .5, 10);
    uint64_t t16, s16; DEV("CreateTexture", N, N, 1, 1, 113, 0, PV(&t16), 0); CALL("D3DTexture", "GetSurfaceLevel", t16, 0, PV(&s16)); DEV("StretchRect", own, 0, s16, 0, 0);
    DEV("SetRenderTarget", 0, ts); clear(1, 0x0000ff); tri(0xff00ff00, .8, 10); grab(ts); check("a plain target with that depth: hidden where the other drew", px[100 * N + 30] == 0x0000ff && !mixed(0x0000ff, 0x00ff00), px[100 * N + 30]);
    clear(3, 0); DEV("SetTexture", 0, t16); struct { float x, y, z, w; uint32_t c; float u, v; } qd[4] = {{-.5, -.5, 0, 1, ~0u, 0, 0}, {N - .5, -.5, 0, 1, ~0u, 1, 0}, {-.5, N - .5, 0, 1, ~0u, 0, 1}, {N - .5, N - .5, 0, 1, ~0u, 1, 1}};
    DEV("SetFVF", 0x144); DEV("DrawPrimitiveUP", 5, 2, PV(qd), 28); grab(ts); check("a 16-bit float target, resolved and drawn as a texture, is smoothed", mixed(0, 0xffffff) > 100 && px[100 * N + 30] == 0xffffff, mixed(0, 0xffffff)); DEV("SetTexture", 0, 0);
    check("its last reference given back", CALL("D3DSurface", "Release", own) == 0, 0);
    present_params(pp, 0); r = DEV("Reset", PV(pp)); states(); DEV("GetRenderTarget", 0, PV(&bb)); clear(3, 0x0000ff); tri(0xffff0000, .5, 10); grab(bb); check("Reset without antialiasing", !r && !mixed(0x0000ff, 0xff0000), r);
    present_params(pp, 4); r = DEV("Reset", PV(pp)); states(); DEV("GetRenderTarget", 0, PV(&bb)); clear(3, 0x0000ff); tri(0xffff0000, .5, 10); grab(bb); check("and with it again: the first picture", !r && hash() == h, r);
    check("Present", DEV("Present", 0, 0, 0, 0) == 0, 0);
    printf("msaa: %d checks, %d failed\n", checks, failed); } return failed != 0; }
