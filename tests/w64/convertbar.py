#!/usr/bin/env python3
"""convertbar.py <DAISY.app> <work folder>: what a conversion says while it runs, for a program that starts a second one
(carriedapp.py's). The bar has to move for the second program too, and never go back; the build log it names has to be
there and grow, with the stages' percentages; the Mac has to be kept awake until the end, and no longer. DAISY's own
folder is not used."""
import os, re, shutil, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import carriedapp as ca, fibers, startprogram as sp
bad = 0
def ok(c, what):
    global bad; bad += not c; print('ok  ' if c else 'FAIL', what, flush=True)
def awake(pid): return f'caffeinate -i -w {pid}' in subprocess.run(['/bin/ps', '-axo', 'command'], capture_output=True, text=True).stdout
if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit(__doc__)
    daisy, w = os.path.abspath(sys.argv[1]), os.path.realpath(sys.argv[2]); shutil.rmtree(w, ignore_errors=True); src = w + '/startprogram'; os.makedirs(src); os.makedirs(w + '/home'); os.makedirs(w + '/apps')
    sp.write(w, 'startprogram', fibers.program(ca.FIRST, ca.DATA, ca.FNS)); sp.write(w, 'other', fibers.program(ca.OTHER, ca.DATA, ca.FNS))
    p = subprocess.Popen(['/bin/bash', daisy + '/Contents/Resources/convert.sh', src], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         env={**os.environ, 'HOME': w + '/home', 'DAISY_GAMES': w + '/games', 'DAISY_APPS': w + '/apps', 'DAISY_TITLE': 'Bar test', 'DAISY_TMP': w})
    bar, second, logs, slept, seen, text = [], None, [], [], 0, ''
    for l in p.stdout:
        l = l.rstrip('\n'); text += l + '\n'
        if l.startswith('PROGRESS '):
            bar.append(int(l[9:])); slept += [] if bar[-1] == 100 or awake(p.pid) else [len(bar)]   # at 100 the script is ending
            if logs and os.path.exists(logs[0]): seen = max(seen, os.path.getsize(logs[0]))
        elif l.startswith('LOG '): logs.append(l[4:])
        elif l.startswith('STAGE Rewriting other.exe'): second = len(bar)
    p.wait(); time.sleep(1)
    ok(p.returncode == 0 and 'DONE ' in text, 'the program is converted')
    if bad: print(text[-1500:])
    ok(second is not None and max(bar[:second] or [100]) < 60, f'the first program does not fill the bar ({max(bar[:second or 0] or [0])})')
    ok(len({x for x in bar[second or len(bar):] if x < 97}) >= 3, f'the bar moves for the second ({sorted(set(bar[second or len(bar):]))})')
    ok(bar == sorted(bar) and bar[-1:] == [100], 'it never goes back, and ends at 100')
    ok(slept in ([], [1]), f'the Mac is kept awake (not at lines {slept[:5]} of {len(bar)}; at the first, caffeinate may still be starting)'); ok(not awake(p.pid), 'and no longer than the conversion')
    ok(len(logs) == 2 and seen > 0 and os.path.exists(logs[1]), f'the log is named and filled while it is written ({seen} bytes), then the copy that is kept ({len(logs)} named)')
    kept = open(logs[1]).read() if len(logs) == 2 and os.path.exists(logs[1]) else ''
    ok(len(re.findall(r'^@P compile 100%$', kept, re.M)) == 2, 'it tells how far each program is')
    sys.exit(bad != 0)
