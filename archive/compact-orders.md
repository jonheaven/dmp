<!-- markdownlint-disable MD024 -->
# ÐMP 1.0 — Compact Signed Orders

Protocol: ÐMP 1.0 (pre-launch; prototype-tested on regtest only)
Wire marker: `"v":"2"` (the compact-order format field; see §2)
Extends: [spec.md](spec.md). Its ops are unchanged unless stated here.
Status: Pre-launch. Nothing in this document has been exercised on mainnet.
Formerly published as `spec-v2.md` ("ÐMP v2"). The old path stays as a redirect, and all section
numbers are unchanged.

## 1. Goal

A compact `list` inscription carries everything needed to fill the order: the seller's
`SIGHASH_SINGLE|ANYONECANPAY` signature, the public key, the dog outpoint, the price, the payout
address and the declared fee terms. Every indexer rebuilds the **same canonical seller PSDT**
byte-for-byte from the order plus the dog's parent transaction from **its own node**. No venue,
listing server or peer indexer is ever asked for a PSDT.

Keywords MUST, SHOULD, MAY are as in RFC 2119.

## 2. Version and compatibility

**Naming.** ÐMP has not launched, so its first release is **ÐMP 1.0**. Fixed-price `list` and
`cancel` in ÐMP 1.0 are the compact signed orders defined here. Earlier drafts of this document
called them "ÐMP v2"; that was a working name only, and there is no ÐMP 2.

**Wire marker.** The `v` field value `"2"` is the on-chain marker of the compact-order format. It is
kept byte-for-byte so that orders inscribed during development, the vectors and the schemas stay valid.
It means "ÐMP 1.0 compact order", not "protocol version 2". The other ops in [spec.md](spec.md)
(`bid`, `offer`, `auction`, `collection`, …) keep `"v":"1.0"` and are also part of ÐMP 1.0.
File names that contain `v2` (`schemas/*-v2.schema.json`, `vectors/dmp_v2_*.json`,
`reference/dmp_v2_reconstruct.py`, `EXAMPLES/v2/`) and the `asig` prefix (§7.2) keep their names for
the same reason.

- `v` MUST be the string `"2"`. An op with `v:"2"` is processed only by the rules here.
- This document defines `op:"list"` and `op:"cancel"`. Any other op with `v:"2"` MUST be ignored.
- **Draft list format (pre-1.0).** A `list` op without `v:"2"` (the [spec.md](spec.md) §4.1 list,
  with an embedded `psdt` or a `psdt_hash`; formerly "v1 list") is a pre-release draft format. It is
  **not part of ÐMP 1.0**, and the only such lists on chain are the four mainnet test listings in §15.
  - Wallets and venues MUST NOT create new draft lists. New listings MUST be compact orders.
  - ÐMP 1.0 indexers SHOULD ignore draft lists. An indexer MAY keep indexing them for compatibility.
    If it does, it MUST apply the draft-list hardening below and the §15 classification.
- `psdt_hash` (draft hash-only list) is venue-dependent by design and MUST NOT appear in a compact list.
  A compact list containing `psdt_hash` is INVALID.
- A draft `list` MUST NOT supersede an active (`listed`) compact order for the same inscription.
- Draft-list hardening (applies to an indexer that indexes draft `list` ops with an embedded `psdt`):
  the indexer MUST verify the PSDT's partial signature(s) against the dog prevout in `non_witness_utxo`, legacy sighash,
  hashtype `0x83`, low-S:
  - P2PKH prevout: one signer, `hash160(pubkey)` equal to the prevout's key hash, scriptCode = the prevout.
  - P2SH prevout: the PSDT input MUST carry `redeem_script` (key `0x04`) with `hash160(redeem_script)`
    equal to the prevout's script hash; `redeem_script` MUST be a §5.4 template (draft lists also accept 65-byte
    uncompressed keys in it); every partial signature MUST be by a key of the script and verify with
    scriptCode = `redeem_script`; and there MUST be at least `m` of them (1 for P2PK).
  - The signed dog input MUST NOT be input 0. A PSDT that signs the dog at input 0 always returns the
    dog's sat to the locked output 0, so no fill can deliver it. Such a list is INVALID
    (`postage_unsafe`, §15).
  - A draft-list fill is a sale only if the dog lands (§8.1) with an owner other than the seller. A payment
    to the seller is not enough on its own.
  - Any other prevout type is INVALID.

  Without this, any party can inscribe a junk-signature PSDT naming someone else's dog. (The first
  version of this check required P2PKH and rejected every P2SH-held dog; that was a regression.)

- **Hardening additions (2026-11-20).** §4.1 exact arithmetic, §8.5 Dogetags, §9.1 near-expiry buffer,
  §17 directed orders, §18 the `0xD2` compact carrier and §19 the order-book digest. They are part of
  ÐMP 1.0 and need no activation height. Every order, fill and cancel that was valid before stays valid
  with the same outcome: §17 applies only to orders whose `mode` is exactly `"directed"`, §18 only to
  OP_RETURN outputs that start with the new `0xD2` code, and §4.1, §8.5, §9.1 and §19 do not change any
  validity outcome.

## 3. Chain values

`chain` is REQUIRED in compact orders and MUST match the indexer's network.

| `chain`             | P2PKH version | P2SH version |
|---------------------|---------------|--------------|
| `dogecoin`          | `0x1e`        | `0x16`       |
| `dogecoin-testnet`  | `0x71`        | `0xc4`       |
| `dogecoin-regtest`  | `0x6f`        | `0xc4`       |

Regtest and testnet share address prefixes; `chain` is what tells them apart. Addresses
(`pay_to`, `royalty_to`, `listing_to`) MUST be base58check P2PKH or P2SH for that chain.

## 4. `list` order (JSON)

```json
{"p":"dmp","v":"2","op":"list","chain":"dogecoin-regtest",
 "inscription_id":"<txid>i<n>","utxo":"<txid>:<vout>","price":"10000000000",
 "pay_to":"<address>","pubkey":"<66 hex>","sig":"<DER hex>83",
 "fees":{"royalty_bps":"500","royalty_to":"<address>","market_bps":"200","listing_to":"<address>"},
 "ts":1792632460,"expiry":1792718860}
```

| field | type | rule |
|---|---|---|
| `p` | string | `"dmp"` |
| `v` | string | `"2"` |
| `op` | string | `"list"` |
| `chain` | string | §3 |
| `inscription_id` | string | the listed inscription, `<64 hex>i<n>` |
| `utxo` | string | `<64 lowercase hex txid>:<vout>`, vout canonical decimal. The outpoint currently holding the dog |
| `price` | string | koinu, `^[1-9][0-9]*$`, ≤ 2^64−1. Gross price the buyer pays (seller net + fees) |
| `pay_to` | string | seller payout address (§3). MAY differ from the owner address |
| `pubkey` | string | P2PKH dog: 33-byte compressed SEC1 key, 66 lowercase hex. MUST be absent when `redeem_script` is present |
| `redeem_script` | string | OPTIONAL. P2SH dog: lowercase hex of the redeem script, one of the §5.4 templates. Replaces `pubkey` |
| `sig` | string | lowercase hex: strict-DER (BIP66) ECDSA signature, **low-S**, followed by hashtype byte `0x83`. Used by P2PKH and single-key P2SH orders. MUST be absent on multisig orders |
| `sigs` | array | multisig P2SH orders only (REQUIRED there): exactly `m` signatures, each formatted like `sig`, in redeem-script key order (§5.4) |
| `fees` | object | OPTIONAL. Keys below; absent = no fees |
| `fees.royalty_bps` | string | decimal `0..2500`. REQUIRED with `royalty_to` when > 0 |
| `fees.royalty_to` | string | address |
| `fees.market_bps` | string | decimal `0..2000` |
| `fees.listing_to` | string | listing-venue fee address. Absent ⇒ the whole market fee goes to the settlement venue |
| `fees.listing_share_bps` | string | decimal `0..10000`, default `"5000"` |
| `ts` | integer | Unix seconds |
| `expiry` | integer | OPTIONAL Unix seconds (§9) |
| `psdt` | string | OPTIONAL base64 of the canonical PSDT (§5.3). If present it MUST equal the rebuild byte-for-byte |
| `asig` | string | OPTIONAL signed-message authorship (§7.2): base64 of 65 bytes. Lets any inscriber publish the order. Single-key orders only |
| `asigs` | array | multisig orders only (REQUIRED there, §7): exactly `m` `asig` strings by distinct script keys, in key order |
| `mode` | string | OPTIONAL. Exactly `"directed"` makes this a directed (buyer-bound) order, §17. Any other value is an ignored unknown field |
| `buyer` | string | directed orders only (REQUIRED there): the one buyer address (§3), §17 |
| `postage` | string | directed orders only (REQUIRED there): koinu of the pinned dog output to the buyer, ≥ 100000, §17 |
| `slot` | integer | OPTIONAL, `1..255`, default 1. The dog signs at `in[slot]` and locks `out[slot]` (§5.1). MUST be absent or 1 on a directed order and on a batch |
| `locktime` | integer | OPTIONAL block height, `0..499999999`, default 0. The template's `nLockTime`; when > 0 the dog's sequence is `0xfffffffe` (§5.1, §20.4). MUST be absent or 0 on a directed order and on a batch |

Exactly one owner shape is valid:

| dog held by | owner field | signature field | authorization (§7) |
|---|---|---|---|
| P2PKH | `pubkey` | `sig` | `asig` or reveal authorship |
| P2SH `<pk> OP_CHECKSIG` | `redeem_script` | `sig` | `asig` (by `pk`) or reveal authorship by `pk` |
| P2SH m-of-n `OP_CHECKMULTISIG` | `redeem_script` | `sigs` (m) | `asigs` (m), REQUIRED |

Any other combination (`pubkey` with `redeem_script`, `sig` on a multisig order, `sigs`/`asigs` on a
single-key order, `asig` on a multisig order, a wrong count) is INVALID.

- Caps are **rejections**, not clamps: `royalty_bps > 2500` or `market_bps > 2000` ⇒ INVALID.
- Emitters SHOULD use the key order shown and omit zero/default fee keys; parsers MUST accept any order.
- Unknown fields are ignored (spec.md §3.2). `buyer` and `postage` on an order without `mode:"directed"`
  are unknown fields.
- A `list` with top-level `items` and no top-level `inscription_id` is a batch (§16). A body with both is a single order, and `items` is an ignored unknown key.
- JSON Schema: `schemas/list-v2.schema.json`. Batch lists: `schemas/list-batch.schema.json`.

### 4.2 Duplicate keys

A compact-order op (`list` or `cancel`) whose body contains the same object key twice, at any depth (top level,
`fees`, …), is INVALID. Keys are compared after JSON string unescaping, so `"pay_to"` and
`"pay\u005fto"` collide. Parsers disagree on duplicates (most keep the last, some the first, some
error), so without this rule two indexers could read different `pay_to` or `fees` from the same bytes.
The SINGLE|ACP signature does not cover `fees` or `pay_to`'s position in the JSON, and `asig` signs the
canonical re-serialization, which has already collapsed the duplicate. This rule applies to compact-order ops only,
including every object inside a batch `items` array (§16.6 B1). Parsing of spec.md ops is unchanged.

### 4.1 Fee split (integer math, floor)

```
royalty    = royalty_to ? floor(price · royalty_bps / 10000) : 0
market     = floor(price · market_bps / 10000)
listing    = (listing_to and market > 0) ? floor(market · listing_share_bps / 10000) : 0
settlement = market − listing
net        = price − royalty − market          (the amount the seller signs)
```

When `fees` is present and `listing_share_bps` is omitted, parsers MUST use `5000`. When `fees` is
absent there is no market fee, so the share is unused and `listing` is 0. The default is not written
onto the order: emitters MAY omit `5000`, and the canonical `asig` bytes follow whatever keys were
actually inscribed.

`net` MUST be ≥ 100000 koinu (hard dust); otherwise the order is INVALID. Same math as
`collaborative-fees.md` §4.

**Exact arithmetic (normative).** `price` is at most 2^64−1 and a bps value at most 10000, so
`price · bps` needs up to 78 bits and overflows a 64-bit integer. Implementations MUST compute every
product and quotient above exactly, with at least 128-bit unsigned integers (or arbitrary precision),
then floor. They MUST NOT wrap, saturate, clamp or use floating point. A value that cannot be
represented exactly (a `price` above 2^64−1, a negative or over-range result) makes the order INVALID;
it is never truncated into range. With the caps in §4 no valid order can reach such a value: at
`price` = 2^64−1, `royalty_bps` 2500 and `market_bps` 2000 the results are royalty 4611686018427387903,
market 3689348814741910323 and net 10145709240540253389. Vectors: `fee_math[]` in
[vectors/dmp_hardening_vectors.json](vectors/dmp_hardening_vectors.json). dogex computes the split in
`u128` and has done so since 1.0; its outcomes are unchanged.

## 5. Canonical template

### 5.1 Unsigned transaction (pinned)

```
version   2 (int32 LE)            locktime 0
in[0]     prevout 00…00 (32 zero bytes) : 0   scriptSig empty   sequence 0xfffffffe   (buyer placeholder)
in[1]     prevout utxo.txid : utxo.vout       scriptSig empty   sequence 0xffffffff   (dog)
out[0]    100000 koinu → scriptPubKey(pay_to)                                         (placeholder)
out[1]    net koinu    → scriptPubKey(pay_to)                                         (signed)
```

That is the template for the default `slot` 1 and `locktime` 0. In general, with `k = slot` and
`L = locktime`:

```
version   2 (int32 LE)            locktime L
in[i]     i < k: prevout 00…00 : i   scriptSig empty   sequence 0xfffffffe   (buyer placeholders)
in[k]     prevout utxo                scriptSig empty   sequence 0xffffffff if L = 0, else 0xfffffffe   (dog)
out[i]    i < k: 100000 koinu → scriptPubKey(pay_to)                         (placeholders)
out[k]    net koinu → scriptPubKey(pay_to)                                    (signed)
```

The placeholder prevouts differ in their index, so no template repeats an input. Everything in §5–§9
that says input 1 or output 1 means `in[k]` and `out[k]`. The signature is over input `k`. Because the
signed output count is `k+1`, a signature is bound to its slot. A non-final dog sequence makes `L`
consensus-enforced: no fill can be mined before block `L + 1`.

This is exactly wow `buildListingPSDT`'s layout with `out[1] = net`.

### 5.2 Signature

`sig` signs the **legacy** (pre-segwit) signature hash of `in[1]` with hashtype `0x83`
(`SIGHASH_SINGLE|SIGHASH_ANYONECANPAY`) and `scriptCode = OP_DUP OP_HASH160 <hash160(pubkey)>
OP_EQUALVERIFY OP_CHECKSIG` (P2PKH dog) or `scriptCode = redeem_script` (P2SH dog, §5.4; every
signature in `sigs` signs this same digest). Any other hashtype, including `SIGHASH_NONE` (`0x02`)
and `SIGHASH_NONE|ANYONECANPAY` (`0x82`), makes the list INVALID (spec.md §3.5). Concretely, the digest is `SHA256d` of: version ‖ 1 input
(`in[1]` with scriptCode) ‖ 2 outputs (`out[0]` blanked to value `0xffffffffffffffff` and empty
script, then `out[1]`) ‖ locktime ‖ `0x83000000`.

The digest commits to the dog outpoint, the dog's sequence, the output count (hence index 1),
`out[1]`, version and locktime. It does **not** commit to `in[0]`, `out[0]`, any other input or
output, or the `fees`/`chain`/`ts`/`expiry` JSON fields. `in[0]`/`out[0]` are pinned only so every
implementation produces identical PSDT bytes.

Because `out[1]` exists, the Dogecoin `SIGHASH_SINGLE` out-of-range bug (digest = 1) cannot apply.

### 5.3 Canonical PSDT bytes

```
"psbt" 0xff
global:  {0x00: unsigned tx (§5.1, empty scriptSigs)}                          0x00
in[0]:   (no keys)                                                             0x00
in[1]:   {0x00: non_witness_utxo = full parent tx of utxo.txid}
         {0x02 ‖ pubkey: sig}            (DER ‖ 0x83, as in the order; one per signer)
         {0x03: 0x83000000}
         {0x04: redeem_script}           (P2SH dogs only)                      0x00
out[0]:  (no keys)                                                             0x00
out[1]:  (no keys)                                                             0x00
```

Keys appear in ascending key-type order, and `0x02` entries in ascending order of the 33 key bytes
(BIP174 key order; for P2PKH and single-key P2SH there is one). Nothing else is present (no global
version, no xpubs, no proprietary keys, no `0x01`). The PSDT is a pure function of `(order, parent tx)`.

### 5.4 P2SH dogs

A dog held on `P2SH(h)` lists with `redeem_script` instead of `pubkey`. The rules:

1. **Hash.** `hash160(redeem_script) = h`, and the parent tx output `utxo.vout` is exactly
   `OP_HASH160 PUSH20(h) OP_EQUAL`. The indexer's owner hash for the dog is `h`.
2. **Templates.** `redeem_script` MUST be byte-for-byte one of:

   | template | bytes |
   |---|---|
   | single-key P2PK | `0x21 <33-byte pk> 0xac` (`<pk> OP_CHECKSIG`) |
   | m-of-n multisig | `OP_m (0x21 <33-byte pk_i>)×n OP_n 0xae` (`OP_CHECKMULTISIG`), `OP_m`/`OP_n` = `0x50+m`/`0x50+n` |

   with `1 ≤ m ≤ n ≤ 15`, every key a compressed SEC1 point on the curve, all keys distinct, and
   nothing before or after. Anything else (uncompressed keys, `OP_CHECKMULTISIGVERIFY`, hash locks,
   timelocks, `n > 15`, a trailing opcode, a non-minimal push) is INVALID as
   `unsupported redeem_script`. `n ≤ 15` is Dogecoin Core's standard P2SH limit (`MAX_P2SH_SIGOPS`);
   a 1-of-1 multisig is allowed (it is not the P2PK template). The script is ≤ 520 bytes by
   construction (15-of-15 = 513).
3. **Signatures.** Each signature signs §5.2 with `scriptCode = redeem_script`, hashtype `0x83`,
   strict DER, low-S. P2PK: `sig` verifies for `pk`. Multisig: `sigs` holds exactly `m` signatures and is
   matched the way `OP_CHECKMULTISIG` matches: walk the keys in script order with a cursor; each
   signature, in array order, advances the cursor past keys until one verifies it (that key is its
   signer, and the cursor moves past it); if the keys run out, INVALID. So signatures come from `m`
   distinct keys and are in key order, which is exactly what consensus accepts.
4. **Canonical scriptSig.** The fill's input 1 scriptSig is rebuilt identically by every implementation:

   ```
   P2PKH         PUSH(sig ‖ 83) PUSH(pubkey)
   P2SH P2PK     PUSH(sig ‖ 83) PUSH(redeem_script)
   P2SH m-of-n   OP_0 PUSH(sigs[0] ‖ 83) … PUSH(sigs[m−1] ‖ 83) PUSH(redeem_script)
   ```

   (Each signature already ends in its hashtype byte, `83` for compact list orders. The construction
   does not depend on the hashtype.) `PUSH(x)` is the minimal push: `len(x)` as one byte if ≤ 75, else
   `0x4c len` (PUSHDATA1) if ≤ 255, else `0x4d len16le` (PUSHDATA2). `OP_0` is the CHECKMULTISIG
   dummy (`0x00`; NULLDUMMY). The scriptSig MUST be ≤ 1650 bytes (Core `MAX_SCRIPT_SIG_SIZE`); the
   templates guarantee it (15-of-15 with 73-byte DER = 1627). This is what bitcoinjs `finalizeInput`
   and Core `signrawtransaction` produce for these scripts.
5. **PSDT.** §5.3 with one `0x02` entry per signer and `0x04 = redeem_script`.

**Why only these templates.** They are the shapes wallets actually use for P2SH custody (Core
`addmultisigaddress`, `createmultisig`, and P2SH-wrapped single keys). Every rule above is decidable
without an interpreter, the scriptSig is unique, and the buy side can price it exactly. Arbitrary
scripts would need a full script engine in every indexer and venue for no known use.

## 6. Validation (indexer)

An indexer processing a compact `list` revealed in block `B` MUST check, in order, and reject (no state
change) on the first failure:

1. Static: §4 types, caps, `chain` = network, `psdt_hash` absent, `net ≥ 100000`, strict DER, low-S,
   hashtype `0x83` (`0x81` for a directed order, §17), pubkey on curve, and the §17.1 checks for a
   directed order.
2. The indexer's own state places `inscription_id` at `utxo` (current outpoint).
3. The dog's current owner hash equals `hash160(pubkey)` (P2PKH) or `hash160(redeem_script)` (P2SH),
   and the parent tx output `utxo.vout` is exactly P2PKH(`hash160(pubkey)`) or
   P2SH(`hash160(redeem_script)`) respectively (§5.4). Other dog scripts cannot list as a compact order.
4. `sig` / `sigs` verify (§5.2, §5.4).
5. **Authorization** (§7): if `asig`/`asigs` is present it MUST verify (§7.2) — a failing one is a
   rejection, with no fallback to reveal authorship. If absent, the list inscription's reveal MUST be
   authored by the order key (§7.1); multisig orders cannot use this path and are INVALID without `asigs`.
6. `|ts − nTime(B)| ≤ 7200`.
7. `expiry`, if present, `> nTime(B)`.
8. If `psdt` is present it equals the §5.3 rebuild byte-for-byte.
9. **Newer `ts` wins, and the locked output is not raised** (§6.1, spec.md §3.5).

(§4.2 duplicate keys are checked before step 1.) A list that passes every step supersedes any earlier
listing record for that inscription.

A batch `list` (§16) is not checked by steps 5, 6 and 7. §16.6 B4, B5 and B6 replace those three steps
for the batch as a whole. Each item is then checked as the single order it resolves to.

### 6.1 Ordering: newer `ts` wins

Let `cur` be the indexer's current listing record for `inscription_id` if it is a compact order, whatever
its status (`listed`, `cancelled`, `expired`). A batch item uses the batch's one `ts` as its `ts` (§16.8).
A new valid compact `list` `new` replaces `cur` only if

- `new.utxo ≠ cur.utxo` (the dog has moved since `cur`; `cur`'s outpoint is gone), or
- `new.ts > cur.ts` (strictly) and the listing-safety rule below accepts `new`.

Otherwise `new` is INVALID. The `ts` failure is `ts not newer than the indexed order for this outpoint`.
A same-outpoint list that fails listing safety is `relist price is above a still-fillable cheaper signature`
or `listing omits a signature while a cheaper one is still fillable`.

**Listing safety** (spec.md §3.5, normative here for compact orders):

- Every `sig` / `sigs[i]` hashtype is `0x83` (`0x81` on a directed order, §17). `0x02` and `0x82` are
  INVALID, as is any other byte.
- An older signature remains fillable until its dog outpoint is spent. Cancel (§9) and expiry do not
  retire it, whatever status the indexer shows.
- On the same outpoint, `new` is INVALID when it carries no signature, or when its locked seller output
  (`net`, §4.1) is greater than the locked output of any still-fillable older signature for that outpoint.
- When `new` is valid, the indexer replaces the stored signature and MUST NOT retain the previous one
  as the current order. The new `net` is then the floor for any later list on that outpoint.
- Raising `net` requires spending the dog to a new outpoint and signing that outpoint. A different
  outpoint is not compared with the old floor.

- **Same outpoint ⇒ same signer.** The owner of `utxo` is fixed, so `cur` and `new` were both signed by
  that key (or, for P2SH, satisfy that script). The rule only decides which of the seller's own orders is current.
- **Tie-break.** Ops are applied in chain order: block height, then transaction index in the block,
  then inscription index in the transaction. With equal `ts` the one applied first stays. Re-inscribing
  an identical order is therefore always a no-op rejection.
- **Why.** An `asig` order (§7.2) can be inscribed by anyone. Without ordering, a third party could
  re-inscribe an older order the seller has replaced and revert it. The `ts` rule stops that. It does
  not let the seller raise `net` on the same outpoint: the older cheaper signature would still be
  fillable, so the higher list is INVALID. A cancel (§9) is final for every order with `ts ≤` the
  cancelled one. A later list with a newer `ts` may replace it only when listing safety accepts the
  new locked output.
- **Re-pricing on the same outpoint.** Sellers MUST use a strictly larger `ts` than their previous
  order, and the new `net` MUST be less than or equal to every still-fillable signature on that
  outpoint. `ts` is bounded by §6 step 6 (`±7200 s` of `nTime`), so a re-price normally uses the current time.
- Draft-list records (no compact order) are not compared; a valid compact list replaces them as before.

**Time base.** Compact orders use block header `nTime` for `ts` and `expiry` (not MTP). Every indexer has it
without reading 11 prior headers, and it is deterministic per block. This deviates from spec.md MUST-102,
which prefers MTP.

## 7. Authorization

The SINGLE|ACP signature (§5.2) does not cover `fees`, `listing_to`, `royalty_to`, `ts` or `expiry`.
Without an extra rule anyone could copy a live order, swap `listing_to`/`royalty_to` (keeping the same
bps, so `net` and `sig` are unchanged), and re-inscribe it to supersede the seller's terms. A compact
`list` or `cancel` is therefore accepted only if it is authorized by the order's owner:

| order | how | who may inscribe |
|---|---|---|
| single-key (P2PKH `pubkey`, P2SH `<pk> OP_CHECKSIG`) | §7.1 reveal tx signed by the key | only the key holder |
| single-key | §7.2 `asig` by the key | anyone (relayer, inscription service, venue) |
| m-of-n multisig | §7.2 `asigs`: `m` signatures by distinct script keys | anyone |

The order key of a single-key order is `pubkey`, or `pk` from the P2PK `redeem_script`.

**Rule.** If the op contains an `asig` or `asigs` key it MUST verify per §7.2, otherwise the op is
INVALID (indexers MUST NOT fall back to §7.1 — a broken `asig` is evidence of tampering). If neither is
present, §7.1 MUST hold, which a multisig order can never satisfy.

**Why m of n for multisig.** The alternative, "any one key of the script", is simpler but lets a single
co-signer act for the group on everything the spending signatures do not cover: cancel the order,
supersede it with a newer `ts`, or rewrite `fees`/`royalty_to`/`listing_to` (a fresh op re-using the
group's `sigs`, which do not cover fees, plus that one key's `asig`). The script owners chose `m` keys
to move the dog; listing terms get the same threshold. It costs no extra round: the co-signers who
produce `sigs` sign the canonical op at the same time. Reveal authorship is excluded because a
doginals reveal is signed by one key.

### 7.1 Reveal authorship

The reveal transaction has an input whose scriptSig ends `<sig> <redeem>` where `sig`'s last byte is
`0x01` (`SIGHASH_ALL`) and `redeem` begins `<33-byte pubkey> OP_CHECKSIGVERIFY` with that pubkey equal
to the order's `pubkey`. This is the doginals P2SH lock used by wow's inscriber. Consensus has already
checked that signature, so the indexer only pattern-matches.

### 7.2 `asig` (signed canonical op)

**Canonical serialization `C(op)`.** Take the op's parsed JSON object, remove the top-level keys
`asig`, `asigs` and `psdt` (`psdt` is derived data, checked separately by §6.8), and serialize:

- object → `{` + members joined by `,` + `}`; member = `C(key)` `:` `C(value)`; members sorted by
  key in ascending **byte** order; this applies at every nesting level (e.g. inside `fees`);
- string → `"` + the raw characters + `"`. Every string (keys included) MUST consist only of bytes
  `0x20..0x7E` excluding `"` (0x22) and `\` (0x5C), so no escaping ever occurs;
- integer → canonical decimal, no sign, no leading zeros, range `0..2^53−1`;
- array → `[` + `C(element)` in array order joined by `,` + `]` (e.g. `sigs`);
- no whitespace anywhere.

Any other value (float, negative, boolean, null, or a forbidden character) makes `asig`
INVALID. All defined compact-order fields already satisfy these rules. Unknown fields are covered too, so a
relayer cannot add or alter any field. JSON with duplicate keys MUST NOT be signed; parsers keep the
last occurrence (prototype behaviour of serde_json / `JSON.parse` / Python `json`).

**Message and digest.**

```
M      = "dmp-v2-asig:" ‖ C(op)                        (ASCII)
digest = SHA256d( varstr("Dogecoin Signed Message:\n") ‖ varstr(M) )
```

The prefix `dmp-v2-asig:` is a fixed wire constant of ÐMP 1.0. Its `v2` is historical and MUST NOT be
changed, since every existing `asig` signs it.

`varstr` is a Bitcoin CompactSize length followed by the bytes. The magic string is 25 bytes, so the
digest input starts `0x19`. This is exactly the digest Dogecoin Core's `signmessage` produces, so
`verifymessage <P2PKH(pubkey)> <asig> <M>` on any Core node is an independent check (Core does not
enforce low-S; dmp does).

**Encoding.** `asig` = standard base64 (with padding, canonical) of 65 bytes `header ‖ r ‖ s`, where
`header = 31 + recid` (`31..34`, compressed key), `r` and `s` are 32-byte big-endian, and `s ≤ n/2`
(low-S).

**Verification.** Decode (65 bytes, canonical base64, header `31..34`, `0 < r,s < n`, low-S); compute
`digest` over `C(op)`; ECDSA-verify `(r,s)` against the order `pubkey`; and require that recovering
with `recid` yields `pubkey` (keeps `asig` interchangeable with Core). Any failure ⇒ INVALID.

**Which key.** For `list`, the op's own order key (`pubkey`, or the P2PK `redeem_script` key). For
`cancel`, the order key of the listing that `list_id` names (the stored order).

**`asigs` (multisig).** An array of exactly `m` strings, each encoded and checked like `asig`, all over
the same digest (`C(op)` excludes `asigs`, so co-signers sign independently). Each entry's recovered
key MUST be a key of the stored or listed `redeem_script`, at a strictly greater script position than
the previous entry's (distinct keys, script order), and MUST verify for that key. Any failure ⇒
INVALID. `verifymessage` checks each entry against `P2PKH(key)`, so it works as an independent check
here as well. A cancel of a multisig order uses `asigs` the same way.

**What it covers.** Everything an attacker could profitably change: `fees.*`, `pay_to`, `price`,
`ts`, `expiry`, `inscription_id`, `utxo`, `sig` and `chain`. Copying an `asig` onto another order
(another dog, another outpoint, other fees) fails because those fields are in `M`. A signed cancel
covers `list_id`, so it cannot be redirected. Re-inscribing an identical, valid op is harmless: it
is the seller's own terms (and is a no-op if it is already the active listing).

**Size.** `asig` adds 98 bytes to the body (`,"asig":"<88 base64 chars>"`); `asigs` adds
`10 + 91·m` (`,"asigs":[…]`).

## 8. Fill, settlement and compliance

### 8.1 Inscription location (normative)

Every rule in this spec that says "the dog is at", "the owner of" or "the dog lands" means the location
computed here. It is the ord sat-flow rule as Doginals indexers apply it (ord / wonky-ord; dogesoft).
The indexer computes it only from transactions in the chain it has connected. It MUST NOT consult any
external service for validity.

- **Inscription ID.** `<reveal txid>i<n>`, where `n` is the index of the inscription among those
  revealed in the transaction (0 for a standard doginal). For a multi-part doginal (the body continues
  across chained reveal transactions), the ID is the **first** part's txid with `i0`.
- **Genesis location.** For a single-transaction reveal, the location is `<reveal txid>:0:0`: the first
  sat of the reveal's input 0 flows to output 0. For a multi-part reveal, it is
  `<completing reveal txid>:0:0`, the transaction that carries the final part. A chain that never
  completes produces no inscription. If output 0 cannot receive the sat (for example, all outputs are
  zero-value), the inscription is lost to fee from genesis.
- **Sat flow (FIFO).** For a transaction spending an outpoint that holds an inscription at offset `o`
  within input `i`, let `abs = (Σ value of inputs 0..i−1) + o`. Walk the outputs in order with a
  running start `s`. Zero-value outputs (OP_RETURN) are skipped and receive nothing. The inscription
  moves to the first output `j` with `s ≤ abs < s + value(out[j])`, at offset `abs − s`. Then
  `location = <txid>:<j>:<abs − s>`.
- **Lost to fee.** If `abs ≥ Σ output values`, the sat goes to the miner. The inscription is no longer
  owned by any script that a ÐMP rule can match. An indexer MAY follow it into the coinbase as ord does;
  for ÐMP it counts as "not landed with a new owner".
- **Several inscriptions on one UTXO.** Each one keeps its own offset and is moved independently by the
  rule above. A compact order's `utxo` names the outpoint, and `inscription_id` names which inscription on it is
  listed. An order is still the seller's signature over the whole outpoint, so a fill moves every
  inscription on it.
- **Owner.** The owner of a location is the scriptPubKey of the output it sits on. ÐMP compares
  script hashes: `hash160(pubkey)` for P2PKH, `hash160(redeem_script)` for P2SH.
- **Input values.** Computing `abs` needs every earlier input's value. Indexers MUST obtain prevout
  values from chain data they hold: their own UTXO set, undo data, or a txindex node. When a value is
  unavailable, the indexer MUST halt that block rather than guess. Treating a missing value as 0 moves
  inscriptions to the wrong output.

Vectors: `vectors/dmp_v2_state_vectors.json` → `location` (11 cases: non-zero offset 1,000,000,
an offset inside a later input, two inscriptions on one UTXO split and together, lost to fee and its
boundary, the last sat, a zero-value output skipped) and `genesis` (single part, 3-part, incomplete).

### 8.2 Fill

- **Is it a fill.** A transaction is a fill of an open order iff `input[1].prevout == utxo` and
  `output[1] == template out[1]` (value and script). These are the only two things the seller's
  `SIGHASH_SINGLE|ANYONECANPAY` signature binds. Validation MUST NOT depend on anything else in the
  layout: not the number of inputs or outputs, not which output carries the dog, and not the
  input 0 or output 0 values.
- **Sale or cancel.** A fill is a **sale** iff the dog, located by §8.1, lands on an output whose owner
  (§8.1) is not the order owner, meaning neither `hash160(pubkey)` nor `hash160(redeem_script)`. If the dog
  lands back with the order owner, or is lost to fee, the spend is a **cancel-by-move**
  (`cancel_kind:"moved"`). The buyer is the address of the output where the dog landed.
- **Any spend that is not a fill** is a cancel-by-move.
- **Canonical layout (what venues SHOULD build).**

  ```
  in[0]  buyer coin, value ≥ net (its value decides where the dog lands)
  in[1]  dog (seller sig, 0x83)
  in[2…] buyer payment / fee coins
  out[0] buyer change = value(in[0]) − net     (so out[0] + out[1] end exactly where the dog sat starts)
  out[1] signed: net → pay_to
  out[2] dog → buyer, value = dog postage
  out[3…] royalty, listing, settlement outputs, optional OP_RETURN, buyer change
  ```

  With `value(out[0]) + value(out[1]) = value(in[0])`, the dog's `abs = value(in[0])` is the first sat
  of `out[2]`, at offset 0. This is dogex's `postage_safe_plan` and the spec.md "postage-safe fill".
- **Other valid layouts.** Any layout that meets the fill rule is a valid fill, and §8.1 decides
  whether it is a sale. Example: a venue uses a 1,000,000-koinu buyer coin as `in[0]` and pays
  `out[0] = 1,000,000 + postage` to the buyer. The dog lands on `out[0]` at offset 1,000,000, and the
  buyer owns it. This is the diggydoge layout. Wallets SHOULD keep the dog at offset 0 (the canonical
  layout), because some wallets spend high-offset sats by accident.
- **State.** `listed → settle_pending` (on a sale) `→ settled`. A fill is `settled` once it has at
  least 6 confirmations, i.e. `tip − fill_height + 1 ≥ 6`. The pending record's seller amount is `net`
  to `pay_to`.
- **Compliance flags** are recorded on the fill. They **never** invalidate a sale:
  - `seller_paid_ok`: the fill rule holds.
  - `royalty_ok`: `null` if no royalty is owed, else (sum paid to `royalty_to`, excluding output 1) ≥ `royalty`.
  - `listing_fee_ok`: same for `listing_to` / `listing`.
  - `settlement_fee_ok`: `null` unless the fill carries a `dmp2` venue tag (§8.3) and `settlement > 0`;
    then the sum paid to the tagged venue script ≥ `settlement`.
  - `fee_split_ok`: `seller_paid_ok` and no flag is `false`.
  - `after_cancel`, `after_expiry`: the fill happened after a signed cancel / after expiry.
- **Why flags, not rules.** Under `SIGHASH_SINGLE|ANYONECANPAY` the buyer chooses every other input
  and output. Royalty and venue fees cannot be enforced by the seller's signature, so indexers
  report them. The seller signs `net`; buyer-side venues add the fee outputs.

Vectors: `fill_layout` (canonical `out[2]` with and without fees, diggydoge `out[0]` at offset
1,000,000 with a venue's own JSON OP_RETURN and with fees unpaid, dog back to the seller, altered `out[1]` (a transfer,
not a fill), dog lost to fee, dog on `in[2]`).

### 8.3 OP_RETURN and the venue tag

Dogecoin Core relays at most **one** OP_RETURN output per transaction, up to 80 bytes of data. So:

- The `dmp2` venue tag `OP_RETURN PUSH("dmp2") PUSH(<settlement venue scriptPubKey>)` (value 0) is
  **OPTIONAL**. It only drives `settlement_fee_ok`.
- ÐMP defines no venue- or brand-specific tags. A venue MAY write its own OP_RETURN (for example a JSON
  object) instead of the `dmp2` tag, as long as it does not conflict with the one-OP_RETURN rule: the
  fill stays valid and `settlement_fee_ok` is `null`. Venues MUST NOT add a second OP_RETURN.
- Indexers read **only the first** OP_RETURN output. They MUST NOT reject a fill for having an
  OP_RETURN of any kind, or several of them (a non-standard but mined transaction is still a fill).
- Informative: indexers MAY record `op_return_kind` on the fill. It is `"dmp2"` for a venue tag, and
  `"json:<k>"` when the data parses as a JSON object, with `<k>` its lexicographically smallest key
  (e.g. `"json:mkt"` for `{"mkt":…}`), and `"dmp-d2"` for a well-formed version-1 `0xD2` carrier (§18).
  It is `"other"` for anything else and absent/`null` when there is no OP_RETURN.
- **Gift note (OPTIONAL).** A fill that delivers the inscription to someone other than the payer MAY
  carry a short UTF-8 note as a third push on the venue tag:
  `OP_RETURN PUSH("dmp2") PUSH(<venue scriptPubKey>) PUSH(<note>)`. With a P2PKH venue that leaves
  47 bytes for the note inside the 80-byte limit. A fill with no venue tag MAY carry the note alone
  (`OP_RETURN PUSH(<note>)`, `op_return_kind:"other"`). Indexers read the venue from the first two pushes
  and MUST ignore anything after them; the note never affects validity or any flag.

- **Open question (tag-free venue check).** Without a `dmp2` tag an indexer cannot tell which output, if
  any, is the settlement-venue fee: the order names no venue address, and any extra output may be buyer
  change. ÐMP 1.0 therefore reports `settlement_fee_ok: null` for untagged fills and MUST NOT guess.
  Checking untagged fills would need either a venue address field on the order (a format change) or an
  aggregate "unattributed outputs" figure; neither is part of 1.0.

### 8.4 Dust and fees (guidance)

These are Dogecoin Core relay defaults, not ÐMP validity rules. A mined fill is a fill whatever it pays.

- Hard dust limit 0.001 DOGE (100000 koinu): outputs below it are not relayed. `net ≥ 100000` is
  already a §6 rule.
- Soft dust 0.01 DOGE (1000000 koinu): each spendable output below it adds 0.01 DOGE to the required fee. An `OP_RETURN` is unspendable, so a zero-value one does not add that fee.
  Venues SHOULD keep royalty, listing and settlement outputs ≥ 0.01 DOGE or merge them into change.
- Fee: Dogecoin Core 1.14.4+ recommends at least 0.01 DOGE/kB. dogex and the reference fills pay
  1 DOGE/kB for margin. A typical canonical fill is 400–700 bytes.
- Sellers SHOULD list with `net ≥ 1 DOGE`.
- Postage: dogs SHOULD keep 100000 koinu (0.001 DOGE) postage; the canonical template's `out[0]`
  placeholder uses that value.

### 8.5 Dogetags (normative)

A **Dogetag** is any OP_RETURN output whose data pushes, concatenated, are non-empty. This is the
dogex Dogetag archive rule (`dogetag.rs`, every OP_RETURN from genesis): take every data push after
`OP_RETURN` in order and join them; small-number opcodes (`OP_1`…`OP_16`) add nothing. The only
OP_RETURN that is not a Dogetag is one whose pushed data is empty (`OP_RETURN` alone, or with only
`OP_0` or small-number opcodes). A push that claims more bytes than the script has left is not a push:
reading stops there, as it does in Dogecoin Core, and it adds nothing.

- An output is a Dogetag whatever else the transaction does: a plain DOGE send with a note, a ÐMP fill,
  an inscription reveal, a Ðunes or other protocol transaction, any wallet's encoding (one push or
  several, any push opcode).
- Nothing in ÐMP decides Dogetag status. `op_return_kind` (§8.3), the `dmp2` tag, DogeTag Offers
  ([dogetag-offers.md](dogetag-offers.md)), the strict `0xD2` carrier rules (§18) and any future ÐMP rule
  classify an OP_RETURN for ÐMP only. A `dmp2` tag, a DogeTag Offer, a well-formed `0xD2` carrier and a
  void `0xD2` candidate with data in it are all still Dogetags.
- A fill whose one OP_RETURN is a personal note is a valid fill (`op_return_kind:"other"`, §8.3) and a
  Dogetag. A directed fill (§17) has no OP_RETURN, because every output is pinned.

Vectors: `dogetag[]` in [vectors/dmp_hardening_vectors.json](vectors/dmp_hardening_vectors.json): a plain
send with a note, a multi-push note, a note inside a fill, the `dmp2` tag, a note alongside an
inscription reveal, a DogeTag Offer marker with an unknown kind, a void `0xD2` candidate, an empty
OP_RETURN and `OP_RETURN OP_1`. dogex checks them against its unchanged Dogetag extractor.

## 9. Cancel and expiry

- **Cancel-by-move (authoritative).** Spending `utxo` other than by a fill cancels the order
  (`cancel_kind:"moved"`). The signature can never be used again because its outpoint is gone.
  A replay of the old order is INVALID by §6 step 2 (the indexer no longer places the dog at `utxo`).
- **Cancel inscription (advisory).**
  `{"p":"dmp","v":"2","op":"cancel","list_id":"<list inscription id>"}`, optionally with `"asig"`
  (§7.2, signed by the listing's order key, so any inscriber may publish it; multisig listings need
  `"asigs"`, m of n). Valid only if
  authorized by the order key (§7) and `list_id` is the current list for that inscription (not
  superseded).
  Cancels carry no `ts` and are not ordered by §6.1. They are bound to `list_id` instead: a cancel
  naming a superseded `list_id` is INVALID, and a cancel of an already-cancelled order changes nothing.
  Re-inscribing the cancelled order (or any older one for the same `utxo`) is INVALID by §6.1, so a
  cancel cannot be undone by a third party. The seller re-lists with a newer `ts` whose `net` is less
  than or equal to every still-fillable signature on that outpoint. Cancel does not retire the signature.
  A batch list is cancelled with this same op (§16.10).
  The order becomes `cancelled` (`cancel_kind:"inscription"`). Venues MUST NOT serve or build fills
  for it. The signature remains valid on-chain until the dog moves, so a later fill is still
  recorded, flagged `after_cancel`. Sellers who need certainty MUST cancel by moving.
- **Expiry.** At the start of the first block with `nTime ≥ expiry`, an open order becomes
  `expired`. Venues MUST NOT serve it. A later fill is recorded, flagged `after_expiry`.

### 9.1 Time base and near-expiry buffer

Compact orders keep block-header `nTime` as their time base (§6.1). Changing a live order's time base to
MTP would change which fills are flagged `after_expiry` on a reindex, so it is not done. Instead:

- `EXPIRY_BUFFER` = 7200 s, the node rule for how far a block's `nTime` may run ahead of network-adjusted time.
- Venues MUST NOT serve an order, or build a fill for it, when `expiry ≤ now + EXPIRY_BUFFER` by
  wall-clock time. A fill built later than that can confirm in a block whose `nTime` already reaches
  `expiry`.
- Seller wallets SHOULD warn when the chosen `expiry` is less than `2 · EXPIRY_BUFFER` away, and SHOULD
  say that expiry is advisory: the signature stays fillable until the dog moves (§9).
- Buyer wallets SHOULD warn before signing a fill within `EXPIRY_BUFFER` of `expiry` that it may be
  recorded with `after_expiry`.

This is a serving rule. It changes no indexer state. dogex's `POST /api/dmp/buy/prepare` returns 409 for
an order inside the buffer.

## 10. Reorgs

All compact-order state is a function of the chain. When a block is disconnected, indexers MUST revert every compact-order
effect of that block: listings created (the record disappears if the list inscription is
orphaned), fills (`settle_pending → listed`, buyer/compliance cleared), cancels, expiries, and the
dog's owner/outpoint. Reconnected blocks are re-validated from scratch (including the `ts` window
against the new block). An implementation MUST keep per-block undo data for at least as many blocks
as its settlement depth (6).

## 11. Serving (informative)

dogex exposes `GET /api/dmp/psdt/{listed or list id}` (old path `/api/dmp/v2/psdt/…` kept as an alias) → `{psbtBase64, psbtHex, sha256, status, …}`
built from its own DB and its own node (`getrawtransaction` for the parent). It returns 409 for
orders that are not `listed`. `POST /api/dmp/buy/prepare` with no `sellerPsbtBase64` rebuilds
locally and uses the indexed fee terms; only the settlement venue comes from the caller.

## 12. Optional enforced-royalty variant (informative)

Under SINGLE|ANYONECANPAY no seller-side construction can force a public buyer to pay a royalty.
Tested on regtest:

- **Seller-signed second pair (does not work).** A seller carrier coin at input 2 signed
  SINGLE|ACP to a royalty output 2: the buyer just omits the pair. The dog's signature still
  verifies and the sale goes through.
- **Buyer-bound order (works).** The seller signs the dog input `SIGHASH_ALL|ANYONECANPAY` (`0x81`)
  over the full output set `[lead→buyer, dog→buyer, seller net, royalty, listing fee, settlement fee]`.
  Buyer inputs stay open, but every output is pinned. Redirecting, dropping or folding the royalty
  fails consensus (`mandatory-script-verify-flag-failed`).
  Tradeoffs: the order names one buyer and the exact lead-coin value (interactive, RFQ-style; not a
  public listing). The buyer must fund the pinned outputs exactly, because there is no change output,
  which needs a prep tx. The order is larger (~780 B JSON with pinned outputs). Fee terms are bound
  by consensus, so §7 authorship is not needed for them. This variant is now normative as
  `mode:"directed"` (§17). The sketch here named it `mode:"enforced"`; that name was never on the
  wire. §17 folds the settlement fee into the listing fee, so the pinned set has no separate
  settlement output.
- **P2SH dogs in a future enforced mode.** §5.4 is written so it carries over unchanged: the templates,
  the hash check, the `OP_CHECKMULTISIG` signature walk, the canonical scriptSig (which takes each
  signature with whatever hashtype byte it carries) and PSDT key `0x04`. Only the hashtype (`0x81`)
  and the pinned output set would differ. `asigs` (m of n) would stay REQUIRED for multisig. Consensus
  would bind the fee terms there, but cancels and supersession are still not covered by the spending
  signatures, so one co-signer must not be able to act alone.

## 13. Security notes

- Signatures MUST be low-S and strict DER so the rebuilt PSDT bytes are unique.
- `chain` is not covered by `sig` (it is by `asig`). Cross-chain replay is prevented by the outpoint (txids differ per chain).
- Two buyers can race for one order. The first confirmed fill wins and the other is a double-spend.
- The parent tx comes from the indexer's own node. With `-txindex` off, Dogecoin Core 1.14 still
  serves the tx while the dog output is unspent, which is always the case for an open order.
- The order JSON sits in the reveal **scriptSig** (the doginals envelope), not witness data, so its
  size is paid at full weight. Measured on regtest (JSON body bytes): 532 no fees; 682 with royalty +
  market + `listing_to` (reveal tx 918 B); 702 + `expiry`; 780 + `asig`; 800 with fees + `expiry` +
  `asig`; 1258–1408 with an embedded `psdt`. For comparison, a draft list with an embedded PSDT is 1059 (reveal 1306 B)
  and a draft `psdt_hash`-only list is 412.
- Batch lists (§16.12), chain bytes for N dogs. A batch of one is not allowed. The 4 KB soft cap does not apply; the cap is 32768 B.

  | N | singles | batch, shared price | batch, per-item price |
  |---|---|---|---|
  | 2 | 2,120 | 1,389 | 1,410 |
  | 10 | 10,600 | 4,461 | 4,650 |
  | 50 | 53,000 | 19,553 | 20,850 |

- P2SH sizes (vectors, bytes):

  | order | JSON body | canonical PSDT | dog scriptSig in the fill |
  |---|---|---|---|
  | P2PKH, no fees | 531 | 376 | 106–107 |
  | P2PKH, fees + `asig` | 824 | 376 | 106–107 |
  | P2SH P2PK, fees + `asig` | 815 | 412 | 108 |
  | P2SH 2-of-3, fees + `asigs` | 1200 | 586 | 253 |
  | P2SH 2-of-3, `asigs` + `psdt` (no fees) | 1820 | 589 | 252 |
  | P2SH 15-of-15 (bound) | — | — | 1627 |

  A P2SH P2PK body is about the size of a P2PKH one (`redeem_script` is 70 hex chars vs 66). Each
  extra multisig key adds 68 hex chars to `redeem_script`; each extra required signature adds about
  147 (`sigs`) + 91 (`asigs`) chars. The buyer pays for the larger dog scriptSig (2-of-3: +147 bytes
  over P2PKH); the dogex buy builder prices it.
- P2SH owners are hash-only on the index (`owner_hash160` holds the script hash); `redeem_script`
  is revealed only in the order. Indexers MUST render P2SH owners as P2SH addresses.

## 14. Conformance vectors

`vectors/dmp_v2_vectors.json`: `valid[]` (order, parent tx, canonical PSDT hex, sighash, fill tx,
fill txid, `fee_split_ok`; for `asig` cases also `asig_canonical`, `asig_message`, `asig_digest`,
`asig_address`; P2SH cases also `dog_script_sig_hex`, `dog_script_sig_bytes` and
`asig_addresses`), `invalid[]` (order, parent tx, reason; `duplicate-key` also carries the raw
`order_json`, which MUST be parsed as given) and `cancel[]` (signed cancel, order pubkey,
`valid`), and `ordering[]` (`current`, `new`, expected `supersedes`, §6.1). An implementation conforms
if it reproduces every `psdt_hex`, `sighash`, `fill_txid`, `dog_script_sig_hex`, `asig_canonical` and `asig_digest`, accepts
every valid case, rejects every invalid case and matches every `supersedes`.
The `asig-*` invalid cases all carry a valid `sig`; only §7.2 rejects them. `reference/dmp_v2_reconstruct.py`
is an independent (non-dogex, non-wow) implementation that checks every vector, including its own
pubkey recovery for `asig`.

Batch lists (§16.16) are `vectors/dmp_v2_batch_vectors.json`, checked by `reference/dmp_v2_batch.py`
(batch `asig`, per-item PSDT, item rejects, ordering, fill of one item, advisory cancel).

`vectors/dmp_v2_state_vectors.json` covers what single-order vectors cannot: `location[]` and
`genesis[]` (§8.1: inputs, inscriptions with offsets, outputs → expected location or `null` for lost),
`fill_layout[]` (§8.2: a raw fill tx against an order → `is_fill`, `outcome` sale | cancelled_moved,
dog location, `op_return_kind`), `reveal_authorship[]` (§7.1: raw reveal tx → authorized or not), and
`state[]` (§6.1, §9, §10: a sequence of blocks, each with `nTime`, list, cancel, fill and move events,
and `reorg` steps that disconnect blocks; the expected listing record after each step). The state is a
pure fold over the connected chain, so a reorg is replayed by disconnecting and reconnecting blocks.
An implementation conforms if it reproduces every expectation. Check them with
`python3 reference/dmp_v2_reconstruct.py state vectors/dmp_v2_state_vectors.json`.

`vectors/dmp_hardening_vectors.json` covers §4.1 exact fee math (`fee_math[]`), §8.5 Dogetags
(`dogetag[]`), §17 directed orders (`directed_valid[]` with template, sighash and PSDT bytes,
`directed_invalid[]`, `directed_fill[]`), §18 carriers (`carrier[]`) and §19 digests (`book_digest[]`).
Check them with `python3 reference/dmp_hardening.py check vectors/dmp_hardening_vectors.json`.

## 15. Draft lists already on mainnet

Four draft-format `list` ops (pre-1.0 test listings) were inscribed on Dogecoin mainnet:

| list inscription | block | dog | price | seller | form |
|---|---|---|---|---|---|
| `bd75ee39…c2d4i0` | 6417318 | `315fdeb6…80edi0` | 420 DOGE | `DDMg44HLnLCHsjdviuxfLsqvUJUG7Rmrat` | embedded `psdt`, dog at input 0 |
| `54f111c3…6236i0` | 6421388 | `169ff297…c3a2i0` | 42 DOGE | `DDMg44HLnLCHsjdviuxfLsqvUJUG7Rmrat` | embedded `psdt`, dog at input 0 |
| `ee6fb2d8…0a42i0` | 6424225 | `12547783…92f4i0` | 1 DOGE | `DLJRAQxPQj9xSzmwvcRP1QzHAS9CJPo2RU` | `psdt_hash`, 3% royalty, 1% market fee |
| `65992ab5…cd6ci0` | 6424299 | `d7a47274…9ffdi0` | 1 DOGE | `DNVASM9WAz1Tc4VGE4ifCwAmv4fnREwSKk` | `psdt_hash`, 3% royalty, 1% market fee |

(The full IDs are in [IMPLEMENTERS.md](IMPLEMENTERS.md#draft-lists-on-mainnet).)

**The two hash-only lists** (`listing_marketplace:"marketplace.dogesoft.io"`) are valid draft-list records
for an indexer that indexes draft lists (§2). The §2 draft-list hardening applies only to an embedded `psdt`, so it does not apply here. They are
venue-dependent by design: another venue cannot fill them without the off-band PSDT. Their outcome
follows the dog's location, like any draft list. A spend where the dog lands (§8.1) with a non-seller
owner and the seller is paid by the spec.md fee plan is a sale. Any other spend is cancel-by-move.

**The two embedded lists** (`listing_marketplace:"dogecoin.dog"`) predate the postage-safe rule
(`bd900e2`). Each embeds a PSDT
with **one input, the dog at input 0** (its genesis outpoint, a 100000-koinu postage coin), and
**one output**, output 0, which pays the price to the seller's own P2PKH. The `0x83` signature is
valid (strict DER, and the key hashes to the dog's prevout), but the shape is the one the spec.md
postage-safe rule forbids (spec.md §3, "Postage-safe fill"). The dog's sat sits at offset 0 of input
0, so by §8.1 it always lands in output 0, which pays the seller. No transaction that uses these
signatures can deliver the dog to a buyer. A buyer who "fills" one pays the seller and receives
nothing.

**Classification (normative).** A draft `list` whose embedded PSDT signs the dog at input 0 is
**INVALID** (`postage_unsafe`). It is never `listed`, and venues MUST NOT serve it. Both embedded
mainnet lists fall under this rule, which is defined by shape, not by ID. If either signature is ever used,
the spend is an ordinary transfer back to the seller. Nothing is listed, so nothing is cancelled and
no sale is recorded. An indexer of draft lists that settles on "the spend pays the seller ≥ price" (662f8d1
MUST-112) would record a false sale here, so such indexers MUST also require the §8.2 sale condition:
the dog lands with an owner other than the seller. The seller retires them by moving the dog or by
listing it as a compact order. Moving the dog also stops a buyer from being misled by an off-index copy of the
PSDT. These two dogs are historical Doginals inscriptions, so judging their current owner requires an index
built from the Doginals floor. The vectors are in `vectors/dmp_v1_psdt_vectors.json`
(`dmp_v2_reconstruct.py v1`).

## 16. Batch list orders

**Decisions (settled, no longer open):**

1. **One shared `expiry`.** Only the header carries `expiry`. Items may not (§16.4). Per-item expiry was cut for minimalism.
2. **A batch has 2 to 50 items.** A batch of one is INVALID (§16.6 B2). One order has one form, the single order.
3. **No activation height.** Batch lists ship in ÐMP 1.0 itself (§16.3). Every indexer that claims 1.0 implements this section.

### 16.1 Goal and design rule

A seller who lists N dogs today inscribes N compact `list` orders, one reveal each (about 1,060 B on
chain per order, §16.12). This section adds one inscription that carries N orders for **one owner key**, with
one authorization signature over the whole set. Header fields (`chain`, owner key, `ts`, and optional
defaults for `price`, `pay_to`, `fees`, and one shared `expiry`) are written once.

**Design rule: a batch is a transport, not a state object.** After fan-out (§16.5) an indexer holds N
ordinary single-order records. Fill (§8.2), cancel-by-move (§9), expiry, ordering (§6.1) and reorgs (§10)
act on those records exactly as on single orders. The only batch-aware pieces are the id format, the
batch-level checks, and the optional item selector on the advisory cancel. The conformance test is one
sentence: *batch validity = §16.6 batch checks, then the existing single-order validity of each resolved item.*

Everything stays layer 1. The batch carries no venue, brand or listing-server reference, and every indexer
rebuilds every item's PSDT from the chain plus its own node, as in §1.

### 16.2 Alternatives considered

| | Idea | Result |
|---|---|---|
| **A** | `op:"list"` with an `items` array and one batch `asig` | **Chosen.** Every byte an indexer needs is on chain. It reuses §5, §6, §7.2 and §8 unchanged. Smallest delta to the spec. |
| **B** | Commit to a merkle root of the N orders; publish leaves later | Rejected, see below. |
| **C** | Compact the shared fields into columns (`"ids":[…],"utxos":[…],"sigs":[…]`), or drop `inscription_id` from items | Rejected for 1.0. |
| **D** | Keep single orders, make mass-inscribing cheap (one commit tx, N reveals) | Not a substitute. Wallets can ship it today, independent of this spec. |
| **E** | A new op (`"op":"list-batch"`) | Rejected. A distinct op name adds nothing over the detection rule in §16.3 and splits the `list` family. |
| **F** | N complete orders concatenated, each with its own `asig` | Rejected. It saves only the envelope and is larger than A. |

**Why not B (merkle root).** A root is about 32 B regardless of N, but it fails the §1 requirement that
*any indexer rebuilds everything from the chain alone*. The chain would hold the root, not the prices,
payout addresses, fees or signatures. A buyer or indexer needs the leaf (price, `pay_to`, `fees`, sig) to
know that an outpoint is listed and on what terms. Leaves would have to come from a venue or peer, which
puts a listing server back in the trust path. Publishing the proof at fill time does not work either. A
depth-6 proof is about 192 B and a fill's `OP_RETURN` carries at most 80 B (§8.3). The fill's scriptSig
and outputs carry the signature, the net payout and the `pay_to`, but not `fees`, `ts` or `expiry`. So
the chain would show a sale but could not say whether it was a fill of a listing. B also does not remove
the dominant cost: each outpoint needs its own `SIGHASH_SINGLE|ANYONECANPAY` signature, 72 B (about 144 hex
chars). B shrinks the inscription to about 0.5 KB for any N, but the same leaf bytes (about 317 B per item,
72 B of it signature) must still be published somewhere before anyone can fill. On chain they cost what A
costs. Off chain they reintroduce the venue. B therefore saves nothing that matters and loses verifiability.

**Why not C.** Columnar arrays save only the repeated key names, about 34 B of a 317 B item (about 10%).
They add a length-mismatch failure mode (three arrays that must agree) and make a per-item override
awkward. Dropping `inscription_id` (66 B per item, about 21%) would force the indexer to guess which
inscription on an outpoint is meant. That is ambiguous when a UTXO holds several, and it differs from a
single order. Both can be added later as an optional compact item form (§16.14) without changing what is defined here.

**Why not D alone.** legacy Doginals index only `vin[0].scriptSig` (§8.1), so N inscriptions need N reveals.
D leaves N bodies of about 800 B, N reveals of about 236 B fixed overhead, and N `asig`s. It saves only
the N commit transactions. It is complementary: a wallet that lists singles SHOULD still use one
commit with N outputs. It is not what a user means by "list these 10 in one action".

### 16.3 Detection and compatibility

A `p:"dmp"`, `v:"2"`, `op:"list"` body is a **batch** iff the top-level key `items` is present **and** the
top-level key `inscription_id` is absent. A body with both is a single order, and `items` is an ignored
unknown key (§2). A body with neither is a malformed single order.

- A batch MUST NOT carry the top-level keys `inscription_id`, `utxo`, `sig`, `sigs`, `psdt` or `psdt_hash`
  (INVALID, §16.6 B2).
- **Old indexers.** An indexer that implements only §4 rejects a batch with `inscription_id required`.
  It never reads a batch as a single order, so there is no mis-parse, only invisibility. The existing rule
  "ignore unknown fields" is not used, because it cannot distinguish a batch from a malformed single.
- **No activation height (decided).** ÐMP 1.0 is pre-launch (§1 status), so batches are part of 1.0 itself.
  Every indexer that implements 1.0 MUST implement this section. There is no flag height and no earlier
  batch-less 1.0 to stay compatible with.
- `v` stays `"2"` and `op` stays `"list"`. No new marker.

### 16.4 Wire format

```json
{
  "p": "dmp", "v": "2", "op": "list", "chain": "dogecoin",
  "pubkey": "<66 hex>",
  "pay_to": "<default payout address>",
  "price": "<default price, koinu string>",
  "fees": { "…": "default fee terms, §4" },
  "ts": 1792632460,
  "expiry": 1792718860,
  "items": [
    { "inscription_id": "<txid>i<n>", "utxo": "<txid>:<vout>", "sig": "<DER+83 hex>",
      "price": "…", "pay_to": "…", "fees": { } }
  ],
  "asig": "<base64>"
}
```

**Header** (every key at top level; types and caps as §4):

| key | req | meaning |
|---|---|---|
| `p`,`v`,`op`,`chain` | yes | `"dmp"`, `"2"`, `"list"`, network (§3). |
| `pubkey` \| `redeem_script` | one of | the single owner of **all** items (§5.4 shapes). Mixed owners are out of scope in v1. |
| `ts` | yes | integer, one value for the whole batch (§6.1, §16.8). |
| `price`, `pay_to`, `fees` | no | defaults used by an item that does not set its own. |
| `expiry` | no | integer, one value for every item (§16.8). Items cannot override it. |
| `asig` \| `asigs` | **yes** | authorization (§16.7). `asig` for a single-key owner, `asigs` (m of n) for multisig. |
| `items` | yes | array of 2 to 50 objects. |

**Item**:

| key | req | meaning |
|---|---|---|
| `inscription_id`, `utxo` | yes | as §4. The dog and its current outpoint. |
| `sig` \| `sigs` | one of | this item's `SIGHASH_SINGLE\|ANYONECANPAY` signature (§5.2), or the m signatures for a multisig owner (§5.4). Which one is fixed by the header's owner shape. |
| `price`, `pay_to`, `fees` | no | override the header value for this item (§16.5). |

Items carry **no** `ts`, `expiry`, `pubkey`, `redeem_script`, `chain`, `p`, `v`, `op`, `asig`, `asigs`, `psdt`,
`psdt_hash` or `items`. Such an item is rejected (§16.6 I1). That keeps a silently ignored "different owner" in one item
from looking like a mixed-owner listing.

A batch has an id like any inscription: `<txid>i<n>` (for a multi-part reveal, the first part's txid, §8.1).

### 16.5 Resolution and fan-out

Item `n` (0-based position in the signed `items` array) resolves to a **single order** `R_n`:

- from the header: `p`, `v`, `op`, `chain`, the owner key, `ts`;
- from the item: `inscription_id`, `utxo`, `sig` or `sigs`;
- `price = item.price ?? header.price`, `pay_to = item.pay_to ?? header.pay_to`, and
  `fees = item.fees ?? header.fees` (which may stay absent);
- `expiry = header.expiry` for every item (which may be absent).

An override **replaces** the header value; there is no merging. `fees` is replaced as a whole object, and
`"fees":{}` on an item means no fees for that item. An item with no `price` and no header `price`, or no
`pay_to` and no header `pay_to`, is rejected (§16.6 I2).

`R_n` has list id **`<batch id>:<n>`**. `n` is canonical decimal in `0..49` and is **never renumbered**
when an item is rejected. Every other layer sees `R_n` as an order whose authorization is "the batch `asig`
verified" (§16.7). Its PSDT is the §5.3 rebuild of `R_n`, so item `n`'s template, `pay_to` and net are exactly
those of a single order with the same resolved fields.

### 16.6 Validation

A batch revealed in block `B` is checked in two tiers. (`B` is the block of the completing reveal for a
multi-part body, §8.1.)

**Batch checks.** Failure makes the **whole batch INVALID**, with no item state changed. Checked in order:

- **B1** §4.2 duplicate keys, at any depth, including inside every item.
- **B2** Shape: §16.3 detection, forbidden top-level keys absent, `items` is an array of 2 to 50 objects
  (a batch of one is INVALID), and the body is at most `MAX_BATCH_BYTES` = 32768 B (§16.11).
- **B3** Header syntax: `chain` is the network; exactly one owner key of a valid shape (§5.4); header
  `price`, `pay_to`, `fees`, `expiry`, `ts` well-formed by §4 (`ts` and `expiry` integers in `0..2^53−1`);
  `asig` present for single-key owners, `asigs` (m distinct, in key order) for multisig, neither otherwise.
- **B4** Authorization: the `asig`/`asigs` verifies over `C(batch)` (§16.7). The reveal-authorship path (§7.1)
  is **not** available to batches, and a missing signature is INVALID.
- **B5** `|ts − nTime(B)| ≤ 7200` (§6 step 6).
- **B6** `expiry`, if present, `> nTime(B)` (§6 step 7). Otherwise the batch is INVALID, because the one shared
  expiry has already passed for every item.

Auth runs before any item check, so a forged batch costs one signature verification, not 50.

**Item checks.** Failure rejects **only that item**, with no effect on the others. For each item `n`, in
this order (cheap and state-only first, signature last):

- **I1** The item is an object with no reserved key (§16.4).
- **I2** Static (§6 step 1 on `R_n`): §4 types and caps, the resolved `price` and `pay_to` exist,
  `net ≥ 100000` (§4.1), `sig`/`sigs` strict DER, low-S, hashtype `0x83`, matching the owner shape.
- **I3** Uniqueness: no other item in this batch has the same `utxo` string or the same `inscription_id`
  string (§16.7).
- **I4** The indexer's state places `inscription_id` at `utxo` (§6 step 2).
- **I5** The dog's owner hash equals the header owner's `hash160`, and the parent output script has the §5.4
  shape (§6 step 3). A dog the header key does not own is rejected here.
- **I6** `sig`/`sigs` verify against the §5.2/§5.4 template of `R_n` (§6 step 4).
- **I7** Ordering (§6.1) against the current record for that `inscription_id`.

An accepted item becomes the current listing record for its `inscription_id`, with `list_id =
<batch id>:<n>` and `auth:"batch"`. Rejected items are not recorded. Indexers SHOULD expose the per-item
reject reason (informative, §16.13).

### 16.7 Authorization, canonical form, per-item signature

**Batch signature.** §7.2 applies unchanged, with `op` = the batch body:

> `C(batch)` = the batch body with the top-level `asig` and `asigs` removed (and `psdt`, which a batch may not
> have), serialized as in §7.2: objects with members sorted by key in byte order **at every level**
> (including inside each item and inside `fees`); strings printable ASCII `0x20`–`0x7E` without `"` or `\`;
> integers canonical decimal in `0..2^53−1`; no whitespace; **arrays keep their order**.
> `M = "dmp-v2-asig:" ‖ C(batch)`. The digest and the 65-byte base64 signature are exactly §7.2.

Nothing new is defined. §7.2 already sorts keys at every level and keeps array order, so `items` serializes
deterministically as written. The signed bytes contain the `items` array, so a relayer cannot add, drop,
reorder or recombine items or change a header default. Domain separation from a single order is the
`items` key being inside the signed bytes. Any Dogecoin-Core-compatible `verifymessage` check of
`P2PKH(pubkey)`, `asig` and `M` verifies a batch. For multisig, `asigs` is m signatures over the same `M`.

**Emitting.** An emitter SHOULD write the body as `C(batch)` with `,"asig":"<base64>"` before the closing
brace. Then the signed bytes are the body bytes with that tail removed and `}` restored. Parsers MUST NOT
rely on this and MUST parse and re-serialize.

**Item order.** The array order is part of the signed bytes and is the identity of `<batch id>:<n>`. There
is no required sort. A reordered body has a different `asig` and a different set of ids, so it cannot be
confused with the original.

**What an item `sig` covers.** Exactly §5.2 for its own resolved order: the legacy sighash of input 1 of the
§5.1 template, with that item's `utxo` as the outpoint and output 1 = `net → pay_to`, hashtype `0x83`.
That commits to this outpoint, the net payout and the payout address. It does not commit to `fees`, `ts`,
`expiry`, `chain` or the other items, and the batch `asig` covers those. An item `sig` is therefore not
transferable to another outpoint, and a revealed `sig` cannot be combined with other items without the owner's `asig`.

**Duplicates inside a batch.** If two items share a `utxo` string or an `inscription_id` string, **all**
of those items are rejected (I3). The rule is symmetric: no first-wins, because "first" would depend on array
order, and the rule is evaluated on the raw strings of all items regardless of their other validity. The seller
who signed both copies gets neither, so the mistake is visible.

### 16.8 Ordering, replay, and expiry

- **One `ts` per batch.** Item `n` is compared by §6.1 with the current record for its `inscription_id`: it
  replaces it only if `utxo` differs or the batch `ts` is strictly newer. Equal `ts` means the first applied in
  chain order wins (height, tx index, inscription index; the batch is one inscription).
- **Replay across batches.** Re-inscribing an old batch is a per-item no-op wherever a newer or equal
  record exists, and it cannot revive a cancelled item (§9). Where an item's outpoint has moved, I4 rejects it.
  A batch whose `ts` is outside the window (B5) is INVALID, so the window bounds how stale a relayed batch
  can be, as for singles.
- **Batch against single.** A single order and a batch item for the same `inscription_id` compete by the
  same rule: strictly newer `ts`, or a different `utxo`.
- **One shared expiry.** Items have no `expiry` of their own. Every accepted item inherits `header.expiry`
  (none if absent) and expires at the first block with `nTime ≥ expiry` (§9). The batch holds no expiry state:
  each item's record carries the value and expires like a single order, so a fill or cancel of one item does not
  change the others. A batch whose `expiry` is not after `nTime(B)` is INVALID (B6). A seller who wants
  different lifetimes inscribes separate batches (one per lifetime, each with 2 or more items) or single orders.
- **Re-pricing.** To lower or keep one locked output, inscribe a single order or a new batch with a
  newer `ts`. Raising it requires a new dog outpoint (spec.md §3.5). A higher `net` on the same outpoint
  is INVALID even when the batch `ts` is newer.

### 16.9 Fill and settlement

Unchanged, per item. A transaction is a fill of item `n` iff it is a fill of `R_n` under §8.2
(`input[1].prevout == utxo` and `output[1]` equals `R_n`'s template output 1). A **partial fill leaves every
other item listed**. Compliance flags, `after_cancel` and `after_expiry` are per item.

**Limitation (v1).** `SIGHASH_SINGLE|ANYONECANPAY` fixes the dog at input 1 and output 1 of the template
(§5.1). One transaction therefore fills one item, and there is no "buy all 10 in one tx". A multi-item fill
would need a different template and is not defined here (§16.14).

### 16.10 Cancel

- **Cancel-by-move** is unchanged and authoritative, per outpoint. A single transaction that spends several
  listed outpoints (other than as a fill) cancels all of them at once, so cancelling N items costs one
  transaction.
- **Advisory cancel** (§9) gains one optional key: `{"p":"dmp","v":"2","op":"cancel","list_id":"<batch id>",
  "items":[0,2,5],"asig":"…"}`.
  - `list_id` MUST be the plain batch inscription id. A `:<n>` suffix is INVALID.
  - `items`, if present, is a non-empty array of strictly ascending distinct integers, each `< len(batch.items)`.
    Absent means all items. An out-of-range or malformed `items` is INVALID.
  - It is authorized like any cancel (§9): `asig`/`asigs` by the batch's order key over `C(cancel)`.
  - It is INVALID if `list_id` is not a known valid batch. This rule is for a cancel of a batch. A cancel whose `list_id` is a single-order inscription id stays §9, and it MUST NOT contain `items`. For each selected index it applies only if the
    item's record is still the current record for that `inscription_id` (not superseded, not already cancelled,
    not moved). Otherwise that index is a no-op. A cancel that changes nothing is a no-op, not an error.
  - An applied cancel sets `cancelled` with `cancel_kind:"inscription"` per item. Cancelled items cannot be revived by
    re-inscribing the same batch (§16.8). Fills after cancel are recorded as `after_cancel`.
- An old indexer ignores a batch cancel (it does not know the batch), as it ignores the batch.

### 16.11 Limits

| limit | value | why |
|---|---|---|
| `MAX_ITEMS` | 50 | bounds work (one batch auth plus at most 50 item sig checks, m each for multisig), reorg-undo size and wallet signing |
| `MAX_BATCH_BYTES` | 32768 | the body as assembled from all reveal parts. A maximal single-key item is about 540 B, so 50 fit |

- **The 4 KB soft cap does not apply to batches.** spec.md "Size Guidelines" ("Bodies SHOULD stay under 4 KB",
  "SHOULD reject … larger than 4 KB") exists to deter spam. A conforming indexer MUST accept batch bodies up to
  `MAX_BATCH_BYTES` and MUST NOT apply the 4 KB rule to them. The spam budget is unchanged because cost still
  scales with bytes: about 1,060 B of chain data per listed dog for a single, about 400 B for a batch (§16.12).
- Multisig batches reach the byte cap first: each item carries m signatures (m = 3 gives about 590 B per item, so
  about 50 items still fit; m ≥ 5 does not).
- Over `MAX_ITEMS` or `MAX_BATCH_BYTES` the whole batch is INVALID. There is no "first 50".
- A body of 32768 B needs about 24 reveal parts at 1,390 B per part, plus one commit, which is 25 chained
  transactions. That stays within the default mempool ancestor limit of 25 (needs regtest, §16.14), so a batch can be relayed in one
  go.

### 16.12 Size and fee economics

This table compares batches with inscribed single orders. Binary asks (§20) are smaller than both: see
"Publishing many asks" in §20.3.

Model: placeholder-length strings (34-char addresses, 72 B DER signatures, 66-hex ids, 87-char `asig`).
Single order body 792 B with `fees` + `expiry` + `asig`, which matches §13's measured 800 B (a 1% model error).
Reveal overhead is 236 B per reveal part (derived from §13: 918 B reveal for a 682 B body), plus 32 B
per commit output; multi-part bodies split at 1,390 B per part (the wallet's single-reveal cap). The part
overhead for chained reveals is an estimate to confirm on regtest.

| N | singles (N × 1,060 B) | batch, shared price | batch, per-item price | batch / singles |
|---|---|---|---|---|
| 1 | 1,060 | not allowed | not allowed | n/a (a batch of one is INVALID; it would be 1,072 B, 101%) |
| 2 | 2,120 | 1,389 | 1,410 | 66% |
| 3 | 3,180 | 1,974 | 2,016 | 62% |
| 10 | 10,600 | 4,461 | 4,650 | 42% |
| 25 | 26,500 | 10,288 | 10,792 | 41% |
| 50 | 53,000 | 19,553 | 20,850 | 37–39% |

(Body bytes: N = 3: 1,438 shared or 1,480 per-item. N = 10: 3,657 or 3,846. N = 50: 16,337 or 17,366.)

- **Marginal item:** about 317 B with a shared price, about 338 B with a per-item price (a `"price":"…"`
  member costs about 21 B), against 1,060 B per single including its reveal and commit output.
- **Fixed batch cost:** about 487 B (shared header plus one 88 B `asig`) plus 268 B per reveal part (236 B reveal
  overhead, 32 B commit output). The break-even is N = 2, the smallest allowed batch. A batch of one would cost about 12 B more than a single, which is one reason it is INVALID.
- **Worst case:** every item overriding `price`, `pay_to` and `fees` is about 539 B per item, and 50 items are
  27,087 B, still about 61% of the singles' 53,000 B.
- At a relay fee near 1 DOGE/kB, 10 listings cost about 4.5 DOGE instead of about 10.6 DOGE.
- **Floor:** each outpoint needs its own signature, 72 B. Nothing in this design (or any alternative that keeps
  the order on chain) can remove that.

### 16.13 Security considerations

- **Duplicate outpoints.** Handled by I3. The seller cannot make a duplicate mean "last wins" or "first wins".
  An indexer cannot count one signature twice.
- **Outpoints the key does not own.** Header `pubkey` is only a claim. I4/I5 require that the indexer's state
  places the dog at `utxo` and that the owner hash matches the key, per item. A batch listing dogs of other people
  has all those items rejected and gets no effect. A third party cannot list a victim's dog with the victim's
  public key, because that needs the victim's `asig` and per-item `sig`.
- **Relay and mix-and-match.** Anyone can inscribe a signed batch (it is `asig`-authorized). They cannot change
  it, take items from it into another batch (the new batch needs the owner's `asig`), or reuse an item `sig` for
  another outpoint or payout (§16.7). The `ts` window (B5) and strict ordering (§16.8) bound replay.
- **`ts` and `expiry`.** `ts` is one value, checked in the window at reveal. There is one `expiry`, so no item
  can hide a longer lifetime than the one the owner signed, and a batch whose `expiry` has passed is INVALID
  (B6). As for singles, only moving the dog gives certainty (§9).
- **Partial acceptance.** The cost of per-item rejection is that a seller can get 7 of 10 items listed.
  Wallets MUST dry-run the batch against §16.6 B5, B6 and every item against I1–I5 before signing and show the result. Indexers SHOULD report the per-item reject
  reason, and venues SHOULD show unlisted items to their seller.
- **Blind signing.** `M` is about 1.4–27 KB of ASCII. A signing UI MUST display, per item, the inscription, the
  gross price, the net payout and the payout address, derived from `M`, and SHOULD show a digest of `M`.
- **Resource use.** Bounded by §16.11. Auth is checked first (B4). Per item the state checks precede the
  signature check, so an item for a dog that is not there costs no signature verification.
- **Mass cancel.** Cancel-by-move over N outpoints is one transaction (§16.10), and the advisory batch cancel is one
  inscription. A seller can pull a whole batch quickly, and the advisory cancel remains advisory.
- **Parser divergence.** The detection rule is defined on the parsed top-level keys. §4.2 (duplicate keys) already makes `items` and
  `inscription_id` unambiguous across parsers.

### 16.14 Open questions

**Needs regtest** (cannot be settled by reading the spec):

1. **Wallet signing.** N PSBT-style signatures plus one message of up to 27 KB. Can wallets present one prompt? What
   do browser wallets' `signMessage` limits allow?
2. **Multi-part parser.** Do the historical envelope parsers (indexers and wallets) handle a body of about 24 chained
   parts? Does every historical indexer reassemble multi-part bodies (a batch above 1,390 B is invisible on one that does
   not)? Confirm the 236 B per-part overhead and the 1,390 B per-part cap.
3. **Ancestor limit.** Is the default mempool ancestor limit 25 in the node versions in use, so that a 24-part body
   plus its commit relays as one chain (§16.11)?

**Deferred (not needed for 1.0):**

4. **Which block is `B`** for a multi-part batch. This section says the block of the completing reveal, consistent with §8.1.
5. **Mixed owners.** Out of scope for v1. A later `groups` form (header per owner) can be added without changing
   what is defined here.
6. **Sweep fills** (one tx filling several items) need a template with the dog at a pinned index other than 1.
7. **Compact item form** (§16.2 C): optional later, only if the 10% to 21% saving justifies a second
   representation.
8. **Cancel selector** versus several cancels. The selector is the smallest addition that makes "cancel one of ten" a single inscription.

### 16.15 Worked examples

Every value is a placeholder: `ab…ab` key, repeated-byte `sig` strings (`30e1e1…e183`), `A…A=` for `asig`,
visibly fake addresses (valid base58 characters, invalid checksum). They validate against
`list-batch.schema.json` and do **not** verify cryptographically. The full unabbreviated bodies, the
canonical strings and digests are in [EXAMPLES/](EXAMPLES/). The wire body is compact JSON; indentation below is for display.
The same header is used by both: `chain` `dogecoin`, `pubkey` `02ab…ab`, `pay_to` `DEXAMPLEPAYADDRESS…`, `ts` 1792632460.

**(a) Three items at one shared price of 10 DOGE** (1,000,000,000 koinu), 2% market fee, shared expiry.

```json
{
  "p": "dmp", "v": "2", "op": "list", "chain": "dogecoin",
  "pubkey": "02abababababababababababababababababababababababababababababababab",
  "pay_to": "DEXAMPLEPAYADDRESSXXXXXXXXXXXXXXXX",
  "price": "1000000000",
  "fees": { "market_bps": "200", "listing_to": "DEXAMPLEMARKETADDRESSXXXXXXXXXXXXX" },
  "ts": 1792632460,
  "expiry": 1792718860,
  "items": [
    { "inscription_id": "1111…1111i0", "utxo": "aaaa…aaaa:0", "sig": "30e1e1…e183" },
    { "inscription_id": "2222…2222i0", "utxo": "bbbb…bbbb:0", "sig": "30e2e2…e283" },
    { "inscription_id": "3333…3333i0", "utxo": "cccc…cccc:1", "sig": "30e3e3…e383" }
  ],
  "asig": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
}
```

Body 1,368 B; `C(batch)` 1,270 B; `M` 1,282 B; digest = SHA256d of the signed-message framing of `M`:
`07aa4b53f28e15bc9a1d828e9f6d3dafe40565aa83a84a84473e7706962795b9` (the value an `asig` would be a
signature over; the placeholder `asig` is not one). `C(batch)` begins
`{"chain":"dogecoin","expiry":1792718860,"fees":{"listing_to":"DEXAMPLEMARKETADDRESS…","market_bps":"200"},"items":[{"inscription_id":"1111…i0","sig":"30e1e1…`
(key order `inscription_id`, `sig`, `utxo` inside items).

Fan-out: ids `<batch id>:0`, `:1`, `:2`. Every item resolves to price 1,000,000,000, market fee 20,000,000, net
980,000,000 → `DEXAMPLEPAYADDRESS…`, expiry 1792718860. For example item 0 is the single order:

```json
{ "p":"dmp","v":"2","op":"list","chain":"dogecoin",
  "pubkey":"02abab…ab","inscription_id":"1111…1111i0","utxo":"aaaa…aaaa:0",
  "price":"1000000000","pay_to":"DEXAMPLEPAYADDRESS…",
  "fees":{"market_bps":"200","listing_to":"DEXAMPLEMARKETADDRESS…"},
  "sig":"30e1e1…e183","ts":1792632460,"expiry":1792718860 }
```

**(b) Three items with per-item prices** (10, 25 and 100 DOGE), no header `price` and no `expiry`; item 1 and item 2 each override `pay_to`.

```json
{
  "p": "dmp", "v": "2", "op": "list", "chain": "dogecoin",
  "pubkey": "02abababababababababababababababababababababababababababababababab",
  "pay_to": "DEXAMPLEPAYADDRESSXXXXXXXXXXXXXXXX",
  "fees": { "market_bps": "200", "listing_to": "DEXAMPLEMARKETADDRESSXXXXXXXXXXXXX" },
  "ts": 1792632460,
  "items": [
    { "inscription_id": "1111…1111i0", "utxo": "aaaa…aaaa:0", "sig": "30e1e1…e183",
      "price": "1000000000" },
    { "inscription_id": "2222…2222i0", "utxo": "bbbb…bbbb:0", "sig": "30e2e2…e283",
      "price": "2500000000", "pay_to": "DEXAMPLEPAYADDRESSNUMBER2XXXXXXXXX" },
    { "inscription_id": "3333…3333i0", "utxo": "cccc…cccc:1", "sig": "30e3e3…e383",
      "price": "10000000000", "pay_to": "DEXAMPLEPAYADDRESSNUMBER3XXXXXXXXX" }
  ],
  "asig": "AAAA…AAAA="
}
```

Body 1,483 B; `C(batch)` 1,385 B; `M` 1,397 B; digest
`cd55017f3c11c578171446f2532b331fbd01a50c379eec0d6f2342bbd0d164c5`.

| id | price | market fee | net | `pay_to` | expiry |
|---|---|---|---|---|---|
| `<batch id>:0` | 1,000,000,000 | 20,000,000 | 980,000,000 | `DEXAMPLEPAYADDRESS…` | none |
| `<batch id>:1` | 2,500,000,000 | 50,000,000 | 2,450,000,000 | `DEXAMPLEPAYADDRESSNUMBER2…` | none |
| `<batch id>:2` | 10,000,000,000 | 200,000,000 | 9,800,000,000 | `DEXAMPLEPAYADDRESSNUMBER3…` | none |

### 16.16 Test vectors

Built, cryptographic vectors (regtest keys; not the §16.15 placeholders) are [vectors/dmp_v2_batch_vectors.json](vectors/dmp_v2_batch_vectors.json), checked by [reference/dmp_v2_batch.py](reference/dmp_v2_batch.py). A `reason` string names the check that failed. It is informative, not a wire format.

Fan-out and PSDT vectors reuse §14: an item's `sig` and PSDT are those of the equivalent resolved single order, so each batch vector can be built from an existing single-order vector plus a real `asig`.

*Valid:* shared price; per-item prices; per-item override of `price`, of `pay_to`, and of `fees` (including
`"fees":{}`); header `expiry` inherited by every item; multisig batch (`asigs`, items with `sigs`); 2 items (the minimum); 50 items;
P2SH single-key owner; one bad item (wrong owner) with the other items listed.

*Invalid (whole batch):* `items` with a top-level `inscription_id` (read as a single order); missing `asig`;
`asig` over a reordered or edited array; 1 item (a batch of one); 51 items; empty `items`; header `expiry` ≤ `nTime(B)`; `items` not an array; duplicate key inside an
item (§4.2); `ts` outside the window; body over 32768 B; top-level `utxo`/`sig`/`psdt`; reveal authorship without `asig`.

*Rejected (item only):* duplicate `utxo`, duplicate `inscription_id` (all copies rejected); no price; net below dust;
dog not at `utxo`; wrong owner; bad `sig`; reserved key in item (including `expiry` and `ts`).

*Ordering:* same-`ts` single vs batch item (first applied wins); older batch re-inscribed (no-op); newer batch for
a subset of the outpoints (those items replaced, others untouched); moved dog (I4).

*Fill and cancel:* fill of item 1 leaves 0 and 2 listed; cancel all; cancel `[1]`; cancel with index out of range
(INVALID); cancel with `:n` suffix (INVALID); consolidation spend of all outpoints cancels all; reorg of the batch block removes all its items.

## 17. Directed (buyer-bound) orders

A directed order is sold to one named buyer, with every fee enforced by consensus. The seller signs
the dog input `SIGHASH_ALL|ANYONECANPAY` (`0x81`) over the full output set, so the buyer can add inputs
but cannot add, drop or change any output. It is the §12 buyer-bound construction, made normative. It is
an RFQ or private-sale tool, not a public listing.

### 17.1 Fields and static checks

A `list` with `mode` exactly `"directed"` is a directed order. Everything in §4–§7 applies, with these
changes:

- `sig` / `sigs[i]` carry hashtype `0x81`. `0x83` on a directed order is INVALID, as are `0x02`, `0x82`
  and any other byte. Strict DER and low-S as in §4.
- `buyer` is REQUIRED: a P2PKH or P2SH address on the order's chain (§3).
- `postage` is REQUIRED: a koinu string (§4 `price` format), ≥ 100000. Wallets SHOULD set it to the
  dog output's value. It is not checked against the chain.
- If `market_bps > 0`, `fees.listing_to` is REQUIRED and `fees.listing_share_bps` MUST be `"10000"`: the
  whole market fee is one pinned output to `listing_to`. A directed fill has no settlement venue.
- Each fee output that is present (royalty > 0, listing > 0) MUST be ≥ 100000 koinu. `net ≥ 100000` as in §4.1.
- A batch list (§16) is never directed. `mode`, `buyer` and `postage` are not resolved into items.
- JSON Schema: `schemas/list-directed.schema.json`.

Example (regtest, from the vectors):

```json
{"p":"dmp","v":"2","op":"list","mode":"directed","chain":"dogecoin-regtest",
 "inscription_id":"<txid>i0","utxo":"<txid>:0","price":"1000000000",
 "pay_to":"<seller address>","buyer":"<buyer address>","postage":"100000",
 "pubkey":"<66 hex>","sig":"<DER hex>81",
 "fees":{"royalty_bps":"500","royalty_to":"<address>","market_bps":"200","listing_to":"<address>","listing_share_bps":"10000"},
 "ts":1790000000}
```

### 17.2 Pinned template

```
version   2 (int32 LE)            locktime 0
in[0]     prevout 00…00 : 0       scriptSig empty   sequence 0xfffffffe   (buyer lead coin, placeholder)
in[1]     prevout utxo            scriptSig empty   sequence 0xffffffff   (dog)
out[0]    100000 koinu → scriptPubKey(buyer)                              (lead returned to the buyer)
out[1]    postage      → scriptPubKey(buyer)                              (the dog)
out[2]    net          → scriptPubKey(pay_to)
out[3]    royalty      → scriptPubKey(royalty_to)       only if royalty > 0
out[3|4]  listing      → scriptPubKey(listing_to)       only if listing > 0 (after royalty when both)
```

`net`, `royalty` and `listing` are §4.1 with `listing_share_bps` 10000 (so `settlement` is 0).

### 17.3 Signature and PSDT

The digest is the legacy signature hash of `in[1]` with hashtype `0x81` and the §5.2 scriptCode:
`SHA256d` of version ‖ 1 input (`in[1]` with scriptCode) ‖ every output of §17.2 ‖ locktime ‖
`0x81000000`. It commits to the dog outpoint and sequence and to every output. It does not commit to any
other input, or to the dog's input index.

The canonical PSDT is §5.3 with the §17.2 transaction, `{0x03: 0x81000000}`, the partial signature(s)
ending in `0x81`, and one empty output map per output. The canonical dog scriptSig is §5.4 rule 4 with
each signature ending in `81`.

### 17.4 Fill

- A transaction is a fill of a directed order iff one of its inputs spends `utxo` and its outputs are
  exactly the §17.2 outputs (same count, order, values and scripts). Any other spend of `utxo` is a
  cancel-by-move (§9). A spend with other outputs cannot carry a valid `0x81` signature anyway.
- The sale is decided as in §8.2: by where the dog lands (§8.1), and the new owner must differ from the
  order key. With a 100000-koinu lead coin at `in[0]` and the dog at `in[1]`, the dog lands at offset 0
  of `out[1]`, the buyer's. The order cannot force that input layout, so a buyer who funds `in[0]`
  differently moves the dog elsewhere, and §8.2 records whatever happened.
- Compliance: a directed fill has `seller_paid_ok`, `royalty_ok` and `listing_fee_ok` true (consensus
  enforced them), `settlement_fee_ok` null, and `fee_split_ok` true.
- The buyer funds the pinned outputs exactly. There is no change output, so the buyer prepares coins
  first (a lead coin of exactly 100000 koinu and funding coins summing to price + postage + the miner
  fee, less the dog's own value).

### 17.5 Ordering, cancel, expiry, serving

- §6.1 newer-`ts`-wins and listing safety apply unchanged. A directed order and a public order on the
  same outpoint are compared by `net` like any two orders.
- Cancel and expiry are §9. Cancel-by-move is the only certain cancel.
- §7 authorization is still REQUIRED. The `0x81` signature binds the fee outputs, but supersession and
  cancels are not covered by it.
- Venues MUST NOT offer a directed order to anyone but `buyer`. Public buy builders that add change or
  venue outputs cannot fill it. dogex `POST /api/dmp/buy/prepare` returns 409 for directed orders, and
  `GET /api/dmp/psdt/{id}` reports `mode` and `buyer`.

### 17.6 Compatibility

Before §17, `mode` was an ignored unknown field and a `0x81` signature was INVALID. So no order that
was valid before changes outcome, with one theoretical exception: an order inscribed with
`"mode":"directed"` and a `0x83` signature was valid and is now INVALID. ÐMP has not launched and no such
order is known. An indexer operator can check by searching stored orders for `"mode":"directed"` before
upgrading.

## 18. Compact OP_RETURN carrier (`0xD2`)

New compact ÐMP data carried in an OP_RETURN uses one binary protocol code byte, not a text marker.
`0xD2` is allocated to ÐMP in the protocol-code registry ([jonheaven/protocol-codes](https://github.com/jonheaven/protocol-codes)) (`0xD0` Ðunes, `0xD1` Ðalkanes,
`0xD2` ÐMP). This section defines the framing. §20 defines the kinds.

### 18.1 Framing (strict)

The scriptPubKey is `OP_RETURN` followed by exactly one push, and nothing after it:

```
6a  <push>  d2 <vk> <payload>         data = d2 ‖ vk ‖ payload, 3 ≤ len(data) ≤ 80
```

`<push>` is the minimal push for `len(data)`: one length byte if ≤ 75, else `4c <len>` (`OP_PUSHDATA1`).
`vk` holds the version in its high nibble and the kind in its low nibble. The 80-byte maximum is
`6a 4c 50 <80 bytes>`, an 83-byte script, which is Dogecoin Core's standard OP_RETURN limit
(`MAX_OP_RETURN_RELAY`). A single push is used because the five bytes of separate code and version
pushes are what a 64-byte signature cannot spare (§20).

- **Candidate.** An output is a `0xD2` candidate iff its scriptPubKey is `OP_RETURN` followed by a push
  whose first data byte is `0xD2`. Every other output, including `dmp2` tags, JSON OP_RETURNs, DogeTag
  Offers, Ðunes (`0xD0`) and Ðalkanes (`0xD1`), is untouched by this section.
- **Void.** A candidate that does not match the framing byte for byte is void for ÐMP: a non-minimal
  push, `len(data)` below 3 or above 80, a second push or any opcode after the push, a truncated push,
  or a payload whose length is not the fixed length of its kind. A void candidate never makes a
  transaction invalid. It is still a Dogetag (§8.5), unless its only push is truncated: then there is no
  data to read.
- **Version.** Version 1 is defined. A well-formed candidate with another version is ignored.
  Unknown kinds are ignored.
- **One per transaction.** Only the first OP_RETURN output of a transaction is read (§8.3).
- **Amounts** inside any kind are unsigned little-endian integers. Sums and products are computed exactly
  (§4.1); a result out of range makes that carrier void.

An earlier draft of this section used three pushes (`6a 01 d2 01 <ver> <n> <payload ≤ 75>`). It defined
no kinds and nothing was carried in it. Under this framing such a script is void.

dogex: `dmp_v2::parse_carrier` and `op_return_kind` `"dmp-d2"` (informative).

### 18.2 Scope

These strict rules apply only to `0xD2` carriers. They do not apply to, and do not change, any existing
marker-based protocol (`dmp2`, DogeTag Offers `Ð:𝕏`/`Ð:X`, Ðialog, Ðignal, ÐSig, ÐPulse and the
others listed in the protocol-code registry ([jonheaven/protocol-codes](https://github.com/jonheaven/protocol-codes))), whose migration, if any, is a separate decision.
No new text (`Ð:`) markers are added by ÐMP.

Vectors: `carrier[]`.

## 19. Order-book state digest

Two indexers can compare their open order books with one hash per block.

After block `B` (height `h`, hash `H`, lowercase hex as displayed) is applied, including expiries, take
every compact-order listing record with status `listed`. For each, form one line:

```
<listed_inscription_id> TAB <list_inscription_id> TAB <utxo> TAB <price> TAB <net> TAB <mode> LF
```

`price` and `net` are decimal koinu; `mode` is `public` or `directed`; `list_inscription_id` is the
inscription that created the order (a batch item uses `<batch id>:<n>`). Sort the lines by their UTF-8
bytes. Then

```
book_digest = SHA256( "dmp-book-v1" LF  h LF  H LF  <line count> LF  <sorted lines> )
```

with `h` and the count in decimal. Two indexers at the same block with the same digest hold the same
open book. The digest is informative: it is not a validity rule, and an indexer that does not publish it
is still conformant. Indexers MAY publish it next to the federation fingerprint. Vectors: `book_digest[]`.

## 20. Binary orders (`0xD2` kinds 1, 2 and 3)

A binary order is a whole ÐMP order in one standard OP_RETURN: 80 bytes, one transaction, no
inscription. It carries only what the spending signature covers, plus a short pointer to the dog.
Everything else comes from the chain:

- the seller key is recovered from the signature;
- the payout script is the dog's own script;
- the time is the carrier's block.

Nothing is left unsigned, so a binary order needs no §7 authorization. Whoever publishes it can only
publish exactly what was signed.

Binary orders are the default carrier for P2PKH dogs. JSON compact orders remain for what binary
orders cannot express: P2SH and multisig dogs, payout to another address, declared fees, directed
orders and batches.

### 20.1 Activation

A carrier counts only in a block at height ≥ **6,500,600** on mainnet, and at any height on testnet and
regtest. Earlier `0xD2` outputs are ignored. Auction terms (kind 3, §20.8) count from mainnet block
**6,509,200**; a kind-3 carrier in an earlier block is ignored.

### 20.2 Common encoding

- **Dog reference.** `ref6 ‖ vout`. `ref6` is the first 6 bytes of the dog outpoint's txid in
  serialized byte order, as the txid appears in an input's prevout. That is the *last* 6 bytes of the
  displayed hex, reversed. `vout` is one byte, so a dog at an output above 255 must move before it
  can use a binary order.
- **Resolution.** The candidates are the outpoints, created in a block before the carrier's, that hold
  at least one inscription (§8.1) when the carrier's transaction is processed, and whose txid starts
  with `ref6` and whose index is `vout`. The order applies to the candidate whose signature verifies.
  Only one can verify, because the signature commits to the full outpoint. With no candidate, or none
  verifying, the order is void.
  A prefix collision costs a verifier one extra check and gives an attacker nothing.
- **Amounts.** `u32` little endian, in units of 100,000 koinu (0.001 DOGE, the hard dust limit). Zero is
  void. The maximum is about 4.29 million DOGE.
- **Signature.** 64 bytes `r ‖ s`, each 32 bytes big endian, `0 < r, s < n`, `s ≤ n/2` (low-S).
  Strict DER is a function of `(r, s)`, so every implementation rebuilds the same DER signature.
- **Key recovery.** For recovery ids 0 and 1 (and 2 and 3 if `r + n < p`), recover `Q` from `(r, s)` and
  the digest. Serialize it compressed. The key is valid iff `P2PKH(hash160(Q))` is the script being
  spent. Dogs on uncompressed-key outputs cannot use binary orders.

### 20.3 Ask (`vk` = `0x11`)

Payload, 78 bytes:

| off | size | field |
|---|---|---|
| 0 | 6 | `ref6`: the dog outpoint's txid prefix |
| 6 | 1 | `vout` |
| 7 | 1 | `slot` `k`, 1..255 (0 is void) |
| 8 | 4 | `net` (amount units) |
| 12 | 2 | `lock`, u16 LE. 0 means no locktime |
| 14 | 64 | seller `r ‖ s` |

**Locktime.** When `lock > 0`, `L` is the unique block height with `L ≡ lock (mod 65536)` and
`B ≤ L < B + 65536` with `B = max(0, H_c − 32768)`, where `H_c` is the carrier's block height. When `lock = 0`, `L = 0`.
A wallet that wants `L ≡ 0 (mod 65536)` uses `L + 1`.

**One coin, everything on it.** An order sells the whole outpoint, so every inscription on it goes to the buyer.
The order carries one name only. A wallet or venue SHOULD show every other inscription on the outpoint before
the seller signs and before the buyer pays. An indexer that cannot trace a koinu far enough to know which
inscription is the oldest SHOULD say so, and not present a newer one as certain.

**Equivalent compact order.** A valid ask *is* the compact order with these fields, and §5–§10 and
§19 apply to it unchanged:

- `inscription_id`: the inscription at the lowest offset on the outpoint. When several sit at that
  offset (one was inscribed on a koinu that already held another), the **oldest** of them: the one whose
  inscription was completed first, in chain order. A later inscription never changes what an earlier one
  is called;
- `utxo`: the resolved outpoint;
- `price` = `net × 100000`, and no `fees`;
- `pay_to`: the dog's address;
- `pubkey`: the recovered key;
- `sig`: DER(`r, s`) ‖ `83`;
- `slot` = `k`, `locktime` = `L`;
- `ts`: the carrier block's `nTime`;
- no `expiry`.

The signature is §5.2 over the §5.1 template with slot `k` and locktime `L`.

**Validation.** §6 steps 1–4 and 9 apply, with these exceptions:

- Authorization (§7), the `ts` window (step 6) and newer-`ts`-wins (§6.1) do not apply. Chain order
  is the order, and listing safety (§6.1) still applies.
- An ask whose signature is already the current one for that outpoint is a no-op.

**Timed asks.** An ask with `L > H_c` is *pending*. It is checked and applied, as if it had just
arrived, at the start of block `L`, if the dog is still at its outpoint. Several asks due at the same
height are applied in carrier chain order. From then on the book shows it, and consensus lets a fill
be mined from block `L + 1`. Several asks pending on one outpoint, with `net` falling as `L` rises,
form a **trustless Dutch auction**. The seller publishes the whole ladder at once, and no step can
fill early.

**Steps open to everyone at once (informative).** A step is public from its block, so a bot watching
the chain can fill a cheap step in block `L + 1`, before any person sees it. That is the Dutch auction
working as signed: a seller should only sign steps they are happy to sell at. Every indexer shows a
step from block `L`, never earlier, so all books show the same price at every height.

**Publishing many asks (informative).** Each ask needs its own carrier transaction, because only the
first OP_RETURN of a transaction is read. Nodes refuse more than 25 unconfirmed transactions in one
ancestor/descendant package. There are two ways to pay for a set:

- **Chain (cheapest).** Each carrier spends the change of the one before it: one input, the carrier and
  the change, 284 bytes, so 0.00284 Ð at 0.01 Ð/kB. Keep the change at 0.01 Ð or more, or Core's dust
  charge applies. One coin should feed at most 24 carriers (one spare for an unconfirmed coin). A
  refused carrier holds back the ones after it.
- **Fan-out.** One funding transaction makes an output per carrier, for at most 23 carriers. Each output
  must be 0.01 Ð or more to avoid the dust charge, and the carrier spends all of it, so every order costs
  about 0.01 Ð. The carriers do not depend on each other.

Larger sets use separate coins, or wait a block. For 100 asks at 0.01 Ð/kB, chains cost about 0.28 Ð
(28 kB) and fan-out about 1.04 Ð (29 kB). Two batches of 50 (§16) cost about 0.43 Ð (41 kB).

**Fill.** §8.2 with `k` in place of 1: `input[k].prevout == utxo` and `output[k]` is the signed
output.

**Sweeps.** Orders at different slots can be filled in one transaction. The buyer puts its own coins
at the free inputs, and places the outputs so that each dog lands with the buyer (§8.1). Wallets
SHOULD use slot 1 unless they sweep-list on purpose. A slot-`k` fill needs `k` buyer inputs before the
dog.

**Cancel.** Cancel-by-move only (§9). A binary order has no `list_id` for a cancel inscription.

### 20.4 Bid (`vk` = `0x12`)

A binary bid is a buyer's signed offer for one dog. The seller accepts it by adding one signature.

Payload, 78 bytes:

| off | size | field |
|---|---|---|
| 0 | 6 | `ref6`: the dog outpoint's txid prefix |
| 6 | 1 | `vout` |
| 7 | 4 | `price` (amount units) |
| 11 | 1 | `flags`. Bit 0 = pays the registry royalty. Other bits MUST be 0 |
| 12 | 2 | reserved, MUST be 0 |
| 14 | 64 | buyer `r ‖ s` |

**Bid coin.** The carrier's input 0 MUST spend an output with index > 0 of some transaction `A`. The bid
coin is `A:0`, which MUST be P2PKH. (The coin cannot be an output of the carrier itself: the bid
signature would then commit to its own carrier's txid.) A buyer funds `A` with the coin, worth the
price plus the miner fee, and a small output that pays for the carrier.

**Canonical fill.**

```
version   2 (int32 LE)            locktime 0
in[0]     dog outpoint            sequence 0xffffffff    seller signs SIGHASH_ALL (0x01) to accept
in[1]     bid coin A:0            sequence 0xffffffff    buyer: DER(r,s) ‖ 01, SIGHASH_ALL
out[0]    value(dog outpoint)  → scriptPubKey(bid coin)          the dog goes to the buyer
out[1]    price − royalty      → scriptPubKey(dog outpoint)      the seller is paid
out[2]    royalty              → royalty_address                 only if flags bit 0
miner fee = value(bid coin) − price
```

The buyer's signature is the legacy `SIGHASH_ALL` digest of `in[1]`, with the coin's P2PKH script as
scriptCode. It commits to the dog outpoint and to every output. Because sat flow is deterministic
(§8.1), the dog lands at `out[0]` at its own offset, and every inscription on the outpoint moves with
it. The seller's script can be anything the seller can sign for, including P2SH and multisig.

**Royalty (flags bit 0).** The terms are `royalty_address` and `royalty_bps` of the dog's primary
collection in the collection registry ([collection-registry.md](collection-registry.md)), and only
for a `verified` tier. `royalty = floor(price × royalty_bps / 10000)`. Bid-side royalties are therefore
**enforced by consensus**. If the terms change, the bid's signature no longer verifies: the bid is
void and never pays a stale address.

**Liveness (serving rule).** A bid is *live* at tip `T` iff all of these hold:

- its carrier is confirmed;
- the dog outpoint and the bid coin are both unspent at `T`;
- `value(bid coin) ≥ price`;
- `price − royalty ≥ 100000`, and `royalty` is 0 or ≥ 100000;
- the signature verifies (§20.2 recovery against the coin's script) for the canonical fill built with
  the terms current at `T`.

Venues MUST NOT show a bid that is not live. Indexers MAY store any well-framed bid. Bids are not
part of the §19 book digest.

**Sale.** A confirmed transaction that spends both the dog outpoint and the coin of a bid recorded
against that outpoint is a **bid sale** if the dog lands (§8.1) on a script other than the seller's.
Consensus has already checked both signatures. The sale is `settle_pending` for 6 confirmations, as
in §8.2. Any other spend of the dog outpoint ends every bid on it.

**What a bid enables.**

- "Accept best offer" settles with one seller signature.
- An English auction is the highest live bid at close. A bidder can withdraw by spending the coin.
  Auction terms (§20.8) let every indexer agree on the reserve, the end block and the leading bid.
- One coin can back bids on many dogs. The first acceptance spends the coin and ends the rest, which
  gives trait and floor bids without custody.
- A single-signature bid on "any dog of collection C" is **not** possible. Consensus cannot see which
  sats carry an inscription, so a seller could fill such a bid with plain coins. A floor offer on a
  collection is one bid per dog, all backed by one coin (see "Floor offers" below).

**Recognised bid fills.** From mainnet block **6,501,000** (any height on testnet and regtest), a
confirmed transaction `T` is a **bid sale** of the inscriptions on outpoint `D`, whether or not a
carrier for the bid was ever seen, iff all of these hold:

- `T` has version 2, locktime 0, exactly two inputs, both with sequence `0xffffffff`, and two or three
  outputs;
- `in[0]` spends `D`, and `D` holds at least one inscription (§8.1) when `T` is processed;
- `in[1]` is a P2PKH spend (`<sig> <pubkey>`, nothing else) whose signature's hashtype byte is `0x01`
  (`SIGHASH_ALL`). Call its key hash the buyer `b`;
- `out[0]` is P2PKH to `b`, and `out[1]` pays the script of `D`, which is not P2PKH to `b`;
- every inscription on `D` lands on `out[0]` (§8.1);
- when `T` has three outputs, `out[2]` is the royalty a royalty-flagged bid signs (above): when `T` is
  processed, the primary collection of the inscription on `D` is `verified` in the registry with a
  `royalty_address` and `royalty_bps` > 0, `out[2]` pays the script of `royalty_address`, and, with
  `P = value(out[1]) + value(out[2])`, `value(out[2]) = floor(P × royalty_bps / 10000)` and both
  `value(out[1])` and `value(out[2])` are at least the dust limit.

The seller is the script of `D`, the buyer is `b`, the price is `value(out[1]) + value(out[2])` (the
second term only when `out[2]` exists), and `value(out[2])` is recorded as the royalty paid. A third output
that is not that royalty is not a bid sale: no valid bid signs it, and it would let a buyer count a
payment to themselves as price. This is the §20.4 canonical fill read from the transaction (and, for a
royalty, the registry state, which is chain data), so every indexer records the same sale without the
carrier. Consensus has already checked both signatures. A fill whose carrier
was also seen is one sale, not two: the carrier's record and the recognised fill share the settlement
txid. Before the activation height, only fills of bids with a seen carrier count.

**Floor offers (informative).** To offer on a whole collection, a wallet signs one bid per dog, all
naming the same coin, and shares them as bid links (§20.5), or publishes some or all of them as
carriers. The first owner to accept spends the coin, which ends every other bid on it. Publishing costs
about 0.01 Ð per dog, so wallets publish the dogs that matter on chain and share the rest as links.
Recognised fills make a sale from a link count like any other.

### 20.5 Share links (informative)

The 80 data bytes (`d2 ‖ vk ‖ payload`) are the order wherever they travel. A share link is
`https://<venue>/o/<base64url(data), no padding>`, whose token is 107 characters. Any wallet can verify an
ask from a link against the chain and fill it (§20.3), with no venue in the path. A sale of an ask that
was never published on chain is an ordinary transfer to indexers.

Auction terms (kind 3, §20.8) have no link form: they count only as a carrier.

A **bid link** carries the coin too, because without a carrier the coin rule has nothing to point at:
the token encodes the 80 data bytes followed by the coin's txid (32 bytes, serialized order) and vout
(4 bytes, little endian), 116 bytes in all (155 characters). The bid is valid iff its signature verifies
for the canonical fill (§20.4) with that coin, and it is live under the same serving rule. Its sale
counts through recognised bid fills (§20.4).

### 20.6 Security notes

- **Bearer.** Any ask or bid signature is fillable by whoever holds it until the outpoint (or coin) is
  spent. Publishing it adds no power. Wallets MUST say so. Only moving the dog (or spending the coin)
  is certain.
- **Replay.** Re-publishing an old ask is harmless. Listing safety rejects one whose `net` is higher
  than a still-fillable signature, and a lower one is the seller's own fillable order.
- **Forgery.** Recovery yields the key a signature verifies under. A key equal to the owner's means the
  owner signed.
- **Slot and time.** Both are in the digest: the slot through the signed output count, and the time
  through `nLockTime` with a non-final dog sequence. Nobody can move an ask to another slot or fill a
  timed step early.
- **Spam.** A junk carrier costs its sender a transaction fee. It costs a verifier one prefix lookup
  and at most four key recoveries.
- **Reorgs.** Carriers, pending asks and bid sales are reverted with their block (§10). A dog outpoint
  that reorgs to another txid no longer matches the signature, and the order is void.

Vectors: `vectors/dmp_binary_vectors.json`. Reference: `reference/dmp_binary.py`.

### 20.7 Design rationale (informative)

Each choice below is weighed against the alternatives that were considered. The goal is fixed: a
Doginal order that every indexer reads the same way, that no venue can hide or hold, and that costs
about as much as an ordinary payment.

**What goes on chain**

| Decision | Chosen | Alternatives | Why |
| --- | --- | --- | --- |
| Publish at all | Optional. The same 80 bytes work off chain as a share link (§20.5); publishing costs one ordinary transaction fee | Off chain only: a venue database, Nostr relays, links | A signature is already fillable off chain, so off chain is not less valid. The problem off chain cannot solve is discovery. A venue database is seen only by that venue, and it can delist, reorder or lose orders. A relay network needs spam filters, and a filter is a gatekeeper. The fee is the spam filter that needs no gatekeeper. Publishing also gives every indexer the same order of events (which signature came first, for listing safety) and keeps the order alive if the venue that made it shuts down. At about 0.01 Ð, it costs far less than a percentage fee on a typical sale |
| Carrier | One standard OP_RETURN, 80 data bytes | Inscription (JSON compact order, §4); inscribed PSDT (draft lists); venue database; Nostr relays | 80 bytes is the most Dogecoin Core relays and miners accept by default, so any node carries it. It is one ordinary transaction: no commit and reveal, and no postage output to guard. An OP_RETURN output is never added to the UTXO set. A database or relay can drop or reorder orders and is not shared by default; the chain is shared by every indexer. The inscribed compact order stays for what does not fit (fees, batches, directed orders) |
| Payload | The seller's signature and the order terms | The whole PSDT (~400–1000 bytes) | Everything else in a listing PSDT is either fixed by §5.1 or already on chain (the dog outpoint, its value and owner script, the parent tx). Only the signature is new information. So the order is the signature, and every indexer rebuilds the same PSDT byte for byte |
| Order key | Recovered from `r ‖ s` (§20.2) | A 33-byte pubkey in the payload | The dog's P2PKH owner hash is already on chain. Recovery tries at most four ids and keeps the key whose `hash160` is the owner. Saves 33 bytes, and a key that is not the owner's cannot verify |
| Signature form | 64-byte `r ‖ s`, low-S | DER (70–72 bytes) plus hashtype | DER is a function of `(r, s)`, so storing it again is waste. Fixed width keeps the layout fixed. Low-S is what relay policy accepts and removes the one malleable form. The hashtype is fixed by the kind, so it is not stored |
| Dog reference | 6-byte txid prefix + vout | Full 36-byte outpoint; (height, tx position, vout) | The full outpoint does not fit with a signature in 80 bytes. Block positions need raw-block access and are not what wallets know. A prefix can collide, but resolution keeps only the candidate whose owner's key the signature recovers to, so a collision can void an order but never redirect one. 48 bits among inscribed outpoints makes that negligible |
| Amounts | u32 in units of 100000 koinu (0.001 Ð) | u64 koinu | 0.001 Ð is Dogecoin's hard dust limit, the smallest output anyone can be paid. A u32 of those reaches 4,294,967.295 Ð per order. Saves 4 bytes |
| Version and kind | One byte: version nibble ‖ kind nibble | Separate bytes | Leaves 15 future versions and kinds. Indexers skip unknown versions, so new kinds never break old indexers |
| Framing | `6a <minimal push> d2 ‖ vk ‖ payload` only | Several pushes; any push opcode | One valid encoding means one way to parse it. A non-minimal push, extra bytes or a wrong length is void, so two indexers cannot disagree about a carrier |

**Asks**

| Decision | Chosen | Alternatives | Why |
| --- | --- | --- | --- |
| Sighash | `SIGHASH_SINGLE\|ANYONECANPAY` (`0x83`) | `SIGHASH_ALL`; `SINGLE` without `ANYONECANPAY` | The seller commits only to the dog input and their own payout. The buyer adds any funding inputs and outputs, so any wallet and any venue can fill. `ALL` would need the buyer's inputs before the seller signs. Without `ANYONECANPAY`, every other input would be fixed. This is the same listing primitive Ordinals and Doginals PSBT markets already use |
| Slot | Byte `k` (default 1), dog at `in[k]`, payout at `out[k]` | Dog always at input 0 | `SINGLE` binds output `k` to input `k`. With the dog at input 0, its first sat would flow into output 0, which is the seller's own payout, and the dog would go back to the seller. A buyer input ahead of the dog pays the seller's output, so the dog lands on a buyer output. Distinct slots also let one transaction sweep several asks. Two draft listings on mainnet signed the dog at input 0 and can never deliver it (IMPLEMENTERS.md, "Draft lists on mainnet"), so slot 0 is void |
| Timed asks | 16-bit `lock` decoding to `nLockTime` within ±32768 blocks of the carrier | Full u32 locktime; a wall-clock expiry | `nLockTime` with a non-final dog sequence is enforced by consensus, so a later, cheaper step of a Dutch auction cannot be mined early, even though its signature is public. 16 bits cover about 22 days each way at one block a minute, which is enough to publish a ladder. A wall-clock expiry cannot be enforced on a signature someone already holds |
| Fees on asks | None in the ask; `pay_to` is the dog's own address | Royalty and venue fields in the payload | Fees do not fit in 80 bytes and are not needed for a valid sale. `ANYONECANPAY` lets the filling venue charge the buyer with its own extra output. Sellers who want royalty terms recorded use the inscribed order (§4), and bids can carry the registry royalty (§20.4) |
| Authorization and time | The signature alone; chain order instead of `ts` | `asig`, a `ts` window, newer-`ts` rule (§7) | An inscribed order's JSON could be replayed or written by someone else, so it needs `asig` and `ts`. A binary ask contains nothing but signed or chain-derived bytes, so anyone may publish it. That is what lets a share link be published by anyone |
| Cancel | Move the dog | A cancel message | A signature is bearer: whoever kept a copy can still fill it. Only spending the outpoint makes it unfillable everywhere at once. A cancel message would claim a guarantee it cannot give |

**Bids**

| Decision | Chosen | Alternatives | Why |
| --- | --- | --- | --- |
| Funds | A coin at the bidder's own address | Escrow at a venue; a venue-held pre-signed PSDT | Nobody but the bidder can move the coin until the owner accepts. No escrow means no custodian to trust. A venue-held PSDT is invisible to other venues |
| Signature | Bidder signs `SIGHASH_ALL` over the canonical fill (§20.4) | `SINGLE\|ANYONECANPAY` from the bidder | The fill is fully determined: dog to the bidder, price to the owner, royalty to the registry. Signing all of it means the owner's one signature completes the sale and nothing can be redirected |
| Coin reference | Output 0 of the tx the carrier's input 0 spends, which must not be output 0 | An outpoint in the payload | Costs zero payload bytes and cannot point at someone else's coin. The carrier spending output 0 itself would destroy the coin, so that case is void |
| Royalty | A flag; terms read from the verified registry when the bid is served | Address and rate in the payload | Do not fit, and would go stale. If the creator changes terms, the bidder's signature no longer matches the fill, so the bid stops being live instead of paying an amount the bidder never signed |
| Liveness | Checked when serving (coins unspent, signature against current terms) | Stored as index state | Depends on two outputs and the registry, any of which can change. The chain enforces the rest: an accepted bid is just a valid transaction |
| Collection-wide bids | Not supported | One signature for "any dog in collection X" | Dogecoin script cannot see which sats an input carries, so no single signature can name "any member". Collection offers stay signed promises (spec.md) |

**Rollout**

| Decision | Chosen | Alternatives | Why |
| --- | --- | --- | --- |
| Activation | Mainnet block 6,500,600; testnet and regtest from 0 | Live as soon as an indexer ships | Every indexer starts counting at the same block, so all order books match from the first carrier |
| Share links | The same 80 bytes, base64url (§20.5) | A venue URL or ID | The link is the order. Any wallet can check it and anyone can publish it on chain, so a link posted anywhere is not tied to the site that made it |

### 20.8 Auction terms (`vk` = `0x13`)

An auction is a dog, its bids (§20.4), and one public promise from the owner: the reserve, the block the
bidding ends, the smallest raise, and how long a late bid extends the end. Kind 3 carries that promise in
21 data bytes. It moves no coin and is not an order. It lets every indexer compute the same leading bid
and the same winner from the chain alone. Settlement is still the §20.4 canonical bid fill: the owner
signs the winning bid, and that one transaction pays the seller and the royalty and moves the dog.

Payload, 19 bytes:

| off | size | field |
|---|---|---|
| 0 | 6 | `ref6`: the dog outpoint's txid prefix (§20.2) |
| 6 | 1 | `vout` |
| 7 | 4 | `reserve` (amount units). 0 means no reserve |
| 11 | 2 | `span`, u16 LE: bidding ends at block `E = H_c + span`. 0 is void |
| 13 | 2 | `raise_bps`, u16 LE: the smallest raise as a share of the leading bid, in basis points, at most 10000 |
| 15 | 2 | `raise_min`, u16 LE: the smallest raise in amount units (0.001 Ð), so at most 65.535 Ð |
| 17 | 1 | `extend`: anti-snipe blocks, 0..255. 0 means none |
| 18 | 1 | `flags`. Bit 0 = the owner may accept before the end. Other bits MUST be 0 |

`H_c` is the carrier's block height. At one block a minute a `span` of 1440 is about a day, and the
largest, 65535, about 45 days.

**Authorization.** The terms carry no signature of their own. The owner authorizes them by signing the
carrier. The *sender* is proven from input 0, the same rule the stack uses for token and registry
operations:

- input 0's scriptSig is exactly two pushes, `<sig> <pubkey>`, with no witness;
- the signature's hashtype byte is `0x01` (`SIGHASH_ALL`), so the signer committed to the `OP_RETURN`
  and no relayer can swap it;
- the key owns the spent output: when the indexer has the previous output, its script MUST be exactly
  `P2PKH(hash160(pubkey))`; otherwise the signature MUST verify for the legacy digest of input 0 with
  that P2PKH script as scriptCode. (A copied public key beside a script that needs no signature proves
  nothing, so a bare pubkey push never counts.)

The sender is `hash160(pubkey)`. No input of the carrier may spend the dog outpoint itself (that would
move the dog, §9). Like asks, auction terms are for dogs on P2PKH outputs.

The owner therefore needs a plain coin at the dog's address. A wallet that keeps the dog alone at an
address sends a small coin there first.

**Resolution.** The candidates are the §20.2 candidates for `ref6 ‖ vout` whose scriptPubKey is
`P2PKH(sender)`. With exactly one, the terms apply to it. With none, or more than one, the terms are
void. (Two dogs at one address with the same 48-bit prefix and vout do not happen by accident, and the
owner can move one.)

**Kind 3 has no link form.** Its authority comes from the carrier's input, and its clock is the
carrier's block, so terms count only as a confirmed carrier. A venue MAY show unconfirmed terms as
pending.

**One auction per outpoint.** The first valid terms in chain order open the auction. Later terms for the
same outpoint are ignored. Any spend of the dog outpoint ends the auction at once, whatever spends it.
To change the terms or run the auction again, the owner moves the dog (a self-send) and publishes new
terms for the new outpoint.

**Bids in the auction.** Process kind-2 carriers (§20.4) in chain order. A bid *counts* for the auction
when all of these hold:

- its carrier comes after the terms carrier in chain order, in a block at height `h ≤ E` (the end as it
  stands when that bid is reached, after earlier extensions);
- it resolves to the auction's outpoint;
- `price ≥ max(reserve, 1 unit)`;
- it is *well funded*: `value(coin) ≥ price`, the coin is P2PKH, and the buyer's signature verifies for
  the canonical fill (§20.4) built with the registry terms current at height `h`.

None of these depends on whether a coin has been spent since, so every indexer counts the same bids from
the chain alone, during a reindex as at the tip. A bid that does not count is still an ordinary §20.4
bid: the owner may accept it, and the sale is labelled below.

**Anti-snipe.** Let `top` be the highest price among bids counted before this one. A counted bid in
block `h` *extends* when `extend > 0`, `h > E − extend`, and either there is no `top` or
`price ≥ top + raise`, where in amount units `raise = max(ceil(top × raise_bps / 10000), raise_min, 1)`.
Then the end becomes `E = h + extend`. A small raise still counts and can still win; it just does not move
the end. Each extension needs a bigger, well-funded bid, so a bidding war ends when one side stops. There
is no cap. `raise_bps` and `raise_min` therefore gate only extensions; venues SHOULD also show
`top + raise` as the suggested next bid.

**Close and winner.** The auction is *closed* after block `E` is processed. The *winner* at tip `T` is the
highest-priced counted bid that is live at `T` (§20.4 serving rule); on equal prices the earlier carrier
wins. A bidder withdraws by spending their coin, and the next counted bid that is still live becomes the
winner. With no live counted bid the auction ended without a sale.

**Griefing (informative).** A bidder can post a bid, extend the end, and then withdraw. Every such step
needs a bigger well-funded bid and two small transaction fees, and the withdrawn bid can never win, so
the cost grows with each step while the auction itself is unharmed.

**Outcome label (informative).** The chain decides every sale. Indexers only label how the auction ended,
when the dog outpoint is spent:

| label | when |
|---|---|
| `won` | a bid sale (§20.4) of a counted bid in a block after `E`, with no higher-priced counted bid still live |
| `early` | a bid sale of a counted bid in a block at or before `E`, with flag bit 0 set |
| `early_unflagged` | the same without flag bit 0. The owner broke their own terms; the sale stands |
| `not_leading` | a bid sale of any other bid, including a bid link (§20.5) that never counted |
| `bought` | a fill of an ask (§20.3): a buy-now price the owner listed alongside the auction |
| `withdrawn` | any other spend of the dog outpoint |

A sale labelled `early_unflagged` or `not_leading` is valid. The label tells buyers and venues the owner
did not keep the terms; it never reverses a sale.

**Not in the book digest.** Auction state is derived from carriers, coin spends and the registry, like bid
liveness, and is not part of §19.

**Reorgs.** Terms, counted bids and extensions are reverted with their block (§10).

**Fee math (Gas Rule).** Every transaction in the flow must pay
`ceil(bytes × 0.01 Ð/kB) + 0.01 Ð × (spendable outputs below 0.01 Ð)`, and no output below 0.001 Ð.

| transaction | typical shape | bytes | floor fee | dust add-on |
|---|---|---:|---:|---|
| terms carrier | 1 P2PKH input at the dog's address; `OP_RETURN` (23-byte script); change | ~224 | 0.00224 Ð | +0.01 Ð if the change is below 0.01 Ð. Below 0.001 Ð, drop the change into the fee |
| bid coin tx `A` | 1–2 inputs; coin `A:0`; carrier funding `A:1`; change | ~260 | 0.0026 Ð | +0.01 Ð for each of `A:1` and change below 0.01 Ð. Funding `A:1` with ≥ 0.01 Ð avoids it |
| bid carrier | spends `A:1`; `OP_RETURN` (83-byte script); change | ~250–284 | 0.0025–0.0028 Ð | the change, if any, as above. Spending `A:1` whole as the fee is simplest |
| canonical fill | dog + coin in; dog, seller, royalty out | ~374–408 | 0.0038–0.0041 Ð | **+0.01 Ð for `out[0]` when the dog's postage is below 0.01 Ð** (a 0.001 Ð dog always is), and per royalty or seller output below 0.01 Ð |

The fill's fee is `value(coin) − price`, fixed when the bidder makes the coin. A wallet MUST size the
coin so the fill meets the floor above, or the winning bid is a transaction no Core node relays. For a
dog with 0.001 Ð postage and outputs above 0.01 Ð, a coin of `price + 0.015 Ð` is enough. Raising a bid
needs a new coin at the new price: one `A` and one carrier, about 0.015 Ð in all with `A:1` at 0.0125 Ð.

Vectors: `auctions[]` (terms) and `auction_book[]` (counting, standing, anti-snipe) in
`vectors/dmp_binary_vectors.json`.

### 20.9 Order relays (informative)

Orders do not need the chain to travel. An ask or bid link (§20.5) is valid wherever it is, so any server
may pass them on. A *relay* is such a server, and relays can pass orders to each other, peer to peer.
Nothing a relay does changes validity, and no relay is trusted:

- **Every order checks itself.** A relay, wallet or venue verifies an ask against the unspent dog and a
  bid against its coin, exactly as from a carrier. A relay cannot forge or alter an order, only fail to
  pass one on. Clients therefore read from more than one relay.
- **Coins are the spam filter.** A relay SHOULD pass only orders that are live: an ask whose dog is
  unspent and whose signature verifies, and a bid that is live under §20.4. Junk then needs a real dog
  or a real coin per order, with no account, key or allowlist in the way. A relay MAY drop orders that
  stop being live.
- **The chain is the clock and the record.** Off-chain order is not shared order. Listing safety, auction
  counting (§20.8), anti-snipe and the end of an auction use carriers and blocks only. A bidder who needs
  a bid to count publishes it as a carrier before the end block. Relays are for speed; the chain is final.
- **Any transport.** HTTP between relays, a WebSocket feed to clients, Nostr events whose content is the
  link token, or anything else. The payload is always the §20.5 token, so a relay on fast hardware and
  one on a slow line carry the same bytes and give the same answers.

A suggested HTTP shape, so relays can peer without coordination:

- `POST /dmp/relay` with body `{"o":"<link token>"}`: verify, store if live, answer `{"ok":true}` or a
  reason;
- `GET /dmp/relay?after=<cursor>&limit=<n>`: live tokens in arrival order, with a `next` cursor;
- a relay that peers polls its peers' `GET` and submits what it does not have to its own `POST` checks.

## 21. Acknowledgements

The §4.1 exact-arithmetic wording, the §18 strict carrier framing, the §9.1 time-buffer approach,
§19's cross-implementation digest and the move from §12's sketch to the normative §17 directed order were
prompted by UsaRandom/nowon's PepeNet `namespace-protocol` specification (strict single-push
OP_RETURN parsing, 128-bit amount math, MTP with a reorg buffer, an ECMH state digest checked across
implementations, and SELL_TO / PAY directed sales). Thank you.
