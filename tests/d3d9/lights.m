/* The lights and generated coordinates of the Direct3D 9 fixed-function pipeline (runtime/d3d9_ff.c), checked on this Mac
   with no Windows program: one triangle facing the viewer is drawn with the shaders made for each case, and its colour
   compared with Direct3D's formula.
   clang -w -DDAISY_BUILDER -Iruntime -framework Foundation -framework Metal -o /tmp/lights tests/d3d9/lights.m runtime/d3d9_ff.c && /tmp/lights
   prints "lights: N checks, 0 failed" */
#import <Metal/Metal.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "d3d9_shader.h"
static int checks, failed; static id<MTLDevice> dev; static id<MTLCommandQueue> q;
static float C[128][4], drv[32][4];
static void draw(const ff_key *k, uint8_t *o) {   /* the middle pixel, r g b a */
    static vlink none; NSError *e = nil; id<MTLFunction> f[2];
    for (int i = 0; i < 2; i++) { char *s = i ? ff_ps_msl(k) : ff_vs_msl(k, &none); id<MTLLibrary> l = [dev newLibraryWithSource:@(s) options:nil error:&e]; if (!l) { printf("FAIL %s\n%s\n", e.localizedDescription.UTF8String, s); _exit(1); } f[i] = [l newFunctionWithName:i ? @"ps_main" : @"vs_main"]; }
    MTLRenderPipelineDescriptor *p = [MTLRenderPipelineDescriptor new]; p.vertexFunction = f[0]; p.fragmentFunction = f[1]; p.colorAttachments[0].pixelFormat = MTLPixelFormatRGBA8Unorm;
    MTLVertexDescriptor *v = [MTLVertexDescriptor vertexDescriptor]; v.attributes[0].format = v.attributes[3].format = MTLVertexFormatFloat3; v.attributes[3].offset = 12; v.attributes[0].bufferIndex = v.attributes[3].bufferIndex = 16; v.layouts[16].stride = 24; p.vertexDescriptor = v;
    id<MTLRenderPipelineState> st = [dev newRenderPipelineStateWithDescriptor:p error:&e]; if (!st) { printf("FAIL %s\n", e.localizedDescription.UTF8String); _exit(1); }
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm width:9 height:9 mipmapped:NO]; td.usage = MTLTextureUsageRenderTarget; id<MTLTexture> t = [dev newTextureWithDescriptor:td];
    MTLRenderPassDescriptor *r = [MTLRenderPassDescriptor renderPassDescriptor]; r.colorAttachments[0].texture = t; r.colorAttachments[0].loadAction = MTLLoadActionClear; r.colorAttachments[0].storeAction = MTLStoreActionStore;
    static const float tri[3][6] = {{-.1, -.1, 0, 0, 0, -1}, {.1, -.1, 0, 0, 0, -1}, {0, .2, 0, 0, 0, -1}};   /* small, so that every corner is lit alike */
    id<MTLCommandBuffer> b = [q commandBuffer]; id<MTLRenderCommandEncoder> c = [b renderCommandEncoderWithDescriptor:r]; [c setRenderPipelineState:st];
    [c setVertexBytes:tri length:sizeof tri atIndex:16]; [c setVertexBytes:C length:sizeof C atIndex:0]; [c setVertexBytes:drv length:sizeof drv atIndex:3]; [c setFragmentBytes:C length:1024 atIndex:0]; [c setFragmentBytes:drv length:sizeof drv atIndex:3];
    [c drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3]; [c endEncoding]; id<MTLBlitCommandEncoder> bl = [b blitCommandEncoder]; [bl synchronizeResource:t]; [bl endEncoding]; [b commit]; [b waitUntilCompleted];
    [t getBytes:o bytesPerRow:36 fromRegion:MTLRegionMake2D(4, 4, 1, 1) mipmapLevel:0];
}
static void want(const char *what, const ff_key *k, float r, float g, float b) { uint8_t o[4]; draw(k, o); checks++; float w[3] = {r, g, b}; for (int i = 0; i < 3; i++) if (fabsf(o[i] / 255.f - w[i]) > .02f) { failed++; printf("FAIL %s: %.2f %.2f %.2f, not %.2f %.2f %.2f\n", what, o[0] / 255., o[1] / 255., o[2] / 255., r, g, b); return; } }
#define V4(i, a, b, c, d) do { float v_[4] = {a, b, c, d}; memcpy(C[i], v_, 16); } while (0)
int main(void) { @autoreleasepool {
    dev = MTLCreateSystemDefaultDevice(); q = [dev newCommandQueue];
    ff_key k; memset(&k, 0, sizeof k); k.attr_diffuse = k.attr_specular = -1; k.attr_normal = 3; memset(k.attr_tex, -1, 8); k.num_rt = 1; k.lighting = 2;
    drv[3][0] = 8;   /* alphatest.x: always */
    V4(0, 5, 0, 0, 0); V4(1, 0, 5, 0, 0); V4(2, 0, 0, 0, .5); V4(3, 0, 0, 0, 1);               /* to the screen */
    V4(4, 1, 0, 0, 0); V4(5, 0, 1, 0, 0); V4(6, 0, 0, 1, 10); V4(52, 1, 0, 0, 0); V4(53, 0, 1, 0, 0); V4(54, 0, 0, 1, 0);   /* 10 before the eye, facing it */
    V4(10, .8, .4, .2, 1); V4(48, .5, .5, .5, 1); V4(49, 1, 1, 1, 1); V4(50, 0, 0, .1, 0); V4(11, .2, .2, .2, 1); C[51][0] = 10;
    want("no light: ambient and emissive", &k, .1, .1, .2);
    C[51][1] = 1; V4(64, 1, 1, 1, 3); V4(68, 0, 0, 1, 0); want("a light from the viewer", &k, .9, .5, .4);
    V4(68, 0, sinf(1.0472f), cosf(1.0472f), 0); want("the same at 60 degrees", &k, .5, .3, .3);
    V4(68, 0, 0, -1, 0); want("from behind", &k, .1, .1, .2);
    V4(64, 1, 1, 1, 1); V4(67, 0, 0, 8, 100); V4(69, 0, .5, 0, 0); want("a point light 2 away, fading with distance", &k, .9, .5, .4);
    C[69][1] = 1; want("twice as fast", &k, .5, .3, .3); C[67][3] = 1; want("out of its range", &k, .1, .1, .2);
    V4(64, 1, 1, 1, 2); V4(67, 0, 0, 8, 100); V4(69, 1, 0, 0, 0); V4(68, 0, 0, 1, 1); V4(70, cosf(.2), cosf(.4), 0, 0); want("in a spot", &k, .9, .5, .4);
    V4(68, 0, 1, 0, 1); want("outside it", &k, .1, .1, .2);
    V4(64, 0, 0, 0, 3); V4(65, 0, .5, 0, 0); V4(68, 0, 0, 1, 0); C[56][0] = 1; ((float *)drv)[4 * 31 + 1] = 1; want("a highlight", &k, .1, .6, .2);
    printf("lights: %d checks, %d failed\n", checks, failed); } return failed != 0; }
