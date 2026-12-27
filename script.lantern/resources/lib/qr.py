"""A small QR code maker: version 3, error level L, up to 53 characters. Enough for a home network address.
No Kodi imports and nothing to install."""
import struct
import zlib

N, DATA, ECC = 29, 55, 15
EXP, LOG = [0] * 512, [0] * 256
x = 1
for i in range(255):
    EXP[i], LOG[x] = x, i
    x = x << 1 ^ (0x11d if x & 128 else 0)
for i in range(255, 512):
    EXP[i] = EXP[i - 255]
MASKS = [lambda r, c: (r + c) % 2, lambda r, c: r % 2, lambda r, c: c % 3, lambda r, c: (r + c) % 3,
         lambda r, c: (r // 2 + c // 3) % 2, lambda r, c: r * c % 2 + r * c % 3,
         lambda r, c: (r * c % 2 + r * c % 3) % 2, lambda r, c: ((r + c) % 2 + r * c % 3) % 2]


def codewords(text):
    raw = text.encode('utf-8')
    if len(raw) > DATA - 2:
        raise ValueError('too long for this QR code')
    bits = '0100' + format(len(raw), '08b') + ''.join(format(b, '08b') for b in raw) + '0000'
    out = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    out += [(0xec, 0x11)[i % 2] for i in range(DATA - len(out))]
    gen = [1]       # Reed-Solomon
    for i in range(ECC):
        nxt = gen + [0]
        for j, g in enumerate(gen):
            if g:
                nxt[j + 1] ^= EXP[LOG[g] + i]
        gen = nxt
    rest = out + [0] * ECC
    for i in range(DATA):
        if rest[i]:
            k = LOG[rest[i]]
            for j, g in enumerate(gen):
                rest[i + j] ^= EXP[LOG[g] + k]
    return out + rest[DATA:]


def matrix(text):
    g = [[None] * N for _ in range(N)]
    for r0, c0 in ((0, 0), (0, N - 7), (N - 7, 0)):
        for r in range(-1, 8):
            for c in range(-1, 8):
                if 0 <= r0 + r < N and 0 <= c0 + c < N:
                    ring = max(abs(r - 3), abs(c - 3))
                    g[r0 + r][c0 + c] = int(ring in (0, 1, 3))
    for i in range(8, N - 8):
        g[6][i] = g[i][6] = 1 - i % 2
    for r in range(-2, 3):
        for c in range(-2, 3):
            g[22 + r][22 + c] = int(max(abs(r), abs(c)) != 1)
    spots = [[(8, i) for i in (0, 1, 2, 3, 4, 5, 7, 8)] + [(i, 8) for i in (7, 5, 4, 3, 2, 1, 0)],
             [(N - 1 - i, 8) for i in range(7)] + [(8, N - 8 + i) for i in range(8)]]
    for r, c in spots[0] + spots[1]:
        g[r][c] = 0
    g[N - 8][8] = 1
    bits = ''.join(format(b, '08b') for b in codewords(text)) + '0' * 7
    free, col, up = [], N - 1, True
    while col > 0:
        if col == 6:
            col -= 1
        for r in (range(N - 1, -1, -1) if up else range(N)):
            free += [(r, c) for c in (col, col - 1) if g[r][c] is None]
        col, up = col - 2, not up
    best = None
    for m, fn in enumerate(MASKS):
        t = [row[:] for row in g]
        for (r, c), b in zip(free, bits):
            t[r][c] = int(b) ^ int(fn(r, c) == 0)
        f = 0b01000 | m
        v = f << 10
        for i in range(4, -1, -1):
            if v >> (i + 10) & 1:
                v ^= 0b10100110111 << i
        f = (f << 10 | v) ^ 0b101010000010010
        for spot in spots:
            for i, (r, c) in enumerate(spot):
                t[r][c] = f >> (14 - i) & 1
        cost = sum(row[i] == row[i + 1] == row[i + 2] for rows in (t, list(zip(*t))) for row in rows for i in range(N - 2))
        if best is None or cost < best[0]:
            best = (cost, t)
    return best[1]


def png(text, path, scale=16, quiet=4):
    """Black on white with the plain border scanners need."""
    rows = [[0] * (N + 2 * quiet)] * quiet + [[0] * quiet + r + [0] * quiet for r in matrix(text)] + [[0] * (N + 2 * quiet)] * quiet
    raw = b''.join((b'\0' + b''.join((b'\0' if v else b'\xff') * scale for v in r)) * scale for r in rows)
    size = (N + 2 * quiet) * scale
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 0, 0, 0, 0)) +
                chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))
