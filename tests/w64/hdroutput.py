#!/usr/bin/env python3
"""hdroutput.py <work folder>: a Direct3D 12 program that looks for an HDR screen and shows frames in HDR10 there (arm64), as
UNCHARTED does. It asks the output for its color space, then the swap chain, sets the space and presents frames of one color,
goes back to the ordinary space and presents them again. A small library put in the program stands for the screen, with the
extended range of an HDR one or none, and reads what the window's layer was given. Any Mac will do, on macOS 26 or later.
The program ends with 42 when it was told of HDR both times, 43 when it was told of none; 1: Direct3D 12 did not start,
2: the output and the swap chain disagree. Shows a small window for two seconds, twice."""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers
from depthcopy import call
from stencilread import lst, made
SW, PQ = 'IDXGISwapChain4', 12
data = ''.join(f'L{n}: .quad 0\n' for n in 'win dev queue alloc list fence rtvs slot factory adapter output swap buf0 buf1 buf2 count'.split()) + 'Liid: .zero 16\nLqdesc: .zero 16\nLflag: .quad 0\nLoutdesc: .zero 160\n'
data += 'Lrtvdesc: .long 2, 3, 0, 0\nLcolor: .float 0.25, 0.5, 0.75, 1\nLdesc: .long 320, 200, 24, 0, 1, 0, 0x20, 3, 0, 4, 0, 0\n .p2align 3\nLclass: .zero 72\nLname: .asciz "hdr output"\n'
IMPORTS = {'KERNEL32.dll': ['ExitProcess', 'Sleep'], 'USER32.dll': ['RegisterClassA', 'CreateWindowExA', 'DefWindowProcA'], 'd3d12.dll': ['D3D12CreateDevice'], 'dxgi.dll': ['CreateDXGIFactory2']}
def shown(n):
    """present the frames of one color for a while"""
    return f' movl $60, Lcount(%rip)\n{n}: ' + call(SW, 'Present', 'Lswap', 1, 0) + f' decl Lcount(%rip)\n jne {n}b\n'
CODE = ''' push %rbx\n sub $112, %rsp
 mov LiDefWindowProcA(%rip), %rax\n mov %rax, Lclass+8(%rip)\n lea Lname(%rip), %rax\n mov %rax, Lclass+64(%rip)\n lea Lclass(%rip), %rcx\n call *LiRegisterClassA(%rip)
 xor %ecx, %ecx\n lea Lname(%rip), %rdx\n mov %rdx, %r8\n mov $0x90000000, %r9d\n movq $100, 32(%rsp)\n movq $100, 40(%rsp)\n movq $320, 48(%rsp)\n movq $200, 56(%rsp)
 movq $0, 64(%rsp)\n movq $0, 72(%rsp)\n movq $0, 80(%rsp)\n movq $0, 88(%rsp)\n call *LiCreateWindowExA(%rip)\n mov %rax, Lwin(%rip)
 xor %ecx, %ecx\n mov $0xb000, %edx\n lea Liid(%rip), %r8\n lea Ldev(%rip), %r9\n call *LiD3D12CreateDevice(%rip)\n mov $1, %ebx\n test %eax, %eax\n jne Lend
 xor %ecx, %ecx\n lea Liid(%rip), %rdx\n lea Lfactory(%rip), %r8\n call *LiCreateDXGIFactory2(%rip)
'''
CODE += made('CreateCommandQueue', '&Lqdesc', '&Liid', '&Lqueue') + made('CreateCommandAllocator', 0, '&Liid', '&Lalloc') + made('CreateCommandList', 0, 0, 'Lalloc', 0, '&Liid', '&Llist') + made('CreateFence', 0, 0, '&Liid', '&Lfence')
CODE += call('IDXGIFactory2', 'CreateSwapChainForHwnd', 'Lfactory', 'Lqueue', 'Lwin', '&Ldesc', 0, 0, '&Lswap') + made('CreateDescriptorHeap', '&Lrtvdesc', '&Liid', '&Lrtvs') + call('ID3D12DescriptorHeap', 'GetCPUDescriptorHandleForHeapStart', 'Lrtvs', '&Lslot')
for k in range(3):
    CODE += call(SW, 'GetBuffer', 'Lswap', k, '&Liid', f'&Lbuf{k}') + made('CreateRenderTargetView', f'Lbuf{k}', 0, 'Lslot') + lst('ClearRenderTargetView', 'Lslot', '&Lcolor', 0, 0)
    CODE += made('GetDescriptorHandleIncrementSize', 2) + ' mov %eax, %eax\n add %rax, Lslot(%rip)\n'
CODE += lst('Close') + call('ID3D12CommandQueue', 'ExecuteCommandLists', 'Lqueue', 1, '&Llist') + call('ID3D12CommandQueue', 'Signal', 'Lqueue', 'Lfence', 1)
CODE += '1: mov $1, %ecx\n call *LiSleep(%rip)\n' + call('ID3D12Fence', 'GetCompletedValue', 'Lfence') + ' cmp $1, %rax\n jb 1b\n'
CODE += call('IDXGIFactory1', 'EnumAdapters1', 'Lfactory', 0, '&Ladapter') + call('IDXGIAdapter1', 'EnumOutputs', 'Ladapter', 0, '&Loutput') + call('IDXGIOutput6', 'GetDesc1', 'Loutput', '&Loutdesc')
CODE += call(SW, 'CheckColorSpaceSupport', 'Lswap', PQ, '&Lflag') + f' mov $42, %ebx\n cmpl ${PQ}, Loutdesc+100(%rip)\n je 1f\n mov $43, %ebx\n1: mov $43, %eax\n sub Lflag(%rip), %eax\n cmp %eax, %ebx\n je 1f\n mov $2, %ebx\n jmp Lend\n1:'
CODE += ' cmp $42, %ebx\n jne 3f\n' + call(SW, 'SetColorSpace1', 'Lswap', PQ) + shown(1) + '3:' + call(SW, 'SetColorSpace1', 'Lswap', 0) + shown(1)
CODE += 'Lend: mov %ebx, %ecx\n call *LiExitProcess(%rip)\n int3\n'
LOOK = '''#import <Cocoa/Cocoa.h>
#import <QuartzCore/QuartzCore.h>
#import <IOSurface/IOSurface.h>
#import <objc/runtime.h>
static NSString *was;
static void look(CALayer *l) { for (CALayer *k in l.sublayers) look(k); id c = l.contents; if (!c || CFGetTypeID((CFTypeRef)c) != IOSurfaceGetTypeID()) return; IOSurfaceRef s = (IOSurfaceRef)c;
    CGColorSpaceRef pq = CGColorSpaceCreateWithName(kCGColorSpaceITUR_2100_PQ); CFTypeRef want = CGColorSpaceCopyPropertyList(pq), has = IOSurfaceCopyValue(s, kIOSurfaceColorSpace); uint32_t f = IOSurfaceGetPixelFormat(s), v;
    IOSurfaceLock(s, kIOSurfaceLockReadOnly, 0); memcpy(&v, (uint8_t *)IOSurfaceGetBaseAddress(s) + 100 * IOSurfaceGetBytesPerRow(s) + 4 * 160, 4); IOSurfaceUnlock(s, kIOSurfaceLockReadOnly, 0);
    int ten = f == 'l10r', b = ten ? 10 : 8, m = ten ? 1023 : 255; NSString *n = [NSString stringWithFormat:@"%@ %@ %@ %.1f %d %d %d", ten ? @"10-bit" : @"8-bit", has ? CFEqual(has, want) ? @"PQ" : @"other" : @"none", [l valueForKey:@"preferredDynamicRange"], [[l valueForKey:@"contentsHeadroom"] doubleValue], v >> 2 * b & m, v >> b & m, v & m];
    if (![n isEqual:was]) { was = [n retain]; fprintf(stderr, "layer %s\\n", n.UTF8String); } }
__attribute__((constructor)) static void go(void) { double k = atof(getenv("LOOK_RANGE")); method_setImplementation(class_getInstanceMethod(NSScreen.class, @selector(maximumPotentialExtendedDynamicRangeColorComponentValue)), imp_implementationWithBlock(^double(id s) { return k; }));
    dispatch_source_t t = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, dispatch_get_main_queue()); dispatch_source_set_timer(t, 0, 50000000, 0); dispatch_source_set_event_handler(t, ^{ for (NSWindow *w in NSApp.windows) look(w.contentView.layer); }); dispatch_resume(t); }
'''
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); open(w + '/look.m', 'w').write(LOOK); look = {'W64_NOALERT': '1', 'DYLD_INSERT_LIBRARIES': w + '/look.dylib'}
    subprocess.run(['clang', '-arch', 'arm64', '-dynamiclib', '-w', '-framework', 'Cocoa', '-framework', 'QuartzCore', '-framework', 'IOSurface', '-o', w + '/look.dylib', w + '/look.m'], check=True)
    plain = '8-bit none standard 0.0 64 128 191'; ok = 1; asm = fibers.program(CODE, data, IMPORTS); (b, app) = fibers.build(w, 'hdroutput', asm)
    if b.returncode: sys.exit('FAIL hdroutput: not converted\n' + (b.stdout + b.stderr)[-1500:])
    for range_, code, layers in (('16', 42, ['10-bit PQ high 7.9 256 512 767', plain]), ('1', 43, [plain])):
        r = subprocess.run([app], env={**os.environ, **look, 'LOOK_RANGE': range_}, capture_output=True, text=True, timeout=60); got = [l[6:] for l in r.stderr.splitlines() if l.startswith('layer ')]
        good = r.returncode == code and got == layers; ok &= good
        print('ok  ' if good else 'FAIL', f"hdroutput: a screen {'with' if code == 42 else 'without'} HDR (exit {r.returncode}, {got})", '' if good else r.stderr[-500:])
    sys.exit(not ok)
