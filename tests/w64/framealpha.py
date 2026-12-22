#!/usr/bin/env python3
"""framealpha.py <work folder>: a Direct3D 11 frame of one color whose alpha is 0 (arm64). Windows shows a frame's color
and takes no notice of its alpha; blended, the window's background showed through instead. A small library put in the
program reads the window's middle as the screen shows it. Shows a small window for a second and a half."""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers, hiddenwin
from depthcopy import call
C = 'ID3D11DeviceContext'
DRAW = call('IDXGISwapChain', 'GetBuffer', 'Lswap', 0, '&Liid', '&Lback') + call('ID3D11Device', 'CreateRenderTargetView', 'Ldev', 'Lback', 0, '&Lview')
DRAW += call(C, 'ClearRenderTargetView', 'Lctx', 'Lview', '&Lcolor') + call('IDXGISwapChain', 'Present', 'Lswap', 0, 0)
CODE = hiddenwin.CODE.replace(' mov $500, %ecx', DRAW + ' mov $1500, %ecx')
DATA = 'Lcolor: .float 0.2, 0.4, 0.6, 0\nLback: .quad 0\nLview: .quad 0\n' + hiddenwin.DATA + '\n .p2align 3\nLiid: .quad 0x4e8948956f15aaf2, 0x9c4e7a7b7c7ad308\n'
LOOK = '''#import <Cocoa/Cocoa.h>
#include <dlfcn.h>
__attribute__((constructor)) static void go(void) { dispatch_after(dispatch_time(0, 1000000000), dispatch_get_main_queue(), ^{
    CGImageRef (*shot)(CGRect, uint32_t, uint32_t, uint32_t) = dlsym(RTLD_DEFAULT, "CGWindowListCreateImage");
    for (NSWindow *w in NSApp.windows) { CGImageRef im = shot && w.isVisible ? shot(CGRectNull, 8, (uint32_t)w.windowNumber, 1) : 0; if (!im) continue; uint8_t p[4] = {0};
        CGContextRef c = CGBitmapContextCreate(p, 1, 1, 8, 4, CGImageGetColorSpace(im), kCGImageAlphaPremultipliedLast); size_t x = CGImageGetWidth(im), y = CGImageGetHeight(im);
        CGContextDrawImage(c, CGRectMake(-(double)(x / 2), -(double)(y / 2), x, y), im); fprintf(stderr, "middle %u %u %u %u\\n", p[0], p[1], p[2], p[3]); } }); }
'''
if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    w = os.path.abspath(sys.argv[1]); open(w + '/look.m', 'w').write(LOOK)
    subprocess.run(['clang', '-arch', 'arm64', '-dynamiclib', '-w', '-framework', 'Cocoa', '-o', w + '/look.dylib', w + '/look.m'], check=True)
    if not fibers.run(w, 'framealpha', fibers.program(CODE, DATA, hiddenwin.IMPORTS), 'a frame of one color'): sys.exit(1)
    r = subprocess.run([w + '/framealpha.out/framealpha.app/Contents/MacOS/framealpha'], env={**os.environ, 'W64_NOALERT': '1', 'DYLD_INSERT_LIBRARIES': w + '/look.dylib'}, capture_output=True, text=True, timeout=60)
    p = [list(map(int, l.split()[1:])) for l in r.stderr.splitlines() if l.startswith('middle ')]
    ok = r.returncode == 42 and len(p) == 1 and p[0][3] == 255 and all(abs(a - b) < 20 for a, b in zip(p[0], (51, 102, 153)))   # the screen's color profile moves them a little
    print('ok  ' if ok else 'FAIL', f"framealpha: a frame's alpha is not shown (exit {r.returncode}, {p})", '' if ok else r.stderr[-500:]); sys.exit(not ok)
