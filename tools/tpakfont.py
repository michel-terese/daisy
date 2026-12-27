#!/usr/bin/env python3
"""Larger font pictures for a game whose text is drawn from small ones (Battle vs. Chess, .pak archives "TPAK" 6).

    tpakfont.py <folder>     enlarges them in every such archive below <folder>, in place (a conversion's copy)
    tpakfont.py --selftest   synthetic archives, both ways a font is stored

The game has its lettering in two sizes, made for screens about 1280 wide, and stretches it: at 2880x1620 by 1.7, and
every step of the small letters shows. The glyph places in its .fnt files are fractions of the picture (0..4096) and
the glyph widths are kept apart from it, so a larger picture takes the small one's place and nothing else changes.

SCALE is 2, not more: the pictures have no smaller copies (mipmaps), and at the game's low resolutions a larger one
would be shrunk by more than the graphics chip's 2x2 filter covers and lose parts of its strokes.

The archive (measured): 'TPAK', u32 6, u32 0, u32 files, ~(6 << 2), then two deflated tables, each after its u32 size and
u32 packed size and with its first word XORed: the names (word ^ files), u32 order[files] between them, the entries
(word ^ packed size + files). An entry is u32 size, u32 offset, u32 name (its place in the table), u16 number of blocks, u16 first
block. Then u32 blocks and per block u32 offset, u32 size, u32 packed size; offsets count from the end of that table.
A texture with blocks has only its 128-byte header at its offset and its picture in the blocks; without, it is whole.
A name is u32 length, its characters XORed by place, 0."""
import math, os, struct, sys, tempfile, zlib

SCALE, SMALLEST, LARGEST = 2, 512, 1024   # pictures of this size are enlarged: the 8-point debug font is not, nor one already done
A8L8 = (0x20001, 0, 16, 0xff, 0, 0, 0xff00)
LIMIT = 64 << 20


class Bad(Exception): pass


def inflate(b, want):
    if not 0 <= want <= LIMIT: raise Bad('a size out of range')
    if len(b) == want: return bytes(b)
    d = zlib.decompressobj(-15)
    try: o = d.decompress(b, want + 1)
    except zlib.error: raise Bad('a block that does not unpack')
    if len(o) != want: raise Bad('a block of another size than stated')
    return o


def deflate(b):
    z = zlib.compressobj(9, zlib.DEFLATED, -15)
    return z.compress(bytes(b)) + z.flush()


def flip(b, key):   # the first word of a table, masked
    return struct.pack('<I', struct.unpack_from('<I', b)[0] ^ (key & 0xffffffff)) + bytes(b[4:])


def names_of(t, n):
    out, p = {}, 0
    for i in range(n):
        k = struct.unpack_from('<I', t, p)[0]; p += 4
        if p + k + 1 > len(t): raise Bad('a name past the end of its table')
        out[p] = bytes(c ^ (((k + j) * 2 + k % 5 + i) & 255) for j, c in enumerate(t[p:p + k])).decode('latin-1'); p += k + 1
    return out


def read(f):
    """number of files, header (up to the entries), names, entries, blocks, where the data starts"""
    n = struct.unpack_from('<I', f, 12)[0]
    if f[:8] != b'TPAK\6\0\0\0' or n > 1 << 20: raise Bad('another kind of archive')
    size, packed = struct.unpack_from('<2I', f, 20)
    if packed < 4 or packed > len(f) - 28: raise Bad('a table past the end')
    names = names_of(inflate(flip(f[28:28 + packed], n), size), n)
    p = 28 + packed; p += -p % 4 + 4 * n; head = bytes(f[:p])
    size, packed = struct.unpack_from('<2I', f, p); p += 8
    if packed < 4 or packed > len(f) - p or size != 16 * n: raise Bad('a table past the end')
    t = inflate(flip(f[p:p + packed], packed + n), size); p += packed; p += -p % 4
    ents = [list(struct.unpack_from('<3I2H', t, 16 * i)) for i in range(n)]
    k = struct.unpack_from('<I', f, p)[0]; p += 4
    if 12 * k > len(f) - p: raise Bad('a table past the end')
    return n, head, names, ents, [list(struct.unpack_from('<3I', f, p + 12 * i)) for i in range(k)], p + 12 * k


def tables(n, head, ents, blocks):   # what stands before the data, the names and order as they were
    t = b''.join(struct.pack('<3I2H', *e) for e in ents); z = deflate(t)
    o = head + struct.pack('<2I', len(t), len(z)) + flip(z, len(z) + n)
    return o + b'\0' * (-len(o) % 4) + struct.pack('<I', len(blocks)) + b''.join(struct.pack('<3I', *b) for b in blocks)


REACH = 4
def weights(shift, blur, total):
    """how much each of the pixels -REACH..REACH gives to a point `shift` pixels off the middle one: a Mitchell filter,
    after a Gaussian blur if asked, as whole numbers that sum to `total`"""
    def m(x):
        x = abs(x)
        return (7 * x ** 3 - 12 * x * x + 16 / 3) / 6 if x < 1 else (-7 / 3 * x ** 3 + 12 * x * x - 20 * x + 32 / 3) / 6 if x < 2 else 0.0
    g = {j: math.exp(-j * j / (2 * blur * blur)) if blur else float(j == 0) for j in range(-2, 3)}
    w = [sum(g[j] * m(d - j - shift) for j in g) for d in range(-REACH, REACH + 1)]
    r = [round(v * total / sum(w)) for v in w]; r[r.index(max(r))] += total - sum(r)
    return r


def enlarge(plane, w, h, gain, blur):
    """One 8-bit picture SCALE times larger. A row is one big number with 32 bits per pixel, so that adding up weighted
    rows, and one row shifted by some pixels, does a whole row at a time. Values are kept 24 up, for a filter that goes
    below 0. `gain` makes edges that much steeper about their middle."""
    K, pad = SCALE, REACH; W = w + 2 * pad
    shifts = [(p + .5) / K - .5 for p in range(K)]
    down, across = [weights(s, blur, 1024) for s in shifts], [weights(s, blur, 860) for s in shifts]
    ones = int.from_bytes(b'\1\0\0\0' * W, 'little'); lift, low, half = ones * (24 << 10), ones * 0xffff, ones << 15
    back = bytes(max(0, min(255, round(((v * 65536 / 55040 - 24) / 255 - .5) * gain * 255 + 127.5))) for v in range(256))
    rows, empty = [0] * pad, bytes(w)
    for y in range(h):
        r = plane[y * w:(y + 1) * w]
        if r == empty: rows.append(0); continue
        b = bytearray(4 * W); b[4 * pad:4 * (pad + w):4] = r; rows.append(int.from_bytes(b, 'little'))
    rows += [0] * pad; out = bytearray()
    for y in range(h):
        near = rows[y:y + 2 * REACH + 1]
        if not any(near): out += bytes(K * K * w); continue
        for c in down:
            v = (sum(a * r for a, r in zip(c, near)) + lift) >> 4 & low
            line = bytearray(K * w)
            for p, a in enumerate(across):
                s = half
                for d, k in zip(range(-REACH, REACH + 1), a): s += k * (v >> 32 * d if d >= 0 else v << -32 * d)
                line[p::K] = (s >> 32 * pad & (1 << 32 * w) - 1).to_bytes(4 * w, 'little')[2::4]
            out += line.translate(back)
    return bytes(out)


def larger(pic, w, h):
    """brightness is the letter, alpha the letter with its dark, soft rim: the letter's edge is smoothed and kept
    crisp, the rim only enlarged (made steeper, it turns into a hard black outline)"""
    out = bytearray(len(pic) * SCALE * SCALE)
    out[0::2] = enlarge(pic[0::2], w, h, 2.2, .7); out[1::2] = enlarge(pic[1::2], w, h, 1, 0)
    return bytes(out)


def convert(f):
    """the archive with larger fonts, and their names; (None, []) when it has none to enlarge"""
    n, head, names, ents, blocks, base = read(f); edits, done = [], []   # edits: offset, old length, new bytes
    for e in ents:
        name = names.get(e[2], ''); at = base + e[1]; h = bytearray(f[at:at + 128])
        if not (name.lower().replace('\\', '/').startswith('fonts/') and name.lower().endswith('.dds')) or len(h) < 128 or h[:4] != b'DDS ': continue
        hh, w = struct.unpack_from('<2I', h, 12); mips = struct.unpack_from('<I', h, 28)[0]
        if struct.unpack_from('<7I', h, 80) != A8L8 or mips > 1 or not (SMALLEST <= w <= LARGEST and SMALLEST <= hh <= LARGEST) or e[0] != 128 + 2 * w * hh: continue
        if e[3] > 1: continue
        struct.pack_into('<3I', h, 12, hh * SCALE, w * SCALE, 2 * w * SCALE); e[0] = 128 + 2 * w * hh * SCALE * SCALE
        if e[3]:
            if e[4] >= len(blocks): raise Bad('a block that is not there')
            b = blocks[e[4]]
            if b[1] != 2 * w * hh or base + b[0] + b[2] > len(f): raise Bad('a font block of another size')
            pic = larger(inflate(f[base + b[0]:base + b[0] + b[2]], b[1]), w, hh); z = deflate(pic)
            edits += [(e[1], 128, bytes(h)), (b[0], b[2], z)]; b[1], b[2] = len(pic), len(z)
        else:
            pic = f[at + 128:at + 128 + 2 * w * hh]
            if len(pic) != 2 * w * hh: raise Bad('a font past the end')
            edits.append((e[1], 128 + len(pic), bytes(h) + larger(pic, w, hh)))
        done.append(name)
    if not done: return None, []
    edits.sort(); parts, p = [], base
    for (o, k, new), nxt in zip(edits, edits[1:] + [(len(f) - base, 0, b'')]):
        if o + k > nxt[0]: raise Bad('files that overlap')
        parts += [f[p:base + o], new]; p = base + o + k
    parts.append(f[p:])
    def moved(o):
        d = 0
        for a, k, new in edits:
            if a < o < a + k: raise Bad('files that overlap')
            if a < o: d += len(new) - k
        return o + d
    for x in ents: x[1] = moved(x[1])
    for b in blocks: b[0] = moved(b[0])
    return b''.join([tables(n, head, ents, blocks)] + parts), done


def run(top):
    for d, _, files in os.walk(top):
        for x in sorted(files):
            p = os.path.join(d, x)
            if not x.lower().endswith('.pak') or os.path.islink(p) or not os.path.isfile(p): continue
            tmp = None
            try:
                with open(p, 'rb') as i:
                    if i.read(8) != b'TPAK\6\0\0\0': continue
                    i.seek(0); f = i.read()
                new, done = convert(f)
                if not new: continue
                # beside it, then in its place: a full disk leaves the archive as it was, and a hard link's other name too
                fd, tmp = tempfile.mkstemp(dir=d)
                with os.fdopen(fd, 'wb') as o: o.write(new)
                os.chmod(tmp, os.stat(p).st_mode & 0o777 | 0o200); os.replace(tmp, p); tmp = None
                print('fonts: %s: %d font pictures made %d times larger' % (x, len(done), SCALE))
            except (Bad, struct.error, OSError, OverflowError) as err:
                print('fonts: %s left as it is: %s' % (x, err))
            finally:
                if tmp and os.path.exists(tmp): os.unlink(tmp)


def selftest():
    fails = 0
    def arm(name, ok):
        nonlocal fails; fails += not ok; print(('ok   ' if ok else 'FAIL ') + name)
    def dds(w, h): return struct.pack('<4s7I44x8I20x', b'DDS ', 124, 0x81007, h, w, 2 * w, 0, 0, 32, *A8L8)
    W, H = 1024, 512; pic = bytearray(2 * W * H)
    for y in range(100, 200):   # a slanted stroke with a rim 3 wide
        for x in range(300 + y // 3, 340 + y // 3): pic[2 * (y * W + x) + 1] = 255
        for x in range(303 + y // 3, 337 + y // 3): pic[2 * (y * W + x)] = 255
    pic = bytes(pic); small = dds(256, 256) + bytes(2 * 256 * 256)
    def pak(blocked):
        files = [('a.txt', b'first'), ('fonts\\big.dds', dds(W, H) + pic), ('fonts\\small.dds', small), ('ui\\big.dds', dds(W, H) + pic), ('z.txt', b'last')]
        t, data, blocks, ents, late = b'', b'', [], [], []
        for i, (name, body) in enumerate(files):
            k = len(name); cut = blocked and body[:4] == b'DDS '
            ents.append([len(body), len(data), len(t) + 4, int(cut), len(late)])
            t += struct.pack('<I', k) + bytes(c ^ (((k + j) * 2 + k % 5 + i) & 255) for j, c in enumerate(name.encode())) + b'\0'
            data += body[:128] if cut else body
            if cut: late.append(body[128:])
        for b in late: z = deflate(b); blocks.append([len(data), len(b), len(z)]); data += z
        n = len(files); z = deflate(t); head = struct.pack('<4s4I2I', b'TPAK', 6, 0, n, ~(6 << 2) & 0xffffffff, len(t), len(z)) + flip(z, n)
        head += b'\0' * (-len(head) % 4) + struct.pack('<%dI' % n, *range(n))
        return files, tables(n, head, ents, blocks) + data
    def unpack(f):
        n, head, names, ents, blocks, base = read(f); out = {}
        for e in ents:
            b = f[base + e[1]:base + e[1] + (128 if e[3] else e[0])]
            for o, u, c in blocks[e[4]:e[4] + e[3]]: b += inflate(f[base + o:base + o + c], u)
            out[names[e[2]]] = b
        return out
    for blocked in (True, False):
        kind = 'in packed blocks' if blocked else 'stored whole'; files, f = pak(blocked)
        arm('the synthetic archive reads back, ' + kind, unpack(f) == dict(files))
        new, done = convert(f); got = unpack(new); big = got.pop('fonts\\big.dds')
        arm('only the large font picture is changed, every other file is the same, ' + kind, done == ['fonts\\big.dds'] and all(got[k] == v for k, v in files if k in got) and len(got) == 4)
        arm('its header says the new size', big[:128] == dds(W * SCALE, H * SCALE) and len(big) == 128 + 2 * W * H * SCALE * SCALE)
        arm('a second run changes nothing', convert(new) == (None, []))
    L, A, w = big[128::2], big[129::2], W * SCALE
    for name, s, src in (('letter', L, pic[0::2]), ('rim', A, pic[1::2])):
        arm('the %s keeps its place and weight (sum %.4f of the original)' % (name, sum(s) / SCALE ** 2 / sum(src)), abs(sum(s) / SCALE ** 2 / sum(src) - 1) < .01)
        arm('the %s is full inside and empty away from it' % name, s[150 * SCALE * w + 370 * SCALE] == 255 and s[150 * SCALE * w + 300 * SCALE] == 0 and not any(s[:90 * SCALE * w]))
    steps = [next(x + 1 - L[y * w + x] / 255 for x in range(w) if L[y * w + x]) for y in range(120 * SCALE, 180 * SCALE)]   # the slanted edge, row by row
    worst = max(abs(b - a - 1 / 3) for a, b in zip(steps, steps[1:]))
    arm('its slanted edge has no steps of whole old pixels (worst %.2f new pixels off)' % worst, worst < 1)
    _, f = pak(True)
    for name, b in (('cut short', f[:len(f) // 2]), ('cut in its tables', f[:60]), ('another version', b'TPAK\7' + f[5:])):
        with tempfile.TemporaryDirectory(prefix='tpakfont-selftest.') as t:
            p = os.path.join(t, 'x.pak'); open(p, 'wb').write(b); run(t)
            arm('an archive %s is left as it is' % name, open(p, 'rb').read() == b and os.listdir(t) == ['x.pak'])
    with tempfile.TemporaryDirectory(prefix='tpakfont-selftest.') as t:
        os.mkdir(t + '/game'); p = t + '/original.pak'; open(p, 'wb').write(f); os.symlink(p, t + '/game/link.pak'); os.link(p, t + '/game/hard.pak'); run(t + '/game')
        arm('the original behind a link is not written', open(p, 'rb').read() == f and open(t + '/game/hard.pak', 'rb').read() != f)
    print('tpakfont selftest: %d failed' % fails); return 1 if fails else 0


if __name__ == '__main__':
    if sys.argv[1:] == ['--selftest']: sys.exit(selftest())
    if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]): print(__doc__); sys.exit(2)
    run(sys.argv[1])
