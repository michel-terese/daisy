/* What conv12.c uses of Apple's Metal shader converter library, for a build without Apple's headers (build_sc.sh takes
   those when they are there). The root signature structures have Direct3D 12's layout (d3d12.h); opaque types are only
   ever handled by pointer. tests/arm64/conv12.py converts shaders with a build made from this. */
#ifndef IRDECL_H
#define IRDECL_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
typedef struct IRError IRError; typedef struct IRCompiler IRCompiler; typedef struct IRObject IRObject; typedef struct IRRootSignature IRRootSignature;
typedef struct IRMetalLibBinary IRMetalLibBinary; typedef struct IRShaderReflection IRShaderReflection; typedef int IRShaderStage;
enum { IRRootSignatureVersion_1_0 = 1, IRRootSignatureVersion_1_1 = 2 };
enum { IRRootParameterTypeDescriptorTable, IRRootParameterType32BitConstants, IRRootParameterTypeCBV, IRRootParameterTypeSRV, IRRootParameterTypeUAV };
enum { IRShaderVisibilityAll = 0 };
enum { IRBytecodeOwnershipNone = 0, IROperatingSystem_macOS = 0, IRCompilerValidationFlagNone = 0, IRGPUFamilyMetal3 = 5001 };
enum { IRCompatibilityFlagBoundsCheck = 1, IRCompatibilityFlagTextureMinLODClamp = 4, IRCompatibilityFlagSamplerLODBias = 8, IRCompatibilityFlagPositionInvariance = 16 };
enum { IRDualSourceBlendingConfigurationForceEnabled = 1, IRStageInCodeGenerationModeUseSeparateStageInFunction = 1 };
typedef struct { uint32_t RangeType, NumDescriptors, BaseShaderRegister, RegisterSpace, OffsetInDescriptorsFromTableStart; } IRDescriptorRange;
typedef struct { uint32_t RangeType, NumDescriptors, BaseShaderRegister, RegisterSpace, Flags, OffsetInDescriptorsFromTableStart; } IRDescriptorRange1;
typedef struct { uint32_t ShaderRegister, RegisterSpace, Num32BitValues; } IRRootConstants;
typedef struct { uint32_t ParameterType; union { struct { uint32_t NumDescriptorRanges; const IRDescriptorRange *pDescriptorRanges; } DescriptorTable; IRRootConstants Constants; struct { uint32_t ShaderRegister, RegisterSpace; } Descriptor; }; uint32_t ShaderVisibility; } IRRootParameter;
typedef struct { uint32_t ParameterType; union { struct { uint32_t NumDescriptorRanges; const IRDescriptorRange1 *pDescriptorRanges; } DescriptorTable; IRRootConstants Constants; struct { uint32_t ShaderRegister, RegisterSpace, Flags; } Descriptor; }; uint32_t ShaderVisibility; } IRRootParameter1;
typedef struct { uint32_t Filter, AddressU, AddressV, AddressW; float MipLODBias; uint32_t MaxAnisotropy, ComparisonFunc, BorderColor; float MinLOD, MaxLOD; uint32_t ShaderRegister, RegisterSpace, ShaderVisibility; } IRStaticSamplerDescriptor;
typedef struct { uint32_t NumParameters; const IRRootParameter *pParameters; uint32_t NumStaticSamplers; const IRStaticSamplerDescriptor *pStaticSamplers; uint32_t Flags; } IRRootSignatureDescriptor;
typedef struct { uint32_t NumParameters; const IRRootParameter1 *pParameters; uint32_t NumStaticSamplers; const IRStaticSamplerDescriptor *pStaticSamplers; uint32_t Flags; } IRRootSignatureDescriptor1;
typedef struct { uint32_t version; union { IRRootSignatureDescriptor desc_1_0; IRRootSignatureDescriptor1 desc_1_1; }; } IRVersionedRootSignatureDescriptor;
_Static_assert(sizeof(IRRootParameter) == 32 && sizeof(IRRootParameter1) == 32 && sizeof(IRStaticSamplerDescriptor) == 52 && sizeof(IRVersionedRootSignatureDescriptor) == 48, "Direct3D 12's layout");
uint32_t IRErrorGetCode(const IRError *);
IRVersionedRootSignatureDescriptor *IRVersionedRootSignatureDescriptorCreateFromBlob(const uint8_t *, size_t, IRError **);
IRRootSignature *IRRootSignatureCreateFromDescriptor(const IRVersionedRootSignatureDescriptor *, IRError **); void IRRootSignatureDestroy(IRRootSignature *);
IRCompiler *IRCompilerCreate(void); void IRCompilerDestroy(IRCompiler *);
void IRCompilerSetGlobalRootSignature(IRCompiler *, const IRRootSignature *); void IRCompilerSetMinimumDeploymentTarget(IRCompiler *, int, const char *); void IRCompilerSetMinimumGPUFamily(IRCompiler *, int);
void IRCompilerSetValidationFlags(IRCompiler *, int); void IRCompilerIgnoreRootSignature(IRCompiler *, bool); void IRCompilerSetCompatibilityFlags(IRCompiler *, int);
void IRCompilerSetDualSourceBlendingConfiguration(IRCompiler *, int); void IRCompilerEnableGeometryAndTessellationEmulation(IRCompiler *, bool); void IRCompilerSetStageInGenerationMode(IRCompiler *, int);
void IRCompilerSetIntRTMask(IRCompiler *, uint8_t);
IRObject *IRObjectCreateFromDXIL(const uint8_t *, size_t, int); IRObject *IRCompilerAllocCompileAndLink(IRCompiler *, const char *, const IRObject *, IRError **); void IRObjectDestroy(IRObject *);
IRShaderStage IRObjectGetMetalIRShaderStage(const IRObject *); bool IRObjectGetMetalLibBinary(const IRObject *, IRShaderStage, IRMetalLibBinary *); bool IRObjectGetReflection(const IRObject *, IRShaderStage, IRShaderReflection *);
IRMetalLibBinary *IRMetalLibBinaryCreate(void); void IRMetalLibBinaryDestroy(IRMetalLibBinary *); size_t IRMetalLibGetBytecodeSize(const IRMetalLibBinary *); size_t IRMetalLibGetBytecode(const IRMetalLibBinary *, uint8_t *);
IRShaderReflection *IRShaderReflectionCreate(void); void IRShaderReflectionDestroy(IRShaderReflection *); const char *IRShaderReflectionCopyJSONString(const IRShaderReflection *);
#endif
