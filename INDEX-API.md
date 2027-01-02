# The index: calls for markets, wallets and bots (draft)

What a UMP index answers, and the quickest way to use it. Any index that gives these answers can stand in for any other.
A small working one is in this repo:

```bash
python3 reference/ump_index.py demo
curl http://127.0.0.1:8211/ump/v1/btc/market/cats
```

The demo is a made-up chain. To run it on a real one you need that chain's inscription index and a node to feed it (§5).

## 1. Which call do I need?

| I want to show | One call | |
| --- | --- | --- |
| **A collection page**: floor, listings, volume, last sales | `GET /market/{collection}` | everything on the page, with what is needed to buy |
| The front page | `GET /market` | the same over all items |
| **A wallet, or any grid of items** | `POST /items` `{"ids": [up to 500]}` | listing, best bid, auction, unpaid fees and owner of each. Never one call per item |
| One item's page | `GET /item/{id}` | the same for one |
| **Buying** | nothing more | `fill` in every listing is all a wallet needs besides the buyer's coins |
| Accepting a bid | `GET /bids/{id}` | `accept.tx` is the whole sale; add two signatures |
| Offers on a collection | `GET /offers/{collection}` | highest first; the top one is also `best_offer` on the collection page |
| **What changed** | `GET /activity?after={cursor}` | every order, sale, cancel and fee since then |
| Fees owed on an item | `GET /unpaid/{id}` | also in every listing |
| Fees owed to a creator or market | `GET /unpaid?to={address}` | |

The base is `/ump/v1/{chain}`, with the chain's short name from [chains.json](chains/chains.json): `/ump/v1/btc/market/…`.

**Fastest way to build a market:** load `/market/{collection}` once, keep it, then ask `/activity?after=` every few seconds and change
only what it names.

## 2. All calls

| Call | Options |
| --- | --- |
| `GET /status` | height, block, number listed, `digest` of the whole book, `starts` (first block whose orders count) and `open` (whether it is reached) |
| `GET /market`, `/market/{collection}` | `limit`, `after`, `unpaid=none` |
| `GET /listings` | `collection`, `seller`, `unpaid=none`, `limit`, `after`. Cheapest first. A coin with several items is listed once, and in the collection of each |
| `GET /listing/{id}` | 404 when not listed |
| `POST /items` | `{"ids": [...]}`, 1 to 500 |
| `GET /item/{id}` | |
| `GET /bids/{id}`, `/bids?bidder=` | live ones, highest first for an item |
| `GET /offers`, `/offers/{collection}` | `bidder`. Live ones, highest first |
| `GET /auctions` | soonest end first |
| `GET /sales` | `item`, `collection`, `from_block`, `after`, `limit`. Oldest first |
| `GET /activity` | the same |
| `GET /unpaid`, `/unpaid/{id}` | `to` |
| `GET /block/{height}` | the hash this index has there |

- **Every answer** starts with `chain`, `height` and `block`: the block it is true for.
- **Amounts are strings** of base units (satoshi, koinu). They can be bigger than JavaScript's safe numbers.
- **Pages.** Pass `next` back as `after`. `limit` is 50 (100 for events), at most 500. `next` is null on the last page of listings; events
  always give a cursor, and `more` says whether to ask again now. When nothing matched and no `after` was sent, it is `{height}:999999`:
  everything up to that block was read.
- **Caching.** The ETag is the tip's hash. Send `If-None-Match` and get an empty 304 until there is a new block.
- **Errors** are 400, 404 or 413 with `{"error": "…"}`.
- **Web pages** on any site may call it, no key needed. An index MUST answer `OPTIONS` (browsers ask before `POST /items` and
  `If-None-Match`), allow the headers `Content-Type` and `If-None-Match`, and expose `ETag`.

## 3. A listing

```json
{ "item": "…i0", "collection": "cats", "also_on_coin": [],
  "price": "436800",
  "dues": [{ "for": "royalty", "to": "bc1p…", "script": "5120…", "amount": "21840" }],
  "total": "458640",
  "unpaid": [{ "item": "…i0", "for": "royalty", "to": "bc1p…", "script": "5120…", "amount": "…", "left": "…", "sale": "txid", "input": 1, "height": 1005 }],
  "unpaid_total": "0",
  "seller": "bc1p…", "height": 1003, "carrier": "txid",
  "exclusive": null,
  "fill": { "coin": { "txid": "…", "vout": 0, "value": "5460", "script": "5120…" },
            "input_index": null, "version": 1, "locktime": 0, "sequence": 4294967295, "time": null,
            "seller_output": { "value": "436800", "script": "5120…" },
            "signature": "…83", "key": "…" } }
```

`price` is what the seller gets. `total` adds this sale's fees. `unpaid` is left from earlier sales of any item on the coin and is **not** in `total`: show it next to it.

**To buy:**

1. Build the sale of [UMP.md §5](UMP.md#5-asks): the item at `input_index` (`null` means any; use 1), `seller_output` at the same place.
2. Add an output for each of `dues`. To settle `unpaid` too, add those outputs and a kind 6 order.
3. Put `signature` in the item's input: P2PKH `<signature> <key>` in the scriptSig; P2WPKH the same two in the witness; P2TR the
   signature alone in the witness. With `exclusive`, send it to the agent instead (UMP.md §7).
4. The buyer signs their coins with ALL.

**Check before the buyer signs. Don't trust the index, this one included:**

- the coin is unspent, and has that value and script (your own node, or two sources);
- `signature` verifies over the transaction *you* built. Then price and payee are what the seller signed;
- everything on the coin (`also_on_coin`) lands on the buyer's output;
- the buyer has seen `price`, `dues`, `total` and `unpaid`.

### An offer on a collection

```json
{ "collection": "…i0", "price": "50000000000", "royalty": true, "to_seller": "47500000000", "bidder": "D…",
  "height": 1005, "carrier": "txid", "coin": { "txid": "…", "vout": 0, "value": "50100000000" },
  "signed_for": ["…i0"], "other_offers_on_coin": 1 }
```

`signed_for` lists the items whose owner can accept now, from bids on the chain by the same coin at this price or more (at most 500); get the sale from `/bids/{id}`. For any other item it is a
promise ([UMP.md §6.1](UMP.md#61-offers-on-a-whole-collection)): show "the buyer has to confirm", and offer to list at `to_seller`. Don't count it as the item's best bid.
`other_offers_on_coin` matters because the first sale ends all of them.

## 4. Staying in step

Events are `ask`, `cancel`, `sale`, `bid`, `offer`, `auction`, `venue_fee`, `fee_paid`, `fee_waived`, `approve`, in chain order, with a cursor `height:n`.
`items` lists everything the event is about: a sale of a coin with several items is one event, with one price, and is found by each of them.

**When blocks are undone**, events after that point are replaced. Keep the hash of the last block you handled. If `GET /block/{height}` gives another
one, step back until they agree, drop what you had after it, and go on from `after={height}:999999`.

Treat a sale as settled after the number of blocks you would wait for a payment of that size on that chain.

## 5. Running one

Feed blocks in order to `Index.apply` (`reference/ump_index.py`), and call `undo` for each block the chain takes back. A block is its height, hash, the hash before it, time,
transactions, and the inscriptions first seen in it: `{id, txid, vout, offset}`. Those come from the chain's inscription index: ord for Bitcoin, ord-litecoin
for Litecoin, a Doginals index for the Dogecoin family, or ARCADE, which has one for most of these chains.

The Python one keeps everything in memory and copies its state to undo a block. It is for reading, testing and comparing. For a live market, keep the
same tables in a database:

| Table | Key | For |
| --- | --- | --- |
| coins that hold an item | `(txid, vout)`; also first 6 bytes of txid + vout | finding what an order names |
| items | id → coin, age, collection | `/item`, `/items` |
| asks, bids, venue fees, auctions | coin | removed when the coin is spent |
| live listings | `(collection, price, item)`, `(seller, price, item)` | `/market`, `/listings`: one range read, no sorting |
| best bid | coin | `/items` |
| offers | coin that pays; also `(collection, price)` | `/offers`, `/market/{collection}` |
| unpaid | item; also `to` | every listing, `/unpaid` |
| events | `(height, n)`; also `(item, …)`, `(collection, …)` | `/activity`, `/sales` |
| undo | height → rows changed | taking a block back |

Only coins that hold an item, and coins behind bids and offers, have to be watched; a node's `gettxout` answers for the second.

**Compare.** `digest` is SHA-256 over the lines `txid:vout item net`, sorted, joined by LF. Two indexes with the same one at the same block show the same listings.
