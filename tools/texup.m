/* texup: one block-compressed picture (DXT1, DXT3, DXT5) twice as large, with the fine detail macOS's own learned
   scaler gives it (VideoToolbox's low latency super resolution, macOS 26: part of the system, nothing to download).
   texup < in > out, for each picture: in: u32 width, u32 height, u32 kind (1, 3, 5), then its blocks; out: the blocks of the
   larger one. Ends with 3, before it reads anything, where the system has no such scaler. tools/tpaktex.py starts it.
   Enlarging alone gives nothing: the graphics chip does as much when it draws. The scaler works on video, whose colours
   are kept at half the size, so only the brightness goes through it: the colours, and the alpha, which a game uses for what
   it likes, are enlarged by an ordinary filter. The result is then corrected so that, made small again, it is the
   original: the game's own smaller copies (mipmaps) stay right beside it. */
#import <Foundation/Foundation.h>
#import <VideoToolbox/VideoToolbox.h>
#include <stdio.h>
#define TILE 512   /* the scaler takes twice the size only for small pictures: a larger one goes in tiles that overlap */
#define EDGE 32
typedef struct { float r, g, b, a; } px;
static float clampf(float v, float a, float b) { return v < a ? a : v > b ? b : v; }
static int wrap(int v, int n) { v %= n; return v < 0 ? v + n : v; }   /* most of these pictures are repeated side by side */

/* ---- DXT ---- */
static size_t dxt_size(int w, int h, int kind) { return (size_t)((w + 3) / 4) * ((h + 3) / 4) * (kind == 1 ? 8 : 16); }
static void rgb565(int v, float *o) { int r = v >> 11, g = v >> 5 & 63, b = v & 31; o[0] = r << 3 | r >> 2; o[1] = g << 2 | g >> 4; o[2] = b << 3 | b >> 2; }
static void palette(int a, int b, int kind, float p[4][4]) {   /* the last colour of a DXT1 block may be a hole */
    rgb565(a, p[0]); rgb565(b, p[1]); int four = kind != 1 || a > b; p[0][3] = p[1][3] = p[2][3] = p[3][3] = 255;
    for (int k = 0; k < 3; k++) { p[2][k] = four ? (2 * p[0][k] + p[1][k]) / 3 : (p[0][k] + p[1][k]) / 2; p[3][k] = four ? (p[0][k] + 2 * p[1][k]) / 3 : 0; }
    if (!four) p[3][3] = 0; }
static void alphas(int a, int b, float *p) { p[0] = a; p[1] = b; for (int i = 1; i < 7; i++) p[i + 1] = a > b ? ((7 - i) * a + i * b) / 7.f : i < 5 ? ((5 - i) * a + i * b) / 5.f : i == 5 ? 0 : 255; }
static void decode(const uint8_t *s, int w, int h, int kind, px *o) {
    for (int y = 0; y < h; y += 4) for (int x = 0; x < w; x += 4, s += kind == 1 ? 8 : 16) {
        const uint8_t *c = kind == 1 ? s : s + 8; float p[4][4], al[8]; uint64_t ab = 0; palette(c[0] | c[1] << 8, c[2] | c[3] << 8, kind, p);
        if (kind == 5) { alphas(s[0], s[1], al); memcpy(&ab, s + 2, 6); } else if (kind == 3) memcpy(&ab, s, 8);
        uint32_t t; memcpy(&t, c + 4, 4);
        for (int i = 0; i < 16; i++) { int X = x + (i & 3), Y = y + (i >> 2); if (X >= w || Y >= h) continue; const float *q = p[t >> 2 * i & 3];
            o[Y * w + X] = (px){q[0], q[1], q[2], kind == 5 ? al[ab >> 3 * i & 7] : kind == 3 ? (ab >> 4 * i & 15) * 17 : q[3]}; } } }
static int to565(const float *c) { return (int)(clampf(c[0], 0, 255) * 31 / 255 + .5f) << 11 | (int)(clampf(c[1], 0, 255) * 63 / 255 + .5f) << 5 | (int)(clampf(c[2], 0, 255) * 31 / 255 + .5f); }
static float fit(const float (*c)[4], int a, int b, uint32_t *t) {   /* the nearest of the four colours for each point; the error */
    float p[4][4], e = 0; palette(a, b, 3, p); *t = 0;
    for (int i = 0; i < 16; i++) { float best = 1e30f; int n = 0; for (int k = 0; k < 4; k++) { float d = 0; for (int j = 0; j < 3; j++) d += (c[i][j] - p[k][j]) * (c[i][j] - p[k][j]); if (d < best) best = d, n = k; } *t |= (uint32_t)n << 2 * i; e += best; }
    return e; }
static void colours(const float (*c)[4], uint8_t *o) {   /* the ends of the line through the block's colours, then the best ones for the points as they were shared out */
    float m[3] = {0}, v[3], cov[6] = {0}; for (int i = 0; i < 16; i++) for (int k = 0; k < 3; k++) m[k] += c[i][k] / 16;
    for (int i = 0; i < 16; i++) { float r = c[i][0] - m[0], g = c[i][1] - m[1], b = c[i][2] - m[2]; cov[0] += r * r; cov[1] += r * g; cov[2] += r * b; cov[3] += g * g; cov[4] += g * b; cov[5] += b * b; }
    v[0] = v[1] = v[2] = 1; for (int n = 0; n < 8; n++) { float a = cov[0] * v[0] + cov[1] * v[1] + cov[2] * v[2], b = cov[1] * v[0] + cov[3] * v[1] + cov[4] * v[2], d = cov[2] * v[0] + cov[4] * v[1] + cov[5] * v[2], l = sqrtf(a * a + b * b + d * d); if (l < 1e-6f) break; v[0] = a / l; v[1] = b / l; v[2] = d / l; }
    float l = v[0] * v[0] + v[1] * v[1] + v[2] * v[2], lo = 1e30f, hi = -1e30f; for (int i = 0; i < 16; i++) { float d = ((c[i][0] - m[0]) * v[0] + (c[i][1] - m[1]) * v[1] + (c[i][2] - m[2]) * v[2]) / l; lo = fminf(lo, d); hi = fmaxf(hi, d); }
    float A[3], B[3]; for (int k = 0; k < 3; k++) { A[k] = m[k] + v[k] * hi; B[k] = m[k] + v[k] * lo; }
    int a = to565(A), b = to565(B); uint32_t t; float e = fit(c, a, b, &t);
    for (int n = 0; n < 2; n++) { static const float w[4] = {1, 0, 2 / 3.f, 1 / 3.f}; float aa = 0, ab = 0, bb = 0, x[3] = {0}, y[3] = {0};
        for (int i = 0; i < 16; i++) { float p = w[t >> 2 * i & 3], q = 1 - p; aa += p * p; ab += p * q; bb += q * q; for (int k = 0; k < 3; k++) { x[k] += p * c[i][k]; y[k] += q * c[i][k]; } }
        float d = aa * bb - ab * ab; if (fabsf(d) < 1e-4f) break; for (int k = 0; k < 3; k++) { A[k] = (x[k] * bb - y[k] * ab) / d; B[k] = (y[k] * aa - x[k] * ab) / d; }
        int a2 = to565(A), b2 = to565(B); uint32_t t2; float e2 = fit(c, a2, b2, &t2); if (e2 >= e) break; a = a2; b = b2; t = t2; e = e2; }
    if (a < b) { int s = a; a = b; b = s; t ^= 0x55555555; } else if (a == b) t = 0;   /* a > b: four colours, in DXT1 too */
    o[0] = a; o[1] = a >> 8; o[2] = b; o[3] = b >> 8; memcpy(o + 4, &t, 4); }
static void encode(const px *s, int w, int h, int kind, uint8_t *out) {
    int bw = (w + 3) / 4, bh = (h + 3) / 4, z = kind == 1 ? 8 : 16;
    dispatch_apply(bh, DISPATCH_APPLY_AUTO, ^(size_t by) { for (int bx = 0; bx < bw; bx++) { float c[16][4]; uint8_t *o = out + (by * bw + bx) * z; int holes = 0;
        for (int i = 0; i < 16; i++) { int X = bx * 4 + (i & 3), Y = (int)by * 4 + (i >> 2); const px *p = &s[(Y < h ? Y : h - 1) * w + (X < w ? X : w - 1)]; memcpy(c[i], p, 16); holes += c[i][3] < 128; }
        if (kind == 1) { colours(c, o); if (holes) {   /* three colours and the hole: a <= b */
            int a = o[0] | o[1] << 8, b = o[2] | o[3] << 8; if (a > b) { int t = a; a = b; b = t; } float p[4][4]; palette(a, b, 1, p); uint32_t t = 0;
            for (int i = 0; i < 16; i++) { int n = 3; if (c[i][3] >= 128) { float best = 1e30f; for (int k = 0; k < 3; k++) { float d = 0; for (int j = 0; j < 3; j++) d += (c[i][j] - p[k][j]) * (c[i][j] - p[k][j]); if (d < best) best = d, n = k; } } t |= (uint32_t)n << 2 * i; }
            o[0] = a; o[1] = a >> 8; o[2] = b; o[3] = b >> 8; memcpy(o + 4, &t, 4); } continue; }
        if (kind == 3) { uint64_t v = 0; for (int i = 0; i < 16; i++) v |= (uint64_t)(int)(clampf(c[i][3], 0, 255) / 17 + .5f) << 4 * i; memcpy(o, &v, 8); }
        else { float lo = 255, hi = 0, p[8]; for (int i = 0; i < 16; i++) { float a = clampf(c[i][3], 0, 255); lo = fminf(lo, a); hi = fmaxf(hi, a); }
            int a = (int)(hi + .5f), b = (int)(lo + .5f); uint64_t v = 0; if (a > b) { alphas(a, b, p); for (int i = 0; i < 16; i++) { int n = 0; for (int k = 1; k < 8; k++) if (fabsf(c[i][3] - p[k]) < fabsf(c[i][3] - p[n])) n = k; v |= (uint64_t)n << 3 * i; } }
            o[0] = a; o[1] = b; memcpy(o + 2, &v, 6); }
        colours(c, o + 8); } }); }

/* ---- twice as large ---- */
static void twice(const float *s, int w, int h, float *o) {   /* one channel, a Catmull-Rom filter */
    static const float k[4] = {-.0703125f, .8671875f, .2265625f, -.0234375f}; float *t = malloc(sizeof *t * 2 * w * h);
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { float a = 0, b = 0; for (int i = 0; i < 4; i++) { a += k[i] * s[y * w + wrap(x + 1 - i, w)]; b += k[i] * s[y * w + wrap(x - 1 + i, w)]; } t[2 * (y * w + x)] = a; t[2 * (y * w + x) + 1] = b; }
    for (int y = 0; y < h; y++) for (int x = 0; x < 2 * w; x++) { float a = 0, b = 0; for (int i = 0; i < 4; i++) { a += k[i] * t[wrap(y + 1 - i, h) * 2 * w + x]; b += k[i] * t[wrap(y - 1 + i, h) * 2 * w + x]; } o[2 * y * 2 * w + x] = a; o[(2 * y + 1) * 2 * w + x] = b; }
    free(t); }
static void off(const float *s, const float *big, int w, int h, float *o) {   /* how far the larger one, made small again, is from the original */
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) { const float *q = big + (size_t)2 * y * 2 * w + 2 * x; o[y * w + x] = s[y * w + x] - (q[0] + q[1] + q[2 * w] + q[2 * w + 1]) / 4; } }
API_AVAILABLE(macos(26.0)) static VTFrameProcessor *g_vt; static CVPixelBufferRef g_in, g_out; static int64_t g_time;
API_AVAILABLE(macos(26.0)) static int scaler(void) {
    if (!VTLowLatencySuperResolutionScalerConfiguration.supported) return 0;
    int two = 0; for (NSNumber *n in [VTLowLatencySuperResolutionScalerConfiguration supportedScaleFactorsForFrameWidth:TILE frameHeight:TILE]) two |= n.floatValue == 2; if (!two) return 0;
    VTLowLatencySuperResolutionScalerConfiguration *c = [[VTLowLatencySuperResolutionScalerConfiguration alloc] initWithFrameWidth:TILE frameHeight:TILE scaleFactor:2];
    uint32_t f = 0; for (NSNumber *n in c.frameSupportedPixelFormats) if (n.unsignedIntValue == kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange) f = n.unsignedIntValue; if (!c || !f) return 0;
    if (CVPixelBufferCreate(0, TILE, TILE, f, (__bridge CFDictionaryRef)c.sourcePixelBufferAttributes, &g_in) || CVPixelBufferCreate(0, 2 * TILE, 2 * TILE, f, (__bridge CFDictionaryRef)c.destinationPixelBufferAttributes, &g_out)) return 0;
    g_vt = [VTFrameProcessor new]; return [g_vt startSessionWithConfiguration:c error:nil]; }
API_AVAILABLE(macos(26.0)) static int detail(const float *s, int w, int h, float *o) {   /* brightness 0..1, through the scaler */
    int step = TILE - 2 * EDGE;
    for (int ty = 0; ty < h; ty += step) for (int tx = 0; tx < w; tx += step) @autoreleasepool {
        CVPixelBufferLockBaseAddress(g_in, 0); uint8_t *p = CVPixelBufferGetBaseAddressOfPlane(g_in, 0), *q = CVPixelBufferGetBaseAddressOfPlane(g_in, 1); size_t pr = CVPixelBufferGetBytesPerRowOfPlane(g_in, 0), qr = CVPixelBufferGetBytesPerRowOfPlane(g_in, 1);
        for (int y = 0; y < TILE; y++) for (int x = 0; x < TILE; x++) p[y * pr + x] = 16 + (int)(clampf(s[wrap(ty + y - EDGE, h) * w + wrap(tx + x - EDGE, w)], 0, 1) * 219 + .5f);
        for (int y = 0; y < TILE / 2; y++) memset(q + y * qr, 128, TILE); CVPixelBufferUnlockBaseAddress(g_in, 0);
        CMTime t = CMTimeMake(g_time++, 30); NSError *e = nil;
        VTLowLatencySuperResolutionScalerParameters *a = [[VTLowLatencySuperResolutionScalerParameters alloc] initWithSourceFrame:[[VTFrameProcessorFrame alloc] initWithBuffer:g_in presentationTimeStamp:t] destinationFrame:[[VTFrameProcessorFrame alloc] initWithBuffer:g_out presentationTimeStamp:t]];
        if (![g_vt processWithParameters:a error:&e]) { fprintf(stderr, "texup: %s\n", e.localizedDescription.UTF8String); return 0; }
        CVPixelBufferLockBaseAddress(g_out, 1); p = CVPixelBufferGetBaseAddressOfPlane(g_out, 0); pr = CVPixelBufferGetBytesPerRowOfPlane(g_out, 0);
        for (int y = 0; y < 2 * step && 2 * ty + y < 2 * h; y++) for (int x = 0; x < 2 * step && 2 * tx + x < 2 * w; x++) o[(size_t)(2 * ty + y) * 2 * w + 2 * tx + x] = (p[(y + 2 * EDGE) * pr + x + 2 * EDGE] - 16) / 219.f;
        CVPixelBufferUnlockBaseAddress(g_out, 1); }
    return 1; }
API_AVAILABLE(macos(26.0)) static int larger(const px *s, int w, int h, px *o) {
    size_t n = (size_t)w * h; float *c = malloc(4 * n), *l = malloc(4 * n), *u = malloc(16 * n), *d = malloc(16 * n), *e = malloc(16 * n), most = 1;
    for (size_t i = 0; i < n; i++) { l[i] = .299f * s[i].r + .587f * s[i].g + .114f * s[i].b; most = fmaxf(most, l[i]); }
    for (size_t i = 0; i < n; i++) l[i] /= most;   /* a dark picture uses the whole range: the scaler's is 8 bits */
    int ok = detail(l, w, h, d); if (ok) {
        /* what is off once it is small again, smoothly taken back */
        off(l, d, w, h, c); twice(c, w, h, e); twice(l, w, h, u); for (size_t i = 0; i < 4 * n; i++) d[i] = (d[i] + e[i] - u[i]) * most;   /* the detail alone */
        for (int k = 0; k < 4; k++) {   /* each channel, then once more what is off: the filter had smoothed it */
            for (size_t i = 0; i < n; i++) c[i] = ((const float *)&s[i])[k]; twice(c, w, h, u); if (k < 3) for (size_t i = 0; i < 4 * n; i++) u[i] += d[i];
            off(c, u, w, h, c); twice(c, w, h, e); for (size_t i = 0; i < 4 * n; i++) ((float *)&o[i])[k] = clampf(u[i] + e[i], 0, 255); } }
    free(c); free(l); free(u); free(d); free(e); return ok; }
int main(void) { @autoreleasepool { if (@available(macOS 26.0, *)) {
    if (!scaler()) return 3; uint32_t q[3];
    while (fread(q, 4, 3, stdin) == 3) {
        int w = q[0], h = q[1], k = q[2]; if (w < 4 || h < 4 || w > 4096 || h > 4096 || (k != 1 && k != 3 && k != 5)) return 1;
        size_t z = dxt_size(w, h, k), Z = dxt_size(2 * w, 2 * h, k); uint8_t *b = malloc(z), *B = malloc(Z); px *s = malloc(sizeof *s * w * h), *S = malloc(sizeof *S * 4 * w * h); if (!b || !B || !s || !S || fread(b, 1, z, stdin) != z) return 1;
        decode(b, w, h, k, s); if (!larger(s, w, h, S)) return 1; encode(S, 2 * w, 2 * h, k, B); if (fwrite(B, 1, Z, stdout) != Z || fflush(stdout)) return 1;
        free(b); free(B); free(s); free(S); }
    return 0; } return 3; } }
