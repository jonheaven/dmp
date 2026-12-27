# ÐMP brand kit

> **Shelved candidate, not the final mark.** This is candidate A, the folded-page Ð (2026-12-15). The
> final mark is still being chosen, with a direction that carries more of Dogecoin's fun. Don't
> publish or embed these files yet.

The ÐMP mark is a Ð whose stem opens like a page of a shared book, with the gold stroke of the Ð bent
into a check where the page folds: one signed order, verified by anyone.

Like the spec, the mark is [CC0](../../LICENSE). Use it to show that a marketplace, wallet or indexer
reads and fills ÐMP orders. No permission is needed.

| File | Use |
| --- | --- |
| `dmp-mark.svg` | The mark on light backgrounds |
| `dmp-mark-white.svg` | The mark on dark backgrounds |
| `dmp-favicon.svg` | 16–32 px. Drawn on the pixel grid with a thicker stroke; switches to a white Ð in dark mode |
| `dmp-wordmark.svg`, `dmp-wordmark-white.svg` | Mark plus "MP" and the full name. The mark is the Ð, so never write "ÐMP" next to it |
| `dmp-verified.svg`, `dmp-verified-dark.svg` | The "ÐMP Verified" badge |
| `mascot/` | The ÐMP Shibe, a 24×24 pixel mascot (keeper and tag poses), also a shelved candidate |
| `stamp/` | Pixel Ð coin with a check, 16/24/32 px: badge for on-chain orders and checked sales, favicon candidate |

**Colours.** Gold `#C2A633`, ink `#111111`, white `#FFFFFF`. The gold stroke stays gold on every
background. Gold is for the mark only: on white it is too faint for text.

**Don't** recolour the gold stroke, add effects (gradients, shadows, outlines), redraw the D, or set
"ÐMP" in type beside the mark. Below 32 px, use the favicon.

**The Verified badge** means an implementation passes the conformance vectors for what it claims
(`vectors/dmp_binary_vectors.json` for binary orders) and is listed in
[IMPLEMENTERS.md](../IMPLEMENTERS.md). Nobody grants it. Anyone can check the claim with
`python3 reference/dmp_binary.py check vectors/dmp_binary_vectors.json` against the implementation's
output.

The wordmark's name lines use Inter, Helvetica Neue or Arial; outline the text before sending the file
to print. "MP" and the mark are paths and look the same everywhere.
