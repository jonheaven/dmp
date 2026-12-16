"""ÐMP mascot: a 24x24 pixel Shibe, hand-placed. Each pose is a grid of palette keys; '.' is transparent.
python shibe.py  -> writes dmp-shibe-*.svg next to this file. Rows are merged into runs (crisp, small)."""
import io, os
PAL = {
    'K': '#1B1410',  # ink
    'O': '#E39B45',  # shiba orange
    'C': '#FBEBD0',  # cream (urajiro)
    'W': '#FFFFFF',  # eye glint
    'P': '#F5C9A3',  # inner ear
    'B': '#F4A28C',  # blush
    'T': '#E8707A',  # tongue
    'L': '#B9B2A6',  # ink lines on a page
    'G': '#C2A633',  # ÐMP gold
    'D': '#8C7820',  # dark gold
}
HEAD = [
    "........................",
    ".....KK..........KK.....",
    "....KOOK........KOOK....",
    "....KOPOK......KOPOK....",
    "...KOPPOOKKKKKKOOPPOK...",
    "...KOPPOOOOOOOOOOPPOK...",
    "..KOOOOOOOOOOOOOOOOOOK..",
    "..KOOOCOOOOOOOOOOCOOOK..",
    "..KOOOOOOOOOOOOOOOOOOK..",
    "..KOOOWKOOOOOOOOWKOOOK..",
    "..KOCCKKCCCCCCCCKKCCOK..",
    "..KCCCCCCCCKKCCCCCCCCK..",
    "..KBCCCCCKCCCCKCCCCCBK..",
    "..KCCCCCCCKTTKCCCCCCCK..",
    "...KCCCCCCCKKCCCCCCCK...",
    "....KKKKKKKKKKKKKKKK.KK.",
]
LEGS = [
    "...KOOCCCCCCCCCCCCOOK...",
    "...KOOOKCCCKKCCCKOOOK...",
    "...KOOOKCCCKKCCCKOOOK...",
    "...KKKKKKKKKKKKKKKKKK...",
    "........................",
]
POSES = {
    # The keeper (from 2C): the order book and the keys. The chain keeps the book; your keys sign it.
    'keeper': [
        *HEAD[:15],
        "GGG.KKKKKKKKKKKKKKKK.KK.",
        "G.GKOOOCCCCCCCCCCOOOKOOK",
        "GGGKOOKKKKKCCKKKKKOOKOCK",
        ".GCKOKWWWWWKKWWWWWKOKOOK",
        ".G.KOKWLLLWKKWGGGWKOKKK.",
        ".GGKOKWWWWWKKWWWWWKOK...",
        ".G.KOKKKKKKKKKKKKKKOK...",
        ".GGKOOOKCCCKKCCCKOOOK...",
        "...KKKKKKKKKKKKKKKKKK...",
    ],
    # Wears a gold tag: every listed dog wears one. For small sizes and emoji.
    'tag': [
        *HEAD[:15],
        "....KKKKKKKKKKKKKKKK.KK.",
        "...KOOOCCCGGGGCCCOOOKOOK",
        "...KOOCCCCGGGDCCCCOOKOCK",
        "...KOOCCCCCGDCCCCCOOKOOK",
        "...KOOCCCCCCCCCCCCOOKKK.",
        "...KOOOKCCCKKCCCKOOOK...",
        "...KOOOKCCCKKCCCKOOOK...",
        "...KKKKKKKKKKKKKKKKKK...",
        "........................",
    ],
}

def svg(rows):
    assert len(rows) == 24 and all(len(r) == 24 for r in rows), [len(r) for r in rows]
    runs = {}
    for y, row in enumerate(rows):
        x = 0
        while x < 24:
            c = row[x]
            w = 1
            while x + w < 24 and row[x + w] == c:
                w += 1
            if c != '.':
                runs.setdefault(c, []).append(f'M{x} {y}h{w}v1h-{w}z')
            x += w
    paths = ''.join(f'<path fill="{PAL[c]}" d="{"".join(d)}"/>' for c, d in runs.items())
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" shape-rendering="crispEdges" '
            'role="img" aria-label="ÐMP Shibe">' + paths + '</svg>\n')

if __name__ == '__main__':
    here = os.path.dirname(os.path.abspath(__file__))
    for name, rows in POSES.items():
        io.open(os.path.join(here, f'dmp-shibe-{name}.svg'), 'w', encoding='utf-8', newline='\n').write(svg(rows))
        print(name, os.path.getsize(os.path.join(here, f'dmp-shibe-{name}.svg')), 'bytes')
