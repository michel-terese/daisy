#!/usr/bin/env python3
"""Sharper scenery for Battle vs. Chess (.pak archives "TPAK" 6, tpakfont.py): the colour pictures of its boards and
landscapes, made for screens about 1280 wide, twice as large, with the detail macOS's learned scaler adds (texup.m).

    tpaktex.py <texup> <folder>     in every such archive below <folder>, in place (a conversion's copy)
    tpaktex.py --selftest           a synthetic archive, with a scaler that only repeats points

The picture gets one more, larger level (they are kept from the smallest to the largest); its own levels stay as they are, so that nothing changes far away. One
without smaller copies (a sky, always seen from near) is replaced. Relief maps, light maps and reflections are left: more
points add nothing to them. Where texup finds no scaler (before macOS 26) the archives stay as they are."""
import os, struct, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tpakfont import Bad, deflate, inflate, flip, read, tables

KINDS = {b'DXT1': 1, b'DXT3': 3, b'DXT5': 5}
SMALLEST, MOST = 128, 2 << 20   # a side at least; points at most: a 32-bit program holds them all in its memory
MARK = b'DAISY x2'              # in the header's reserved words: done


def wanted(name):
    n = name.lower().replace('\\', '/').split('/')
    return n[0] == 'mapskit' and n[-1].endswith('.dds') and 'lightmaps' not in n and not n[-1][:-4].endswith(('_nm', '_nrm', '_cm')) and 'cubemap' not in n[-1]


def convert(f, enlarge):
    """the archive with larger pictures, and their names; (None, []) when it has none"""
    n, head, names, ents, blocks, base = read(f); jobs = []
    for e in ents:
        name, at = names.get(e[2], ''), base + e[1]; h = f[at:at + 128]
        if not wanted(name) or len(h) < 128 or h[:4] != b'DDS ' or not e[3]: continue
        hh, w = struct.unpack_from('<2I', h, 12); mips = max(1, struct.unpack_from('<I', h, 28)[0]); kind = KINDS.get(h[84:88])
        if not kind or MARK in h or struct.unpack_from('<I', h, 112)[0] or w % 4 or hh % 4 or min(w, hh) < SMALLEST or w * hh > MOST: continue
        if e[3] != mips or e[4] + e[3] > len(blocks): raise Bad('a picture whose blocks are not its levels')
        o, size, packed = blocks[e[4] + e[3] - 1]   # the smallest level comes first
        if size != w * hh // (2 if kind == 1 else 1) or base + o + packed > len(f): raise Bad('a picture of another size than stated')
        jobs.append((e, name, w, hh, kind, mips, inflate(f[base + o:base + o + packed], size)))
    if not jobs: return None, []
    top = {id(e): (big, mips) for (e, _, _, _, _, mips, _), big in zip(jobs, enlarge([j[2:5] + j[6:] for j in jobs]))}
    data, table, first = bytearray(f[base:]), [], {}
    for e, name, w, h, kind, mips, pic in jobs:
        d = bytearray(f[base + e[1]:base + e[1] + 128]); grown = 4 * len(pic) if mips > 1 else 3 * len(pic); e[0] += grown
        struct.pack_into('<3I', d, 12, 2 * h, 2 * w, 4 * len(pic)); struct.pack_into('<I', d, 28, mips + 1 if mips > 1 else struct.unpack_from('<I', d, 28)[0])
        d[32:32 + len(MARK)] = MARK; data[e[1]:e[1] + 128] = d
    for e in sorted((e for e in ents if e[3]), key=lambda e: e[4]):   # the blocks again, in their order, the new ones with theirs
        own = blocks[e[4]:e[4] + e[3]]
        if id(e) in top:
            big, mips = top[id(e)]; z = deflate(big); z = z if len(z) < len(big) else big; data += b'\0' * (-len(data) % 4); own = (own if mips > 1 else []) + [[len(data), len(big), len(z)]]; data += z
        elif (e[4], e[3]) in first: e[4] = first[e[4], e[3]]; continue
        else: first[e[4], e[3]] = len(table)
        e[3], e[4] = len(own), len(table); table += own
    if len(table) > 0xffff: raise Bad('too many blocks')
    return tables(n, head, ents, table) + bytes(data), [j[1] for j in jobs]


def scaler(tool):
    def enlarge(pics):
        r = subprocess.run([tool], input=b''.join(struct.pack('<3I', *p[:3]) + p[3] for p in pics), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if r.returncode or len(r.stdout) != 4 * sum(len(p[3]) for p in pics): raise Bad('the scaler stopped (%d)' % r.returncode)
        o = 0
        for p in pics: yield r.stdout[o:o + 4 * len(p[3])]; o += 4 * len(p[3])
    return enlarge


def run(tool, top):
    paks = []
    for d, _, files in os.walk(top):
        for x in sorted(files):
            p = os.path.join(d, x)
            if x.lower().endswith('.pak') and not os.path.islink(p) and os.path.isfile(p):
                with open(p, 'rb') as i:
                    if i.read(8) == b'TPAK\6\0\0\0': paks.append(p)
    if not paks: return
    if subprocess.run([tool], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
        print('scenery: left as it is, this Mac has no learned scaler (macOS 26)'); return
    def one(p):
        tmp = None
        try:
            with open(p, 'rb') as i: f = i.read()
            new, done = convert(f, scaler(tool))
            if not new: return
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(p))   # beside it, then in its place, as tpakfont.py
            with os.fdopen(fd, 'wb') as o: o.write(new)
            os.chmod(tmp, os.stat(p).st_mode & 0o777 | 0o200); os.replace(tmp, p); tmp = None
            print('scenery: %s: %d pictures made twice as large' % (os.path.basename(p), len(done)))
        except (Bad, struct.error, OSError, OverflowError) as err:
            print('scenery: %s left as it is: %s' % (os.path.basename(p), err))
        finally:
            if tmp and os.path.exists(tmp): os.unlink(tmp)
    with ThreadPoolExecutor(4) as x: list(x.map(one, paks))   # packing the blocks takes the time, and runs beside Python


def unpack(f):
    n, head, names, ents, blocks, base = read(f); out = {}
    for e in ents:
        b = f[base + e[1]:base + e[1] + (128 if e[3] else e[0])]
        for o, u, c in blocks[e[4]:e[4] + e[3]]: b += inflate(f[base + o:base + o + c], u)
        if len(b) != e[0]: raise Bad('a file of another size than stated')
        out[names[e[2]]] = b
    return out


def selftest():
    fails = 0
    def arm(name, ok):
        nonlocal fails; fails += not ok; print(('ok   ' if ok else 'FAIL ') + name)
    def dds(w, h, cc, mips):
        b = 8 if cc == b'DXT1' else 16; lv = [bytes([i + 1]) * (max(1, (w >> i) // 4) * max(1, (h >> i) // 4) * b) for i in range(mips)]
        return struct.pack('<4s7I44x2I4s20x4I4x', b'DDS ', 124, 0xa1007, h, w, len(lv[0]), 0, mips if mips > 1 else 0, 32, 4, cc, 0x401008, 0, 0, 0), lv[::-1]
    pics = {'mapskit\\a\\textures\\wall_d.dds': dds(256, 512, b'DXT5', 9), 'mapskit\\a\\textures\\wall_nm.dds': dds(256, 256, b'DXT5', 9), 'mapskit\\a\\lightmaps\\wall.dds': dds(512, 512, b'DXT1', 1),
            'mapskit\\a\\textures\\sky_d.dds': dds(512, 128, b'DXT1', 1), 'mapskit\\a\\textures\\tiny_d.dds': dds(64, 64, b'DXT5', 7), 'models\\k_d.dds': dds(256, 256, b'DXT5', 9), 'mapskit\\a\\textures\\huge_d.dds': dds(2048, 2048, b'DXT1', 2)}
    t, data, blocks, ents, want = b'', b'', [], [], {}
    for i, name in enumerate(['a.txt'] + list(pics) + ['z.txt']):
        k = len(name); h, lv = pics.get(name, (b'text of ' + name.encode(), [])); body = h + b''.join(lv); want[name] = body
        ents.append([len(body), len(data), len(t) + 4, len(lv), len(blocks)]); t += struct.pack('<I', k) + bytes(c ^ (((k + j) * 2 + k % 5 + i) & 255) for j, c in enumerate(name.encode())) + b'\0'; data += h
        for l in lv: z = deflate(l); blocks.append([len(data), len(l), len(z)]); data += z
    n = len(ents); z = deflate(t); head = struct.pack('<4s4I2I', b'TPAK', 6, 0, n, ~(6 << 2) & 0xffffffff, len(t), len(z)) + flip(z, n); head += b'\0' * (-len(head) % 4) + struct.pack('<%dI' % n, *range(n))
    f = tables(n, head, ents, blocks) + data; arm('the synthetic archive reads back', unpack(f) == want)
    new, done = convert(f, lambda ps: [b'\xee' * (4 * len(p[3])) for p in ps]); got = unpack(new); wall, sky = 'mapskit\\a\\textures\\wall_d.dds', 'mapskit\\a\\textures\\sky_d.dds'
    arm('the wall and the sky are enlarged, nothing else is', done == [wall, sky] and all(got[k] == want[k] for k in want if k not in done) and len(got) == n)
    w, s = got[wall], got[sky]; size = 256 * 512
    arm('the wall has one more level, its own ones are the same', struct.unpack_from('<2I', w, 12) == (1024, 512) and struct.unpack_from('<I', w, 28)[0] == 10 and w[-4 * size:] == b'\xee' * 4 * size and w[128:-4 * size] == want[wall][128:])
    arm('the sky is replaced', struct.unpack_from('<2I', s, 12) == (256, 1024) and struct.unpack_from('<I', s, 28)[0] == 0 and s[128:] == b'\xee' * (512 * 128 * 2))
    arm('a second run changes nothing', convert(new, None) == (None, []))
    def stops(ps): raise Bad('x')
    try: convert(f, stops); arm('a scaler that stops is told', False)
    except Bad: arm('a scaler that stops is told', True)
    print('tpaktex selftest: %d failed' % fails); return 1 if fails else 0


if __name__ == '__main__':
    if sys.argv[1:] == ['--selftest']: sys.exit(selftest())
    if len(sys.argv) != 3: sys.exit(__doc__)
    run(sys.argv[1], sys.argv[2])
