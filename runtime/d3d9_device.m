/* IDirect3DDevice9 objects, state and resources on Metal (draws are in d3d9_draw.m).
 *
 * Objects handed to the game live in low memory ({vtbl, ref, native pointer}); their Metal state lives in a native
 * struct. Texture locks return low-memory shadows that are uploaded by a blit on unlock; vertex and index buffers are
 * Metal buffers made directly over low pages. One command buffer per frame; a render pass opens lazily on the first
 * draw or clear for the bound targets and closes when targets change, an upload needs a blit, or the frame ends.
 */
#include "d3d9_priv.h"
#import <ImageIO/ImageIO.h>
#import <CoreServices/CoreServices.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>

static int g_tr = -1;
#define TR(...) do { if (g_tr < 0) g_tr = getenv("PE2_TRACE_D3D") != 0; if (g_tr) fprintf(stderr, __VA_ARGS__); } while (0)
CAMetalLayer *pe2_window_layer(gp h);
__attribute__((weak)) void pe2_layer_trace(CAMetalLayer *ly);
__attribute__((weak)) int pe2_present_surface(CAMetalLayer *ly, id<MTLTexture> src, id<MTLCommandBuffer> cb, void (*draw)(id<MTLTexture>, id<MTLTexture>));
void pe2_window_size(gp h, int *cw, int *ch);
void pe2_d3d_caps(uint32_t *c);
device *g_dev;

/* ---------------- formats (unsupported packed 16-bit formats are widened to BGRA8 on upload) ----------------
   A format without alpha reads as 1 whatever a shader wrote there: the glow of Chessmaster, kept in R5G6B5 targets, is faded
   by that alpha, and the light of its first frames stayed on the screen. */
#define SWZ(r, g, b, a) {MTLTextureSwizzle##r, MTLTextureSwizzle##g, MTLTextureSwizzle##b, MTLTextureSwizzle##a}
static const fmtinfo FMTS[] = {
    {20, MTLPixelFormatBGRA8Unorm, 3, 1, CV_888, 0, 0, SWZ(Red, Green, Blue, One), 1},   /* R8G8B8: 3 bytes a texel (b, g, r), no 24-bit format in Metal */
    {21, MTLPixelFormatBGRA8Unorm, 4, 1, 0, 0, 0, {0}, 0},
    {22, MTLPixelFormatBGRA8Unorm, 4, 1, 0, 0, 0, SWZ(Red, Green, Blue, One), 1},
    {23, MTLPixelFormatBGRA8Unorm, 2, 1, CV_565, 0, 0, SWZ(Red, Green, Blue, One), 1},
    {24, MTLPixelFormatBGRA8Unorm, 2, 1, CV_X1555, 0, 0, SWZ(Red, Green, Blue, One), 1},
    {25, MTLPixelFormatBGRA8Unorm, 2, 1, CV_1555, 0, 0, {0}, 0},
    {26, MTLPixelFormatBGRA8Unorm, 2, 1, CV_4444, 0, 0, {0}, 0},
    {28, MTLPixelFormatA8Unorm, 1, 1, 0, 0, 0, {0}, 0},
    {31, MTLPixelFormatRGB10A2Unorm, 4, 1, 0, 0, 0, {0}, 0},
    {32, MTLPixelFormatRGBA8Unorm, 4, 1, 0, 0, 0, {0}, 0},
    {34, MTLPixelFormatRG16Unorm, 4, 1, 0, 0, 0, SWZ(Red, Green, One, One), 1},
    {36, MTLPixelFormatRGBA16Unorm, 8, 1, 0, 0, 0, {0}, 0},
    {50, MTLPixelFormatR8Unorm, 1, 1, 0, 0, 0, SWZ(Red, Red, Red, One), 1},
    {51, MTLPixelFormatRG8Unorm, 2, 1, 0, 0, 0, SWZ(Red, Red, Red, Green), 1},
    {60, MTLPixelFormatRG8Snorm, 2, 1, 0, 0, 0, SWZ(Red, Green, One, One), 1},
    {63, MTLPixelFormatRGBA8Snorm, 4, 1, 0, 0, 0, {0}, 0},
    {111, MTLPixelFormatR16Float, 2, 1, 0, 0, 0, SWZ(Red, One, One, One), 1},
    {112, MTLPixelFormatRG16Float, 4, 1, 0, 0, 0, SWZ(Red, Green, One, One), 1},
    {113, MTLPixelFormatRGBA16Float, 8, 1, 0, 0, 0, {0}, 0},
    {114, MTLPixelFormatR32Float, 4, 1, 0, 0, 0, SWZ(Red, One, One, One), 1},
    {115, MTLPixelFormatRG32Float, 8, 1, 0, 0, 0, SWZ(Red, Green, One, One), 1},
    {116, MTLPixelFormatRGBA32Float, 16, 1, 0, 0, 0, {0}, 0},
    {0x31545844, MTLPixelFormatBC1_RGBA, 8, 4, 0, 0, 0, {0}, 0},
    {0x32545844, MTLPixelFormatBC2_RGBA, 16, 4, 0, 0, 0, {0}, 0},
    {0x33545844, MTLPixelFormatBC2_RGBA, 16, 4, 0, 0, 0, {0}, 0},
    {0x34545844, MTLPixelFormatBC3_RGBA, 16, 4, 0, 0, 0, {0}, 0},
    {0x35545844, MTLPixelFormatBC3_RGBA, 16, 4, 0, 0, 0, {0}, 0},
    {75, MTLPixelFormatDepth32Float_Stencil8, 4, 1, 0, 1, 1, {0}, 0},
    {77, MTLPixelFormatDepth32Float_Stencil8, 4, 1, 0, 1, 1, {0}, 0},
    {71, MTLPixelFormatDepth32Float, 4, 1, 0, 1, 0, {0}, 0},
    {80, MTLPixelFormatDepth16Unorm, 2, 1, 0, 1, 0, {0}, 0},
    {70, MTLPixelFormatDepth16Unorm, 2, 1, 0, 1, 0, {0}, 0},
    {0x5A544E49, MTLPixelFormatDepth32Float_Stencil8, 4, 1, 0, 1, 1, {0}, 0},
};
static const fmtinfo *fmt_of(uint32_t f) { for (size_t i = 0; i < sizeof FMTS / sizeof *FMTS; i++) if (FMTS[i].d3d == f) return &FMTS[i]; return 0; }

/* ---------------- objects ---------------- */
static const char *RES_M[] = {"QueryInterface", "AddRef", "Release", "GetDevice", "SetPrivateData", "GetPrivateData",
                              "FreePrivateData", "SetPriority", "GetPriority", "PreLoad", "GetType"};
static const char *SURF_M[] = {"GetContainer", "GetDesc", "LockRect", "UnlockRect", "GetDC", "ReleaseDC"};
static const char *BASETEX_M[] = {"SetLOD", "GetLOD", "GetLevelCount", "SetAutoGenFilterType", "GetAutoGenFilterType", "GenerateMipSubLevels"};
static const char *TEX_M[] = {"GetLevelDesc", "GetSurfaceLevel", "LockRect", "UnlockRect", "AddDirtyRect"};
static const char *CUBE_M[] = {"GetLevelDesc", "GetCubeMapSurface", "LockRect", "UnlockRect", "AddDirtyRect"};
static const char *VOLTEX_M[] = {"GetLevelDesc", "GetVolumeLevel", "LockBox", "UnlockBox", "AddDirtyBox"};
static const char *VOLUME_M[] = {"QueryInterface", "AddRef", "Release", "GetDevice", "SetPrivateData", "GetPrivateData", "FreePrivateData", "GetContainer", "GetDesc", "LockBox", "UnlockBox"};
static const char *BUF_M[] = {"Lock", "Unlock", "GetDesc"};
static const char *DECL_M[] = {"QueryInterface", "AddRef", "Release", "GetDevice", "GetDeclaration"};
static const char *SHADER_M[] = {"QueryInterface", "AddRef", "Release", "GetDevice", "GetFunction"};
static const char *QUERY_M[] = {"QueryInterface", "AddRef", "Release", "GetDevice", "GetType", "GetDataSize", "Issue", "GetData"};
static const char *SB_M[] = {"QueryInterface", "AddRef", "Release", "GetDevice", "Capture", "Apply"};
static const char *SWAP_M[] = {"QueryInterface", "AddRef", "Release", "Present", "GetFrontBufferData", "GetBackBuffer", "GetRasterStatus", "GetDisplayMode", "GetDevice", "GetPresentParameters"};
static uint32_t vt_make(const char *iface, const char **a, int na, const char **b, int nb, const char **c, int nc) {
    const char *all[64]; int n = 0;
    for (int i = 0; i < na; i++) all[n++] = a[i];
    for (int i = 0; i < nb; i++) all[n++] = b[i];
    for (int i = 0; i < nc; i++) all[n++] = c[i];
    return com_vtable(iface, all, n);
}
static uint32_t g_vt[16];
static void vtables(void) {
    if (g_vt[1]) return;
    g_vt[K_SURF] = vt_make("D3DSurface", RES_M, 11, SURF_M, 6, 0, 0);
    g_vt[K_TEX] = vt_make("D3DTexture", RES_M, 11, BASETEX_M, 6, TEX_M, 5);
    g_vt[K_CUBE] = vt_make("D3DCube", RES_M, 11, BASETEX_M, 6, CUBE_M, 5);
    g_vt[K_VOL] = vt_make("D3DVolTex", RES_M, 11, BASETEX_M, 6, VOLTEX_M, 5);
    g_vt[K_VOLUME] = vt_make("D3DVolume", VOLUME_M, 11, 0, 0, 0, 0);
    g_vt[K_VB] = vt_make("D3DVB", RES_M, 11, BUF_M, 3, 0, 0);
    g_vt[K_IB] = vt_make("D3DIB", RES_M, 11, BUF_M, 3, 0, 0);
    g_vt[K_DECL] = vt_make("D3DDecl", DECL_M, 5, 0, 0, 0, 0);
    g_vt[K_VS] = vt_make("D3DShader", SHADER_M, 5, 0, 0, 0, 0);
    g_vt[K_PS] = g_vt[K_VS];
    g_vt[K_QUERY] = vt_make("D3DQuery", QUERY_M, 8, 0, 0, 0, 0);
    g_vt[K_SB] = vt_make("D3DStateBlock", SB_M, 6, 0, 0, 0, 0);
    g_vt[K_SWAP] = vt_make("D3DSwap", SWAP_M, 10, 0, 0, 0, 0);
}
res *res_new(int kind) {
    vtables();
    res *r = calloc(1, sizeof *r); r->kind = kind; r->ref = 1;
    uint32_t *o = com_new(g_vt[kind], 32);   /* com_new writes the whole vtable pointer (64 bits in the 64-bit build) */
    uint64_t p = (uint64_t)(uintptr_t)r; memcpy(o + CO_RES, &p, 8); o[CO_KIND] = kind;
    r->obj = LO32(o);
    return r;
}
float f_of(uint32_t u) { float f; memcpy(&f, &u, 4); return f; }
uint32_t u_of(float f) { uint32_t u; memcpy(&u, &f, 4); return u; }

/* ---------------- command stream ---------------- */
static _Atomic uint64_t g_gpu_us;   /* what the GPU spent on finished command buffers since the last line of the log */
void cmd_begin(device *d) {
    if (d->cmd) return;
    d->cmd = [[d->q commandBuffer] retain];
    d->submit++;
    uint64_t id_ = d->submit; device *dd = d;
    [d->cmd addCompletedHandler:^(id<MTLCommandBuffer> cb) {
        if (cb.status == MTLCommandBufferStatusError) fprintf(stderr, "d3d: command buffer failed: %s\n", cb.error.localizedDescription.UTF8String);
        { double t = cb.GPUEndTime - cb.GPUStartTime; if (t > 0 && t < 1) atomic_fetch_add(&g_gpu_us, (uint64_t)(t * 1e6)); }
        atomic_store(&dd->done, id_);
    }];
}
void enc_end(device *d) { if (d->enc) { [d->enc endEncoding]; [d->enc release]; d->enc = nil; } }
void cmd_commit(device *d, int wait) {
    enc_end(d);
    if (!d->cmd) return;
    [d->cmd commit];
    if (wait) [d->cmd waitUntilCompleted];
    [d->cmd release]; d->cmd = nil;
}
static void wait_for(device *d, uint64_t id_) {
    if (id_ == 0 || atomic_load(&d->done) >= id_) return;
    if (d->cmd && id_ >= d->submit) { cmd_commit(d, 0); }
    while (atomic_load(&d->done) < id_) usleep(100);
}

/* ---------------- textures ---------------- */
static uint32_t mipcount(uint32_t w, uint32_t h, uint32_t dd) { uint32_t m = w > h ? w : h; if (dd > m) m = dd; uint32_t n = 1; while (m > 1) { m >>= 1; n++; } return n; }
static void level_dims(res *t, uint32_t l, uint32_t *w, uint32_t *h, uint32_t *dd) {
    *w = t->w >> l; *h = t->h >> l; *dd = t->kind == K_VOL ? t->d >> l : 1; if (!*w) *w = 1; if (!*h) *h = 1; if (!*dd) *dd = 1;
}
static void level_pitch(res *t, uint32_t l, uint32_t *pitch, uint32_t *rows) {
    uint32_t w, h, dd; level_dims(t, l, &w, &h, &dd);
    if (t->fi->block == 4) { *pitch = ((w + 3) / 4) * t->fi->bpp; *rows = (h + 3) / 4; }
    else { *pitch = w * t->fi->bpp; *rows = h; }
}
static uint32_t g_zoom;   /* for the texture being made */
static res *tex_create(device *d, int kind, uint32_t w, uint32_t h, uint32_t dep, uint32_t levels, uint32_t usage, uint32_t fmt, uint32_t pool) {
    const fmtinfo *fi = fmt_of(fmt);
    if (!fi) { fprintf(stderr, "d3d: texture format %#x not supported\n", fmt); return 0; }
    if (!w) w = 1; if (!h) h = 1; if (!dep) dep = 1;
    res *t = res_new(kind);
    t->fmt = fmt; t->usage = usage; t->pool = pool; t->w = w; t->h = h; t->d = dep; t->fi = fi; t->zoom = g_zoom;
    uint32_t maxl = mipcount(w, h, kind == K_VOL ? dep : 1);
    t->levels = levels == 0 || levels > maxl ? maxl : levels;
    if (usage & 0x400) t->levels = maxl;           /* D3DUSAGE_AUTOGENMIPMAP */
    t->faces = kind == K_CUBE ? 6 : 1;
    MTLTextureDescriptor *td = [MTLTextureDescriptor new];
    td.textureType = kind == K_CUBE ? MTLTextureTypeCube : kind == K_VOL ? MTLTextureType3D : MTLTextureType2D;
    td.pixelFormat = fi->mtl; td.width = w * (t->zoom ?: 1); td.height = h * (t->zoom ?: 1); td.depth = kind == K_VOL ? dep : 1; td.mipmapLevelCount = t->levels;
    td.usage = MTLTextureUsageShaderRead | MTLTextureUsagePixelFormatView;
    if ((usage & 3) || fi->depth || t->zoom) td.usage |= MTLTextureUsageRenderTarget;
    td.storageMode = MTLStorageModePrivate;
    t->tex = [d->dev newTextureWithDescriptor:td];
    [td release];
    if (!t->tex) { fprintf(stderr, "d3d: newTexture %ux%u fmt %#x failed\n", w, h, fmt); return 0; }
    if (fi->has_sw) t->view = [t->tex newTextureViewWithPixelFormat:fi->mtl textureType:t->tex.textureType levels:NSMakeRange(0, t->levels) slices:NSMakeRange(0, t->faces) swizzle:fi->sw];
    else t->view = [t->tex retain];
    uint32_t nsub = t->levels * t->faces;
    t->sub_obj = calloc(nsub, 4); t->shadow = calloc(nsub, sizeof(uint8_t *)); t->pitch = calloc(nsub, 4); t->slice = calloc(nsub, 4);
    if (fi->depth || (usage & 1)) {          /* targets start defined: clear them once */
        MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
        if (fi->depth) {
            rp.depthAttachment.texture = t->tex; rp.depthAttachment.loadAction = MTLLoadActionClear; rp.depthAttachment.clearDepth = 1.0; rp.depthAttachment.storeAction = MTLStoreActionStore;
            if (fi->stencil) { rp.stencilAttachment.texture = t->tex; rp.stencilAttachment.loadAction = MTLLoadActionClear; rp.stencilAttachment.storeAction = MTLStoreActionStore; }
        } else { rp.colorAttachments[0].texture = t->tex; rp.colorAttachments[0].loadAction = MTLLoadActionClear; rp.colorAttachments[0].storeAction = MTLStoreActionStore; rp.colorAttachments[0].clearColor = MTLClearColorMake(0, 0, 0, 1); }
        if (kind == K_TEX) { enc_end(d); cmd_begin(d); id<MTLRenderCommandEncoder> e = [d->cmd renderCommandEncoderWithDescriptor:rp]; [e endEncoding]; }
    }
    return t;
}
/* ---------------- antialiasing (multisampling) ----------------
   The samples per pixel a surface of this format gets for a D3DMULTISAMPLE_TYPE (2..16 samples; 0 none; 1, "as the driver
   likes", is not offered): what was asked if the Mac's GPU can, else 1. Formats a GPU of those years could not
   antialias but Metal can (16-bit float) are offered: games ask before they use them. 32-bit float colours cannot be
   averaged by every GPU and are not. PE2_NO_MSAA offers none. */
uint32_t d9_samples(id<MTLDevice> dev, uint32_t fmt, uint32_t type) {
    static int off = -1; if (off < 0) off = getenv("PE2_NO_MSAA") != 0;
    if (off || type < 2 || type > 16) return 1;
    switch (fmt) {
    case 21: case 22: case 23: case 31: case 32: case 34: case 36: case 111: case 112: case 113:
    case 70: case 71: case 75: case 77: case 80: return [dev supportsTextureSampleCount:type] ? type : 1;
    default: return 1;
    }
}
static void ms_attach(MTLRenderPassDescriptor *rp, res *t, id<MTLTexture> tx, MTLLoadAction la, MTLStoreAction sa) {
    if (t->fi->depth) {
        rp.depthAttachment.texture = tx; rp.depthAttachment.loadAction = la; rp.depthAttachment.storeAction = sa; rp.depthAttachment.clearDepth = 1.0;
        if (t->fi->stencil) { rp.stencilAttachment.texture = tx; rp.stencilAttachment.loadAction = la; rp.stencilAttachment.storeAction = sa; }
    } else { rp.colorAttachments[0].texture = tx; rp.colorAttachments[0].loadAction = la; rp.colorAttachments[0].storeAction = sa; rp.colorAttachments[0].clearColor = MTLClearColorMake(0, 0, 0, 1); }
}
static void ms_create(device *d, res *t, uint32_t type, uint32_t zoom) {
    uint32_t n = d9_samples(d->dev, t->fmt, type); if (n < 2) return;
    MTLTextureDescriptor *td = [MTLTextureDescriptor new];
    td.textureType = MTLTextureType2DMultisample; td.sampleCount = n; td.pixelFormat = t->fi->mtl; td.width = t->w * (zoom ?: 1); td.height = t->h * (zoom ?: 1);
    td.usage = MTLTextureUsageRenderTarget; td.storageMode = MTLStorageModePrivate;
    t->ms = [d->dev newTextureWithDescriptor:td]; [td release];
    if (!t->ms) { fprintf(stderr, "d3d: no %ux antialiased %ux%u fmt %#x\n", n, t->w, t->h, t->fmt); return; }
    t->samples = n;
    MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor]; ms_attach(rp, t, t->ms, MTLLoadActionClear, MTLStoreActionStore);   /* defined from the start, as tex is */
    enc_end(d); cmd_begin(d); [[d->cmd renderCommandEncoderWithDescriptor:rp] endEncoding];
    static int said; if (said++ < 8) fprintf(stderr, "d3d: %ux antialiasing for a %s %ux%u fmt %#x\n", n, t->fi->depth ? "depth buffer" : "target", t->w, t->h, t->fmt);
}
/* what was drawn antialiased, into the picture anything else reads; depth and stencil take the first sample's */
void ms_resolve(device *d, res *t) {
    if (!t || !t->ms || !t->ms_new) return;
    MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor]; ms_attach(rp, t, t->ms, MTLLoadActionLoad, MTLStoreActionStoreAndMultisampleResolve);
    if (t->fi->depth) { rp.depthAttachment.resolveTexture = t->tex; if (t->fi->stencil) rp.stencilAttachment.resolveTexture = t->tex; } else rp.colorAttachments[0].resolveTexture = t->tex;
    enc_end(d); cmd_begin(d); [[d->cmd renderCommandEncoderWithDescriptor:rp] endEncoding];
    t->ms_new = 0;
}
/* PE2_AA_TARGETS=<format>:<samples>[:<times larger>]: square render target textures of this D3DFORMAT are antialiased although the program
   asked for none, as a graphics driver's own setting would do. For shadow maps kept as colours (Battle vs. Chess): each
   point is all shadow or none, and the edge of a moving piece jumps from point to point. Larger, for casters a point or
   two wide (a sword); the program goes on with the size it asked for. */
static uint32_t aa_target(device *d, uint32_t kind, uint32_t w, uint32_t h, uint32_t levels, uint32_t usage, uint32_t fmt, uint32_t *zoom) {
    static uint32_t f = 0, n = 0, z = 1; static int once; if (!once) { once = 1; const char *e = getenv("PE2_AA_TARGETS"); if (e && sscanf(e, "%u:%u:%u", &f, &n, &z) < 2) n = 0; if (!z) z = 1; }
    if (!n || kind != K_TEX || fmt != f || !(usage & 1) || w != h || w < 256 || levels != 1) return 0;
    while (n > 1 && d9_samples(d->dev, fmt, n) != n) n /= 2;
    *zoom = n > 1 && z > 1 && w * z <= 8192 ? z : 0;
    return n > 1 ? n : 0;
}
/* PE2_BACKBUFFER=<times larger>[:<samples>[:<drawings>[:<shown>]]]: the back buffer, and a depth buffer used with it, are drawn that many times
   larger than the program was told, and antialiased although it asked for none, as a graphics driver's own settings do. For
   a game that knows points only, on a screen with two pixels to a point: what it draws is made of the screen's own pixels.
   <drawings>: how many times larger its flat drawings are made (art_zoom); <shown>: see art_fit. */
static uint32_t g_bbart; static float g_bbfit;
static uint32_t bb_zoom(uint32_t w, uint32_t h, uint32_t *samples) {
    static uint32_t z = 1, n = 0; static int once; if (!once) { once = 1; const char *e = getenv("PE2_BACKBUFFER"); if (e && sscanf(e, "%u:%u:%u:%f", &z, &n, &g_bbart, &g_bbfit) < 1) z = 1; if (!z || z > 4) z = 1; if (z < 2 || g_bbart > 8) g_bbart = 0; }
    *samples = n; return z > 1 && w * z <= 16384 && h * z <= 16384 ? z : 0;
}
/* a picture drawn over another one of another scale (src, dst: x, y, w, h in texels). 2 x 2 texels made
   one are their mean; one made 2 x 2 is repeated, so that what is copied there and back, however often, stays the same */
static void scale_copy(device *d, id<MTLTexture> st, uint32_t sl, uint32_t sf, const uint32_t *src, id<MTLTexture> dt, uint32_t dl, uint32_t df, const uint32_t *dst) {
    static NSMutableDictionary *pipes; static id<MTLLibrary> lib; static id<MTLSamplerState> smp, near;
    if (!lib) { NSError *e = nil; lib = [d->dev newLibraryWithSource:@"#include <metal_stdlib>\nusing namespace metal; struct V { float4 p [[position]]; float2 t; };"
        "vertex V v(uint i [[vertex_id]], constant float4 &r [[buffer(0)]]) { V o; float2 c = float2(i & 1, i >> 1); o.p = float4(c.x * 2 - 1, 1 - c.y * 2, 0, 1); o.t = r.xy + c * r.zw; return o; }"
        "fragment float4 f(V i [[stage_in]], texture2d<float> x [[texture(0)]], sampler s [[sampler(0)]]) { return x.sample(s, i.t, level(0)); }" options:nil error:&e];
        if (!lib) { fprintf(stderr, "d3d: scaled copy: %s\n", e.localizedDescription.UTF8String); return; }
        MTLSamplerDescriptor *sd = [MTLSamplerDescriptor new]; sd.minFilter = sd.magFilter = MTLSamplerMinMagFilterLinear; smp = [d->dev newSamplerStateWithDescriptor:sd]; sd.minFilter = sd.magFilter = MTLSamplerMinMagFilterNearest; near = [d->dev newSamplerStateWithDescriptor:sd]; [sd release]; pipes = [NSMutableDictionary new]; }
    NSNumber *k = @(dt.pixelFormat); id<MTLRenderPipelineState> p = pipes[k];
    if (!p) { MTLRenderPipelineDescriptor *pd = [MTLRenderPipelineDescriptor new]; id<MTLFunction> v = [lib newFunctionWithName:@"v"], f = [lib newFunctionWithName:@"f"]; pd.vertexFunction = v; pd.fragmentFunction = f; pd.colorAttachments[0].pixelFormat = dt.pixelFormat;
        NSError *e = nil; p = [d->dev newRenderPipelineStateWithDescriptor:pd error:&e]; [pd release]; [v release]; [f release]; if (!p) { fprintf(stderr, "d3d: scaled copy: %s\n", e.localizedDescription.UTF8String); return; } pipes[k] = p; [p release]; }
    id<MTLTexture> from = [st newTextureViewWithPixelFormat:st.pixelFormat textureType:MTLTextureType2D levels:NSMakeRange(sl, 1) slices:NSMakeRange(sf, 1)];
    float W = from.width, H = from.height, r[4] = {src[0] / W, src[1] / H, src[2] / W, src[3] / H};
    MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor]; rp.colorAttachments[0].texture = dt; rp.colorAttachments[0].level = dl; rp.colorAttachments[0].slice = df; rp.colorAttachments[0].loadAction = MTLLoadActionLoad; rp.colorAttachments[0].storeAction = MTLStoreActionStore;
    enc_end(d); cmd_begin(d); id<MTLRenderCommandEncoder> e = [d->cmd renderCommandEncoderWithDescriptor:rp];
    [e setRenderPipelineState:p]; [e setViewport:(MTLViewport){dst[0], dst[1], dst[2], dst[3], 0, 1}]; [e setVertexBytes:r length:sizeof r atIndex:0]; [e setFragmentTexture:from atIndex:0]; [e setFragmentSamplerState:dst[2] > src[2] ? near : smp atIndex:0];
    [e drawPrimitives:MTLPrimitiveTypeTriangleStrip vertexStart:0 vertexCount:4]; [e endEncoding]; [from release];
}
/* a picture of the size the program knows, to read an enlarged target back or to write into it; the caller releases it */
static id<MTLTexture> plain_size(device *d, res *t, uint32_t w, uint32_t h) {
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:t->fi->mtl width:w height:h mipmapped:NO]; td.usage = MTLTextureUsageShaderRead | MTLTextureUsageRenderTarget; td.storageMode = MTLStorageModePrivate; return [d->dev newTextureWithDescriptor:td];
}
/* Letters, icons and flat pieces are pictures of a few pixels, made for a screen of the program's own size; enlarged as they
   are shown, they are soft on a finer one. In A4R4G4B4, the format of drawings with soft edges and few colours (never
   photographs), they are made larger once, as they are uploaded: a smooth curve through their pixels, whose edges are then
   steepened between the lightest and the darkest of the pixels around. Where there are no soft edges, no more than 4 colours in
   3 x 3 pixels of 16 bits (drawings of 32 have soft ones), the outlines are carried on along their slant (Scale2x, twice), or they would keep their stairs. Texture
   coordinates have no unit: nothing else changes. */
static uint32_t art_zoom(uint32_t w, uint32_t h, uint32_t usage, uint32_t fmt) {
    return g_bbart && fmt == 26 && !usage && w >= 16 && h >= 16 && w * g_bbart <= 4096 && h * g_bbart <= 4096 ? g_bbart : 0;
}
/* A8R8G8B8 holds photographs too: a drawing (the pieces of Chessmaster's 2D boards) is known by what is in it, a cut-out
   shape with most of its pixels like the one beside. Its texture is then made anew, larger. */
static int art_flat(const uint8_t *m, uint32_t pitch, uint32_t w, uint32_t h) {
    uint32_t clear = 0, solid = 0, same = 0, n = 0;
    for (uint32_t y = 0; y < h; y++) { const uint8_t *p = m + (size_t)y * pitch; for (uint32_t x = 0; x < w; x++, p += 4) { if (p[3] < 8) { clear++; continue; } if (p[3] > 247) solid++; if (x + 1 < w && p[7] >= 8) { n++; int d = 0; for (int k = 0; k < 3; k++) d += abs(p[k] - p[k + 4]); same += d < 10; } } }
    return clear * 20 > w * h && solid * 20 > w * h && same * 10 > n * 6;
}
static void art_new(device *d, res *t) {
    g_zoom = g_bbart; res *n = tex_create(d, K_TEX, t->w, t->h, 1, t->levels, t->usage, t->fmt, t->pool); g_zoom = 0; if (!n) return;
    [t->tex release]; [t->view release]; t->tex = n->tex; t->view = n->view; n->tex = nil; n->view = nil; t->zoom = g_bbart; t->art = 1;
}
/* A square drawing that begins at the left and lower edges, of which the program shows a part (<shown>, 0.7 for Chessmaster) of
   the width and height and that is up to a twentieth larger than this part: the round icons of its menu are 47 pixels wide,
   44.8 are shown, and the circle was cut off at the right and the top; their blur hid it. Its size in pixels, or 0. */
static uint32_t art_fit(const res *t) {
    if (!(g_bbfit > 0 && g_bbfit < 1) || t->fmt != 26 || t->w != t->h || !t->shadow[0]) return 0;
    uint32_t x0 = t->w, x1 = 0, y0 = t->h, y1 = 0; for (uint32_t y = 0; y < t->h; y++) for (uint32_t x = 0; x < t->w; x++) if (((const uint16_t *)(t->shadow[0] + y * t->pitch[0]))[x] >> 12) { if (x < x0) x0 = x; if (x >= x1) x1 = x + 1; if (y < y0) y0 = y; if (y >= y1) y1 = y + 1; }
    uint32_t m = x1 > t->h - y0 ? x1 : t->h - y0, o = x1 > t->h - y0 ? t->h - y0 : x1; float shown = g_bbfit * t->w;
    return x0 <= 1 && y1 + 1 >= t->h && m > shown + .5f && m <= shown * 1.05f + 1 && o + 2 >= m ? m : 0;
}
static void art_draw(device *d, id<MTLTexture> src, id<MTLTexture> to, float z, int slant) {
    static id<MTLRenderPipelineState> p; static int bad; if (bad) return;
    if (!p) { NSError *e = nil; id<MTLLibrary> lib = [d->dev newLibraryWithSource:@"#include <metal_stdlib>\nusing namespace metal; typedef texture2d<float> T;"
        "vertex float4 v(uint i [[vertex_id]]) { return float4((i & 1) * 4.0 - 1, 1 - (i >> 1) * 4.0, 0, 1); }"
        "static float w(float x) { x = abs(x); return x < 1 ? (7 * x * x * x - 12 * x * x + 16.0 / 3) / 6 : x < 2 ? (-7.0 / 3 * x * x * x + 12 * x * x - 20 * x + 32.0 / 3) / 6 : 0; }"   /* Mitchell and Netravali's cubic */
        "static float4 at(T x, int2 p) { float4 c = x.read(uint2(clamp(p, int2(0), int2(x.get_width(), x.get_height()) - 1))); return c.a < 0.1 ? float4(0) : c; }"
        "static float4 epx(float4 v, float4 U, float4 D, float4 L, float4 R, int2 s) { float4 a = s.x ? R : L, b = s.y ? D : U; return all(a == b) && any(a != (s.x ? L : R)) && any(b != (s.y ? U : D)) ? a : v; }"
        "static float4 at2(T x, int2 P) { P = clamp(P, int2(0), 2 * int2(x.get_width(), x.get_height()) - 1); int2 p = P >> 1; return epx(at(x, p), at(x, p + int2(0, -1)), at(x, p + int2(0, 1)), at(x, p + int2(-1, 0)), at(x, p + int2(1, 0)), P & 1); }"
        "fragment float4 f(float4 q [[position]], T x [[texture(0)]], constant float2 &o_ [[buffer(0)]]) { float z = o_.x;"
        " float2 p = q.xy / z - 0.5, b = floor(p); float4 s = 0; float t = 0; float4 lo = 1, hi = 0; float3 clo = 1, chi = 0; int2 n = int2(x.get_width(), x.get_height());"
        " for (int j = -1; j < 3; j++) for (int i = -1; i < 3; i++) { float2 o = b + float2(i, j); float4 c = x.read(uint2(clamp(int2(o), int2(0), n - 1))); float k = w(p.x - o.x) * w(p.y - o.y); float4 m = float4(c.rgb * c.a, c.a); s += k * m; t += k;"
        "  if (all(abs(p - o) < 1.5)) { lo.a = min(lo.a, c.a); hi.a = max(hi.a, c.a); if (c.a > 0.1) { clo = min(clo, c.rgb); chi = max(chi, c.rgb); } } }"
        " s /= t; float3 c = s.a > 0.004 ? s.rgb / s.a : float3(0); if (any(clo > chi)) { clo = chi = c; } float g = 2.4;"
        " float a = hi.a > lo.a ? lo.a + (hi.a - lo.a) * saturate(((s.a - lo.a) / (hi.a - lo.a) - 0.5) * g + 0.5) : s.a;"
        " float3 r = max(chi - clo, 1e-4), u = saturate((c - clo) / r); u = saturate((u - 0.5) * g + 0.5); float4 soft = float4(clo + r * u, a); if (o_.y == 0) return soft;"
        " int2 P = int2(floor(q.xy / z)); float4 d[4]; int m = 0; for (int k = 0; k < 9; k++) { float4 v = at(x, P + int2(k % 3, k / 3) - 1); int f = 0; while (f < m && any(d[f] != v)) f++; if (f == m) { if (m == 4) return soft; d[m++] = v; } }"
        " int2 Q = int2(floor(q.xy / z * 4)), H = Q >> 1; float4 e = epx(at2(x, H), at2(x, H + int2(0, -1)), at2(x, H + int2(0, 1)), at2(x, H + int2(-1, 0)), at2(x, H + int2(1, 0)), Q & 1);"
        " return e.a > 0 ? e : float4(soft.rgb, 0); }" options:nil error:&e];
        MTLRenderPipelineDescriptor *pd = [MTLRenderPipelineDescriptor new]; id<MTLFunction> v = [lib newFunctionWithName:@"v"], f = [lib newFunctionWithName:@"f"]; pd.vertexFunction = v; pd.fragmentFunction = f; pd.colorAttachments[0].pixelFormat = to.pixelFormat;
        if (lib) p = [d->dev newRenderPipelineStateWithDescriptor:pd error:&e]; [pd release]; [v release]; [f release]; [lib release]; if (!p) { bad = 1; fprintf(stderr, "d3d: enlarged drawings: %s\n", e.localizedDescription.UTF8String); return; } }
    MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor]; rp.colorAttachments[0].texture = to; rp.colorAttachments[0].loadAction = MTLLoadActionDontCare; rp.colorAttachments[0].storeAction = MTLStoreActionStore;
    enc_end(d); cmd_begin(d); id<MTLRenderCommandEncoder> e = [d->cmd renderCommandEncoderWithDescriptor:rp];
    [e setRenderPipelineState:p]; [e setFragmentTexture:src atIndex:0]; [e setFragmentBytes:(float[]){z, slant} length:8 atIndex:0]; [e drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3]; [e endEncoding];
}
static void art_upload(device *d, id<MTLTexture> src, res *t) {   /* the smaller levels are made of the large one: the program's own are of sizes that now stand elsewhere */
    uint32_t z = t->zoom, m = art_fit(t);
    if (!m) art_draw(d, src, t->tex, z, t->fmt == 26);
    else { id<MTLTexture> all = plain_size(d, t, t->w * z, t->h * z); art_draw(d, src, all, z, 1); uint32_t to = (uint32_t)(g_bbfit * t->w * z) - 1;
        MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor]; rp.colorAttachments[0].texture = t->tex; rp.colorAttachments[0].loadAction = MTLLoadActionClear; rp.colorAttachments[0].storeAction = MTLStoreActionStore; rp.colorAttachments[0].clearColor = MTLClearColorMake(0, 0, 0, 0);
        enc_end(d); cmd_begin(d); [[d->cmd renderCommandEncoderWithDescriptor:rp] endEncoding];
        scale_copy(d, all, 0, 0, (uint32_t[]){0, (t->h - m) * z, m * z, m * z}, t->tex, 0, 0, (uint32_t[]){0, t->h * z - to, to, to}); [all release]; }
    if (t->levels > 1) { id<MTLBlitCommandEncoder> be = [d->cmd blitCommandEncoder]; [be generateMipmapsForTexture:t->tex]; [be endEncoding]; }
}
static void ms_drop(res *t) { [t->ms release]; t->ms = nil; t->samples = 0; t->ms_new = t->tex_new = t->st_new = 0; }   /* the commands that use it hold it */
static res *surface_for(res *t, uint32_t level, uint32_t face) {
    uint32_t i = face * t->levels + level;
    if (!t->sub_obj[i]) {
        res *s = res_new(t->kind == K_VOL ? K_VOLUME : K_SURF);
        s->parent = t; s->level = level; s->face = face; s->fmt = t->fmt; s->fi = t->fi; s->usage = t->usage; s->pool = t->pool;
        uint32_t dd; level_dims(t, level, &s->w, &s->h, &dd); s->d = dd;
        s->ref = 0;
        t->sub_obj[i] = s->obj;
    }
    return R(t->sub_obj[i]);
}
static res *surf_create(device *d, uint32_t w, uint32_t h, uint32_t fmt, uint32_t usage, uint32_t mstype, uint32_t zoom) {
    g_zoom = zoom; res *t = tex_create(d, K_TEX, w, h, 1, 1, usage, fmt, 0); g_zoom = 0;
    if (!t) return 0;
    if (mstype) ms_create(d, t, mstype, zoom);
    res *s = surface_for(t, 0, 0); s->ref = 1;
    return s;
}
static void readback(device *d, res *t, uint32_t l, uint32_t face) {
    uint32_t i = face * t->levels + l, pitch, rows; level_pitch(t, l, &pitch, &rows);
    uint32_t w, h, dd; level_dims(t, l, &w, &h, &dd);
    if (t->fi->cv || t->fi->depth || (t->zoom && t->small)) return;
    ms_resolve(d, t); id<MTLTexture> from = t->tex, one = nil;
    if (t->zoom) { from = one = plain_size(d, t, w, h); scale_copy(d, t->tex, 0, 0, (uint32_t[]){0, 0, w * t->zoom, h * t->zoom}, one, 0, 0, (uint32_t[]){0, 0, w, h}); }
    id<MTLBuffer> b = [d->dev newBufferWithLength:pitch * rows * dd options:MTLResourceStorageModeShared];
    enc_end(d); cmd_begin(d);
    id<MTLBlitCommandEncoder> be = [d->cmd blitCommandEncoder];
    [be copyFromTexture:from sourceSlice:face sourceLevel:l sourceOrigin:MTLOriginMake(0, 0, 0) sourceSize:MTLSizeMake(w, h, dd)
               toBuffer:b destinationOffset:0 destinationBytesPerRow:pitch destinationBytesPerImage:pitch * rows];
    [be endEncoding];
    cmd_commit(d, 1); cmd_begin(d);
    memcpy(t->shadow[i], b.contents, pitch * rows * dd);
    [b release]; [one release];
    t->gpu_dirty = 0;
}
static uint8_t *lock_sub(device *d, res *t, uint32_t l, uint32_t face, uint32_t *pitch_out, uint32_t *slice_out) {
    uint32_t i = face * t->levels + l, pitch, rows; level_pitch(t, l, &pitch, &rows);
    uint32_t w, h, dd; level_dims(t, l, &w, &h, &dd);
    if (!t->shadow[i]) { t->shadow[i] = SH_ALLOC(pitch * rows * dd); t->pitch[i] = pitch; t->slice[i] = pitch * rows; }
    if (t->gpu_dirty) readback(d, t, l, face);
    *pitch_out = pitch; if (slice_out) *slice_out = pitch * rows;
    return t->shadow[i];
}
static void convert_row(const fmtinfo *fi, const uint8_t *src, uint8_t *dst, uint32_t w) {
    const uint16_t *s = (const uint16_t *)src;
    if (fi->cv == CV_888) { for (uint32_t x = 0; x < w; x++) { dst[4 * x] = src[3 * x]; dst[4 * x + 1] = src[3 * x + 1]; dst[4 * x + 2] = src[3 * x + 2]; dst[4 * x + 3] = 255; } return; }
    for (uint32_t x = 0; x < w; x++) {
        uint16_t v = s[x]; uint8_t r, g, b, a;
        switch (fi->cv) {
        case CV_565: r = (v >> 11) * 255 / 31; g = ((v >> 5) & 63) * 255 / 63; b = (v & 31) * 255 / 31; a = 255; break;
        case CV_1555: a = v & 0x8000 ? 255 : 0; r = ((v >> 10) & 31) * 255 / 31; g = ((v >> 5) & 31) * 255 / 31; b = (v & 31) * 255 / 31; break;
        case CV_X1555: a = 255; r = ((v >> 10) & 31) * 255 / 31; g = ((v >> 5) & 31) * 255 / 31; b = (v & 31) * 255 / 31; break;
        default: a = (v >> 12) * 17; r = ((v >> 8) & 15) * 17; g = ((v >> 4) & 15) * 17; b = (v & 15) * 17;
        }
        dst[4 * x] = b; dst[4 * x + 1] = g; dst[4 * x + 2] = r; dst[4 * x + 3] = a;
    }
}
/* PE2_TEX_DIR=<folder>: each uncompressed picture a program loads in a texture, as a PNG named by its order, size and
   D3DFORMAT: which art a game draws with, and how fine it is */
static void dump_texture(const res *t, uint32_t l, uint32_t pitch, uint32_t w, uint32_t h) {
    static int no; const char *dir = getenv("PE2_TEX_DIR"); if (!dir || l || t->kind != K_TEX || !(t->fi->cv || t->fmt == 21 || t->fmt == 22)) return;
    uint32_t *px = malloc((size_t)w * h * 4); if (!px) return; const uint8_t *m = t->shadow[0];
    for (uint32_t y = 0; y < h; y++) { uint32_t *o = px + (size_t)y * w; if (t->fi->cv) convert_row(t->fi, m + y * pitch, (uint8_t *)o, w); else memcpy(o, m + y * pitch, w * 4); if (t->fmt == 22) for (uint32_t x = 0; x < w; x++) o[x] |= 0xff000000u; }
    CGDataProviderRef p = CGDataProviderCreateWithData(0, px, (size_t)w * h * 4, 0); CGColorSpaceRef cs = CGColorSpaceCreateDeviceRGB(); CGImageRef im = CGImageCreate(w, h, 8, 32, (size_t)w * 4, cs, kCGImageAlphaFirst | kCGBitmapByteOrder32Little, p, 0, false, kCGRenderingIntentDefault);
    char path[1024]; snprintf(path, sizeof path, "%s/tex_%04d_%ux%u_%x.png", dir, no++, w, h, t->fmt); CFURLRef u = CFURLCreateFromFileSystemRepresentation(0, (const UInt8 *)path, strlen(path), false); CGImageDestinationRef dst = CGImageDestinationCreateWithURL(u, CFSTR("public.png"), 1, 0);
    if (dst) { CGImageDestinationAddImage(dst, im, 0); CGImageDestinationFinalize(dst); CFRelease(dst); } CFRelease(u); CGImageRelease(im); CGColorSpaceRelease(cs); CGDataProviderRelease(p); free(px);
}
static void upload_sub(device *d, res *t, uint32_t l, uint32_t face) {
    uint32_t i = face * t->levels + l, pitch, rows; level_pitch(t, l, &pitch, &rows);
    uint32_t w, h, dd; level_dims(t, l, &w, &h, &dd);
    if (!t->shadow[i] || t->fi->depth) return;
    dump_texture(t, l, pitch, w, h);
    if (g_bbart && !t->art && !l && t->kind == K_TEX && t->fmt == 21 && !t->usage && !t->zoom && w >= 16 && h >= 16 && w <= 256 && h <= 256 && art_flat(t->shadow[i], pitch, w, h)) art_new(d, t);
    if (t->art && l) return;
    uint32_t dpitch = t->fi->cv ? w * 4 : pitch;
    id<MTLBuffer> b = [d->dev newBufferWithLength:dpitch * rows * dd options:MTLResourceStorageModeShared];
    if (t->fi->cv) { for (uint32_t z = 0; z < dd; z++) for (uint32_t y = 0; y < rows; y++) convert_row(t->fi, t->shadow[i] + z * pitch * rows + y * pitch, (uint8_t *)b.contents + z * dpitch * rows + y * dpitch, w); }
    else memcpy(b.contents, t->shadow[i], pitch * rows * dd);
    enc_end(d); cmd_begin(d); id<MTLTexture> one = t->zoom ? plain_size(d, t, w, h) : nil;
    id<MTLBlitCommandEncoder> be = [d->cmd blitCommandEncoder];
    [be copyFromBuffer:b sourceOffset:0 sourceBytesPerRow:dpitch sourceBytesPerImage:t->kind == K_VOL ? dpitch * rows : 0 sourceSize:MTLSizeMake(w, h, dd)
             toTexture:one ?: t->tex destinationSlice:face destinationLevel:l destinationOrigin:MTLOriginMake(0, 0, 0)];
    if ((t->usage & 0x400) && l == 0 && t->levels > 1 && !t->art) [be generateMipmapsForTexture:t->tex];
    [be endEncoding];
    [b release]; if (t->art) { art_upload(d, one, t); [one release]; } else if (one) { scale_copy(d, one, 0, 0, (uint32_t[]){0, 0, w, h}, t->tex, 0, 0, (uint32_t[]){0, 0, w * t->zoom, h * t->zoom}); [one release]; }
    t->ms_new = 0; t->tex_new = t->ms != nil;
}

/* ---------------- buffers ---------------- */
static backing *bk_new(device *d, uint32_t size) {
    for (backing **pp = &d->free_bk; *pp; pp = &(*pp)->next) {
        backing *b = *pp;
        if (b->size >= size && b->size <= size * 2 + 4096 && b->last_use <= atomic_load(&d->done)) { *pp = b->next; b->next = 0; return b; }
    }
    backing *b = calloc(1, sizeof *b);
    b->size = (size + 0xfff) & ~0xfffu;
    b->mem = P(pages_alloc(b->size));
    if (!b->mem) { fprintf(stderr, "d3d: out of low memory for a %u byte buffer\n", size); free(b); return 0; }
    b->buf = [d->dev newBufferWithBytesNoCopy:b->mem length:b->size options:MTLResourceStorageModeShared deallocator:nil];
    return b;
}
static void bk_retire(device *d, backing *b) { b->next = d->free_bk; d->free_bk = b; }

/* ---------------- device ---------------- */
static const char *DEV_M[] = {"QueryInterface","AddRef","Release","TestCooperativeLevel","GetAvailableTextureMem",
 "EvictManagedResources","GetDirect3D","GetDeviceCaps","GetDisplayMode","GetCreationParameters","SetCursorProperties",
 "SetCursorPosition","ShowCursor","CreateAdditionalSwapChain","GetSwapChain","GetNumberOfSwapChains","Reset","Present",
 "GetBackBuffer","GetRasterStatus","SetDialogBoxMode","SetGammaRamp","GetGammaRamp","CreateTexture","CreateVolumeTexture",
 "CreateCubeTexture","CreateVertexBuffer","CreateIndexBuffer","CreateRenderTarget","CreateDepthStencilSurface",
 "UpdateSurface","UpdateTexture","GetRenderTargetData","GetFrontBufferData","StretchRect","ColorFill",
 "CreateOffscreenPlainSurface","SetRenderTarget","GetRenderTarget","SetDepthStencilSurface","GetDepthStencilSurface",
 "BeginScene","EndScene","Clear","SetTransform","GetTransform","MultiplyTransform","SetViewport","GetViewport",
 "SetMaterial","GetMaterial","SetLight","GetLight","LightEnable","GetLightEnable","SetClipPlane","GetClipPlane",
 "SetRenderState","GetRenderState","CreateStateBlock","BeginStateBlock","EndStateBlock","SetClipStatus","GetClipStatus",
 "GetTexture","SetTexture","GetTextureStageState","SetTextureStageState","GetSamplerState","SetSamplerState",
 "ValidateDevice","SetPaletteEntries","GetPaletteEntries","SetCurrentTexturePalette","GetCurrentTexturePalette",
 "SetScissorRect","GetScissorRect","SetSoftwareVertexProcessing","GetSoftwareVertexProcessing","SetNPatchMode",
 "GetNPatchMode","DrawPrimitive","DrawIndexedPrimitive","DrawPrimitiveUP","DrawIndexedPrimitiveUP","ProcessVertices",
 "CreateVertexDeclaration","SetVertexDeclaration","GetVertexDeclaration","SetFVF","GetFVF","CreateVertexShader",
 "SetVertexShader","GetVertexShader","SetVertexShaderConstantF","GetVertexShaderConstantF","SetVertexShaderConstantI",
 "GetVertexShaderConstantI","SetVertexShaderConstantB","GetVertexShaderConstantB","SetStreamSource","GetStreamSource",
 "SetStreamSourceFreq","GetStreamSourceFreq","SetIndices","GetIndices","CreatePixelShader","SetPixelShader",
 "GetPixelShader","SetPixelShaderConstantF","GetPixelShaderConstantF","SetPixelShaderConstantI","GetPixelShaderConstantI",
 "SetPixelShaderConstantB","GetPixelShaderConstantB","DrawRectPatch","DrawTriPatch","DeletePatch","CreateQuery"};
static uint32_t g_dev_vt;

static void state_defaults(device *d) {
    dstate *s = &d->s; memset(s, 0, sizeof *s);
    uint32_t *rs = s->rs;
    rs[7] = d->pp[9] ? 1 : 0; rs[8] = 3; rs[9] = 2; rs[14] = 1; rs[16] = 1; rs[19] = 2; rs[20] = 1; rs[22] = 3; rs[23] = 4;
    rs[25] = 8; rs[37] = u_of(1.0f); rs[38] = u_of(1.0f); rs[53] = rs[54] = rs[55] = 1; rs[56] = 8;
    rs[58] = rs[59] = 0xffffffff; rs[60] = 0xffffffff; rs[136] = 1; rs[137] = 1; rs[141] = 1; rs[142] = 1; rs[145] = 1; rs[146] = 2;
    rs[154] = u_of(1.0f); rs[155] = u_of(1.0f); rs[158] = u_of(1.0f); rs[161] = 1; rs[162] = 0xffffffff; rs[166] = u_of(64.0f);
    rs[168] = 0xf; rs[171] = 1; rs[172] = 3; rs[173] = 1; rs[178] = u_of(1.0f); rs[179] = u_of(1.0f); rs[182] = u_of(1.0f);
    rs[186] = rs[187] = rs[188] = 1; rs[189] = 8; rs[190] = rs[191] = rs[192] = 0xf; rs[193] = 0xffffffff; rs[207] = 2; rs[208] = 1; rs[209] = 1;
    for (int i = 0; i < 8; i++) {
        uint32_t *t = s->tss[i];
        t[1] = i == 0 ? 4 : 1; t[2] = 2; t[3] = 1; t[4] = i == 0 ? 2 : 1; t[5] = 2; t[6] = 1; t[11] = i; t[26] = t[27] = t[28] = 1;
    }
    for (int i = 0; i < 20; i++) { uint32_t *m = s->samp[i]; m[1] = m[2] = m[3] = 1; m[5] = m[6] = 1; m[10] = 1; }
    for (int i = 0; i < 512; i++) for (int k = 0; k < 4; k++) s->xf[i][k * 5] = 1.0f;
    for (int i = 0; i < 16; i++) s->stream_freq[i] = 1;
    memset(d->light_set, 0, sizeof d->light_set); memset(d->light_on, 0, sizeof d->light_on);
}
static void set_default_viewport(device *d) {
    res *t = d->rt[0];
    d->s.vp[0] = d->s.vp[1] = 0; d->s.vp[2] = t ? t->w : 640; d->s.vp[3] = t ? t->h : 480; d->s.vpz[0] = 0; d->s.vpz[1] = 1;
    d->s.scissor[0] = d->s.scissor[1] = 0; d->s.scissor[2] = d->s.vp[2]; d->s.scissor[3] = d->s.vp[3];
}
/* The device's cursor: its picture becomes the Mac's pointer (w64/user32.m, the window layer; a build without it has
   none), so it moves with the mouse at once, whatever the game's frame rate. The pointer is where the mouse is:
   SetCursorPosition, which games call from their mouse messages, has nothing to move. */
__attribute__((weak)) void pe2_d3d_cursor(const uint32_t *px, int w, int h, int hx, int hy, double scale) { (void)px; (void)w; (void)h; (void)hx; (void)hy; (void)scale; }
__attribute__((weak)) void pe2_d3d_cursor_show(int on) { (void)on; }
static struct { uint32_t *px, w, h, hx, hy; } g_cur;
static void cursor_show(device *d) {   /* at the size it has on the game's screen, which is scaled to the window */
    if (!g_cur.px) return;
    CGSize v = d->layer.bounds.size; double k = d->pp[0] && d->pp[1] ? fmin(v.width / d->pp[0], v.height / d->pp[1]) : 1; if (!(k > 0.1 && k < 10)) k = 1;
    TR("d3d: cursor %ux%u, hot spot %u,%u, scale %.2f\n", g_cur.w, g_cur.h, g_cur.hx, g_cur.hy, k);
    pe2_d3d_cursor(g_cur.px, (int)g_cur.w, (int)g_cur.h, (int)g_cur.hx, (int)g_cur.hy, k);
}
static void make_backbuffer(device *d) {
    uint32_t w = d->pp[0], h = d->pp[1];
    if (!w || !h) { int cw, ch; pe2_window_size(d->hwnd, &cw, &ch); w = cw; h = ch; d->pp[0] = w; d->pp[1] = h; }
    uint32_t f = d->pp[2] == 22 || d->pp[2] == 0 ? 21 : d->pp[2];
    uint32_t n, z = bb_zoom(w, h, &n), own = d->pp[4] < 2 && n > 1;
    d->bb = surf_create(d, w, h, f, 1, own ? n : d->pp[4], z);
    d->ds_auto = d->pp[9] ? surf_create(d, w, h, d->pp[10], 2, own ? n : d->pp[4], z) : 0;
    if (own) { d->bb->parent->unasked = 1; if (d->ds_auto) d->ds_auto->parent->unasked = 1; }
    if (z) fprintf(stderr, "d3d: the back buffer is drawn %u times larger: %ux%u\n", z, w * z, h * z);
    d->rt[0] = d->bb; d->ds = d->ds_auto;
    d->layer.drawableSize = CGSizeMake(w * (z ?: 1), h * (z ?: 1)); [CATransaction flush];   /* this thread never sleeps in a run loop: send the change now */
    extern void pe2_set_mode(gp, int, int);
    pe2_set_mode(d->hwnd, d->pp[8] ? 0 : w, d->pp[8] ? 0 : h);      /* exclusive fullscreen: the display is now this mode; 0: windowed */
    cursor_show(d);
    set_default_viewport(d);
}
COM(IDirect3D9, CreateDevice, 7) {
    @autoreleasepool {
        uint32_t ppv[14]; gp ph = pp_in(ppv, P(a[5])); uint32_t *pp = ppv;
        fprintf(stderr, "d3d: CreateDevice %ux%u fmt %u windowed %u depth %u/%u\n", pp[0], pp[1], pp[2], pp[8], pp[9], pp[10]);
        device *d = calloc(1, sizeof *d); g_dev = d;
        d->dev = MTLCreateSystemDefaultDevice(); d->q = [d->dev newCommandQueue];
        memcpy(d->pp, pp, 56); d->hwnd = ph ? ph : a[3];
        d->layer = [pe2_window_layer(d->hwnd) retain];
        if (!d->layer) { fprintf(stderr, "d3d: no window layer\n"); return D3DERR_INVALIDCALL; }
        d->layer.device = d->dev; d->layer.pixelFormat = MTLPixelFormatBGRA8Unorm; d->layer.framebufferOnly = NO;
        d->layer.displaySyncEnabled = pp[13] != 0x80000000u && !getenv("PE2_NO_VSYNC");
        [CATransaction flush];   /* the layer's device and format reach the compositor; without it every frame was dropped (presentedTime 0) */
        d->inflight = dispatch_semaphore_create(2);
        d->libs = [NSMutableDictionary new]; d->pipes = [NSMutableDictionary new]; d->dss = [NSMutableDictionary new];
        d->samplers = [NSMutableDictionary new]; d->fvfdecls = [NSMutableDictionary new];
        for (int i = 0; i < 3; i++) d->ring[i] = [d->dev newBufferWithLength:32u << 20 options:MTLResourceStorageModeShared];
        cmd_begin(d);
        make_backbuffer(d);
        state_defaults(d);
        set_default_viewport(d);   /* state_defaults clears the state, and the default viewport is the whole back buffer */
        if (!g_dev_vt) g_dev_vt = com_vtable("IDirect3DDevice9", DEV_M, 119);
        uint32_t *o = com_new(g_dev_vt, 16); d->obj = LO32(o);
        PUTOBJ(a[6], d->obj);
        fprintf(stderr, "d3d: Metal device %s\n", d->dev.name.UTF8String);
        return D3D_OK;
    }
}

#define DEV device *d = g_dev; (void)d
/* The device answers only as itself (IUnknown, IDirect3DDevice9). It answered yes to everything, and D3DX asks for
   IDirect3DDevice9Ex before it makes a texture: on a 9Ex device D3DPOOL_MANAGED does not exist, so every managed
   texture (all of Battle vs Chess's .dds files: logos, fonts, interface, cursor) failed with D3DERR_INVALIDCALL and
   the screen stayed black. A yes also took a reference, as COM wants: the caller releases what it got. */
COM(IDirect3DDevice9, QueryInterface, 3) {
    static const uint8_t IUNK[16] = {0,0,0,0, 0,0, 0,0, 0xc0,0,0,0,0,0,0,0x46};
    static const uint8_t IDEV9[16] = {0x96,0x3b,0x22,0xd0, 0x7a,0xbf, 0xfd,0x43, 0x92,0xbd,0xa4,0x3b,0x0d,0x82,0xb9,0xeb};
    const uint8_t *iid = a[1] ? P(a[1]) : 0;
    if (iid && (!memcmp(iid, IUNK, 16) || !memcmp(iid, IDEV9, 16))) { PUTOBJ(a[2], a[0]); ((uint32_t *)P(a[0]))[CO_REF]++; return 0; }
    if (a[2]) *(uint32_t *)P(a[2]) = 0;
    return E_NOINTERFACE;
}
COM(IDirect3DDevice9, AddRef, 1) { return ++((uint32_t *)P(a[0]))[CO_REF]; }
COM(IDirect3DDevice9, Release, 1) { uint32_t *o = P(a[0]); return o[CO_REF] ? --o[CO_REF] : 0; }
COM(IDirect3DDevice9, TestCooperativeLevel, 1) { return D3D_OK; }
COM(IDirect3DDevice9, GetAvailableTextureMem, 1) { return 256u << 20; }
COM(IDirect3DDevice9, EvictManagedResources, 1) { return D3D_OK; }
extern uint32_t pe2_d3d9_obj;
COM(IDirect3DDevice9, GetDirect3D, 2) { PUTOBJ(a[1], pe2_d3d9_obj); if (pe2_d3d9_obj) ((uint32_t *)P(pe2_d3d9_obj))[CO_REF]++; return pe2_d3d9_obj ? D3D_OK : D3DERR_INVALIDCALL; }
COM(IDirect3DDevice9, GetDeviceCaps, 2) { pe2_d3d_caps(P(a[1])); return D3D_OK; }
COM(IDirect3DDevice9, GetDisplayMode, 3) { DEV; uint32_t *m = P(a[2]); m[0] = d->pp[0]; m[1] = d->pp[1]; m[2] = 60; m[3] = 22; return D3D_OK; }
COM(IDirect3DDevice9, GetCreationParameters, 2) { DEV; uint32_t *c = P(a[1]); c[0] = 0; c[1] = 1; PUTPTR(A32(c + 2), d->hwnd); c[2 + sizeof(gp) / 4] = 0x40; return D3D_OK; }
COM(IDirect3DDevice9, SetCursorProperties, 4) { @autoreleasepool { DEV;   /* (device, hot spot x, y, surface) */
    res *s = R(a[3]); if (!s || !s->parent || (s->parent->fmt != 21 && s->parent->fmt != 22)) return D3DERR_INVALIDCALL;
    uint32_t w, h, dd, pitch; level_dims(s->parent, s->level, &w, &h, &dd); if (w > 256 || h > 256) return D3DERR_INVALIDCALL;
    const uint8_t *m = lock_sub(d, s->parent, s->level, s->face, &pitch, 0); uint32_t *px = malloc(w * h * 4); if (!px) return D3DERR_INVALIDCALL;
    for (uint32_t y = 0; y < h; y++) { memcpy(px + y * w, m + y * pitch, w * 4); if (s->parent->fmt == 22) for (uint32_t x = 0; x < w; x++) px[y * w + x] |= 0xff000000u; }
    free(g_cur.px); g_cur.px = px; g_cur.w = w; g_cur.h = h; g_cur.hx = a[1]; g_cur.hy = a[2]; cursor_show(d); return D3D_OK; } }
COM(IDirect3DDevice9, SetCursorPosition, 4) { return 0; }
COM(IDirect3DDevice9, ShowCursor, 2) { static uint32_t on; uint32_t was = on; on = a[1] != 0; if (on != was) pe2_d3d_cursor_show((int)on); return was; }   /* games call it every frame */
COM(IDirect3DDevice9, GetNumberOfSwapChains, 1) { return 1; }
COM(IDirect3DDevice9, SetDialogBoxMode, 2) { return D3D_OK; }
COM(IDirect3DDevice9, SetGammaRamp, 4) { return 0; }
COM(IDirect3DDevice9, GetGammaRamp, 3) { uint16_t *r = P(a[2]); for (int i = 0; i < 256; i++) r[i] = r[256 + i] = r[512 + i] = i * 257; return 0; }
COM(IDirect3DDevice9, GetRasterStatus, 3) { memset(P(a[2]), 0, 8); return D3D_OK; }
COM(IDirect3DDevice9, SetSoftwareVertexProcessing, 2) { return D3D_OK; }
COM(IDirect3DDevice9, GetSoftwareVertexProcessing, 1) { return 0; }
COM(IDirect3DDevice9, SetNPatchMode, 2) { return D3D_OK; }
COM(IDirect3DDevice9, GetNPatchMode, 1) { return 0; }
COM(IDirect3DDevice9, ValidateDevice, 2) { if (a[1]) *(uint32_t *)P(a[1]) = 1; return D3D_OK; }
COM(IDirect3DDevice9, SetPaletteEntries, 3) { return D3D_OK; }
COM(IDirect3DDevice9, GetPaletteEntries, 3) { return D3DERR_INVALIDCALL; }
COM(IDirect3DDevice9, SetCurrentTexturePalette, 2) { return D3D_OK; }
COM(IDirect3DDevice9, GetCurrentTexturePalette, 2) { *(uint32_t *)P(a[1]) = 0; return D3D_OK; }
COM(IDirect3DDevice9, SetClipStatus, 2) { return D3D_OK; }
COM(IDirect3DDevice9, GetClipStatus, 2) { memset(P(a[1]), 0, 8); return D3D_OK; }
COM(IDirect3DDevice9, BeginScene, 1) { DEV; d->in_scene = 1; return D3D_OK; }
COM(IDirect3DDevice9, EndScene, 1) { DEV; d->in_scene = 0; return D3D_OK; }
COM(IDirect3DDevice9, CreateAdditionalSwapChain, 3) { return D3DERR_NOTAVAILABLE; }
COM(IDirect3DDevice9, ProcessVertices, 7) { return D3DERR_INVALIDCALL; }
COM(IDirect3DDevice9, DrawRectPatch, 4) { return D3DERR_INVALIDCALL; }
COM(IDirect3DDevice9, DrawTriPatch, 4) { return D3DERR_INVALIDCALL; }
COM(IDirect3DDevice9, DeletePatch, 2) { return D3D_OK; }

/* ---------------- swap chain / present ---------------- */
static uint32_t swapchain(device *d) { if (!d->swap) { res *r = res_new(K_SWAP); d->swap = r->obj; } return d->swap; }
COM(IDirect3DDevice9, GetSwapChain, 3) { DEV; uint32_t s = swapchain(d); ((uint32_t *)P(s))[CO_REF]++; PUTOBJ(a[2], s); return D3D_OK; }
COM(D3DSwap, QueryInterface, 3) { PUTOBJ(a[2], a[0]); return 0; }
COM(D3DSwap, AddRef, 1) { return ++((uint32_t *)P(a[0]))[CO_REF]; }
COM(D3DSwap, Release, 1) { uint32_t *o = P(a[0]); return o[CO_REF] ? --o[CO_REF] : 0; }
COM(D3DSwap, GetDevice, 2) { PUTOBJ(a[1], g_dev->obj); ((uint32_t *)P(g_dev->obj))[CO_REF]++; return D3D_OK; }
COM(D3DSwap, GetPresentParameters, 2) { pp_out(P(a[1]), g_dev->pp, g_dev->hwnd); return D3D_OK; }
COM(D3DSwap, GetDisplayMode, 2) { DEV; uint32_t *m = P(a[1]); m[0] = d->pp[0]; m[1] = d->pp[1]; m[2] = 60; m[3] = 22; return D3D_OK; }
COM(D3DSwap, GetRasterStatus, 2) { memset(P(a[1]), 0, 8); return D3D_OK; }
COM(D3DSwap, GetBackBuffer, 4) { DEV; d->bb->ref++; PUTOBJ(a[3], d->bb->obj); return D3D_OK; }
COM(D3DSwap, GetFrontBufferData, 2) { return D3D_OK; }
static int g_frames; static double g_t0;
/* Frame dump: with PE2_SHOT_DIR set, the back buffer is written as PNG every PE2_SHOT_EVERY frames (default 300).
   This is the frame the game rendered, not a photo of the screen. */
static void dump_frame(device *d, uint64_t n) {
    res *bt = d->bb->parent; uint32_t w = bt->w * (bt->zoom ?: 1), h = bt->h * (bt->zoom ?: 1);
    id<MTLBuffer> b = [d->dev newBufferWithLength:w * h * 4 options:MTLResourceStorageModeShared];
    id<MTLBlitCommandEncoder> be = [d->cmd blitCommandEncoder];
    [be copyFromTexture:bt->tex sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0, 0, 0) sourceSize:MTLSizeMake(w, h, 1)
               toBuffer:b destinationOffset:0 destinationBytesPerRow:w * 4 destinationBytesPerImage:w * h * 4];
    [be endEncoding];
    cmd_commit(d, 1); cmd_begin(d);
    CGColorSpaceRef cs = CGColorSpaceCreateDeviceRGB();
    CGContextRef ctx = CGBitmapContextCreate(b.contents, w, h, 8, w * 4, cs, kCGImageAlphaNoneSkipFirst | kCGBitmapByteOrder32Little);
    CGImageRef img = CGBitmapContextCreateImage(ctx);
    char path[1024]; snprintf(path, sizeof path, "%s/frame_%06llu.png", getenv("PE2_SHOT_DIR"), n);
    CFURLRef url = CFURLCreateFromFileSystemRepresentation(0, (const UInt8 *)path, strlen(path), false);
    CGImageDestinationRef dst = CGImageDestinationCreateWithURL(url, kUTTypePNG, 1, 0);
    CGImageDestinationAddImage(dst, img, 0); CGImageDestinationFinalize(dst);
    CFRelease(dst); CFRelease(url); CGImageRelease(img); CGContextRelease(ctx); CGColorSpaceRelease(cs); [b release];
    fprintf(stderr, "d3d: wrote %s\n", path);
}
static uint64_t g_total_frames;
uint64_t pe2_frame_no(void) { return g_total_frames; }
/* A frame rate limit. Games of the Direct3D 9 years ran at the 60 Hz of their screens with vertical sync; on a Mac
   the layer syncs to the display (120 Hz with ProMotion) or not at all, and a game made for 60 can misbehave far
   above it (Battle vs Chess at 400 frames per second: menus that stop taking keys) while it keeps a core and the GPU
   busy for nothing. With vertical sync asked (any interval but IMMEDIATE) frames are held to 60 per second;
   PE2_MAX_FPS sets another limit (30, 120...) or, at 0, none; it applies to a game that asked for no sync too. */
static void frame_cap(device *d) {
    static double cap = -1, next;
    if (cap < 0) { const char *e = getenv("PE2_MAX_FPS"); cap = e ? atof(e) : -2; if (e) fprintf(stderr, "d3d: frame rate limit %g\n", cap); }
    double fps = cap >= 0 ? cap : (d->pp[13] != 0x80000000u ? 60 : 0);
    if (fps <= 0) { next = 0; return; }
    double per = 1.0 / fps, now = CACurrentMediaTime();
    if (next == 0 || now > next + per) next = now;   /* late by more than a frame: start again from now, no catching up */
    next += per;
    if (next > now) usleep((useconds_t)((next - now) * 1e6));
}
/* src: the part of the back buffer to show, dst: where in the window's client area it goes, 0 = all. What falls outside the
   window is cut off, not squeezed in: Chessmaster keeps a back buffer of the screen's size, draws as much as its window
   needs and presents the whole at its own size. The drawable takes the size of the part shown, the layer stretches it. */
static uint32_t present(device *d, const int32_t *src, const int32_t *dst) {
    @autoreleasepool {
        enc_end(d); cmd_begin(d); ms_resolve(d, d->bb->parent);
        g_total_frames++;
        if (g_total_frames % 600 == 2 && getenv("PE2_LAYER_TRACE") && pe2_layer_trace) pe2_layer_trace(d->layer);   /* where the game's layer is */
        if (getenv("PE2_SHOT_DIR")) { int every = getenv("PE2_SHOT_EVERY") ? atoi(getenv("PE2_SHOT_EVERY")) : 300; if (every > 0 && g_total_frames % every == 0) dump_frame(d, g_total_frames); }
        if (pe2_present_surface && pe2_present_surface(d->layer, d->bb->parent->tex, d->cmd, 0)) goto shown;
        uint32_t sx = 0, sy = 0, sw = d->bb->parent->w, sh = d->bb->parent->h;
        if (src && src[0] >= 0 && src[1] >= 0 && src[2] > src[0] && src[3] > src[1] && (uint32_t)src[2] <= sw && (uint32_t)src[3] <= sh) { sx = (uint32_t)src[0]; sy = (uint32_t)src[1]; sw = (uint32_t)src[2] - sx; sh = (uint32_t)src[3] - sy; }
        if (dst && d->pp[8] && dst[0] <= 0 && dst[1] <= 0) {   /* a window larger than dst still gets the picture stretched over it */
            int cw, ch; pe2_window_size(d->hwnd, &cw, &ch); int dw = dst[2] - dst[0], dh = dst[3] - dst[1];
            if (dst[2] >= cw && dst[3] >= ch && (dw > cw || dh > ch)) {
                sx += (uint32_t)((int64_t)-dst[0] * sw / dw); sy += (uint32_t)((int64_t)-dst[1] * sh / dh);
                sw = (uint32_t)((int64_t)cw * sw / dw); sh = (uint32_t)((int64_t)ch * sh / dh); if (!sw) sw = 1; if (!sh) sh = 1;
            }
        }
        { uint32_t z = d->bb->parent->zoom ?: 1; sx *= z; sy *= z; sw *= z; sh *= z; }
        { CGSize z = d->layer.drawableSize; if (z.width != sw || z.height != sh) { d->layer.drawableSize = CGSizeMake(sw, sh); [CATransaction flush]; } }
        id<CAMetalDrawable> dr = [d->layer nextDrawable];
        if (dr) {
            id<MTLBlitCommandEncoder> be = [d->cmd blitCommandEncoder];
            res *bt = d->bb->parent;
            uint32_t w = sw < dr.texture.width ? sw : (uint32_t)dr.texture.width, h = sh < dr.texture.height ? sh : (uint32_t)dr.texture.height;
            { static int said; if (!said++) fprintf(stderr, "d3d: present %ux%u format %lu -> drawable %lux%lu format %lu\n", bt->w, bt->h, (unsigned long)bt->tex.pixelFormat, (unsigned long)dr.texture.width, (unsigned long)dr.texture.height, (unsigned long)dr.texture.pixelFormat); }
            [be copyFromTexture:bt->tex sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(sx, sy, 0) sourceSize:MTLSizeMake(w, h, 1)
                      toTexture:dr.texture destinationSlice:0 destinationLevel:0 destinationOrigin:MTLOriginMake(0, 0, 0)];
            [be endEncoding];
            if (g_total_frames % 600 == 3 && getenv("PE2_LAYER_TRACE")) [dr addPresentedHandler:^(id<MTLDrawable> x) { fprintf(stderr, "d3d: drawable presented at %.3f (0 = never shown)\n", x.presentedTime); }];
            [d->cmd presentDrawable:dr];
        }
        shown:;
        dispatch_semaphore_t sem = d->inflight;
        dispatch_semaphore_wait(sem, DISPATCH_TIME_FOREVER);
        [d->cmd addCompletedHandler:^(id<MTLCommandBuffer> cb) { if (cb.status == MTLCommandBufferStatusError) { static int said; if (said++ < 3) fprintf(stderr, "d3d: frame command buffer failed: %s\n", cb.error.localizedDescription.UTF8String); } dispatch_semaphore_signal(sem); }];   /* a failed buffer drops its frame */
        d->ring_use[d->ring_idx] = d->submit;
        cmd_commit(d, 0);
        /* next frame's transient data goes to the next ring; wait if that ring is still in use */
        d->ring_idx = (d->ring_idx + 1) % 3; d->ring_off = 0;
        wait_for(d, d->ring_use[d->ring_idx]);
        cmd_begin(d);
        g_frames++;
        frame_cap(d);
        double now = CACurrentMediaTime();
        if (!g_t0) g_t0 = now;
        static double last, longest; static int late; if (last) { double t = now - last; if (t > longest) longest = t; late += t > .025; } last = now;   /* late: a 60 Hz screen showed the frame before it twice */
        if (now - g_t0 >= 5.0) { fprintf(stderr, "d3d: %.1f fps, %llu draws/frame, longest frame %.0f ms, %d late, GPU %.1f ms a frame\n", g_frames / (now - g_t0), d->draws / (g_frames ? g_frames : 1), longest * 1000, late, atomic_exchange(&g_gpu_us, 0) / 1000.0 / (g_frames ? g_frames : 1)); longest = 0; late = 0; g_frames = 0; d->draws = 0; g_t0 = now; }
        extern void pe2_pump_events(void); extern void pe2_autoclick_frame(uint64_t);
        pe2_autoclick_frame(g_total_frames);
        pe2_pump_events();
    }
    return D3D_OK;
}
COM(IDirect3DDevice9, Present, 5) { return present(g_dev, a[1] ? P(a[1]) : 0, a[2] ? P(a[2]) : 0); }
COM(D3DSwap, Present, 6) { return present(g_dev, a[1] ? P(a[1]) : 0, a[2] ? P(a[2]) : 0); }
COM(IDirect3DDevice9, GetBackBuffer, 5) { DEV; d->bb->ref++; PUTOBJ(a[4], d->bb->obj); return D3D_OK; }
COM(IDirect3DDevice9, Reset, 2) {
    @autoreleasepool { DEV; uint32_t ppv[14]; pp_in(ppv, P(a[1])); uint32_t *pp = ppv;
    fprintf(stderr, "d3d: Reset %ux%u fmt %u windowed %u interval %#x\n", pp[0], pp[1], pp[2], pp[8], pp[13]);
    /* the presentation interval of the new parameters: a game that made its device without vertical sync (a small
       windowed device to read the adapter, Battle vs Chess) and Reset it for the screen with it kept running unsynced */
    d->layer.displaySyncEnabled = pp[13] != 0x80000000u && !getenv("PE2_NO_VSYNC");
    cmd_commit(d, 1);
    memcpy(d->pp, pp, 56);
    if (d->bb) ms_drop(d->bb->parent); if (d->ds_auto) ms_drop(d->ds_auto->parent);   /* large, and the program has given them back */
    cmd_begin(d);
    for (int i = 1; i < 4; i++) d->rt[i] = 0;
    make_backbuffer(d);
    state_defaults(d);
    set_default_viewport(d);
    return D3D_OK; }
}

/* ---------------- resource creation ---------------- */
static uint32_t out_obj(gp pp, res *r) { if (!r) return D3DERR_INVALIDCALL; PUTOBJ(pp, r->obj); return D3D_OK; }
COM(IDirect3DDevice9, CreateTexture, 9) { @autoreleasepool { DEV; TR("d3d: CreateTexture %ux%u lv %u usage %#x fmt %#x pool %u\n", a[1], a[2], a[3], a[4], a[5], a[6]); uint32_t zoom = 0, aa = aa_target(d, K_TEX, a[1], a[2], a[3], a[4], a[5], &zoom), art = aa ? 0 : art_zoom(a[1], a[2], a[4], a[5]); g_zoom = art ?: zoom; res *t = tex_create(d, K_TEX, a[1], a[2], 1, a[3], a[4], a[5], a[6]); g_zoom = 0; if (t && art) t->art = 1; if (t && aa) { ms_create(d, t, aa, zoom); t->forced = t->ms != nil; if (zoom) { MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:t->fi->mtl width:t->w height:t->h mipmapped:NO]; td.usage = MTLTextureUsageShaderRead | MTLTextureUsageRenderTarget; td.storageMode = MTLStorageModePrivate; t->small = [d->dev newTextureWithDescriptor:td]; } } return out_obj(a[7], t); } }
COM(IDirect3DDevice9, CreateVolumeTexture, 10) { @autoreleasepool { DEV; return out_obj(a[8], tex_create(d, K_VOL, a[1], a[2], a[3], a[4], a[5], a[6], a[7])); } }
COM(IDirect3DDevice9, CreateCubeTexture, 8) { @autoreleasepool { DEV; return out_obj(a[6], tex_create(d, K_CUBE, a[1], a[1], 1, a[2], a[3], a[4], a[5])); } }
COM(IDirect3DDevice9, CreateRenderTarget, 9) { @autoreleasepool { DEV; return out_obj(a[7], surf_create(d, a[1], a[2], a[3], 1, a[4], 0)); } }
COM(IDirect3DDevice9, CreateDepthStencilSurface, 9) { @autoreleasepool { DEV; return out_obj(a[7], surf_create(d, a[1], a[2], a[3], 2, a[4], 0)); } }
COM(IDirect3DDevice9, CreateOffscreenPlainSurface, 7) { @autoreleasepool { DEV; return out_obj(a[5], surf_create(d, a[1], a[2], a[3], 0, 0, 0)); } }
static res *buf_create(device *d, int kind, uint32_t len, uint32_t usage, uint32_t fmt_or_fvf, uint32_t pool) {
    res *b = res_new(kind);
    b->size = len ? len : 4; b->usage = usage; b->fvf = fmt_or_fvf; b->fmt = fmt_or_fvf; b->pool = pool;
    b->bk = bk_new(d, b->size);
    return b->bk ? b : 0;
}
COM(IDirect3DDevice9, CreateVertexBuffer, 7) { @autoreleasepool { DEV; return out_obj(a[5], buf_create(d, K_VB, a[1], a[2], a[3], a[4])); } }
COM(IDirect3DDevice9, CreateIndexBuffer, 7) { @autoreleasepool { DEV; return out_obj(a[5], buf_create(d, K_IB, a[1], a[2], a[3], a[4])); } }

/* the last reference to an antialiased surface is gone: its samples, up to 16 times a picture, go unless it is still bound */
static void ms_unused(res *s) { device *d = g_dev; for (int i = 0; i < 4; i++) if (d->rt[i] == s) return; if (d->ds == s || d->bb == s || d->ds_auto == s) return; ms_drop(s->parent); }
#define RESCOMMON(I) \
    COM(I, QueryInterface, 3) { PUTOBJ(a[2], a[0]); R(a[0])->ref++; return 0; } \
    COM(I, AddRef, 1) { return ++R(a[0])->ref; } \
    COM(I, Release, 1) { res *r = R(a[0]); if (r->ref) r->ref--; if (!r->ref && r->kind == K_SURF && r->parent->ms) ms_unused(r); return r->ref; } \
    COM(I, GetDevice, 2) { PUTOBJ(a[1], g_dev->obj); return D3D_OK; } \
    COM(I, SetPrivateData, 5) { return D3D_OK; } \
    COM(I, GetPrivateData, 4) { return 0x88760866u; } \
    COM(I, FreePrivateData, 2) { return D3D_OK; } \
    COM(I, SetPriority, 2) { return 0; } \
    COM(I, GetPriority, 1) { return 0; } \
    COM(I, PreLoad, 1) { return 0; }
RESCOMMON(D3DSurface) RESCOMMON(D3DTexture) RESCOMMON(D3DCube) RESCOMMON(D3DVolTex) RESCOMMON(D3DVB) RESCOMMON(D3DIB)
COM(D3DSurface, GetType, 1) { return 1; }
COM(D3DTexture, GetType, 1) { return 3; }
COM(D3DCube, GetType, 1) { return 5; }
COM(D3DVolTex, GetType, 1) { return 4; }
COM(D3DVB, GetType, 1) { return 6; }
COM(D3DIB, GetType, 1) { return 7; }
#define BASETEX(I) \
    COM(I, SetLOD, 2) { return 0; } COM(I, GetLOD, 1) { return 0; } \
    COM(I, GetLevelCount, 1) { return R(a[0])->levels; } \
    COM(I, SetAutoGenFilterType, 2) { return D3D_OK; } COM(I, GetAutoGenFilterType, 1) { return 2; } \
    COM(I, GenerateMipSubLevels, 1) { @autoreleasepool { res *t = R(a[0]); device *d = g_dev; enc_end(d); cmd_begin(d); if (t->levels > 1) { id<MTLBlitCommandEncoder> be = [d->cmd blitCommandEncoder]; [be generateMipmapsForTexture:t->tex]; [be endEncoding]; } return 0; } }
BASETEX(D3DTexture) BASETEX(D3DCube) BASETEX(D3DVolTex)

static void level_desc(res *t, uint32_t l, uint32_t *o) {
    uint32_t w, h, dd; level_dims(t, l, &w, &h, &dd);
    o[0] = t->fmt; o[1] = 1; o[2] = t->usage; o[3] = t->pool; o[4] = 0; o[5] = 0; o[6] = w; o[7] = h;
}
COM(D3DTexture, GetLevelDesc, 3) { res *t = R(a[0]); if (a[1] >= t->levels) return D3DERR_INVALIDCALL; level_desc(t, a[1], P(a[2])); return D3D_OK; }
COM(D3DCube, GetLevelDesc, 3) { res *t = R(a[0]); if (a[1] >= t->levels) return D3DERR_INVALIDCALL; level_desc(t, a[1], P(a[2])); return D3D_OK; }
COM(D3DVolTex, GetLevelDesc, 3) { res *t = R(a[0]); uint32_t w, h, dd; level_dims(t, a[1], &w, &h, &dd); uint32_t *o = P(a[2]); o[0] = t->fmt; o[1] = 2; o[2] = t->usage; o[3] = t->pool; o[4] = w; o[5] = h; o[6] = dd; return D3D_OK; }
COM(D3DTexture, GetSurfaceLevel, 3) { res *t = R(a[0]); if (a[1] >= t->levels) return D3DERR_INVALIDCALL; res *s = surface_for(t, a[1], 0); s->ref++; PUTOBJ(a[2], s->obj); return D3D_OK; }
COM(D3DCube, GetCubeMapSurface, 4) { res *t = R(a[0]); res *s = surface_for(t, a[2], a[1]); s->ref++; PUTOBJ(a[3], s->obj); return D3D_OK; }
COM(D3DVolTex, GetVolumeLevel, 3) { res *t = R(a[0]); res *s = surface_for(t, a[1], 0); s->ref++; PUTOBJ(a[2], s->obj); return D3D_OK; }
static uint32_t lock_rect(res *t, uint32_t l, uint32_t face, gp lr, gp rect) {
    uint32_t pitch; device *d = g_dev;
    @autoreleasepool {
        uint8_t *p = lock_sub(d, t, l, face, &pitch, 0);
        if (rect) { int32_t *rc = P(rect); p += t->fi->block == 4 ? (rc[1] / 4) * pitch + (rc[0] / 4) * t->fi->bpp : rc[1] * pitch + rc[0] * t->fi->bpp; }
        uint32_t *o = P(lr); o[0] = pitch; PUTPTR(lr + sizeof(gp), p);   /* D3DLOCKED_RECT: pBits follows at pointer alignment */
        return D3D_OK;
    }
}
COM(D3DTexture, LockRect, 5) { res *t = R(a[0]); if (a[1] >= t->levels) return D3DERR_INVALIDCALL; t->locked_off = a[4]; return lock_rect(t, a[1], 0, a[2], a[3]); }
COM(D3DTexture, UnlockRect, 2) { @autoreleasepool { res *t = R(a[0]); if (!(t->locked_off & 0x10)) upload_sub(g_dev, t, a[1], 0); return D3D_OK; } }
COM(D3DTexture, AddDirtyRect, 2) { return D3D_OK; }
COM(D3DCube, LockRect, 6) { res *t = R(a[0]); t->locked_off = a[5]; return lock_rect(t, a[2], a[1], a[3], a[4]); }
COM(D3DCube, UnlockRect, 3) { @autoreleasepool { res *t = R(a[0]); if (!(t->locked_off & 0x10)) upload_sub(g_dev, t, a[2], a[1]); return D3D_OK; } }
COM(D3DCube, AddDirtyRect, 3) { return D3D_OK; }
COM(D3DVolTex, LockBox, 5) { @autoreleasepool { res *t = R(a[0]); uint32_t pitch, slice; uint8_t *p = lock_sub(g_dev, t, a[1], 0, &pitch, &slice); uint32_t *o = P(a[2]); o[0] = pitch; o[1] = slice; PUTPTR(A32(o + 2), p); return D3D_OK; } }
COM(D3DVolTex, UnlockBox, 2) { @autoreleasepool { upload_sub(g_dev, R(a[0]), a[1], 0); return D3D_OK; } }
COM(D3DVolTex, AddDirtyBox, 2) { return D3D_OK; }
COM(D3DVolume, QueryInterface, 3) { return E_NOINTERFACE; }
COM(D3DVolume, AddRef, 1) { return ++R(a[0])->ref; }
COM(D3DVolume, Release, 1) { res *r = R(a[0]); if (r->ref) r->ref--; return r->ref; }
COM(D3DVolume, GetDevice, 2) { PUTOBJ(a[1], g_dev->obj); return 0; }
COM(D3DVolume, SetPrivateData, 5) { return 0; }
COM(D3DVolume, GetPrivateData, 4) { return 0x88760866u; }
COM(D3DVolume, FreePrivateData, 2) { return 0; }
COM(D3DVolume, GetContainer, 3) { res *s = R(a[0]); PUTOBJ(a[2], s->parent->obj); return 0; }
COM(D3DVolume, GetDesc, 2) { res *s = R(a[0]); uint32_t *o = P(a[1]); o[0] = s->fmt; o[1] = 3; o[2] = s->usage; o[3] = s->pool; o[4] = s->w; o[5] = s->h; o[6] = s->d; return 0; }
COM(D3DVolume, LockBox, 4) { @autoreleasepool { res *s = R(a[0]); uint32_t pitch, slice; uint8_t *p = lock_sub(g_dev, s->parent, s->level, 0, &pitch, &slice); uint32_t *o = P(a[1]); o[0] = pitch; o[1] = slice; PUTPTR(A32(o + 2), p); return 0; } }
COM(D3DVolume, UnlockBox, 1) { @autoreleasepool { res *s = R(a[0]); upload_sub(g_dev, s->parent, s->level, 0); return 0; } }
COM(D3DSurface, GetContainer, 3) {
    res *s = R(a[0]);
    if (s->parent && s->parent->sub_obj[0] != s->obj) { PUTOBJ(a[2], s->parent->obj); return 0; }
    if (s->parent && s->parent->levels > 1) { PUTOBJ(a[2], s->parent->obj); return 0; }
    PUTOBJ(a[2], g_dev->obj); return 0;
}
COM(D3DSurface, GetDesc, 2) { res *s = R(a[0]); uint32_t *o = P(a[1]); o[0] = s->fmt; o[1] = 1; o[2] = s->usage; o[3] = s->pool; o[4] = s->parent->unasked ? 0 : s->parent->samples; o[5] = 0; o[6] = s->w; o[7] = s->h; return 0; }
COM(D3DSurface, LockRect, 4) { res *s = R(a[0]); s->locked_off = a[3]; return lock_rect(s->parent, s->level, s->face, a[1], a[2]); }
COM(D3DSurface, UnlockRect, 1) { @autoreleasepool { res *s = R(a[0]); if (!(s->locked_off & 0x10)) upload_sub(g_dev, s->parent, s->level, s->face); return 0; } }
COM(D3DSurface, GetDC, 2) { *(uint32_t *)P(a[1]) = 0x00060001; return 0; }
COM(D3DSurface, ReleaseDC, 2) { return 0; }

static uint32_t buf_lock(res *b, uint32_t off, gp pp, uint32_t flags) {
    device *d = g_dev;
    if (flags & 0x2000) {
        if (b->bk->last_use > atomic_load(&d->done)) { backing *nb = bk_new(d, b->size); if (nb) { bk_retire(d, b->bk); b->bk = nb; } }
    } else if (!(flags & 0x1000) && !(flags & 0x10)) {
        if (b->bk->last_use > atomic_load(&d->done)) wait_for(d, b->bk->last_use);
    }
    PUTPTR(pp, b->bk->mem + off);
    return D3D_OK;
}
COM(D3DVB, Lock, 5) { return buf_lock(R(a[0]), a[1], a[3], a[4]); }
COM(D3DVB, Unlock, 1) { return D3D_OK; }
COM(D3DVB, GetDesc, 2) { res *b = R(a[0]); uint32_t *o = P(a[1]); o[0] = 0; o[1] = 6; o[2] = b->usage; o[3] = b->pool; o[4] = b->size; o[5] = b->fvf; return 0; }
COM(D3DIB, Lock, 5) { return buf_lock(R(a[0]), a[1], a[3], a[4]); }
COM(D3DIB, Unlock, 1) { return D3D_OK; }
COM(D3DIB, GetDesc, 2) { res *b = R(a[0]); uint32_t *o = P(a[1]); o[0] = b->fmt; o[1] = 7; o[2] = b->usage; o[3] = b->pool; o[4] = b->size; return 0; }

/* ---------------- copies ---------------- */
static void blit_copy(device *d, res *src, const int32_t *sr, res *dst, const int32_t *dr) {
    res *st = src->parent, *dt = dst->parent;
    uint32_t sx = sr ? sr[0] : 0, sy = sr ? sr[1] : 0, w = sr ? sr[2] - sr[0] : src->w, h = sr ? sr[3] - sr[1] : src->h;
    uint32_t dx = dr ? dr[0] : 0, dy = dr ? dr[1] : 0;
    if (dr && ((uint32_t)(dr[2] - dr[0]) != w || (uint32_t)(dr[3] - dr[1]) != h)) {
        static int warned; if (!warned++) fprintf(stderr, "d3d: scaled StretchRect copies unscaled (first %ux%u -> %dx%d)\n", w, h, dr[2] - dr[0], dr[3] - dr[1]);
        if ((uint32_t)(dr[2] - dr[0]) < w) w = dr[2] - dr[0];
        if ((uint32_t)(dr[3] - dr[1]) < h) h = dr[3] - dr[1];
    }
    if (!sr && !dr && (src->w != dst->w || src->h != dst->h)) { w = src->w < dst->w ? src->w : dst->w; h = src->h < dst->h ? src->h : dst->h; }
    if (st->fi->mtl != dt->fi->mtl) { static int warned2; if (!warned2++) fprintf(stderr, "d3d: copy between formats %#x -> %#x skipped\n", st->fmt, dt->fmt); return; }
    if (sx + w > src->w) w = src->w - sx; if (sy + h > src->h) h = src->h - sy;
    if (dx + w > dst->w) w = dst->w - dx; if (dy + h > dst->h) h = dst->h - dy;
    if (st->small || dt->small) { static int warned3; if (!warned3++) fprintf(stderr, "d3d: copy of an enlarged target skipped\n"); return; }
    ms_resolve(d, st); if (dt->ms_new && (dx || dy || w < dst->w || h < dst->h)) ms_resolve(d, dt);   /* a part of dt stays */
    uint32_t sz = st->zoom ?: 1, dz = dt->zoom ?: 1; if (sz != dz) { if (dt->fi->depth) return; scale_copy(d, st->tex, src->level, src->face, (uint32_t[]){sx * sz, sy * sz, w * sz, h * sz}, dt->tex, dst->level, dst->face, (uint32_t[]){dx * dz, dy * dz, w * dz, h * dz}); goto copied; }
    sx *= sz; sy *= sz; dx *= sz; dy *= sz; w *= sz; h *= sz;
    enc_end(d); cmd_begin(d);
    id<MTLBlitCommandEncoder> be = [d->cmd blitCommandEncoder];
    [be copyFromTexture:st->tex sourceSlice:src->face sourceLevel:src->level sourceOrigin:MTLOriginMake(sx, sy, 0) sourceSize:MTLSizeMake(w, h, 1)
              toTexture:dt->tex destinationSlice:dst->face destinationLevel:dst->level destinationOrigin:MTLOriginMake(dx, dy, 0)];
    [be endEncoding];
    copied: dt->gpu_dirty = 1; dt->ms_new = 0; dt->tex_new = dt->ms != nil;
}
COM(IDirect3DDevice9, StretchRect, 6) { @autoreleasepool { DEV; blit_copy(d, R(a[1]), a[2] ? P(a[2]) : 0, R(a[3]), a[4] ? P(a[4]) : 0); return 0; } }
COM(IDirect3DDevice9, UpdateSurface, 5) {
    @autoreleasepool { DEV; res *s = R(a[1]), *t = R(a[3]);
    uint32_t sp, dp; uint8_t *sm = lock_sub(d, s->parent, s->level, s->face, &sp, 0), *dm = lock_sub(d, t->parent, t->level, t->face, &dp, 0);
    uint32_t rows = s->fi->block == 4 ? (s->h + 3) / 4 : s->h;
    for (uint32_t y = 0; y < rows; y++) memcpy(dm + y * dp, sm + y * sp, sp < dp ? sp : dp);
    upload_sub(d, t->parent, t->level, t->face); return 0; }
}
COM(IDirect3DDevice9, UpdateTexture, 3) {
    @autoreleasepool { DEV; res *s = R(a[1]), *t = R(a[2]);
    for (uint32_t f = 0; f < t->faces; f++) for (uint32_t l = 0; l < t->levels && l < s->levels; l++) {
        uint32_t sp, dp, sl, dl; uint8_t *sm = lock_sub(d, s, l, f, &sp, &sl), *dm = lock_sub(d, t, l, f, &dp, &dl);
        memcpy(dm, sm, sl < dl ? sl : dl); upload_sub(d, t, l, f);
    }
    return 0; }
}
COM(IDirect3DDevice9, GetRenderTargetData, 3) {
    @autoreleasepool { DEV; res *s = R(a[1]), *t = R(a[2]);
    uint32_t sp, dp; s->parent->gpu_dirty = 1; uint8_t *sm = lock_sub(d, s->parent, s->level, s->face, &sp, 0), *dm = lock_sub(d, t->parent, t->level, t->face, &dp, 0);
    for (uint32_t y = 0; y < s->h; y++) memcpy(dm + y * dp, sm + y * sp, sp < dp ? sp : dp);
    return 0; }
}
COM(IDirect3DDevice9, GetFrontBufferData, 3) { return D3D_OK; }
COM(IDirect3DDevice9, ColorFill, 4) {
    @autoreleasepool { DEV; res *s = R(a[1]); uint32_t c = a[3];
    MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
    rp.colorAttachments[0].texture = s->parent->tex; rp.colorAttachments[0].level = s->level; rp.colorAttachments[0].slice = s->face;
    rp.colorAttachments[0].loadAction = MTLLoadActionClear; rp.colorAttachments[0].storeAction = MTLStoreActionStore;
    rp.colorAttachments[0].clearColor = MTLClearColorMake(((c >> 16) & 255) / 255.0, ((c >> 8) & 255) / 255.0, (c & 255) / 255.0, (c >> 24) / 255.0);
    enc_end(d); cmd_begin(d);
    id<MTLRenderCommandEncoder> e = [d->cmd renderCommandEncoderWithDescriptor:rp]; [e endEncoding];
    if (s->parent->ms) { rp.colorAttachments[0].texture = s->parent->ms; e = [d->cmd renderCommandEncoderWithDescriptor:rp]; [e endEncoding]; s->parent->ms_new = s->parent->tex_new = 0; }
    s->parent->gpu_dirty = 1; return 0; }
}

/* ---------------- targets and passes ---------------- */
COM(IDirect3DDevice9, SetRenderTarget, 3) {
    DEV; if (a[1] > 3) return D3DERR_INVALIDCALL;
    res *s = R(a[2]);
    if (!s && a[1] == 0) return D3DERR_INVALIDCALL;
    if (d->rt[a[1]] != s) { enc_end(d); d->rt[a[1]] = s; }
    if (a[1] == 0) set_default_viewport(d);
    { extern uint64_t pe2_frame_no(void); static long dl = -2; if (dl == -2) dl = getenv("PE2_DRAWLOG_FRAME") ? atol(getenv("PE2_DRAWLOG_FRAME")) : -1;
      if (dl >= 0 && pe2_frame_no() == (uint64_t)dl) fprintf(stderr, "setrt: %u -> %s %ux%u\n", a[1], s ? (s == d->bb ? "BB" : "offscreen") : "none", s ? s->w : 0, s ? s->h : 0); }
    return D3D_OK;
}
COM(IDirect3DDevice9, GetRenderTarget, 3) { DEV; res *s = a[1] < 4 ? d->rt[a[1]] : 0; if (!s) return 0x8876086Cu; s->ref++; PUTOBJ(a[2], s->obj); return 0; }
COM(IDirect3DDevice9, SetDepthStencilSurface, 2) { DEV; res *s = R(a[1]); if (d->ds != s) { enc_end(d); d->ds = s; } return 0; }
COM(IDirect3DDevice9, GetDepthStencilSurface, 2) { DEV; if (!d->ds) { *(uint32_t *)P(a[1]) = 0; return 0x8876086Cu; } d->ds->ref++; PUTOBJ(a[1], d->ds->obj); return 0; }
void begin_pass(device *d) {
    if (d->enc) return;
    res *ds = d->ds; if (ds && (ds->w < d->rt[0]->w || ds->h < d->rt[0]->h)) ds = 0;
    if (ds && d->rt[0]->parent == d->bb->parent && (ds->parent->zoom != d->bb->parent->zoom || (d->bb->parent->unasked && !ds->parent->samples && !ds->parent->unasked))) {   /* the program's own depth buffer, with a back buffer made larger: it becomes as large */
        uint32_t z = d->bb->parent->zoom, n = d->bb->parent->samples; res *p = ds->parent; g_zoom = z; res *nt = tex_create(d, K_TEX, p->w, p->h, 1, 1, p->usage, p->fmt, p->pool); g_zoom = 0;
        if (nt) { ms_drop(p); [p->tex release]; [p->view release]; p->tex = nt->tex; p->view = nt->view; nt->tex = nil; nt->view = nil; p->zoom = z; if (n > 1) ms_create(d, p, n, z); p->unasked = 1; }
    }
    /* antialiased when every target and the depth buffer have the same samples and none was last written as a plain
       picture (a copy into it), unless this pass clears it; else all are drawn to as plain pictures */
    uint32_t n = d->rt[0]->parent->samples; int ms = n > 1;
    /* made antialiased by PE2_AA_TARGETS: samples for a picture begun with a clear (the shadow map), none for one drawn over
       the whole target (its blur), where they would cost four times the memory traffic for the same result */
    if (d->rt[0]->parent->forced && !(d->clear_flags & 1) && !d->rt[0]->parent->ms_live) ms = 0;
    /* a target antialiased by PE2_AA_TARGETS with the program's plain depth buffer: that gets samples too */
    if (ms && d->rt[0]->parent->sub_obj[0] && (d->rt[0]->parent->usage & 1) && d->rt[0]->parent->forced && ds && !ds->parent->ms) { ms_create(d, ds->parent, n, d->rt[0]->parent->zoom); ds->parent->tex_new = ds->parent->ms != nil; }
    for (int i = 0; i < 4 && ms; i++) if (d->rt[i]) ms = d->rt[i]->parent->samples == n && (!d->rt[i]->parent->tex_new || (d->clear_flags & 1));
    int dsall = ds && (d->clear_flags & 2) && (!ds->fi->stencil || (d->clear_flags & 4));
    if (ds && ms) ms = ds->parent->samples == n && (!ds->parent->tex_new || dsall || ((d->clear_flags & 2) && !ds->parent->st_new));
    d->pass_samples = ms ? n : 1; d->pass_zoom = d->rt[0]->parent->zoom && (ms || !d->rt[0]->parent->small) ? d->rt[0]->parent->zoom : 1;
    if (!ms) { for (int i = 0; i < 4; i++) if (d->rt[i] && !(d->clear_flags & 1)) ms_resolve(d, d->rt[i]->parent); if (ds && !dsall) ms_resolve(d, ds->parent); }
    if (d->rt[0]->parent->forced) d->rt[0]->parent->ms_live = ms;
    #define DRAWN(t) do { (t)->ms_new = ms; (t)->tex_new = !ms && (t)->ms; } while (0)
    cmd_begin(d);
    MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor renderPassDescriptor];
    for (int i = 0; i < 4; i++) {
        res *s = d->rt[i]; if (!s) continue;
        DRAWN(s->parent);
        int fresh = !ms && s->parent->small && !s->parent->small_new; s->parent->small_new = !ms && s->parent->small;
        if (d->clear_flags & 1) memcpy(s->parent->bare, d->clear_color, 16);
        rp.colorAttachments[i].texture = ms ? s->parent->ms : s->parent->small_new ? s->parent->small : s->parent->tex; rp.colorAttachments[i].level = s->level; rp.colorAttachments[i].slice = s->face;
        rp.colorAttachments[i].storeAction = MTLStoreActionStore;
        if (ms && s->parent->forced) { rp.colorAttachments[i].storeAction = MTLStoreActionStoreAndMultisampleResolve; rp.colorAttachments[i].resolveTexture = s->parent->tex; s->parent->ms_new = 0; }   /* it is read next: averaged as it is stored */
        if (d->clear_flags & 1) { rp.colorAttachments[i].loadAction = MTLLoadActionClear; rp.colorAttachments[i].clearColor = MTLClearColorMake(d->clear_color[0], d->clear_color[1], d->clear_color[2], d->clear_color[3]); }
        else if (fresh) { rp.colorAttachments[i].loadAction = MTLLoadActionClear; rp.colorAttachments[i].clearColor = MTLClearColorMake(s->parent->bare[0], s->parent->bare[1], s->parent->bare[2], s->parent->bare[3]); }
        else rp.colorAttachments[i].loadAction = MTLLoadActionLoad;
        s->parent->gpu_dirty = 1;
    }
    if (ds) {
        DRAWN(ds->parent); ds->parent->st_new = !ms && (ds->parent->st_new || (d->clear_flags & 4)); id<MTLTexture> dtx = ms ? ds->parent->ms : ds->parent->tex;
        rp.depthAttachment.texture = dtx; rp.depthAttachment.storeAction = MTLStoreActionStore;
        if (d->clear_flags & 2) { rp.depthAttachment.loadAction = MTLLoadActionClear; rp.depthAttachment.clearDepth = d->clear_z; }
        else rp.depthAttachment.loadAction = MTLLoadActionLoad;
        if (ds->fi->stencil) {
            rp.stencilAttachment.texture = dtx; rp.stencilAttachment.storeAction = MTLStoreActionStore;
            if (d->clear_flags & 4) { rp.stencilAttachment.loadAction = MTLLoadActionClear; rp.stencilAttachment.clearStencil = d->clear_stencil; }
            else rp.stencilAttachment.loadAction = MTLLoadActionLoad;
        }
    }
    d->clear_flags = 0;
    d->enc = [[d->cmd renderCommandEncoderWithDescriptor:rp] retain];
}
COM(IDirect3DDevice9, Clear, 7) {
    @autoreleasepool { DEV;
    uint32_t flags = a[3], c = a[4];
    if (!d->ds) flags &= 1; else if (!d->ds->fi->stencil) flags &= 3;
    enc_end(d);
    d->clear_flags |= flags & 7;
    if (flags & 1) { d->clear_color[0] = ((c >> 16) & 255) / 255.0f; d->clear_color[1] = ((c >> 8) & 255) / 255.0f; d->clear_color[2] = (c & 255) / 255.0f; d->clear_color[3] = (c >> 24) / 255.0f; }
    if (flags & 2) d->clear_z = f_of(a[5]);
    if (flags & 4) d->clear_stencil = a[6];
    if (a[1]) { static int w; if (!w++) fprintf(stderr, "d3d: Clear with %u rects treated as a full clear\n", a[1]); }
    { extern uint64_t pe2_frame_no(void); static long dl = -2; if (dl == -2) dl = getenv("PE2_DRAWLOG_FRAME") ? atol(getenv("PE2_DRAWLOG_FRAME")) : -1;
      if (dl >= 0 && pe2_frame_no() == (uint64_t)dl) fprintf(stderr, "clear: flags %u color %08x rt %s %ux%u\n", a[3], c, d->rt[0] == d->bb ? "BB" : "offscreen", d->rt[0]->w, d->rt[0]->h); }
    begin_pass(d);
    return D3D_OK; }
}

/* ---------------- state ---------------- */
static dstate *ST(device *d) { return d->rec ? &d->rec->s : &d->s; }
static smask *MK(device *d) { return d->rec ? &d->rec->m : 0; }
COM(IDirect3DDevice9, SetRenderState, 3) { DEV; if (a[1] < 256) { ST(d)->rs[a[1]] = a[2]; if (MK(d)) MK(d)->rs[a[1]] = 1; } return 0; }
COM(IDirect3DDevice9, GetRenderState, 3) { DEV; *(uint32_t *)P(a[2]) = a[1] < 256 ? d->s.rs[a[1]] : 0; return 0; }
COM(IDirect3DDevice9, SetTextureStageState, 4) { DEV; if (a[1] < 8 && a[2] < 33) { ST(d)->tss[a[1]][a[2]] = a[3]; if (MK(d)) MK(d)->tss[a[1]][a[2]] = 1; } return 0; }
COM(IDirect3DDevice9, GetTextureStageState, 4) { DEV; *(uint32_t *)P(a[3]) = a[1] < 8 && a[2] < 33 ? d->s.tss[a[1]][a[2]] : 0; return 0; }
static int samp_idx(uint32_t s) { return s < 16 ? (int)s : s >= 257 && s <= 260 ? (int)(16 + s - 257) : -1; }
COM(IDirect3DDevice9, SetSamplerState, 4) { DEV; int i = samp_idx(a[1]); if (i >= 0 && a[2] < 14) { ST(d)->samp[i][a[2]] = a[3]; if (MK(d)) MK(d)->samp[i][a[2]] = 1; } return 0; }
COM(IDirect3DDevice9, GetSamplerState, 4) { DEV; int i = samp_idx(a[1]); *(uint32_t *)P(a[3]) = i >= 0 && a[2] < 14 ? d->s.samp[i][a[2]] : 0; return 0; }
COM(IDirect3DDevice9, SetTexture, 3) { DEV; int i = samp_idx(a[1]); if (i >= 0) { ST(d)->tex[i] = a[2]; if (MK(d)) MK(d)->tex[i] = 1; } return 0; }
COM(IDirect3DDevice9, GetTexture, 3) { DEV; int i = samp_idx(a[1]); uint32_t t = i >= 0 ? d->s.tex[i] : 0; if (t) R(t)->ref++; PUTOBJ(a[2], t); return 0; }
COM(IDirect3DDevice9, SetTransform, 3) { DEV; if (a[1] < 512) { memcpy(ST(d)->xf[a[1]], P(a[2]), 64); if (MK(d)) MK(d)->xf[a[1]] = 1; } return 0; }
COM(IDirect3DDevice9, GetTransform, 3) { DEV; if (a[1] < 512) memcpy(P(a[2]), d->s.xf[a[1]], 64); return 0; }
COM(IDirect3DDevice9, MultiplyTransform, 3) {
    DEV; if (a[1] >= 512) return 0; float *m = d->s.xf[a[1]], *n = P(a[2]), r[16];
    for (int i = 0; i < 4; i++) for (int j = 0; j < 4; j++) { r[i * 4 + j] = 0; for (int k = 0; k < 4; k++) r[i * 4 + j] += m[i * 4 + k] * n[k * 4 + j]; }
    memcpy(m, r, 64); return 0;
}
COM(IDirect3DDevice9, SetViewport, 2) { DEV; uint32_t *v = P(a[1]); memcpy(ST(d)->vp, v, 16); ST(d)->vpz[0] = f_of(v[4]); ST(d)->vpz[1] = f_of(v[5]); if (MK(d)) MK(d)->vp = 1; return 0; }
COM(IDirect3DDevice9, GetViewport, 2) { DEV; uint32_t *v = P(a[1]); memcpy(v, d->s.vp, 16); v[4] = u_of(d->s.vpz[0]); v[5] = u_of(d->s.vpz[1]); return 0; }
COM(IDirect3DDevice9, SetScissorRect, 2) { DEV; memcpy(ST(d)->scissor, P(a[1]), 16); if (MK(d)) MK(d)->scissor = 1; return 0; }
COM(IDirect3DDevice9, GetScissorRect, 2) { DEV; memcpy(P(a[1]), d->s.scissor, 16); return 0; }
COM(IDirect3DDevice9, SetMaterial, 2) { DEV; memcpy(ST(d)->material, P(a[1]), 68); if (MK(d)) MK(d)->material = 1; return 0; }
COM(IDirect3DDevice9, GetMaterial, 2) { DEV; memcpy(P(a[1]), d->s.material, 68); return 0; }
COM(IDirect3DDevice9, SetLight, 3) { DEV; if (a[1] < 32 && a[2]) { memcpy(d->light[a[1]], P(a[2]), 104); d->light_set[a[1]] = 1; } return 0; }
COM(IDirect3DDevice9, GetLight, 3) { DEV; if (a[1] >= 32 || !d->light_set[a[1]]) return D3DERR_INVALIDCALL; memcpy(P(a[2]), d->light[a[1]], 104); return 0; }
COM(IDirect3DDevice9, LightEnable, 3) {
    DEV; if (a[1] >= 32) return 0;
    if (!d->light_set[a[1]]) { float *l = d->light[a[1]]; memset(l, 0, 104); l[0] = f_of(3); l[1] = l[2] = l[3] = 1; l[18] = 1; d->light_set[a[1]] = 1; }   /* never described: white, along z */
    d->light_on[a[1]] = a[2] != 0; return 0; }
COM(IDirect3DDevice9, GetLightEnable, 3) { DEV; if (a[1] >= 32 || !d->light_set[a[1]]) return D3DERR_INVALIDCALL; *(uint32_t *)P(a[2]) = d->light_on[a[1]]; return 0; }
COM(IDirect3DDevice9, SetClipPlane, 3) { DEV; if (a[1] < 6) { memcpy(ST(d)->clip[a[1]], P(a[2]), 16); if (MK(d)) MK(d)->clip[a[1]] = 1; } return 0; }
COM(IDirect3DDevice9, GetClipPlane, 3) { DEV; if (a[1] < 6) memcpy(P(a[2]), d->s.clip[a[1]], 16); return 0; }
COM(IDirect3DDevice9, SetStreamSource, 5) {
    DEV; if (a[1] >= 16) return D3DERR_INVALIDCALL;
    dstate *s = ST(d); s->stream[a[1]] = a[2]; s->stream_off[a[1]] = a[3]; s->stream_stride[a[1]] = a[4]; if (MK(d)) MK(d)->stream[a[1]] = 1; return 0;
}
COM(IDirect3DDevice9, GetStreamSource, 5) { DEV; uint32_t i = a[1] & 15; PUTOBJ(a[2], d->s.stream[i]); if (d->s.stream[i]) R(d->s.stream[i])->ref++; *(uint32_t *)P(a[3]) = d->s.stream_off[i]; *(uint32_t *)P(a[4]) = d->s.stream_stride[i]; return 0; }
COM(IDirect3DDevice9, SetStreamSourceFreq, 3) { DEV; if (a[1] < 16) { ST(d)->stream_freq[a[1]] = a[2]; if (MK(d)) MK(d)->streamfreq[a[1]] = 1; } return 0; }
COM(IDirect3DDevice9, GetStreamSourceFreq, 3) { DEV; *(uint32_t *)P(a[2]) = d->s.stream_freq[a[1] & 15]; return 0; }
COM(IDirect3DDevice9, SetIndices, 2) { DEV; ST(d)->indices = a[1]; if (MK(d)) MK(d)->indices = 1; return 0; }
COM(IDirect3DDevice9, GetIndices, 2) { DEV; if (d->s.indices) R(d->s.indices)->ref++; PUTOBJ(a[1], d->s.indices); return 0; }
COM(IDirect3DDevice9, SetVertexDeclaration, 2) { DEV; ST(d)->decl = a[1]; ST(d)->fvf = 0; if (MK(d)) MK(d)->decl = 1; return 0; }
COM(IDirect3DDevice9, GetVertexDeclaration, 2) { DEV; PUTOBJ(a[1], d->s.decl); return 0; }
COM(IDirect3DDevice9, SetFVF, 2) { DEV; ST(d)->fvf = a[1]; ST(d)->decl = 0; if (MK(d)) MK(d)->fvf = 1; return 0; }
COM(IDirect3DDevice9, GetFVF, 2) { DEV; *(uint32_t *)P(a[1]) = d->s.fvf; return 0; }
COM(IDirect3DDevice9, SetVertexShader, 2) { DEV; ST(d)->vs = a[1]; if (MK(d)) MK(d)->vs = 1; return 0; }
COM(IDirect3DDevice9, GetVertexShader, 2) { DEV; PUTOBJ(a[1], d->s.vs); if (d->s.vs) R(d->s.vs)->ref++; return 0; }
COM(IDirect3DDevice9, SetPixelShader, 2) { DEV; ST(d)->ps = a[1]; if (MK(d)) MK(d)->ps = 1; return 0; }
COM(IDirect3DDevice9, GetPixelShader, 2) { DEV; PUTOBJ(a[1], d->s.ps); if (d->s.ps) R(d->s.ps)->ref++; return 0; }
#define CONSTS(NAME, field, lim, width) \
    COM(IDirect3DDevice9, Set##NAME, 4) { DEV; if (a[1] + a[3] > lim) return D3DERR_INVALIDCALL; memcpy(ST(d)->field[a[1]], P(a[2]), a[3] * width); if (MK(d)) memset(MK(d)->field + a[1], 1, a[3]); return 0; } \
    COM(IDirect3DDevice9, Get##NAME, 4) { DEV; if (a[1] + a[3] > lim) return D3DERR_INVALIDCALL; memcpy(P(a[2]), d->s.field[a[1]], a[3] * width); return 0; }
CONSTS(VertexShaderConstantF, vsf, 256, 16)
CONSTS(PixelShaderConstantF, psf, 224, 16)
CONSTS(VertexShaderConstantI, vsi, 16, 16)
CONSTS(PixelShaderConstantI, psi, 16, 16)
COM(IDirect3DDevice9, SetVertexShaderConstantB, 4) { DEV; if (a[1] + a[3] > 16) return D3DERR_INVALIDCALL; memcpy(&ST(d)->vsb[a[1]], P(a[2]), a[3] * 4); if (MK(d)) memset(MK(d)->vsb + a[1], 1, a[3]); return 0; }
COM(IDirect3DDevice9, GetVertexShaderConstantB, 4) { DEV; memcpy(P(a[2]), &d->s.vsb[a[1] & 15], a[3] * 4); return 0; }
COM(IDirect3DDevice9, SetPixelShaderConstantB, 4) { DEV; if (a[1] + a[3] > 16) return D3DERR_INVALIDCALL; memcpy(&ST(d)->psb[a[1]], P(a[2]), a[3] * 4); if (MK(d)) memset(MK(d)->psb + a[1], 1, a[3]); return 0; }
COM(IDirect3DDevice9, GetPixelShaderConstantB, 4) { DEV; memcpy(P(a[2]), &d->s.psb[a[1] & 15], a[3] * 4); return 0; }

/* ---------------- state blocks ---------------- */
static void sb_apply(device *d, sblock *b, int capture) {
    dstate *src = capture ? &d->s : &b->s, *dst = capture ? &b->s : &d->s; smask *m = &b->m;
    for (int i = 0; i < 256; i++) if (m->rs[i]) dst->rs[i] = src->rs[i];
    for (int i = 0; i < 8; i++) for (int k = 0; k < 33; k++) if (m->tss[i][k]) dst->tss[i][k] = src->tss[i][k];
    for (int i = 0; i < 20; i++) { for (int k = 0; k < 14; k++) if (m->samp[i][k]) dst->samp[i][k] = src->samp[i][k]; if (m->tex[i]) dst->tex[i] = src->tex[i]; }
    for (int i = 0; i < 16; i++) {
        if (m->stream[i]) { dst->stream[i] = src->stream[i]; dst->stream_off[i] = src->stream_off[i]; dst->stream_stride[i] = src->stream_stride[i]; }
        if (m->streamfreq[i]) dst->stream_freq[i] = src->stream_freq[i];
        if (m->vsi[i]) memcpy(dst->vsi[i], src->vsi[i], 16);
        if (m->psi[i]) memcpy(dst->psi[i], src->psi[i], 16);
        if (m->vsb[i]) dst->vsb[i] = src->vsb[i];
        if (m->psb[i]) dst->psb[i] = src->psb[i];
    }
    for (int i = 0; i < 256; i++) if (m->vsf[i]) memcpy(dst->vsf[i], src->vsf[i], 16);
    for (int i = 0; i < 224; i++) if (m->psf[i]) memcpy(dst->psf[i], src->psf[i], 16);
    for (int i = 0; i < 512; i++) if (m->xf[i]) memcpy(dst->xf[i], src->xf[i], 64);
    for (int i = 0; i < 6; i++) if (m->clip[i]) memcpy(dst->clip[i], src->clip[i], 16);
    if (m->indices) dst->indices = src->indices;
    if (m->decl) dst->decl = src->decl;
    if (m->fvf) dst->fvf = src->fvf;
    if (m->vs) dst->vs = src->vs;
    if (m->ps) dst->ps = src->ps;
    if (m->vp) { memcpy(dst->vp, src->vp, sizeof dst->vp); memcpy(dst->vpz, src->vpz, 8); }
    if (m->scissor) memcpy(dst->scissor, src->scissor, 16);
    if (m->material) memcpy(dst->material, src->material, 68);
}
COM(IDirect3DDevice9, CreateStateBlock, 3) {
    DEV; res *r = res_new(K_SB); sblock *b = calloc(1, sizeof *b); r->sb = b;
    memset(&b->m, 1, sizeof b->m);
    sb_apply(d, b, 1);
    PUTOBJ(a[2], r->obj); return 0;
}
/* As in D3D9: a BeginStateBlock while already recording is refused and the outer recording continues (replacing
   it lost the outer block, so its End restored nothing and an effect pass's COLORWRITEENABLE 0 stuck) */
COM(IDirect3DDevice9, BeginStateBlock, 1) { DEV; if (d->rec) return D3DERR_INVALIDCALL; sblock *b = calloc(1, sizeof *b); b->s = d->s; d->rec = b; return 0; }
COM(IDirect3DDevice9, EndStateBlock, 2) { DEV; if (!d->rec) return D3DERR_INVALIDCALL; res *r = res_new(K_SB); r->sb = d->rec; d->rec = 0; PUTOBJ(a[1], r->obj); return 0; }
COM(D3DStateBlock, QueryInterface, 3) { return E_NOINTERFACE; }
COM(D3DStateBlock, AddRef, 1) { return ++R(a[0])->ref; }
COM(D3DStateBlock, Release, 1) { res *r = R(a[0]); if (r->ref) r->ref--; return r->ref; }
COM(D3DStateBlock, GetDevice, 2) { PUTOBJ(a[1], g_dev->obj); return 0; }
COM(D3DStateBlock, Capture, 1) { sb_apply(g_dev, R(a[0])->sb, 1); return 0; }
COM(D3DStateBlock, Apply, 1) { sb_apply(g_dev, R(a[0])->sb, 0); return 0; }

/* ---------------- declarations and shaders ---------------- */
COM(IDirect3DDevice9, CreateVertexDeclaration, 3) {
    DEV; uint8_t *e = P(a[1]); uint32_t n = 0;
    while (*(uint16_t *)(e + 8 * n) != 0xff && n < 64) n++;
    res *r = res_new(K_DECL); r->nelem = n; r->elems = malloc(8 * (n + 1)); memcpy(r->elems, e, 8 * (n + 1));
    r->decl_id = ++d->next_id;
    PUTOBJ(a[2], r->obj); return 0;
}
COM(D3DDecl, QueryInterface, 3) { return E_NOINTERFACE; }
COM(D3DDecl, AddRef, 1) { return ++R(a[0])->ref; }
COM(D3DDecl, Release, 1) { res *r = R(a[0]); if (r->ref) r->ref--; return r->ref; }
COM(D3DDecl, GetDevice, 2) { PUTOBJ(a[1], g_dev->obj); return 0; }
COM(D3DDecl, GetDeclaration, 3) { res *r = R(a[0]); if (a[1]) memcpy(P(a[1]), r->elems, 8 * (r->nelem + 1)); *(uint32_t *)P(a[2]) = r->nelem + 1; return 0; }
static uint32_t create_shader(device *d, int kind, gp code, gp pp) {
    const uint32_t *t = P(code); uint32_t n = 1;
    while (t[n] != 0x0000FFFF && n < 1u << 20) { uint32_t op = t[n] & 0xffff; if (op == 0xFFFE) n += 1 + ((t[n] >> 16) & 0x7fff); else n++; }
    n++;
    res *r = res_new(kind); r->code = malloc(4 * n); memcpy(r->code, t, 4 * n); r->ncode = n; r->sh_id = ++d->next_id;
    char err[256];
    if (shader_info(r->code, n, &r->info, err, sizeof err)) fprintf(stderr, "d3d: shader parse: %s\n", err);
    extern void d3d_harvest_shader(res *sh); d3d_harvest_shader(r);
    TR("d3d: Create%sShader %d.%d id %u (%u tokens)\n", kind == K_VS ? "Vertex" : "Pixel", r->info.major, r->info.minor, r->sh_id, n);
    PUTOBJ(pp, r->obj); return 0;
}
COM(IDirect3DDevice9, CreateVertexShader, 3) { DEV; return create_shader(d, K_VS, a[1], a[2]); }
COM(IDirect3DDevice9, CreatePixelShader, 3) { DEV; return create_shader(d, K_PS, a[1], a[2]); }
COM(D3DShader, QueryInterface, 3) { return E_NOINTERFACE; }
COM(D3DShader, AddRef, 1) { return ++R(a[0])->ref; }
COM(D3DShader, Release, 1) { res *r = R(a[0]); if (r->ref) r->ref--; return r->ref; }
COM(D3DShader, GetDevice, 2) { PUTOBJ(a[1], g_dev->obj); return 0; }
COM(D3DShader, GetFunction, 3) { res *r = R(a[0]); if (a[1]) memcpy(P(a[1]), r->code, 4 * r->ncode); *(uint32_t *)P(a[2]) = 4 * r->ncode; return 0; }

/* ---------------- queries ---------------- */
COM(IDirect3DDevice9, CreateQuery, 3) {
    if (a[1] != 8 && a[1] != 9) return D3DERR_NOTAVAILABLE;
    if (!a[2]) return D3D_OK;
    res *r = res_new(K_QUERY); r->qtype = a[1]; PUTOBJ(a[2], r->obj); return 0;
}
COM(D3DQuery, QueryInterface, 3) { return E_NOINTERFACE; }
COM(D3DQuery, AddRef, 1) { return ++R(a[0])->ref; }
COM(D3DQuery, Release, 1) { res *r = R(a[0]); if (r->ref) r->ref--; return r->ref; }
COM(D3DQuery, GetDevice, 2) { PUTOBJ(a[1], g_dev->obj); return 0; }
COM(D3DQuery, GetType, 1) { return R(a[0])->qtype; }
COM(D3DQuery, GetDataSize, 1) { return 4; }
COM(D3DQuery, Issue, 2) { res *r = R(a[0]); if (a[1] & 1) { r->qsubmit = g_dev->submit; r->qissued = 1; } return 0; }
COM(D3DQuery, GetData, 4) {
    @autoreleasepool { res *r = R(a[0]); device *d = g_dev;
    if (!r->qissued) { if (a[1] && a[2] >= 4) *(uint32_t *)P(a[1]) = r->qtype == 8 ? 1 : 0; return 0; }
    if (atomic_load(&d->done) < r->qsubmit) {
        if (d->cmd && r->qsubmit == d->submit) { cmd_commit(d, 0); cmd_begin(d); }
        return S_FALSE;
    }
    if (a[1] && a[2] >= 4) *(uint32_t *)P(a[1]) = r->qtype == 8 ? 1 : 100000;
    return D3D_OK; }
}
