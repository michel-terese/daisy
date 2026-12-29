#!/usr/bin/env python3
"""carriedapp.py <DAISY.app> <work folder>: a 64-bit program converted by an app/convert.sh of its own (arm64), whose files
have to be in the app, under its signature, and only what it writes in its DAISY folder. It starts in its sandbox, with no
DAISY folder yet, as on another Mac: it changes one of its files, then starts a second program of its folder, which has to
see the change (42; 1: its file was not found, 2: not written, 3: the second program did not start, 5: it did not end
with 7, 8: it read something else). A folder of the layout from before is then tidied: what the app has goes, a save and a
changed file stay, and so does what the program wrote, after one more conversion too. DAISY's own folder is not used."""
import os, plistlib, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers, startprogram as sp
OPENED = lambda acc: f' lea Lname(%rip), %rcx\n mov ${acc}, %edx\n mov $7, %r8d\n xor %r9d, %r9d\n movq $3, 32(%rsp)\n mov %r9, 40(%rsp)\n mov %r9, 48(%rsp)\n call *LiCreateFileA(%rip)\n cmp $-1, %rax\n je 9f\n mov %rax, Lfile(%rip)\n'
IO = lambda f, b: f' mov Lfile(%rip), %rcx\n lea {b}(%rip), %rdx\n mov $4, %r8d\n lea Lgot(%rip), %r9\n movq $0, 32(%rsp)\n call *Li{f}(%rip)\n'
FNS = {'KERNEL32.dll': sp.FNS['KERNEL32.dll'] + ['CreateFileA', 'ReadFile', 'WriteFile', 'CloseHandle']}
DATA = sp.DATA + 'Lname: .asciz "C:\\\\daisy\\\\sub\\\\in.txt"\n .p2align 3\nLfile: .quad 0\nLgot: .long 0\nLnew: .ascii "NEW!"\nLbuf: .quad 0\n'
FIRST = ' sub $88, %rsp\n mov $1, %ebx\n' + OPENED('0xc0000000') + ' mov $2, %ebx\n' + IO('WriteFile', 'Lnew') + ' test %eax, %eax\n je 9f\n mov Lfile(%rip), %rcx\n call *LiCloseHandle(%rip)\n mov $3, %ebx\n' + sp.start('other', 'args') + ' test %eax, %eax\n je 9f\n' + sp.ended(7) + ' mov $42, %ebx\n' + sp.END
OTHER = ' sub $88, %rsp\n mov $8, %ebx\n' + OPENED('0x80000000') + IO('ReadFile', 'Lbuf') + ' mov Lbuf(%rip), %eax\n cmp Lnew(%rip), %eax\n jne 9f\n mov $7, %ebx\n' + sp.END
bad = 0
def ok(c, what):
    global bad; bad += not c; print('ok  ' if c else 'FAIL', what, flush=True)
if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit(__doc__)
    daisy, w = os.path.abspath(sys.argv[1]), os.path.realpath(sys.argv[2]); shutil.rmtree(w, ignore_errors=True); src = f'{w}/startprogram'; os.makedirs(src + '/sub')
    sp.write(w, 'startprogram', fibers.program(FIRST, DATA, FNS)); sp.write(w, 'other', fibers.program(OTHER, DATA, FNS))
    text = {'sub/in.txt': 'base in the app', 'big.dat': 'x' * 100000, 'set.cfg': 'as delivered'}
    for f, t in text.items(): open(f'{src}/{f}', 'w').write(t); os.utime(f'{src}/{f}', (1.6e9, 1.6e9))
    for f in ('.DS_Store', 'sub/.DS_Store'): open(f'{src}/{f}', 'w').write('Finder')
    subprocess.run(['/usr/bin/xattr', '-w', 'com.apple.FinderInfo', '0' * 32, src + '/big.dat'])   # the signature refuses it in an app
    games = os.path.expanduser(f'~/Library/Application Support/DAISY/essai-{os.getpid()}'); apps, home = w + '/apps', w + '/home'; os.makedirs(apps); os.makedirs(home)
    title = 'Carried test'; app, d = f'{apps}/{title}.app', f'{games}/{title}'; res = app + '/Contents/Resources'
    def convert():
        r = subprocess.run(['/bin/bash', daisy + '/Contents/Resources/convert.sh', src], env={**os.environ, 'HOME': home, 'DAISY_GAMES': games, 'DAISY_APPS': apps, 'DAISY_TITLE': title, 'DAISY_TMP': w}, capture_output=True, text=True)
        if 'DONE' not in r.stdout: print(r.stdout[-1500:] + r.stderr[-1500:]); raise SystemExit('did not convert')
    def run():
        i = plistlib.load(open(app + '/Contents/Info.plist', 'rb')); r = subprocess.run([f'{app}/Contents/MacOS/{i["CFBundleExecutable"]}'], env={**{k: v for k, v in os.environ.items() if not k.startswith('W64')}, 'W64_NOALERT': '1', 'DAISY_LAUNCHER': '0'}, capture_output=True, text=True, timeout=90)
        if r.returncode != 42: print(r.stderr[-900:])
        return r.returncode
    def rd(p): return open(p).read() if os.path.exists(p) else None
    def signed(): return subprocess.run(['/usr/bin/codesign', '--verify', '--deep', '--strict', app], capture_output=True).returncode == 0
    try:
        os.makedirs(games); convert()
        ok(all(rd(f'{res}/drive_c/data/{f}') == t for f, t in text.items()), 'the program\'s files are in the app'); ok(rd(res + '/daisy-root').startswith('~/'), 'the app names nobody'); ok(signed(), 'the signature is good')
        ok(not any('.DS_Store' in fs for _, _, fs in os.walk(app)) and os.path.exists(src + '/.DS_Store'), 'no .DS_Store in the app; those of the source stay'); ok(os.listdir(apps) == [title + '.app'], 'nothing is left beside the app')
        shutil.rmtree(d); r = run(); ok(r == 42, f'it runs with no DAISY folder yet, and its second program sees what it wrote (exit {r})')
        ok(rd(d + '/data/sub/in.txt') == 'NEW! in the app' and sorted(os.listdir(d + '/data')) == ['sub'], 'only what it wrote is in the DAISY folder'); ok(signed(), 'the app has not changed')
        # the layout from before
        shutil.rmtree(d + '/data'); shutil.copytree(src, d + '/data', ignore=shutil.ignore_patterns('*.exe')); os.makedirs(d + '/data/AppData'); open(d + '/data/AppData/1.save', 'w').write('saved'); open(d + '/data/set.cfg', 'w').write('as i like it'); os.makedirs(d + '/sc'); open(d + '/options.txt', 'w').write('fps=30\n')
        convert(); left = sorted(os.path.relpath(os.path.join(a, f), d) for a, _, fs in os.walk(d) for f in fs)
        ok(left == ['data/AppData/1.save', 'data/set.cfg', 'options.txt'] and rd(d + '/data/set.cfg') == 'as i like it', f'a folder of the old layout keeps the save and the changed file ({left})')
        r = run(); convert(); ok(r == 42 and rd(d + '/data/sub/in.txt') == 'NEW! in the app' and rd(d + '/data/AppData/1.save') == 'saved', 'a new conversion keeps what the program wrote')
    finally: shutil.rmtree(games, ignore_errors=True)
    sys.exit(bad != 0)
