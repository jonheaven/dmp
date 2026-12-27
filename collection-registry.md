# UMP collections (draft)

Puts a collection's list of pieces, its creator and its royalty on the chain, so every market shows the same one. Works on every chain in
[chains/chains.json](chains/chains.json) that has an inscription index, for old collections too: no piece is moved or inscribed again.

**Status:** draft, 2026-12-26. Checked by [`reference/collection_registry.py`](reference/collection_registry.py) and
[`vectors/collection_registry_vectors.json`](vectors/collection_registry_vectors.json). Traits, numbers and names are in
[collection-traits.md](collection-traits.md). It comes from [ÐMP's registry](archive/collection-registry.md); §10 says what changed.

**In short.** Inscribe the list of ids. Inscribe a **manifest** that names the list, the creator's address and the royalty. Approve the manifest from
the creator's address with one small transaction.

## 1. Terms

| Term | Meaning |
| --- | --- |
| **Manifest** | An inscription with `"op": "collection"` (§4) |
| **Chunk** | An inscription that holds part of the list (§3) |
| **Canonical id** | An inscription id matching `^[0-9a-f]{64}i(0\|[1-9][0-9]*)$` |
| **Position** | Place in the chain: block height, then transaction, then order in it. Earlier is smaller |
| **Accepted at** | The position of the last approval that a manifest or update needs (§5). **H** is its height |
| **State at H−1** | The chain after block H−1 |
| **Inscriber** of X | The address of the output X was first in, once its body was complete. It never changes |
| **Origin address** | `creator_address` of the manifest |
| **Signer** | The address that must approve the next update: the origin address until a handover (§8.3) |

Addresses are compared by their output scripts, never as text: a SegWit or Taproot address in capitals is the same address.

## 2. Limits

| Limit | Value |
| --- | --- |
| Chunk body | 32,768 bytes |
| Chunks per list | 1 to 256 |
| Members per list | 1 to 100,000 |
| Chunk window | every chunk complete by block **H + 1440** |

A chunk holds up to 489 ids as text, so 10,000 members need 21.

## 3. Chunks

Indexes MUST NOT reject a chunk for its content type. The first byte of the body decides the form:

- **Text** (anything but `{`): one or more canonical ids, each followed by one LF. The last LF is optional. Nothing else: no CR, spaces, empty
  lines or comments. Wallets SHOULD use this, as `text/plain;charset=utf-8`.
- **JSON** (`{`): an object with `"p": "ump"`, `"op": "collection-chunk"` and `"ids"`, an array of one or more canonical ids.

A chunk is **malformed** if it is too long, breaks its form, or has an id twice.

## 4. The manifest

```json
{
  "p": "ump", "op": "collection", "chain": "btc",
  "slug": "cats", "name": "Cats",
  "creator_address": "bc1p…",
  "royalty_address": "bc1p…", "royalty_bps": "500",
  "criteria": {
    "members_root": "<64 lowercase hex>",
    "members_count": "10000",
    "members_chunks": ["<chunk inscription id>", "…"]
  }
}
```

| Field | Rule |
| --- | --- |
| `chain` | The short name of the chain it is inscribed on |
| `slug` | `^[a-z0-9-]{1,64}$` |
| `creator_address` | P2PKH, P2WPKH or P2TR, one that UMP.md §2 allows on this chain. It approves the manifest |
| `royalty_bps` | Optional text, `"0"` to `"2500"` |
| `royalty_address` | Where the royalty goes. Without it, `creator_address` |
| `members_root`, `members_count`, `members_chunks` | The list: its root (§4.1), how many, and 1 to 256 different chunk ids in any order. A chunk may come after the manifest, inside the window |
| `parent_inscription_id` | Optional. An inscription the creator holds or made, as proof of who they are (§6) |
| `name`, `description`, `image`, `links` | Optional, for display. `image` is an inscription id |
| `traits` | Optional, [collection-traits.md §5](collection-traits.md) |

Unknown keys are ignored. A key written twice makes the manifest invalid.

### 4.1 The root

SHA-256, in lowercase hex, of all ids sorted by byte value and joined with one LF, none at the end. (`…i10` sorts before `…i9`.)

### 4.2 Status

An accepted manifest is `pending` until all its chunks are complete, then checked in this order:

1. a chunk not complete by H + 1440: `invalid`, `chunk_missing`;
2. a malformed chunk: `chunk_invalid`; an id in two chunks: `duplicate_member`; a wrong count: `count_mismatch`; a wrong root: `root_mismatch`;
3. else `valid`, and the members are exactly the list.

`invalid` is final. A manifest that isn't valid has no members and takes part in nothing.

## 5. Approval

Anybody can inscribe anything, so a manifest counts only when its creator says so on the chain: a **kind 7** order ([UMP.md §3](UMP.md#3-orders))
that names the inscription, sent from `creator_address` (§3.4 there). It is 36 bytes in one small transaction.

- The inscription MUST be complete on the chain before the approval. An approval of something that isn't there yet says nothing, so what was
  approved can't be filled in later.
- A manifest takes its place in the chain **when it is approved**, not when it was inscribed. Nobody can inscribe early and approve late to jump the line.
- An update needs the approval of the current signer (§8). Further approvals of the same inscription change nothing.
- Who inscribed it, and who paid, doesn't matter.

**Why not a signed message?** Every chain has its own message format, and Taproot and SegWit have others again. A transaction works the same
everywhere, and the network has already checked it.
**Why not sign the inscription's own transaction?** On some chains the signature doesn't cover the inscription's content, so somebody building a
transaction together with the creator could swap it. An approval names the finished inscription inside data the signature does cover.

## 6. Verified or community

Let S be the origin address and P the `parent_inscription_id`. A valid manifest is **`verified`** when one of these holds, checked in this order:

| `verified_by` | Rule |
| --- | --- |
| `parent_holder` | P was held by S at state H−1 |
| `parent_inscriber` | P existed at state H−1 and its inscriber is S |
| `member_inscriber` | More than half of the members were inscribed before block H by S |

Otherwise it is **`community`**. Only chain data counts; no market or list can make a manifest verified. One early buyer can't claim a collection by
having minted its first piece: it takes a majority, or the parent.

Markets MUST show which it is. Only a verified manifest's royalty is ever owed (UMP.md §8).

## 7. Two that disagree

Rank all valid manifests that aren't retired: verified first, then the earlier one.

- **A slug** belongs to the first with it. The others stay valid and are found by id.
- **A piece in several collections** is shown under the first that lists it.
- **No takeover.** A later manifest never replaces an earlier one of the same tier. Update your own, or retire it.

A pending manifest that becomes valid takes the place it was accepted at.

## 8. Updates

```json
{ "p": "ump", "op": "collection-update", "chain": "btc", "collection_id": "<manifest id>",
  "supersedes": "<manifest id, or the last accepted update>", "patch": { "royalty_bps": "300" } }
```

`chain` is the manifest's. It is judged once, when the last approval it needs arrives, and accepted if the signer approved it and `supersedes` is the last accepted one. It then
is the last one, even if a new list it carries fails later. `patch` may change `name`, `description`, `image`, `links`, `royalty_address`,
`royalty_bps`, `criteria`, `traits` and `retired`. One with `slug`, `chain`, `parent_inscription_id` or `creator_address` is rejected whole.

### 8.1 A new list

`patch.criteria` is checked like §4.2, with H the update's. The old list stays until the new one is valid. A newer one cancels a pending one. The tier is
then worked out again, with `parent_holder` checked against the current signer. The manifest keeps its id and place.

### 8.2 Retiring

`"retired": true` ends the collection for good: its slug, its members, its royalty.

### 8.3 Handing over

A top-level `"handover": { "to": "<address>" }` makes `to` the signer. **Both** the current signer and `to` must approve the update, so nobody hands a
collection to a wrong address. The tier doesn't change.

## 9. Cost (informative)

On Dogecoin at 0.01 Ð/kB, 10,000 members (21 chunks, 670 KB) and a manifest cost about **8.6 Ð**, by the estimate in the reference code. The approval is one
ordinary transaction. On Bitcoin, 670 KB of list is about 168,000 vB at one witness byte per quarter vB, plus overhead: work out the price from the fee rate of the day.

## 10. What changed from ÐMP

- Approval by a transaction, on every chain, in place of a Dogecoin signed message.
- Place in the chain counts from the approval.
- Only lists. ÐMP's other ways to say who is a member (rules, ranges, parents, inline lists) and its supply, vote and auction settings are gone.
- `"p": "ump"`, and `chain` is a short name from chains.json.
