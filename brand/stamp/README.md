# ÐMP stamp

A pixel gold Ð coin with a check breaking out of its corner: "a Dogecoin sale, checked on chain".
Use it as the badge on on-chain orders and checked sales, and as the favicon.

| File | Use |
| --- | --- |
| `dmp-stamp-16.svg` | Favicon, inline badges |
| `dmp-stamp-24.svg` | List rows, chips |
| `dmp-stamp-32.svg` | Cards, headers; scale up by whole numbers only |
| `stamp.py` | Generator: `python stamp.py` rewrites the three SVGs |
| `preview.png` | Large views, then actual size on dark and light |

Each size is drawn for its own grid, never scaled from another. The Ð and the 16 px check are placed by
hand; the coin ring and the larger checks are built from rules in `stamp.py`. Keep
`shape-rendering="crispEdges"` and render with nearest-neighbour scaling.

One file works on dark and light backgrounds: the ink outline separates it from light pages, the gold
from dark ones. The palette matches the pixel Shibe (`../mascot/`), which stays the mascot.

Status: candidate, not adopted.
