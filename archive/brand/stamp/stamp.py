"""ÐMP stamp: a pixel gold Ð coin with a check breaking out of its corner. One hand-drawn glyph and
check per size (16, 24, 32), never scaled. python stamp.py -> dmp-stamp-{16,24,32}.svg next to this file.
The coin is built from rules (chamfered corners, light top-left / shaded bottom-right ring);
the Ð and the check are drawn by hand below."""
import io, os

PAL = {
    'K': '#1B1410',  # ink outline (same ink as the Shibe)
    'F': '#231C14',  # face
    'H': '#F6D873',  # gold highlight
    'G': '#D9B23A',  # gold
    'D': '#8C6A18',  # gold shade
    'Y': '#FFE58A',  # glyph
    'S': '#5E4810',  # glyph emboss shadow
    'N': '#34C77B',  # check
    'M': '#1E8F55',  # check shade
}

# Per size: coin edge (the coin is smaller than the canvas, so the check breaks out of its corner),
# chamfer, ring thickness, glyph origin, emboss shadow, check box (size, stroke radius).
SPEC = {
    16: dict(coin=14, chamfer=2, ring=1, glyph=(3, 3), shadow=False, check=(8, 0.85)),
    24: dict(coin=21, chamfer=3, ring=2, glyph=(4, 4), shadow=True, check=(11, 1.15)),
    32: dict(coin=28, chamfer=4, ring=3, glyph=(6, 6), shadow=True, check=(14, 1.5)),
}

GLYPH = {
    16: [
        ".XXXX..",
        ".XX.XX.",
        ".XX..XX",
        "XXXX.XX",
        ".XX..XX",
        ".XX.XX.",
        ".XXXX..",
    ],
    24: [
        "..XXXXXX...",
        "..XXXXXXXX.",
        "..XX...XXX.",
        "..XX....XXX",
        "..XX.....XX",
        "XXXXXX...XX",
        "XXXXXX...XX",
        "..XX.....XX",
        "..XX....XXX",
        "..XX...XXX.",
        "..XXXXXXXX.",
        "..XXXXXX...",
    ],
    32: [
        "..XXXXXXXX....",
        "..XXXXXXXXXX..",
        "..XXX....XXXX.",
        "..XXX.....XXX.",
        "..XXX......XXX",
        "..XXX......XXX",
        "XXXXXXX....XXX",
        "XXXXXXX....XXX",
        "..XXX......XXX",
        "..XXX......XXX",
        "..XXX.....XXX.",
        "..XXX....XXXX.",
        "..XXXXXXXXXX..",
        "..XXXXXXXX....",
    ],
}

# At 16 px a computed check turns to mush; this one is placed by hand (outline is added below).
CHECK_16 = [
    "........",
    ".....NN.",
    "....NN..",
    ".N.NN...",
    ".NNN....",
    "..N.....",
    "........",
    "........",
]


def check(box, r, hand=None):
    """A thick check in a box x box square, drawn from two segments (or by hand), shaded underneath when
    there is room, outlined in ink."""
    pts = [(1.6, box * 0.52), (box * 0.40, box - 2.2), (box - 1.6, 1.8)]

    def dist(px, py, a, b):
        (ax, ay), (bx, by) = a, b
        vx, vy = bx - ax, by - ay
        t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / (vx * vx + vy * vy)))
        return ((px - ax - t * vx) ** 2 + (py - ay - t * vy) ** 2) ** 0.5

    g = [list(row) for row in hand] if hand else [['.'] * box for _ in range(box)]
    for y in range(box):
        for x in range(box):
            if not hand and min(dist(x + 0.5, y + 0.5, pts[0], pts[1]), dist(x + 0.5, y + 0.5, pts[1], pts[2])) <= r:
                g[y][x] = 'N'
    for y in range(box):
        for x in range(box):
            if not hand and g[y][x] == 'N' and (y + 1 >= box or g[y + 1][x] != 'N'):
                g[y][x] = 'M'
    for y in range(box):
        for x in range(box):
            if g[y][x] == '.' and any(
                0 <= y + dy < box and 0 <= x + dx < box and g[y + dy][x + dx] in 'NM'
                for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                g[y][x] = 'K'
    return [''.join(r) for r in g]


def coin(n, size, chamfer, ring):
    """An n x n canvas with a size x size coin in its top-left."""
    inside = [[x < size and y < size and min(x, size - 1 - x) + min(y, size - 1 - y) >= chamfer
               for x in range(n)] for y in range(n)]
    depth = [[-1] * n for _ in range(n)]
    frontier = []
    for y in range(n):
        for x in range(n):
            if not inside[y][x]:
                continue
            edge = x in (0, size - 1) or y in (0, size - 1) or any(
                not inside[y + dy][x + dx] for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            if edge:
                depth[y][x] = 0
                frontier.append((x, y))
    d = 0
    while frontier:
        nxt = []
        for x, y in frontier:
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                X, Y = x + dx, y + dy
                if 0 <= X < n and 0 <= Y < n and inside[Y][X] and depth[Y][X] < 0:
                    depth[Y][X] = d + 1
                    nxt.append((X, Y))
        frontier, d = nxt, d + 1
    g = [['.'] * n for _ in range(n)]
    for y in range(n):
        for x in range(n):
            k = depth[y][x]
            if k < 0:
                continue
            if k == 0:
                g[y][x] = 'K'
            elif k <= ring:
                light = x + y < size - 1
                if k == 1:
                    g[y][x] = 'H' if light else 'D'
                else:
                    g[y][x] = 'G'
            else:
                g[y][x] = 'F'
    return g


def stamp(n):
    s = SPEC[n]
    g = coin(n, s['coin'], s['chamfer'], s['ring'])
    gx, gy = s['glyph']
    rows = GLYPH[n]
    assert len({len(r) for r in rows}) == 1, n
    if s['shadow']:
        for y, row in enumerate(rows):
            for x, c in enumerate(row):
                if c == 'X':
                    X, Y = gx + x + 1, gy + y + 1
                    if g[Y][X] == 'F':
                        g[Y][X] = 'S'
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            if c == 'X':
                g[gy + y][gx + x] = 'Y'
    box, r = s['check']
    rows = check(box, r, CHECK_16 if n == 16 else None)
    cx = cy = n - box
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            if c != '.':
                g[cy + y][cx + x] = c
    return [''.join(r) for r in g]


def svg(rows, label='ÐMP'):
    n = len(rows)
    runs = {}
    for y, row in enumerate(rows):
        x = 0
        while x < n:
            c, w = row[x], 1
            while x + w < n and row[x + w] == c:
                w += 1
            if c != '.':
                runs.setdefault(c, []).append(f'M{x} {y}h{w}v1h-{w}z')
            x += w
    paths = ''.join(f'<path fill="{PAL[c]}" d="{"".join(d)}"/>' for c, d in runs.items())
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" width="{n}" height="{n}" '
            f'shape-rendering="crispEdges" role="img" aria-label="{label}">' + paths + '</svg>\n')


if __name__ == '__main__':
    here = os.path.dirname(os.path.abspath(__file__))
    for n in (16, 24, 32):
        rows = stamp(n)
        path = os.path.join(here, f'dmp-stamp-{n}.svg')
        io.open(path, 'w', encoding='utf-8', newline='\n').write(svg(rows))
        print(n, os.path.getsize(path), 'bytes')
        print('\n'.join(rows))
