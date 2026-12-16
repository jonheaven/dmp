# Proposal: 80-byte binary orders (ÐMP asks and bids in one OP_RETURN)

Status: **adopted 2026-12-15** as compact-orders §18 (framing) and §20 (binary orders). This note keeps the
reasoning. The normative text, which differs in details (6-byte txid prefix instead of block position,
a lock window around the carrier height, registry royalty checked at serving time), is in compact-orders.md.
Touches: compact-orders §18 (framing), new §21 (binary orders), base spec §4.2 `bid`.

## 1. The question

Compact orders (compact-orders §1) already stopped putting PSDT bytes on chain: an order carries only
what every indexer needs to rebuild the same PSDT from its own node. That raises an obvious question:
is what's left small enough to fit in one Dogecoin OP_RETURN (80 data bytes, one per transaction)?

We reserved the `0xD2` OP_RETURN code for ÐMP (§18) but defined no kinds. The JSON compact order is
about 800 B, and most of that is fields the spending signature does not cover. That is also why the
§7 authorization layer (`asig`, reveal authorship, the `ts` window and newer-`ts`-wins) exists.

**Answer: yes, for asks and for dog-specific bids.** It only works if the order carries nothing that
the chain or the signature already decides.

## 2. Design rule

> If the spending signature does not cover it, and the chain cannot derive it, it does not belong in the order.

Apply that rule to the JSON compact `list` field by field:

| JSON field | bytes | binary order |
|---|---|---|
| `p`, `v`, `op`, `chain` | ~40 | `0xD2` + one version/kind byte. Chain is implied by where the tx is mined. |
| `inscription_id` | ~70 | **dropped.** The outpoint decides it, and a fill moves every inscription on it anyway (§8.1). |
| `utxo` (txid:vout) | ~70 | **7 bytes**: block height, tx position and vout of the dog's outpoint. This is chain-derived, like a Lightning short channel id. |
| `pubkey` | 66 | **dropped.** ECDSA public-key recovery from `(r,s)` and the sighash, matched against the owner hash the indexer already holds. |
| `sig` (hex DER + 83) | ~146 | **64 bytes** `r‖s`. Strict-DER low-S is a pure function of `(r,s)`, so the indexer re-encodes it. |
| `pay_to` | ~36 | **dropped.** Payout goes to the dog's own script (implicit, and covered by the signature). |
| `price` / `fees` | ~120 | **4 bytes** `net`, the only value the seller's signature binds. Royalty comes from the collection registry, and venue fees are added on the buyer side (already true under §8.2). |
| `ts` | ~16 | **dropped.** Block order is the order. |
| `expiry` | ~20 | **dropped.** It was never enforceable. Replaced by an *enforceable start* (`nLockTime`, §4.3). |
| `asig` | ~98 | **dropped.** There is nothing unsigned left to tamper with (§5). |

## 3. Framing change (§18)

Today's framing is `6a 01 d2 01 <ver> <n> <payload ≤ 75>`. That spends 5 bytes on push opcodes and
caps the payload at 75 bytes. Replace it with one 80-byte push:

```
6a 4c 50  d2  <vk>  <78 bytes>          script = 83 bytes (Core MAX_OP_RETURN_RELAY)
          │    └─ high nibble version (1), low nibble kind
          └─ ÐMP protocol code
```

§18 defines no kinds and nothing is on chain, so changing the framing now costs nothing. It is
required: under the old framing (kind byte + at most 74 bytes) even a bare ask, with no slot and no
lock, needs 7 + 4 + 64 = 75 bytes, one too many.

**To verify on regtest (1.14.9):** `OP_RETURN PUSHDATA1 0x50 <80 bytes>` relays and mines as standard.

## 4. Kind 1: ask (seller order)

### 4.1 Payload (78 bytes)

| off | size | field |
|---|---|---|
| 0 | 4 | `h`: block height of the dog outpoint's transaction, u32 LE |
| 4 | 2 | `pos`: that transaction's index in the block, u16 LE |
| 6 | 1 | `vout` (dogs at vout > 255 must move first) |
| 7 | 1 | `k`: slot, `1..255`. The dog is at `in[k]` and the net payout at `out[k]` |
| 8 | 4 | `net`: u32 LE in units of 100,000 koinu (0.001 DOGE, the hard dust). Max ≈ 4.29 M DOGE |
| 12 | 2 | `lock`: 0 = none, else `nLockTime = h + 10·lock` (block height, up to ~455 days after `h`) |
| 14 | 64 | `r ‖ s`, low-S |

### 4.2 Template and signature

This is §5.1 generalized to slot `k`: version 2; `in[0..k-1]` placeholders; `in[k]` = the dog with
sequence `0xffffffff` (or `0xfffffffe` when `lock > 0`, so the locktime is enforced); `out[0..k-1]`
placeholders; `out[k]` = `net × 100000` → the dog's own scriptPubKey; nLockTime as above. The
signature is legacy `SIGHASH_SINGLE|ANYONECANPAY` (0x83) over `in[k]`.

The digest commits to the dog outpoint, `out[k]`, the output count `k+1` (and so the slot), the dog's
sequence and `nLockTime`. Every one of those is either in the payload or derived from the chain.

### 4.3 Indexer validation

1. Resolve `(h, pos, vout)` → outpoint from its own chain. The indexer's state must hold an inscription
   there, on a P2PKH script.
2. Rebuild the digest. Recover the candidate keys (at most 2 for `r < n`). Accept the order iff
   `hash160` of a recovered key (compressed or uncompressed) equals the outpoint's key hash.
3. Book rules carry over unchanged. The order is live until the outpoint is spent. On the same
   outpoint the current price is the lowest `net` among orders whose `nLockTime ≤ tip + 1`, and
   listing safety (§6.1) stays: a higher `net` on the same outpoint is rejected.

Junk costs the spammer a transaction fee and the indexer one lookup plus at most two recoveries.

### 4.4 What the extra bytes buy

- **Sweeps.** Today every order is signed at index 1, so no transaction can fill two of them (§16.14
  Q6 is still open). An order at slot `k` composes with orders at other slots. A sweeper puts its own
  coins in the gaps, which is the "dummy UTXO" pattern ord buyers already use. Wallets SHOULD pick `k`
  uniformly from 1..4. Trade-off: a slot-`k` single buy needs `k` buyer inputs ahead of the dog, about
  148 B each, which costs fractions of a DOGE.
- **Trustless Dutch auctions.** The seller publishes a whole descending ladder at once: `net` falls
  and `lock` rises at each step. Consensus will not mine a step before its height. Nobody holds
  custody, the seller does not have to be online, and nobody can leak the floor early.

## 5. Why no authorization layer

JSON compact orders need §7 because a relayer could copy the signature and swap fields it does not
cover (`fees`, `royalty_to`, `listing_to`, `ts`, `expiry`). A binary ask has no such field. Every
byte is either covered by the signature (`net`, slot, lock and implicitly the outpoint) or is a lookup
hint (`h/pos/vout`), and a tampered hint fails step 2.

Anyone who publishes a binary order can only publish exactly what the seller signed. That signature
is already a bearer instrument, fillable by whoever holds it. The honest safety statement for wallets
is: **any order you ever signed is live until you move the dog.** Cancel is a move, and so is raising
the price (self-send, then re-list).

## 6. Kind 2: bid (buyer order, dog-specific, royalty enforced)

Base-spec bids are intents with an optional fat `psdt` and no defined sighash. A binary bid is a
**bearer offer the seller accepts with one signature**.

### 6.1 Coin reference trick

A bid must name the buyer's funding coin. An explicit reference (7 B) does not fit, and the coin
cannot be an output of the carrier transaction itself, because the bid signature would have to commit
to its own carrier's txid. Instead:

> The bid coin is output 0 of the transaction that the carrier's input 0 spends. That input must
> spend an output other than 0.

Wallet flow: tx A creates `[out0 = bid coin (price + miner fee), out1 = carrier funding, change]`,
then tx B spends `A:1` and carries the bid. That is about 544 B for both, compared with about 1 KB for
a commit/reveal inscription. One coin can back many bids (see §6.4).

### 6.2 Payload (78 bytes)

| off | size | field |
|---|---|---|
| 0 | 7 | dog ref `h, pos, vout` (as §4.1) |
| 7 | 4 | `price`: u32 LE, units of 0.001 DOGE |
| 11 | 1 | flags: bit 0 = pays the registry royalty |
| 12 | 2 | reserved, 0 |
| 14 | 64 | `r ‖ s` of the buyer, low-S |

### 6.3 Canonical fill (fully pinned)

```
version 2, locktime 0
in[0]  dog outpoint                       seller signs SIGHASH_ALL when accepting
in[1]  bid coin (A:0), P2PKH              buyer's signature, SIGHASH_ALL (0x01)
out[0] value(dog outpoint) → buyer        (bid coin's script; the dog lands here at its own offset)
out[1] price − royalty     → seller       (the dog outpoint's script)
out[2] royalty → registry royalty_address (only if flag bit 0; registry state at the carrier's block)
miner fee = value(bid coin) − price
```

The buyer's `SIGHASH_ALL` commits to the dog outpoint and to every output. Sat flow is deterministic,
so the buyer is guaranteed the dog and the creator is guaranteed the royalty. **This makes royalties
consensus-enforced on every bid-side sale.** The seller's script can be anything they can spend,
P2SH and multisig included. The bid is live until the dog moves or the coin is spent. If the registry
changed between signing and confirmation, the rebuild does not verify and the bid is void. It fails
safe and never pays the wrong address.

### 6.4 What it enables

- **"Accept best offer"**: one seller signature, instant settlement.
- **English auctions**: the seller accepts the highest live bid at close. Bidders can withdraw by
  spending their coin. Without covenants nobody can force a bid to stay open.
- **Trait or floor bids, made trustless**: one coin backs a per-dog bid for each dog in a set. The
  first acceptance spends the coin and kills the rest. It costs one signature per targeted dog.
  A true "any dog in collection C" bid with one signature is impossible on Dogecoin, because consensus
  cannot see which sat goes where. The seller could hand back plain coins of postage value. Do not
  promise it.

## 7. Three carriers, one format

The 80 bytes (`d2 ‖ vk ‖ payload`) are the order wherever they travel:

| carrier | cost | when |
|---|---|---|
| OP_RETURN | ~284 B, one tx (≈ 0.003 DOGE at 0.01/kB; 0.28 at dogex's 1/kB) | Permanent and canonical. Every indexer has it, nobody can drop it, and the §19 digest covers it |
| inscription batch | ~80 B per order plus envelope | Bulk |
| link / QR / Nostr | free | `doginals.lol/o/<107 base64url chars>`. **A listing you can tweet.** Any wallet fills it against the chain, and no venue sits in the path. (An off-chain bid carries its coin explicitly, about 85 B.) |

Compared with today:

| | JSON compact (inscription) | binary |
|---|---|---|
| list 1 dog | ~1,060 B, commit + reveal | ~284 B, one tx, any wallet that can add an OP_RETURN |
| list 10 | ~4,461 B batch, multi-part reveal | ~2,840 B |
| bid | intent; not fillable without the seller | bearer, royalty-enforced, ~544 B |
| sweep | impossible (all orders at index 1) | slots |
| auction | social | Dutch: trustless. English: highest live bid |

## 8. What stays on JSON compact orders

The JSON path remains for cases the binary path cannot express:

- P2SH and multisig dogs (asks need key recovery).
- Payout to an address other than the dog's own.
- Directed orders with pinned fee outputs (§17).
- Dogs at vout > 255.

## 9. Recommended cuts before launch

ÐMP has not launched, so these cuts are free now and expensive later. Satoshi's and Casey's lesson
is the same: the protocols that survive have tiny cores.

- **Normative core**: ask, bid, cancel-by-move, collection registry, book digest.
- **Move to an "extensions / informative" appendix**: `vote`, `counteroffer`, `decline`, `accept`
  (a binary accept *is* the fill), `transfer` (the chain already records it), advisory `cancel`
  (sellers are told to move anyway), per-order `fees` (registry royalty plus buyer-side venue fees).
- **Venue pay**: a listing wallet that wants a fee takes it in the carrier transaction. The protocol
  needs no listing-share field.

## 10. Open items

1. Regtest relay: a PUSHDATA1 80-byte OP_RETURN on 1.14.9; pubkey recovery vectors (compressed and
   uncompressed); a slot-3 single fill; a two-slot sweep; a locktime ladder rejected before its
   height; the bid A/B flow; a bid voided by a registry change.
2. Height-indexed lookup in dogex: `(h, pos)` → txid from its own block data.
3. wowweb: raw `(r,s)` export from the signer (some wallet APIs return only DER or a finalized tx).
   MyDoge, Doge Soft and Spooky support is unknown.
4. Decide whether the JSON compact `list` remains normative for P2PKH at all, or becomes the
   "rich" path only.
