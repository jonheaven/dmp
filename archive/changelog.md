# Launch Draft Summary

## Draft: UMP, the same order book on every chain (2026-12-26)

Draft for review, not live anywhere. ÐMP's Dogecoin orders do not change.

- **[UMP.md](../UMP.md)**: version 2 of the 80-byte order, the same on 21 networks listed in [chains/chains.json](../chains/chains.json). SegWit and Taproot
  addresses, amounts that fit any coin's price, and one rule for the price: the lowest one signed that still works.
- **Exclusive listings** (§7): a market or creator signs each sale too, so fees can't be dropped. The listing is on the chain for all to see.
- **Unpaid fees** (§9): what a sale skipped is counted against the item, shown with every listing, and can be paid or let go on the chain.
- **[INDEX-API.md](../INDEX-API.md)**: one call per page of a market, and a working index in `reference/ump_index.py`.
- Checked: 374 signed transactions, honest and cheating, through node code (`tools/ump-consensus`). No sale on a live network yet.

## Draft registry revision 1.4: compact traits (2026-12-26)

Still a draft: not adopted, not implemented. No order, manifest or member rule changes, and every 1.3 test case gives the
same result.

- **Code chunks** ([collection-traits.md](collection-traits.md) §3.2): labels once, then one character per piece and
  trait. Ids are not repeated; the new `traits_ids` names the member chunks they are in. A real 10,000-piece collection
  takes 72 KB and about 0.9 Ð, against 16.9 Ð as rows. The root is the same for both forms.
- **Piece numbers** (`#`, §3.3) and `piece_name`: 1.3 had no place for the 123 of "Doge #123". `#` could be an ordinary
  key in 1.3; now it is the number.
- **`source_sha256`**: which file a table was made from.
- **`pack` and `unpack`** in `reference/collection_traits.py`: a marketplace's JSON to chunks and back. Run on eight
  published lists (16,569 pieces), every trait and name came back the same.
- Traits as value numbers beside each id were in ARCADE's `arcade-collection` first.

## Where ÐMP came from (2026-12-26)

No rule changes. The README now says how the idea started, when each part was published, and what came before it. It also has
a credit line for projects that build on ÐMP. Using it is optional: the license is still CC0.

## A cut-off note is not a note (2026-12-26)

No order changes. A push that claims more bytes than the script has left holds no data, so an OP_RETURN with only that is
not a Dogetag (§8.5). The reference code and dogex always read it this way, and so does Dogecoin Core. One test vector
(`truncated`) said the opposite, because the generator marked every carrier as a Dogetag without checking. Now it checks.

## Which inscription a binary order names (2026-12-25)

§20.3 said "the inscription at the lowest offset". Two can share one koinu, and it didn't say which is meant. Now it does:
the **oldest**. dogex already did this in nearly every case, so no order changes hands or price; an index that named the
newer one shows a different name for the same coin. Venues should also show everything else on the coin, because the
buyer gets all of it. The why is in dogespecs ADR-043.

## The order book from your own Dogecoin Core (2026-12-25)

No rule changes. New program in [book/](book/): it reads every binary listing and bid (§20) out of a Dogecoin Core you
run, serves the read profile on your own computer, and compares itself with any other index. Written from the spec with
no code shared with dogex, so a match means something. It has not yet read the whole live chain.

Writing it turned up two mistakes in dogex, not in the spec: changes inside one block were missed, and a sale was
forgotten if the buyer moved or relisted the dog within six blocks. If you run an index, [testing.md](testing.md) cases
9 and 10 check for both.

## Auction terms activate at 6,509,200 (2026-12-22)

Auction terms (§20.8, `0xD2` kind 3) now count from mainnet block **6,509,200**, moved forward from
6,510,000. The change was made at tip 6,509,106, before either height, so no terms were ever counted
under the old height and no indexer needs to reprocess anything. An indexer that still uses 6,510,000
misses every auction opened in between, so update before 6,509,200. Nothing else about the rules
changes. Testnet and regtest are unchanged (live from 0). Other 6,510,000 activations (DXD v2, Dunes
parity) are separate protocols and do not move.

## Binary auction terms, order relays, small core (2026-12-18)

Decided in dogespecs ADR-017. Unbuilt everywhere.

- **Auction terms** (compact-orders §20.8, `0xD2` vk `0x13`): reserve, end block, smallest raise and
  anti-snipe blocks in 21 data bytes, one OP_RETURN, signed by the dog's owner through the carrier's
  input 0 (strict P2PKH, `SIGHASH_ALL`). Counts from mainnet block **6,509,200** (first set to
  6,510,000, see above). No link form.
- Every well-funded bid at or above the reserve by the end block counts; coin spends never change
  counting, so a reindex gives the same book. A late bid that beats the top by the smallest raise moves
  the end. One auction per outpoint until the dog moves. The winner is the highest counted bid still
  live. Sales are
  labelled `won`, `early`, `early_unflagged`, `not_leading`, `bought` or `withdrawn`; labels never
  reverse a sale.
- **Fee math** for the terms carrier, bid coin, bid carrier and canonical fill. A bid coin must cover
  the fill's soft-dust add-on for a 0.001 Ð dog (about `price + 0.015 Ð`).
- **Order relays** (§20.9, informative): servers pass link tokens peer to peer, accept only live orders
  (coins are the spam filter), and never decide validity; auctions use blocks, not relay time.
- **Small core** (spec.md §1): `counteroffer`, `accept`, `decline` and `vote` are extensions an indexer
  may skip. The JSON `auction` op stays valid; binary terms are preferred for P2PKH dogs.
- Vectors: `auctions[]` (11) and `auction_book[]` (3) in `vectors/dmp_binary_vectors.json`, hand-written
  from `reference/dmp_binary.py`; run `python reference/dmp_binary.py check vectors/dmp_binary_vectors.json`.

## Draft registry revision 1.3: collection traits (2026-12-17)

Draft, not adopted, not implemented; needs the owner's sign-off. Backward compatible: optional
fields that older indexers ignore, and membership never depends on them. New document:
[collection-traits.md](collection-traits.md).

- **Trait chunks**: TSV text inscriptions, a `#traits` header of keys, then one row per piece.
- **`traits` object** on `explicit` / `parent` manifests and `patch.traits` on `collection-update`:
  `traits_root` (SHA-256 over sorted ids and sorted key/value pairs), `traits_count`, `traits_chunks`.
- Trait status resolves separately (pending / valid / invalid, H + 1440 window) from the object,
  chunk bytes and completion heights only. No membership check: rows for non-members are inert.
- Traits never decide whether an update is accepted; current / pending / `null` rules in §5.1.
- Strict UTF-8, split on `0x0A` / `0x09` only, controls and bidi characters forbidden.
- A piece's traits: verified tables first, then the earliest installing op, falling through when a
  table has no row. Community traits are labelled with their signer; seeding keys must not be inscribers.
- Activation height set at adoption.
- Ord galleries are kept for small curated sets: on Doginals the ord tags fit in the final
  transaction only (about 1.4 KB), so a gallery cannot hold a whole collection.
- Cost ≈ 17.9 Ð for 10,000 pieces × 8 traits.
- Vectors: `vectors/collection_traits_vectors.json`, checked by `reference/collection_traits.py`
  (stdlib only). An all-empty row is the same as no row everywhere but `traits_count`.

## Recognised bid fills, bid links, floor offers (2026-12-16)

- **Recognised bid fills** (§20.4), from mainnet block **6,501,000**: a transaction with the canonical
  bid fill shape is a bid sale even if no carrier for the bid was seen. Seller, buyer, price and royalty
  are read from the transaction. Fixes sales of bids filled before their carrier was indexed, and makes
  off-chain bids count.
- **Recognised fills check the royalty output** (§20.4, same activation): a third output counts only
  when it pays the dog's verified registry royalty address exactly `floor(price × royalty_bps / 10000)`.
  Otherwise the transaction is not a bid sale. Closes a hole where any third output was counted as
  royalty and price. dogex checks this from the first block it applies the rule.
- **Bid links** (§20.5): 80 data bytes plus the coin outpoint, 116 bytes. Bids can now be shared off chain.
- **Floor offers** (§20.4, informative): one bid per dog, one shared coin; publish what matters, link the rest.

## Binary orders activate at 6,500,600 (2026-12-15)

Binary orders (§20) now activate at mainnet block **6,500,600**, moved forward from 6,510,000. The
change was made at tip 6,500,529, before either height, so no carrier was ever counted under the old
height and no indexer needs to reprocess anything. Testnet and regtest are unchanged (live from 0).
The other 6,510,000 activations (DXD v2, Dunes parity) are separate protocols and do not move.

## Draft registry revision 1.2: drop rules (2026-11-21)

Draft, not frozen; it is frozen after the first live drop that uses it. Backward compatible: a
manifest without `mint` resolves as in 1.1. New document: [drop-rules.md](drop-rules.md). New vectors:
`vectors/drop_rules_vectors.json`, checked by `reference/drop_rules.py`.

- **`mint` object** on a `fixed` + `parent` + `supply_locked` manifest: `opens_at_height`,
  `closes_at_height`, `price_koinu` + `pay_to`, `studio_fee_bps` / `studio_fee_min_koinu` /
  `studio_fee_to`, `max_per_inscriber`, `seed: "child-blockhash-v1"`, `seed_delay` (default 6, 3–144).
  Invalid mint rules leave the manifest valid but with no members (fail closed).
- **Membership** in position order: single-transaction children only, inside the open window, paid in
  the funding (commit) transaction within 30 blocks, under the inscriber cap and the supply. Each koinu
  of a funding output pays for one child across all drops.
- **Seed** = SHA-256 of `dmp-drop-seed|1|<child id>|<blockhash(Hc + seed_delay)>`: nobody can pick traits.
- Brains use ord's `/r/inscription/<id>`, `/r/blockheight`, `/r/blockhash/<h>` and show "unrevealed"
  where those are missing.

## Spec revision 1.1: on-chain collection registry (2026-11-20)

Backward compatible. Wire `v` stays `"1.0"`; every op that was valid before keeps its outcome, and the
existing vectors are unchanged. New document: [collection-registry.md](collection-registry.md). New
vectors: `vectors/collection_registry_vectors.json`, checked by `reference/collection_registry.py`.

- **Committed member lists.** A `fixed` + `explicit` manifest may carry `criteria.members_root`,
  `members_count` and `members_chunks` instead of an inline list. Root = SHA-256 of the canonical ids
  sorted by byte value and joined with LF, no trailing LF. Chunks are text (one id per LF line) or JSON
  (`{"p":"dmp","op":"collection-chunk","ids":[…]}`), ≤ 32,768 bytes each, ≤ 256 chunks, ≤ 100,000
  members. `pending` until every chunk is confirmed, `invalid` after 1,440 blocks or on any mismatch.
- **Verification tiers** from chain data at H−1: `parent_holder`, `parent_inscriber`, or a strict
  majority of members inscribed by the creator (`member_inscriber`). Everything else is `community`.
  "First member's inscriber" is deliberately not a rule.
- **Precedence** (MUST-050 refined): verified beats community; within a tier the earliest wins, for the
  slug and for each member's primary collection. Pending, invalid and retired manifests take no part.
- **collection-update:** signed by the current signer (MUST-062), list replacement (`patch.criteria`),
  `patch.retired: true` (final), dual-signed `handover` for signer rotation, `creator_address` and the
  other immutable keys rejected (MUST-067).
- New rules MUST-059, MUST-066, MUST-067. Schemas: `collection.json` and `collection-update.json` gain
  the new fields; new `collection-chunk.json`. Examples: `EXAMPLES/collection-registry-manifest.json`,
  `EXAMPLES/collection-registry-handover.json`.

## Hardening additions (2026-11-20)

No activation height. Every order, fill and cancel that was valid before keeps its outcome; the existing
vectors are unchanged. New vectors: `vectors/dmp_hardening_vectors.json`, checked by
`reference/dmp_hardening.py`.

- **§4.1 exact arithmetic.** Fee products are computed exactly in at least 128 bits; never wrapped,
  saturated or truncated. An unrepresentable value makes the order INVALID. Vectors at `price` = 2^64−1.
- **§8.5 Dogetags.** Every OP_RETURN with non-empty pushed data is a Dogetag (the dogex archive rule),
  whatever else the transaction does. ÐMP classification never changes that. DogeTag Offers §3.1a: the
  `Ð:𝕏`/`Ð:X` marker only identifies the offer layer.
- **§9.1 near-expiry buffer.** The time base stays block `nTime`. Venues stop serving 7200 s before
  `expiry`; wallets warn.
- **§17 directed orders** (`mode:"directed"`, `buyer`, `postage`): the §12 buyer-bound construction made
  normative. `0x81` over every output; royalty and listing fee enforced by consensus.
  `schemas/list-directed.schema.json`.
- **§18 `0xD2` compact carrier.** New ÐMP OP_RETURN data uses protocol code byte `0xD2` (after `0xD0`
  Ðunes and `0xD1` Ðalkanes) plus a version byte, with strict byte-exact framing. No kinds defined yet.
  No new text markers; existing marker-based protocols are unchanged.
- **§19 order-book digest.** One SHA-256 per block over the open book, for cross-indexer comparison.
- **§20 acknowledgements.** Credit to UsaRandom/nowon's PepeNet `namespace-protocol`.

## One version: ÐMP 1.0 (2026-11-03)

Wire versions are `"1.0"` and compact-order `"2"`. `"1.1"` and `"1.2"` are not versions.
`chain` on every op is `dogecoin`, `dogecoin-testnet`, or `dogecoin-regtest`.
Listing signatures are hashtype `0x83` only; a later list cannot raise the locked output
while an older signature for that outpoint is still fillable. `listing_share_bps` defaults
to `5000` when `fees` omits it. `bid` / `offer` / `counteroffer` `psdt` has a pinned
unsigned-transaction template (spec.md §3.6). `range` and `rule_based` collection
membership stay open: indexers store the collection and do not invent members.
Compact batch cancels carry `items` (compact-orders §16.10).



## Fee caps, collection royalty, settle net (decisions approved 2026-10-23)

Spec, schemas, reference and one vector change. Compact-order wire bytes and the v2 vectors are unchanged.

- **Royalty cap 2500 bps (25%) everywhere**, as a rejection, not a clamp: collection manifests (MUST-054, was
  `0..1000`), draft `list` (`schemas/list.json`, string and integer form), compact orders (unchanged),
  `settle.fees`. `schemas/collection.json` and `schemas/list-v2.schema.json` patterns now encode the caps.
- **Draft `market_fee_bps` ≤ 2000 in string form too** (`schemas/list.json` pattern; integer form already).
- **No `fees` ⇒ no fees.** A collection manifest's `royalty_bps` is never inherited and is informational
  only (MUST-107 rewritten, spec.md §4.3 notes, security.md §3.9, collaborative-fees.md §9.1).
- **Settle**: MUST-032 is now seller ≥ **seller net** (`price` minus declared fees, compact-orders §4.1
  math), not ≥ `price`. Royalty, listing and settlement fee mismatches are flags (`royalty_ok`,
  `listing_fee_ok`, `settlement_fee_ok`, `fee_split_ok`) and never make a settle Failed or Interrupted
  (MUST-033, MUST-037, §15, §15.1, implementation-guide.md). `settle` gains a 1.0 `fees` object (spec.md
  §4.3 schema, inline example, §4.13.3, `schemas/settle.json`); `royalty_paid` / `platform_fee` are draft
  claims. An over-cap or malformed settle `fees` makes the settle invalid.
- **No brand tags.** Brand-specific OP_RETURN examples removed from compact-orders.md §8.3,
  collaborative-fees.md, security.md §2.1, IMPLEMENTERS.md and MIGRATION-from-draft.md. A venue MAY use its
  own OP_RETURN if it respects the one-OP_RETURN rule; `dmp2` stays optional. Tag-free settlement-venue
  verification is recorded as an open question (§8.3).
- Reference: `dmp_reference.py` MUST-054 cap 2500, fee-cap checks for draft `list` and `settle.fees`;
  TV-115 (built-in) and TV-116 (`reference/test_vectors.json`) now use `"2600"` (was `"1500"`, which is
  valid under the new cap).

## Canonical fees and honest guarantees (docs only)

No wire bytes, vectors or reference code changed.

- The compact order's `fees` object (`royalty_bps`, `royalty_to`, `market_bps`, `listing_to`,
  `listing_share_bps`; caps 2500 / 2000 as rejections) is the only ÐMP 1.0 fee format.
- [collaborative-fees.md](collaborative-fees.md) is rewritten in 1.0 fields, with the same 100 DOGE
  example computed by compact-orders §4.1. The flat fields (`royalty_address`, `market_fee_bps`,
  `listing_fee_address`, `listing_fee_share_bps`, `listing_marketplace`) are now marked draft (pre-1.0),
  with a draft → 1.0 mapping table, precedence (compact-order fields win) and the cap differences.
- security.md §3.9 no longer says PSDT settlement gives cryptographic royalty enforcement. The seller's
  `0x83` signature commits only to `in[1]` and `out[1]`. New §2.1 "What is guaranteed vs verified",
  linked from README and IMPLEMENTERS.
- spec.md §1, §3.4 and §4.1 present the flat fee fields as draft only.
- CONFORMANCE.md adds levels (indexer, wallet, marketplace, interop-tested) tied to an exact spec commit,
  and a two-indexer interop agreement test.
- adoption-roadmap.md: "automatic royalty enforcement" is now royalty compliance reporting.

## Naming: ÐMP 1.0 (no "v2")

ÐMP has not launched, so the protocol's first release is **ÐMP 1.0**. "v1" and "v2" were working
names during development. This is a naming change only: no wire bytes, vectors or examples changed.

- `spec-v2.md` → [compact-orders.md](compact-orders.md) ("ÐMP 1.0 — Compact Signed Orders"), with the
  same section numbers. `spec-v2.md` stays as a redirect.
- `MIGRATION-v1-to-v2.md` → [MIGRATION-from-draft.md](MIGRATION-from-draft.md). The old path redirects.
- The "v1 list" (spec.md §4.1 `list` with an embedded `psdt` or `psdt_hash`) is now the **draft list
  format (pre-1.0)**. Wallets and venues MUST NOT create new draft lists, and indexers SHOULD ignore
  them. An indexer that still indexes them MUST apply the draft-list hardening and the §15
  classification.
- Kept unchanged on the wire: `"v":"2"` (the compact-order marker), `"v":"1.0"` (spec.md ops), the
  `dmp-v2-asig:` prefix and the `dmp2` OP_RETURN tag. File names with `v2`/`v1` (schemas, vectors,
  `EXAMPLES/v2/`, the reconstructor and its `v1` mode) are kept so existing links and scripts work.
- IMPLEMENTERS.md: the "v1 mainnet lists" section is now "Draft lists on mainnet"
  (`#draft-lists-on-mainnet`).
- Reference indexer API: `/api/dmp/psdt/{id}` and `/api/dmp/verify-order` are canonical, and the
  `/api/dmp/v2/…` paths stay as aliases.

## Compact orders implementer-ready (formerly "v2 implementer-ready")

- compact-orders (then spec-v2) §8.1 is a normative inscription location rule: ord FIFO, offsets, several inscriptions per
  UTXO, zero-value outputs, sats lost to fee, and multi-part reveal genesis.
- §8.2 makes fill validation layout-agnostic. Only the `in[1]`/`out[1]` binding is fixed, the
  canonical layout puts the dog on `out[2]`, and a fill with the dog on `out[0]` is also a sale.
- §8.3 limits a fill to one OP_RETURN, makes the `dmp2` tag optional, and lets a dogesoft `ds` tag
  coexist with it. §8.4 adds dust and fee guidance.
- The draft-list (then "v1") hardening rejects a PSDT that signs the dog at input 0 (`postage_unsafe`). §15 classifies
  the four draft (then "v1") mainnet lists.
- New: IMPLEMENTERS.md, MIGRATION-v1-to-v2.md, CONFORMANCE.md, `schemas/cancel-v2.schema.json`,
  `EXAMPLES/v2/`, the state and v1 vector files, and the reconstructor `state` and `v1` modes.
- spec.md: fixed the inscription-ID definition (`i<n>` is the index within the reveal, not an
  output) and the P2PKH-only prevout text.

## v1.0 launch draft

ÐMP v1.0 is the Doginals Marketplace Protocol launch draft. Four draft-format (pre-1.0) `list`
inscriptions exist on mainnet (compact-orders §15).

## Included

- Marketplace intents: `list`, `bid`, `auction`, `offer`, `counteroffer`, `accept`, `decline`, `cancel`, and `settle`.
- Provenance operations: `transfer`, `collection`, and `collection-update`.
- Creator-signed manifests and deterministic canonical JSON signatures.
- UTXO-native ownership verification by address-match against indexed inscription state.
- Settlement verification against real Dogecoin transaction outputs.
- Optional `parent_inscription_id` on root `collection`, aligned with DRC-721 native parent tags.
- ÐMP DogeTag Offers as the OP_RETURN signaling extension.

Future changes after public launch should be tracked here with clear versioning and migration guidance.

## Draft updates (pre-launch)

### 2026-12-15 — Binary orders in one OP_RETURN (compact-orders §20) and one-push `0xD2` framing (§18)

- **§20.7 design rationale** (informative): every binary-order choice against the alternatives considered,
  starting with why to publish at all when a signature already works off chain. **[WHY.md](WHY.md)**: TL;DR,
  closed marketplace books vs ÐMP, why venues should join, FAQ. **`llms.txt`** for AI assistants.

- **§18 framing** is now `OP_RETURN` + one minimal push of `d2 ‖ vk ‖ payload` (3..80 bytes, `vk` = version
  nibble ‖ kind nibble). The three-push draft defined no kinds and carried nothing; under the new rule it is void.
- **§20.3 ask** (`vk` 0x11, 78-byte payload): 6-byte txid prefix + vout, slot, net, lock, 64-byte `r‖s`. The
  seller key is recovered, payout is the dog's own script, `ts` is the block. No §7 authorization: every byte is
  signed or chain-derived. An ask is exactly a compact order with `slot`/`locktime`.
- **`slot` and `locktime`** (§4, §5.1) on compact orders: sweeps (several orders in one fill) and timed asks
  (trustless Dutch auctions with consensus-enforced steps).
- **§20.4 bid** (`vk` 0x12): a buyer `SIGHASH_ALL` bearer offer for one dog. The seller accepts with one
  signature. With flag bit 0 the registry royalty output is pinned, so bid-side royalties are consensus-enforced.
  Bid coin = output 0 of the transaction the carrier's input 0 spends.
- **§20.5 share links**: the same 80 bytes as `/o/<base64url>` (107 characters).
- Activation: mainnet height 6,510,000. Vectors `vectors/dmp_binary_vectors.json`, reference
  `reference/dmp_binary.py` (self-contained secp256k1). The slot-1 ask's template and sighash match
  `dmp_v2_reconstruct.py`.

### 2026-10-25 — batch list orders

- **Batch `list`** ([compact-orders.md §16](compact-orders.md)). One inscription carries 2 to 50 orders for one owner key. After fan-out each item is an ordinary single order with id `<batch id>:<n>`. One shared `expiry`. Authorization is `asig` / `asigs` only (no reveal-authorship fallback). A bad item rejects only itself; a duplicate `utxo` or `inscription_id` rejects every copy. Advisory cancel gains optional `items`. Batch bodies are accepted up to 32768 B; the 4 KB soft cap does not apply to them.
- Schema: `schemas/list-batch.schema.json`. Vectors: `vectors/dmp_v2_batch_vectors.json` (`reference/dmp_v2_batch.py`).

### 2026-10-21 — v2 ordering and duplicate keys

- **Newer `ts` wins** ([compact-orders.md §6.1](compact-orders.md)). A v2 `list` for an outpoint that already has an indexed v2 order (listed, cancelled or expired) is valid only with a strictly larger `ts`. On equal `ts`, the op first in chain order (height, tx index, inscription index) stays. A third party re-inscribing an older or identical `asig` order is rejected, and a cancelled order cannot be revived. Cancels stay bound to `list_id`.
- **Duplicate JSON keys** ([§4.2](compact-orders.md)) at any depth make a v2 op INVALID. v1 parsing is unchanged.
- Vectors: `ordering[]` (5 cases) and the `duplicate-key` invalid case with a raw `order_json`.

### 2026-10-21 — v2 compact signed orders (draft, regtest-tested)

New `"v":"2"` `list`/`cancel` ([compact-orders.md](compact-orders.md)). No venue hosts the PSDT any more.

- The order carries the seller's SIGHASH_SINGLE|ANYONECANPAY signature, pubkey, outpoint, price, `pay_to` and fee terms. Every indexer rebuilds the same canonical PSDT from its own node.
- Authorization: either the reveal is signed by the order key, or the op carries `asig`, a Dogecoin signed-message signature over the canonical op (fee terms, `listing_to`, `expiry` included). With `asig`, any inscriber may publish the order.
- Fee terms are declared; compliance flags never invalidate a sale. Cancel-by-move is authoritative; a signed cancel is advisory. `expiry` uses block nTime.
- v1: embedded PSDT signatures MUST verify against the P2PKH dog prevout. A v1 `list` cannot supersede an active v2 order.
- Conformance vectors: `vectors/dmp_v2_vectors.json`. Independent reference: `reference/dmp_v2_reconstruct.py`.

### 2026-10-21 — The fill is the settle

A fixed-price `settle` inscription does not change listing status (MUST-112). The fill transaction is
the sale: dog moved, locked output paid. Auction `settle` is only a pointer at a fill that already paid.

- Embedded `psdt`: `inscription_id`, `price`, and `seller` MAY be omitted. If present they MUST match the lock.
- Hash-only lists still carry those three fields.
- Cancel is the self-spend. Royalty stays on the collection inscription.
- Do not shorten JSON keys. Omit fields the indexer can already see.

### 2026-10-20 — Postage-safe fill, sale tx settles, marker is only `dmp`

- Portable list signs the dog at **input 1** and locks **output 1**. Do not fill a postage dog signed at input 0 against a price-sized output 0.
- Fixed-price settlement is the spend that pays the list and moves the dog. A `settle` inscription is optional. Auctions still use an explicit settle op. Superseded 2026-10-21: that inscription does not change a fixed-price list.
- `p` MUST be ASCII `"dmp"`. A styled marker is not ÐMP. Nothing was inscribed that way.

### 2026-10-14 — Canonical wire marker `p:"dmp"` + Doginals naming

- Emitters MUST set `p` to ASCII `"dmp"`.
- Expansion is **Doginals Marketplace Protocol**.
- Branding in docs/UI remains **ÐMP**.
- `dog` marker is out of scope for ÐMP — reserved for GDR / eternal.dog lab.

### 2026-09-03 — L1 write budget (UTXO-maxi hardening)

Answer to “inscription ÐMP won’t scale to millions of users”: that critique only lands if every bid is a
fat envelope (BRC-20 / old DRC-20 mode). NFT markets scale with pieces + sales, not fungible transfer chatter.
Dogecoin envelopes are **scriptSig** (no witness discount).

- **MUST-111**: complete market MUST NOT require an inscription per bid/offer/decline/cancel/page view.
- **MUST-112**: sale truth is payment + dog-move tx; `settle` / DOTC are optional receipts. Superseded 2026-10-21: a fixed-price `settle` inscription does not change status.
- **SHOULD-113**: write-budget table — DogeTag / off-band PSDT / `psdt_hash` / DOTC for chatter; envelopes for
  durable collection + list/auction + optional one receipt per sale.
- Explicit **Not Dunes**: fungible edicts cannot bind unique Doginal + PSDT + royalty terms.
- README / §4.14 / DogeTag / adoption roadmap aligned: live book off envelopes by default.

### 2026-08-30 — Satoshi + Casey wire reboot

The fill template is the contract (`SIGHASH_SINGLE | ANYONECANPAY` seller PSDT). The inscription is a pointer
and ownership proof. **Every op stays** (`list`, `bid`, `auction`, `offer`, negotiation, `cancel`, `settle`,
collections). This is not a protocol shrink.

- Implied fields MAY be omitted: `currency` = DOGE, `chain` = `dogecoin`, `v` = `1.0`, `listing_type` =
  `fixed_price` (MUST-109).
- `listing_fee_address` + `market_fee_bps` are how a listing venue is paid. `listing_marketplace` is a tag.
  *(Superseded: these are draft (pre-1.0) fields. ÐMP 1.0 uses the compact order's `fees.listing_to` + `fees.market_bps`.)*
- `psdt` SHOULD be on-chain for portable Buy Now. `psdt_hash` is allowed when the parent tx is fat (MUST-110).
  Hash-only lists are not chain-alone fillable.
- Do not compact-rename remaining keys (`lm`). Fat bytes are `nonWitnessUtxo` on Dogecoin P2PKH, not JSON labels.
- `list` still does **not** spend the listed dog. The example comment that said otherwise was wrong.

### 2026-08-05 — Collaborative marketplace fees

- [collaborative-fees.md](collaborative-fees.md): multi-venue rake (listing + settlement) + royalty split physics.
- list schema: `market_fee_bps`, `listing_fee_address`, `listing_fee_share_bps`, `listing_marketplace`.
  *(Superseded: draft (pre-1.0) fields. ÐMP 1.0 fees are the compact order's `fees` object; see collaborative-fees.md §9.)*
- Ecosystem: the operator collective plan (not in this repo).

**Hardening status:** The full pre-launch hardening patch (MUST-099 through MUST-108, `bid_id` / `expiry` / `co_sellers` / `list_id`–`auction_id` alignment) is **live** in `spec.md`, `security.md`, examples, and `vectors/conformance.json` for this draft.

### 2026-05-08 — Verification hardening (editorial / v1.0 draft)

- **MUST-008**: global rules for positive koinu strings (no leading zeros; ≤ 2^64 − 1).
- **Settle**: **MUST-096** (buyer ≠ seller), **MUST-097** (`list_id` / `auction_id` inscription match),
  **MUST-098** (listing `seller` match when those refs present); §4.3 notes on safe royalty multiplication.
- **MUST-099–MUST-101**: `bid_id` → `offer` / `accept` resolution, optional offer `list_id`/`auction_id`
  linkage vs settle, buyer must match root offer buyer.
- **MUST-102–MUST-103**: §3.3 timestamp sanity (±2h vs MTP; use inscription `ts` for comparisons per rules).
- **MUST-104–MUST-106**: optional **`co_sellers`** on `list`/`auction`; cancel input rules after bids/offers;
  **`reason`** enum on `cancel` with legacy note.
- **MUST-107**: zero royalty ⇒ `royalty_paid` zero/absent (list/auction/collection basis).
- **MUST-108**: offer `expiry` vs MTP at settle confirmation.
- **Reorgs**: explicit requirement to downgrade settles/transfers if `settlement_txid` / `transfer_txid` drops
  from the best chain.
- **§15.3–§15.4**: settlement reference, cancel, and timestamp edge cases.
- **§10**: removed duplicate immutable-field bullet.
- **Design record**: the DMP hardening patch (integrated; normative
  text is in this spec).
