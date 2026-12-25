# dmp-book: the order book, from your own Dogecoin Core

If you run Dogecoin Core, you already have every ÐMP listing ever made. This small program reads them out. It asks
nobody's server, has nothing to install but Node, and is public domain like the rest of this repo.

```bash
node dmp-book.mjs
```

It reads the chain from just before ÐMP's first block, then serves the book at <http://127.0.0.1:8210>, with a plain page
to look at and the same paths any other ÐMP index has ([implementation-guide §11](../implementation-guide.md#11-api-surface)).
A dApp or bot written for one works with this one by changing the address.

**It only reads.** It never asks for a key, and it has no way to send a payment. Of Core's commands it can use six, all of
them questions: `getblockchaininfo`, `getblockhash`, `getblock`, `getblockheader`, `getrawtransaction`, `gettxout`.

> **Status: new (2026-12-25).** It passes this repo's test vectors, made-up chains with undone blocks, and has read blocks
> from Core's files. It has not yet read the whole live chain from start to finish. If you run it, please say how it went.

## What you need

- Dogecoin Core with its whole chain. A pruned one won't do.
- `server=1` and `txindex=1` in `dogecoin.conf`. If `txindex` is new for you, start Core once with `-reindex`; that takes
  Core a long time, and only has to happen once.
- Node 20 or newer, on the same computer as Core.

| Option | |
| --- | --- |
| `--core <folder>` | Core's data folder, if it isn't the usual one |
| `--keep <folder>` | where this program keeps its notes (default `.dmp-book` in your home folder). Delete it to start over |
| `--port <number>` | default 8210 |
| `--share` | let other computers on your network read it. Without it, only yours can |
| `--ask <address>` | ask this index for a coin's full name when Core can't find it yet. The answer is checked against the seller's signature, so it can't lie |
| `--chain test` | the test chain, or `regtest` |

## Compare it with another index

```bash
node dmp-book.mjs compare https://dogex.command.dog/api/dmp
```

It lists every order the two disagree on, and why. **This is the point of the program.** It was written from the spec by
itself, in another language than dogex, sharing no code. When both read the same chain and get the same book, that says
something. When they don't, one of them is wrong or the spec is unclear; please [open an issue](https://github.com/jonheaven/dmp/issues).

It has paid for itself already: writing it turned up two mistakes in dogex. A dog listed and sold in the same block was
still shown for sale, and a sale was forgotten if the buyer moved or relisted the dog within six blocks.

## What it reads, and what it doesn't

| | |
| --- | --- |
| Binary listings (§20.3), also timed ones | yes |
| Price changes, cancels by moving, sales | yes |
| Binary bids (§20.4), and sales to a bidder | yes |
| Undone blocks | yes: it goes back and reads the new ones |
| Listings written as inscriptions (JSON) | no. They are counted in `/api/dmp/notes?kind=inscribed`, so you know they exist |
| Auctions (§20.8), collections, bids that pay a collection's royalty | no. Such bids say "not checked" |
| Inscription pictures, names, rarity | no |

So an empty answer means "no binary order", not "no order anywhere".

## How it finds the dog

An order names its coin by six bytes, to fit in 80. Core has no question for "which transaction starts like this?", so the
program looks in its own list of recent transactions, then in the index files `txindex=1` makes. Those files are only
read, also while Core is running. The signature then says whether it is the right coin, because it covers the full name.

An order never says which inscription is on the coin. The program follows the coin back, one transaction at a time, to
where the inscription was made. If it can't settle that, it says so in `/api/dmp/notes?kind=lost` and leaves the order out.

Known gaps:

- Core writes its newest index entries to disk a bit later. An order for such a coin can show as `lost` until the program
  has found it. `--ask` fills the gap.
- If two inscriptions sit on the very same koinu, an order names the oldest (§20.3). To be sure of that, the program
  follows the koinu back to before the first doginal. After 2,000 transactions it stops, names the oldest it found, and
  marks the row `maybe_older_inscription`. Coin, price and sale are certain either way.
- A dog that has moved more than about 400 times since it was inscribed is not traced.

## Is it right?

Don't take its word for it, or any index's. An index can leave an order out. It can't change one, if you do
[the checks](../NO-INDEXER.md#3-check-before-you-sign) before you sign. `/api/dmp/digest` gives one short code for the
whole book at a block: two programs with the same code hold the same listings.

```bash
node --test book.test.mjs                 # about a minute at most
SEEDS=1-40 node --test book.test.mjs      # more made-up chains
```

The made-up chains are random listings, sales, moves, bids and undone blocks. A second, slower reader that works the
other way round (forward from the inscription, not back from the coin) has to agree after every step.

| File | |
| --- | --- |
| `rules.mjs` | the protocol: bytes, signatures, what counts as a sale. No network, no files. Copy it if it's useful |
| `core.mjs` | talking to Dogecoin Core, and reading its index files |
| `book.mjs` | following the chain and keeping the book |
| `dmp-book.mjs` | the command, the page and the answers |
