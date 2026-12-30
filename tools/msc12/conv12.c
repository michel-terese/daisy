/* conv12 <in dir> <out dir>: every <kind>_<shader>_<root>.req in <in> becomes <out>/<name>.metallib + .json (Apple's converter; run once, at build).
   <in>: <shader>.dxc (DXIL container), <root>.rts (root signature). Emulation requests (geometry/tessellation) are .reqg: the vertex shader is built for it. */
#if __has_include(<metal_irconverter/metal_irconverter.h>)
#include <metal_irconverter/metal_irconverter.h>
#else
#include "irdecl.h"
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <dirent.h>
#include <sys/stat.h>
static uint8_t *rd(const char *p, size_t *n) { FILE *f = fopen(p, "rb"); if (!f) return 0; fseek(f, 0, 2); *n = ftell(f); rewind(f); uint8_t *b = malloc(*n + 1); fread(b, 1, *n, f); fclose(f); return b; }
static void wr(const char *p, const void *b, size_t n) { char t[1200]; snprintf(t, 1200, "%s.tmp", p); FILE *f = fopen(t, "wb"); if (!f) return; fwrite(b, 1, n, f); fclose(f); rename(t, p); }
/* A compute shader reads its buffers with their bounds checked. Direct3D gives 0 past the end of a view, and a shader may count on it:
   one with 128 threads takes the length of a loop from a view of 64 entries. Without the check the length is whatever follows in
   memory, and the loop holds the GPU until the Mac restarts. Its file ends in _b, so one converted without the check is not taken. */
/* a shader of model 5 holds no DXIL, and the converter crashes on it, which would lose the requests after it: dxone.py takes those */
static int dxil(const uint8_t *b, size_t n) { if (n < 32 || memcmp(b, "DXBC", 4)) return 0; uint32_t np = *(uint32_t *)(b + 28); for (uint32_t i = 0; i < np && 36 + 4ull * i <= n; i++) { uint32_t o = *(uint32_t *)(b + 32 + 4 * i); if ((uint64_t)o + 4 <= n && !memcmp(b + o, "DXIL", 4)) return 1; } return 0; }
int main(int c, char **v) {
    DIR *d = opendir(v[1]); struct dirent *e; int ok = 0, bad = 0, had = 0; if (!d) return 1; mkdir(v[2], 0755);
    while ((e = readdir(d))) {
        char *x = strrchr(e->d_name, '.'); if (!x || (strcmp(x, ".req") && strcmp(x, ".reqg"))) continue; int emu = !strcmp(x, ".reqg");
        char nm[256], k[8], sh[32], rs[32], p[1200]; snprintf(nm, 256, "%.*s%s", (int)(x - e->d_name), e->d_name, emu ? "_g" : ""); if (sscanf(nm, "%4[a-z0-9]_%16[0-9a-f]_%16[0-9a-f]", k, sh, rs) != 3) continue;
        int cs = !strcmp(k, "cs"); if (cs) strlcat(nm, "_b", sizeof nm);
        snprintf(p, 1200, "%s/%s.metallib", v[2], nm); struct stat st; if (!stat(p, &st)) { had++; continue; }
        size_t n, m; snprintf(p, 1200, "%s/%s.dxc", v[1], sh); uint8_t *b = rd(p, &n); snprintf(p, 1200, "%s/%s.rts", v[1], rs); uint8_t *r = rd(p, &m); if (!b || !r) { printf("%s: no input\n", nm); bad++; continue; }
        if (!dxil(b, n)) { free(b); free(r); snprintf(p, 1200, "%s/%s.metal", v[2], nm); if (!stat(p, &st)) had++; else { printf("%s: model 5, left to dxone.py\n", nm); bad++; } continue; }
        IRError *er = 0; IRVersionedRootSignatureDescriptor *rd_ = IRVersionedRootSignatureDescriptorCreateFromBlob(r, m, &er);
        if (!rd_) { printf("%s: root signature %d\n", nm, er ? IRErrorGetCode(er) : -1); bad++; continue; }
        IRRootParameter1 xp[96]; if (!strcmp(k, "vx")) { /* merged stages: the hidden buffers come after the game's own root parameters */
            char t[1200]; snprintf(t, 1200, "%s/%s.pull", v[1], sh); size_t tn; uint8_t *tb = rd(t, &tn); int np = 0; if (tb) { char q[16] = {0}; memcpy(q, tb, tn < 15 ? tn : 15); np = atoi(q); free(tb); }
            if (rd_->version == IRRootSignatureVersion_1_0) { IRRootSignatureDescriptor *q = &rd_->desc_1_0; IRRootParameter *xq = (IRRootParameter *)xp; if (np < 2 || q->NumParameters + np > 96) { printf("%s: hidden buffers %d\n", nm, np); bad++; continue; } memcpy(xq, q->pParameters, q->NumParameters * sizeof *xq);
                for (int i = 0; i < np; i++) { IRRootParameter *z = &xq[q->NumParameters + i]; memset(z, 0, sizeof *z); z->ParameterType = IRRootParameterTypeSRV; z->Descriptor.ShaderRegister = i; z->Descriptor.RegisterSpace = 2000; z->ShaderVisibility = IRShaderVisibilityAll; }
                static IRDescriptorRange rg0[96][32]; for (uint32_t i = 0; i < q->NumParameters; i++) { IRRootParameter *z = &xq[i]; int sv = z->ShaderVisibility; if (sv < 1 || sv > 4) continue; z->ShaderVisibility = IRShaderVisibilityAll; if (sv == 1) continue; uint32_t add = 100 * sv;
                    if (z->ParameterType == IRRootParameterTypeDescriptorTable) { uint32_t nr = z->DescriptorTable.NumDescriptorRanges < 32 ? z->DescriptorTable.NumDescriptorRanges : 32; memcpy(rg0[i], z->DescriptorTable.pDescriptorRanges, nr * sizeof **rg0); for (uint32_t j = 0; j < nr; j++) rg0[i][j].RegisterSpace += add; z->DescriptorTable.pDescriptorRanges = rg0[i]; }
                    else if (z->ParameterType == IRRootParameterType32BitConstants) z->Constants.RegisterSpace += add; else z->Descriptor.RegisterSpace += add; }
                static IRStaticSamplerDescriptor ss0[64]; uint32_t nss = q->NumStaticSamplers < 64 ? q->NumStaticSamplers : 64; if (nss) { memcpy(ss0, q->pStaticSamplers, nss * sizeof *ss0); for (uint32_t i = 0; i < nss; i++) { int sv = ss0[i].ShaderVisibility; if (sv < 1 || sv > 4) continue; ss0[i].ShaderVisibility = IRShaderVisibilityAll; if (sv > 1) ss0[i].RegisterSpace += 100 * sv; } q->pStaticSamplers = ss0; }
                q->pParameters = xq; q->NumParameters += np; } else {
            IRRootSignatureDescriptor1 *q = &rd_->desc_1_1; if (np < 2 || q->NumParameters + np > 96) { printf("%s: hidden buffers %d\n", nm, np); bad++; continue; } memcpy(xp, q->pParameters, q->NumParameters * sizeof *xp);
            for (int i = 0; i < np; i++) { IRRootParameter1 *z = &xp[q->NumParameters + i]; memset(z, 0, sizeof *z); z->ParameterType = IRRootParameterTypeSRV; z->Descriptor.ShaderRegister = i; z->Descriptor.RegisterSpace = 2000; z->ShaderVisibility = IRShaderVisibilityAll; }
            /* a parameter visible to one merged stage alone: seen by the merged vertex shader, and in that stage's space (tools/gsmerge.py visfix) */
            static IRDescriptorRange1 rg1[96][32]; for (uint32_t i = 0; i < q->NumParameters; i++) { IRRootParameter1 *z = &xp[i]; int sv = z->ShaderVisibility; if (sv < 1 || sv > 4) continue; z->ShaderVisibility = IRShaderVisibilityAll; if (sv == 1) continue; uint32_t add = 100 * sv;
                if (z->ParameterType == IRRootParameterTypeDescriptorTable) { uint32_t nr = z->DescriptorTable.NumDescriptorRanges < 32 ? z->DescriptorTable.NumDescriptorRanges : 32; memcpy(rg1[i], z->DescriptorTable.pDescriptorRanges, nr * sizeof **rg1); for (uint32_t j = 0; j < nr; j++) rg1[i][j].RegisterSpace += add; z->DescriptorTable.pDescriptorRanges = rg1[i]; }
                else if (z->ParameterType == IRRootParameterType32BitConstants) z->Constants.RegisterSpace += add; else z->Descriptor.RegisterSpace += add; }
            static IRStaticSamplerDescriptor ss1[64]; uint32_t nss = q->NumStaticSamplers < 64 ? q->NumStaticSamplers : 64; if (nss) { memcpy(ss1, q->pStaticSamplers, nss * sizeof *ss1); for (uint32_t i = 0; i < nss; i++) { int sv = ss1[i].ShaderVisibility; if (sv < 1 || sv > 4) continue; ss1[i].ShaderVisibility = IRShaderVisibilityAll; if (sv > 1) ss1[i].RegisterSpace += 100 * sv; } q->pStaticSamplers = ss1; }
            q->pParameters = xp; q->NumParameters += np; } }
        IRRootSignature *root = IRRootSignatureCreateFromDescriptor(rd_, &er); if (!root) { printf("%s: root create %d\n", nm, er ? IRErrorGetCode(er) : -1); bad++; continue; }
        IRCompiler *co = IRCompilerCreate(); IRCompilerSetGlobalRootSignature(co, root); IRCompilerSetMinimumDeploymentTarget(co, IROperatingSystem_macOS, "14.0.0"); IRCompilerSetMinimumGPUFamily(co, IRGPUFamilyMetal3);
        IRCompilerSetValidationFlags(co, IRCompilerValidationFlagNone); IRCompilerIgnoreRootSignature(co, true); IRCompilerSetCompatibilityFlags(co, (cs || getenv("DAISY_BOUNDS") ? IRCompatibilityFlagBoundsCheck : 0) | IRCompatibilityFlagSamplerLODBias | IRCompatibilityFlagTextureMinLODClamp | IRCompatibilityFlagPositionInvariance);
        if (!strncmp(k, "ps", 2) && k[2]) IRCompilerSetIntRTMask(co, (uint8_t)strtoul(k + 2, 0, 16));   /* these color outputs return the bits of their floats */
        if (!strcmp(k, "pd")) IRCompilerSetDualSourceBlendingConfiguration(co, IRDualSourceBlendingConfigurationForceEnabled);
        if (emu) { IRCompilerEnableGeometryAndTessellationEmulation(co, true); IRCompilerSetStageInGenerationMode(co, IRStageInCodeGenerationModeUseSeparateStageInFunction); }
        IRObject *in = IRObjectCreateFromDXIL(b, n, IRBytecodeOwnershipNone), *out = in ? IRCompilerAllocCompileAndLink(co, 0, in, &er) : 0;
        if (!out) { printf("%s: convert %d\n", nm, er ? IRErrorGetCode(er) : -1); bad++; continue; }
        IRShaderStage sg = IRObjectGetMetalIRShaderStage(out); IRMetalLibBinary *lib = IRMetalLibBinaryCreate(); if (!IRObjectGetMetalLibBinary(out, sg, lib)) { printf("%s: no library\n", nm); bad++; continue; }
        IRShaderReflection *rf = IRShaderReflectionCreate(); IRObjectGetReflection(out, sg, rf); const char *js = IRShaderReflectionCopyJSONString(rf);
        snprintf(p, 1200, "%s/%s.json", v[2], nm); wr(p, js, strlen(js)); size_t z = IRMetalLibGetBytecodeSize(lib); uint8_t *o = malloc(z); IRMetalLibGetBytecode(lib, o); snprintf(p, 1200, "%s/%s.metallib", v[2], nm); wr(p, o, z); ok++;
        IRMetalLibBinaryDestroy(lib); IRShaderReflectionDestroy(rf); IRObjectDestroy(out); IRObjectDestroy(in); IRCompilerDestroy(co); IRRootSignatureDestroy(root); free(b); free(r); free(o); }
    printf("%d converted, %d already there, %d not\n", ok, had, bad); return 0; }
