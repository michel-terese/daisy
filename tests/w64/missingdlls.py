#!/usr/bin/env python3
"""missingdlls.py <DAISY.app> <work folder>: what a conversion says of libraries that are not in the program's folder. A program
that only names one while it runs (d3dx9_30.dll) is told there are optional ones, without a name or anything to do; one that
also imports msvcp120.dll is told that name too. In both cases the end of last-build.log lists them all, each as needed or
optional. DAISY's own folder is not used."""
import os, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fibers, startprogram as sp
OPT = 'Some optional DLLs were not converted. The full list is at the end of last-build.log.'
def convert(daisy, w, name, fns):
    src = f'{w}/{name}/startprogram'; os.makedirs(src); [os.makedirs(f'{w}/{name}/{d}') for d in ('home', 'apps')]
    sp.write(f'{w}/{name}', name, fibers.program(' sub $40, %rsp\n mov $42, %ecx\n call *LiExitProcess(%rip)\n int3\n', 'Lname: .asciz "d3dx9_30.dll"\n', fns))
    return subprocess.Popen(['/bin/bash', daisy + '/Contents/Resources/convert.sh', src], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            env={**os.environ, 'HOME': f'{w}/{name}/home', 'DAISY_GAMES': f'{w}/{name}/games', 'DAISY_APPS': f'{w}/{name}/apps', 'DAISY_TITLE': name, 'DAISY_TMP': f'{w}/{name}'})
if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit(__doc__)
    daisy, w = os.path.abspath(sys.argv[1]), os.path.realpath(sys.argv[2]); shutil.rmtree(w, ignore_errors=True); bad = 0
    k = {'KERNEL32.dll': ['ExitProcess']}
    runs = {n: convert(daisy, w, n, f) for n, f in (('optional', k), ('needed', {**k, 'MSVCP120.dll': ['_Xtime_get_ticks']}))}
    for n, p in runs.items():
        out = p.communicate()[0]; notes = [l[5:] for l in out.splitlines() if l.startswith('NOTE ') and 'sandbox' not in l]
        try: log = open(f'{w}/{n}/home/Library/Application Support/DAISY/last-build.log').read()
        except OSError: log = ''
        i, j, a, b = (log.rfind(x) for x in ('REQUIRED: ', 'OPTIONAL: ', '  msvcp120.dll - ', '  d3dx9_30.dll - '))
        for ok, what in (('DONE ' in out, 'it is converted'),
                         (notes == [OPT] if n == 'optional' else len(notes) == 1 and 'msvcp120.dll' in notes[0] and 'd3dx9' not in notes[0] and notes[0].endswith(OPT), f'the message {notes}'),
                         ((i < 0 and a < 0 if n == 'optional' else 0 < i < a < j) and 0 < j < b, 'the log ends with the list')):
            bad += not ok; print('ok  ' if ok else 'FAIL', f'{n}: {what}')
        if 'DONE ' not in out: print(out[-900:])
    sys.exit(bad != 0)
