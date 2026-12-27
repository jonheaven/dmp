> **This is history. Don't build on it.** ÐMP became [UMP](../README.md): the same idea and the same author, on every chain that works like Bitcoin,
> Dogecoin included. **ÐMP is abandoned:** from Dogecoin block 6,516,000 markets and indexes should show only UMP, and nobody should make new
> ÐMP listings now. Everything in this folder is as it was on 26 December 2026. Statements like "canonical" and "default" below were true of ÐMP then.
>
> The repo's notes list four old test listings on Dogecoin. Two of them, for 420 and 42 DOGE, must not be bought: the buyer pays and the item goes back to
> the seller ([why](compact-orders.md#15-draft-lists-already-on-mainnet)). A signature for a listing works until its item moves, so if you ever listed with ÐMP, move the item.

# ÐMP — Doginals Marketplace Protocol

**This repository is the canonical public specification for ÐMP (`p: "dmp"`).**

ÐMP records Doginal marketplace intent on-chain: listings, cancels, fills and more. Any indexer
with a full node can verify that intent against UTXO movement, so no venue's API is the source of
truth.

**Every chain, not only Dogecoin:** [UMP.md](../UMP.md) is the draft that takes this to Bitcoin, Litecoin, Pepecoin and 9 more
chains, with exclusive listings and a tally of unpaid fees. Building a market? Start at [INDEX-API.md](../INDEX-API.md).

**New here? Read [WHY.md](WHY.md)**: the TL;DR, how a listing fits in one 80-byte OP_RETURN, a
comparison with closed marketplace books, and the FAQ. Every design decision is justified against
its alternatives in [compact-orders.md §20.7](compact-orders.md#207-design-rationale-informative).

**ÐMP 1.0** has not launched yet. Its fixed-price format is the **compact signed order**. A compact `list` inscription carries
the seller's `SIGHASH_SINGLE|ANYONECANPAY` signature and the order terms. Every indexer rebuilds
the same seller PSDT byte for byte from its own node, and any wallet can fill the order.

| | |
| ---: | --- |
| **Spec revision** | 1.1 (2026-11-20): adds the on-chain [collection registry](collection-registry.md). Wire `v` is unchanged |
| **Version** | ÐMP 1.0 = compact signed orders ([compact-orders.md](compact-orders.md), wire `"v":"2"`) + the ops in [spec.md](spec.md) (wire `"v":"1.0"`). There is no ÐMP 2; `"2"` is only the compact-order wire marker |
| **Status** | Pre-launch draft, tested on regtest. It stays pre-launch until a cross-venue trade between independent implementations is proven on mainnet. The earlier `list` format with an embedded `psdt`/`psdt_hash` is a **draft (pre-1.0)** format: do not create it; indexers should ignore it |
| **Durable payload** | **Binary orders** (default from mainnet block 6,500,600): a listing or bid in one 80-byte OP_RETURN, `0xD2` ([§20](compact-orders.md#20-binary-orders-0xd2-kinds-1-and-2)). **Inscribed orders**: JSON in a Dogecoin inscription with `"p": "dmp"`, for orders with fees, batches or a named buyer |
| **Fill** | One transaction, with the seller's signature on `in[1]`/`out[1]` and the dog on any buyer output. The fill is the settlement |
| **Guarantees** | The seller's net payout is enforced by signature. Royalties and venue fees are declared on the order and **verified** by indexers, not enforced. See [what is guaranteed vs verified](security.md#21-what-is-guaranteed-vs-verified) |
| **Chain** | Dogecoin |
| **License** | [CC0 1.0](../LICENSE) (public domain) |

ÐMP is **not** a token standard. It governs how unique Doginals are listed and traded. Fungibles
stay on Ðunes and Treats.

## Authors

Jon Heaven — GitHub [@jonheaven](https://github.com/jonheaven) · X [@jontype](https://x.com/jontype)

If you ship this in a wallet, marketplace or indexer, emit `"p": "dmp"` only and keep the op
shapes identical, so every indexer sees one order book.

## Where this came from

**The idea is Jon Heaven’s.** Doginals live on a chain nobody owns, but the markets for them were run by companies, each
with its own private book. When the market split between Doge Labs and Doggy Market, a listing on one wasn’t on the other.
ÐMP is the answer to that: put the listings on Dogecoin, so there is one book and every market can show it. Jon came to it
from what was happening on Dogecoin, without knowing what had been done for Bitcoin Ordinals. Later Jon studied how Bitcoin
markets do it and designed this version for Dogecoin, where a transaction is cheap enough to put every listing on the chain.

| Date (UTC) | |
| --- | --- |
| 31 August 2026 | First public version of this spec |
| 24 October 2026 | First ÐMP 1.0 listing filled on mainnet: 6.9 Ð, block 6,427,853, transaction `11a4847a75fc211ec297be8f5312144515b376266b09e912d5c0c771a24cb44e` |
| 16 December 2026 | Binary orders: a whole listing or bid in 80 bytes |

**What came before, and what ÐMP builds on:**

- **Ordinals**, by Casey Rodarmor, and **[Doginals](https://github.com/apezord/doginals)**, by apezord. Without them there is nothing to list.
- **The seller’s signature.** Signing only “this item in, this much paid to me”, so that any buyer can finish the sale, was
  already how Ordinals and Doginals markets worked. [OpenOrdex](https://github.com/orenyomtov/openordex) published it as open
  source for Bitcoin in February 2023. ÐMP puts that signature on the chain.
- **Order books on a chain.** [Counterparty](https://github.com/CounterpartyXCP/counterparty-core) on Bitcoin, and
  [Dogeparty](https://github.com/DogepartyXDP/Documentation) on Dogecoin, keep orders on the chain for their own tokens. ÐMP’s
  orders are for inscriptions, and a sale is one ordinary Dogecoin transaction.

If something here started with you and we missed it, [open an issue](https://github.com/jonheaven/ump/issues) and we will add it.

### If you build on ÐMP

You don’t have to ask, and the license doesn’t require credit. A line in your README or about page is appreciated:

```text
Order book: ÐMP by Jon Heaven, https://github.com/jonheaven/ump
```

## Start here

| You are… | Read |
| --- | --- |
| **Deciding whether to adopt ÐMP** | **[WHY.md](WHY.md)** |
| **Building a dApp or bot, no indexer** | **[NO-INDEXER.md](NO-INDEXER.md)**: read orders from any indexer, check them yourself, trade safely from a bot |
| **Running Dogecoin Core** | **[book/](book/)**: a small program that reads every binary listing and bid out of your own Core, no server needed |
| **Building an indexer, wallet or venue** | **[IMPLEMENTERS.md](IMPLEMENTERS.md)**, then [compact-orders.md](compact-orders.md) |
| **Already shipped draft (pre-1.0) lists** | **[MIGRATION-from-draft.md](MIGRATION-from-draft.md)** |
| **Claiming conformance** | [CONFORMANCE.md](CONFORMANCE.md) and [vectors/](vectors/) |
| **Need JSON today** | [EXAMPLES/v2/](EXAMPLES/v2/) and [schemas/](schemas/) |
| **Other ops (auctions, offers, collections, …)** | [spec.md](spec.md) and [implementation-guide.md](implementation-guide.md) |

## Binary orders in one screen

```text
OP_RETURN  d2 11 | ref6 (6) | vout (1) | slot (1) | price (4, ×0.001 Ð) | lock (2) | r‖s (64)   = 80 bytes  (ask)
OP_RETURN  d2 12 | ref6 (6) | vout (1) | price (4) | flags (1) | 00 00 | r‖s (64)                = 80 bytes  (bid)
```

- **Ask.** `r‖s` is the seller's `0x83` signature over the §5.1 template. The key is recovered from it
  and must own the dog. Every indexer rebuilds the same seller PSDT; any buyer fills it.
- **Bid.** A coin at the bidder's own address plus the bidder's `SIGHASH_ALL` signature over the
  canonical fill. The owner accepts with one signature.
- **Cancel** by moving the dog (asks) or spending the coin (bids). **Share** the same 80 bytes as a
  link, free; anyone may publish it.

```bash
python3 reference/dmp_binary.py check vectors/dmp_binary_vectors.json   # no dependencies
```

## Compact orders in one screen

```json
{"p":"dmp","v":"2","op":"list","chain":"dogecoin",
 "inscription_id":"<txid>i0","utxo":"<txid>:<vout>","price":"1000000000",
 "pay_to":"<seller address>","pubkey":"<66 hex>","sig":"<DER hex>83",
 "fees":{"royalty_bps":"500","royalty_to":"<address>","market_bps":"200","listing_to":"<address>"},
 "ts":1792632460,"expiry":1792718860}
```

- **Template.** `in[0]` is the buyer's placeholder, `in[1]` is the dog (`utxo`), `out[0]` is 100000
  koinu to `pay_to`, and `out[1]` is the seller's net. The seller signs `in[1]` with `0x83`.
- **Validity.** The order is valid only if the signature verifies against the rebuilt template and
  the order key authorized the inscription (reveal signed by it, or an `asig`). Duplicate keys are
  rejected. A newer `ts` wins.
- **Fill.** The fill spends `in[1]` and keeps `out[1]`, with any layout for the rest. It is a sale
  when the dog lands, by ord FIFO sat flow, with someone other than the seller. Any other spend of
  the dog is cancel-by-move.
- **Cancel.** `{"p":"dmp","v":"2","op":"cancel","list_id":"<list id>"}` is advisory. Moving the dog
  is authoritative.
- **Fees.** `fees` is the only ÐMP 1.0 fee format. Royalty and venue-fee outputs are added by the buyer's
  venue; indexers flag a sale that skips one (`fee_split_ok: false`) but never reject it.
- **Settled** at 6 confirmations. Reorgs roll the state back.

```bash
python3 -m pip install ecdsa
python3 reference/dmp_v2_reconstruct.py vectors vectors/dmp_v2_vectors.json
python3 reference/dmp_v2_reconstruct.py state   vectors/dmp_v2_state_vectors.json
python3 reference/dmp_v2_reconstruct.py v1      vectors/dmp_v1_psdt_vectors.json   # draft-list hardening
```

---

## Other ÐMP 1.0 operations (spec.md)

| Operation | Purpose |
| --- | --- |
| `list` | Fixed-price listing. Use the compact order ([compact-orders.md](compact-orders.md)); the spec.md form with `psdt`/`psdt_hash` is the draft (pre-1.0) format |
| `bid` | Buyer declares intent to purchase |
| `settle` | Records completed transfer + payment verification |
| `cancel` | Revokes any active intent (list, bid, offer, counteroffer) |
| `auction` | Creates an auction with configurable modes |
| `offer` | Private push-style offer from buyer to seller |
| `counteroffer` | Seller responds with alternate terms |
| `accept` | Accepts an offer or counteroffer |
| `decline` | Declines an offer or counteroffer |
| `transfer` | Explicit non-sale ownership transfer (gifts, airdrops) |
| `collection` | Creator-signed collection manifest |
| `collection-update` | Append-only update: metadata, member list, retire, signer handover |
| `vote` | DAO governance signal |

---

## Documentation

| Document | Description |
| --- | --- |
| [WHY.md](WHY.md) | TL;DR, how binary orders work, closed books vs ÐMP, why marketplaces should join, FAQ |
| [compact-orders.md](compact-orders.md) | ÐMP 1.0 compact signed orders (normative; formerly `spec-v2.md`, which now redirects). §20: binary orders in one OP_RETURN; §20.7: design rationale |
| [IMPLEMENTERS.md](IMPLEMENTERS.md) | Implementer guide, reference, vectors, draft lists on mainnet |
| [MIGRATION-from-draft.md](MIGRATION-from-draft.md) | What a draft (pre-1.0) implementation must change (formerly `MIGRATION-v1-to-v2.md`) |
| [CONFORMANCE.md](CONFORMANCE.md) | Conformance checklist |
| [spec.md](spec.md) | ÐMP 1.0 protocol specification (all other ops) |
| [collection-registry.md](collection-registry.md) | On-chain collection registry: committed member lists, verified vs community tiers, precedence, handover (spec revision 1.1) |
| [UMP.md](../UMP.md) | Draft: one order book format for 21 networks. SegWit and Taproot, exclusive listings, unpaid fees |
| [INDEX-API.md](../INDEX-API.md) | Draft: the calls an index answers, and the quickest one for each page of a market |
| [chains/chains.json](../chains/chains.json) | What differs from chain to chain |
| [collection-traits.md](collection-traits.md) | Draft: a collection's traits, numbers and names on chain, about 1 Ð for 10,000 pieces. Packs a marketplace's JSON and gives it back |
| [drop-rules.md](drop-rules.md) | Draft registry 1.2: public mints written into the manifest (open/close heights, price, venue fee, supply, block-hash trait seed), enforced by indexers as membership |
| [dogetag-offers.md](dogetag-offers.md) | Lightweight OP_RETURN offer signaling extension |
| [implementation-guide.md](implementation-guide.md) | How to build a compliant indexer |
| [NO-INDEXER.md](NO-INDEXER.md) | Use ÐMP from a dApp or bot with no indexer of your own; the L1-safe bot pattern |
| [security.md](security.md) | Threat model, mitigations, and [what is guaranteed vs verified](security.md#21-what-is-guaranteed-vs-verified) |
| [adoption-roadmap.md](adoption-roadmap.md) | Phased adoption strategy |
| [philosophy-and-design.md](philosophy-and-design.md) | Design principles and philosophy |
| [collaborative-fees.md](collaborative-fees.md) | Listing-venue / settlement-venue fee split and royalties, in 1.0 `fees` fields, with the draft → 1.0 field mapping |
| [changelog.md](changelog.md) | Version history |
| [brand/](brand/) | Shelved logo candidate (not final) |
| [contributing.md](contributing.md) | How to contribute |
| [testing.md](testing.md) | Testing approach and scenarios |
| [EXAMPLES/](EXAMPLES/) | JSON operation examples (incl. `collection-with-parent-inscription.json` for ÐMP 1.0) |
| [schemas/](schemas/) | JSON Schema validation files |
| [vectors/](vectors/) | Conformance vectors |
| [reference/](reference/) | Python spec.md validator and compact-order reconstructor |
| [book/](book/) | The binary order book from your own Dogecoin Core, and a way to compare two indexes |

---

## spec.md reference validator

```bash
python reference/dmp_reference.py validate EXAMPLES/list-op.json
python reference/dmp_reference.py test-vectors
python3 reference/collection_registry.py check vectors/collection_registry_vectors.json
python3 reference/drop_rules.py check vectors/drop_rules_vectors.json
```

---

## Repo layout

```text
compact-orders.md       ÐMP 1.0 compact orders (normative)
spec.md                 ÐMP 1.0 other ops (normative)
IMPLEMENTERS.md         implementer guide
MIGRATION-from-draft.md draft (pre-1.0) → 1.0 changes
spec-v2.md, MIGRATION-v1-to-v2.md   redirects to the files above
CONFORMANCE.md          conformance checklist
implementation-guide.md indexer / marketplace behavior
security.md             threat model
EXAMPLES/               JSON operation examples
schemas/                JSON Schema files
vectors/                conformance vectors
reference/              spec.md validator, compact-order reconstructor
book/                   the order book from your own Dogecoin Core (Node, no dependencies)
```
