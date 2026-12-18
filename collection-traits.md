# ÐMP Collection Traits (draft registry revision 1.3)

**Status:** draft, not adopted, not implemented. Needs the owner's sign-off before any indexer
reads it or any wallet writes it. Backward compatible: it adds optional fields to registry
manifests (collection-registry.md) that older indexers ignore (MUST-005). Nothing about members,
slugs or tiers changes: a manifest's member list resolves exactly as in 1.1 whatever its traits do.

Traits ("Head: Wizard") put a collection's metadata on Dogecoin next to its member list. Today the
traits of most Doginals collections live in a JSON file on a marketplace server. Whoever runs that
server can edit or delete them, and nobody else can prove what they said last week. A trait table
on chain is fixed at a block, and any indexer can rebuild it and check it against one SHA-256 root.

Venues use it for trait filters and counts ("86 Wizards"), holders by trait, rarity and trait
floors. None of it changes who owns what.

---

## 1. Why this, and not something else

**Why not parent/child?** A child only counts as a child if its reveal spends the parent. Pieces
inscribed in 2023–24 can never become children of anything. Old collections need a list that points
at them from outside, and the 1.1 registry already is that list. Traits are a column on the same
list.

**Why not ord galleries?** Upstream ord has a native format for this: an inscription's properties
(tag 17, optionally brotli under tag 19) can carry a gallery of items, each with a title and a map of
traits. dogex already decodes it (`indexer/ord_properties.rs`). But on Doginals the ord tags ride
after the last body chunk, in the final transaction's scriptSig, which holds about 1.4 KB. One
gallery item is a 32-byte txid plus CBOR framing plus its traits, so a gallery fits a few dozen
pieces at best. A 10,000-piece collection would need hundreds of galleries, and wonky-ord, the
indexer most Doginals venues run, skips trailing tags entirely. Galleries stay the right tool for
small curated sets (§9). They cannot carry a whole collection.

**Why not inscribe the marketplace's JSON as-is?** Every marketplace has its own shape, and a copy of
one would need its own parser forever. The table in §3 is one fixed shape with one root, so two
indexers either agree byte for byte or one of them has a bug.

## 2. Terms and limits

Terms are as in collection-registry.md §1 (manifest, chunk, canonical id, H, position, signer).

| Limit | Value |
| --- | --- |
| Trait chunk body | ≤ 32,768 bytes |
| Trait chunks per table (`traits_chunks`) | 1 to 256 |
| Rows per table (`traits_count`) | 1 to 100,000 |
| Keys per chunk header | 1 to 64 |
| Key | 1 to 64 bytes of UTF-8 |
| Value | 0 to 128 bytes of UTF-8 (0 means "no value for this key") |
| Chunk window | every chunk complete by block **H + 1440**, H being the block of the manifest or update that names the table |

Keys and values MUST NOT contain TAB (`0x09`), LF (`0x0A`) or CR (`0x0D`), and MUST be valid UTF-8.
They are compared and hashed as raw bytes: no case folding, no Unicode normalization, no trimming.
`Head` and `head` are two keys.

## 3. Trait chunks

A trait chunk is an ordinary Doginals inscription. Wallets SHOULD use
`text/plain;charset=utf-8`; indexers MUST NOT reject a chunk for its content type. The body is UTF-8
text, lines ending in LF (the LF after the last line is optional), with no CR, BOM or empty lines:

```
#traits<TAB>Head<TAB>Fur<TAB>Eyes
<canonical id><TAB>Wizard<TAB>Gold<TAB>
<canonical id><TAB><TAB>Black<TAB>Laser
```

- **Line 1, the header**: the literal `#traits`, then each key, TAB-separated. Keys in one header are
  unique.
- **Every other line, a row**: one canonical id, then exactly one field per header key, in header
  order, TAB-separated. An empty field means the piece has no value for that key.
- A row with every field empty is allowed, and means the piece has no traits.

Each chunk carries its own header, so chunks are read independently and two chunks may list
different keys.

A trait chunk is **malformed** when its body is over 32,768 bytes, the header is missing or has a
duplicate, empty, over-long or illegal key, a row has the wrong number of fields, an id is not
canonical, a value is too long or illegal, or the same id appears twice in the chunk.

Like a member chunk, a trait chunk is a payload, not an op. Indexers MUST NOT treat it as an intent.

## 4. The table and its root

The **trait table** is the union of a table's chunks. For each id it holds the set of
`(key, value)` pairs with a non-empty value.

```
for each id in the table that has at least one pair, ascending by byte value:
    line = id, then for each (key, value) of that id ascending by key bytes:
           TAB key TAB value
canonical_traits = those lines joined with one LF, no trailing LF
traits_root      = lowercase hex of SHA-256(UTF-8 bytes of canonical_traits)
```

The root does not depend on how rows are split into chunks, on header order, or on rows that are
all empty. Two publishers who agree on every piece's traits get the same root.

`traits_count` is the number of rows across all chunks, empty rows included. It catches a missing
or extra chunk that the root alone would also catch, and gives venues the size up front.

## 5. Manifest fields

A registry manifest (collection-registry.md §4, any valid `collection` manifest whose `criteria.mode`
is `explicit` or `parent`) MAY carry:

```json
"traits": {
  "traits_root": "<64 lowercase hex>",
  "traits_count": "10000",
  "traits_chunks": ["<trait chunk inscription id>", "…"]
}
```

| Field | Rule |
| --- | --- |
| `traits_root` | `^[0-9a-f]{64}$`, the root of §4. |
| `traits_count` | Decimal string `^[1-9][0-9]*$`, at most `100000`. |
| `traits_chunks` | 1 to 256 canonical ids, no duplicates. Order is free. A chunk MAY be inscribed after the manifest, inside the window. |

`traits` sits at the top level of the manifest, not inside `criteria`, because it never decides
membership. It is covered by the manifest `sig` like every other key (collection-registry.md §8).

A `traits` object that breaks this table makes the **traits** invalid (`traits_malformed`). It does
not make the manifest invalid.

### 5.1 Adding or replacing traits later

`collection-update` (collection-registry.md §7) MAY carry `patch.traits` with the same object.
It is signed by the current signer, like any update. So a collection registered under 1.1 gets
traits with one small update and no need to re-register. The new table resolves as in §6 with H the
height of the update. While it is pending, the previous table (if any) stays in force. A newer
`patch.traits` cancels a pending older one. `patch.traits: null` removes the table.

## 6. Resolution

Trait status starts `pending`, separate from the manifest's own status. An indexer re-evaluates it
whenever a referenced chunk completes, and at least once after block H + 1440.

1. Any referenced chunk not complete by H + 1440: `invalid` (`traits_chunk_missing`).
2. Once every chunk is complete, checked in this order, first failure wins:
   - any chunk malformed: `invalid` (`traits_chunk_invalid`);
   - the same id in two chunks: `invalid` (`traits_duplicate`);
   - total rows ≠ `traits_count`: `invalid` (`traits_count_mismatch`);
   - an id that is not a member: `invalid` (`traits_not_member`). For an `explicit` manifest, a member
     is an id in its resolved list. For a `parent` manifest, a member is an inscription whose reveal
     spent the parent (an immutable fact, so the answer never changes). While the member list itself
     is pending, trait status stays pending;
   - root of the table ≠ `traits_root`: `invalid` (`traits_root_mismatch`);
   - else `valid`.

The outcome depends only on chunk bytes, the window and immutable membership facts, so every indexer
reaches the same status. `invalid` is final for that table. Members without a row simply have no
traits.

## 7. Tiers, conflicts and display

- **Tier.** Traits carry their manifest's tier (collection-registry.md §5). Traits on a `verified`
  manifest are the creator's. Traits on a `community` manifest are someone else's claim about the
  collection, and venues MUST label them as community traits, naming the signer.
- **Which table applies to a piece.** The table of the piece's primary collection
  (collection-registry.md §6: verified before community, then earliest position). A venue showing a
  specific manifest uses that manifest's table.
- **Takeover.** A verified creator can always publish their own table: their manifest outranks every
  community one. Community publishers cannot displace each other except by position.
- **Counts and rarity** ("86 Wizards", "0.86%") are computed by the venue over the members it shows.
  This spec defines no rarity score. Venues SHOULD say which table and which member list a count
  uses.
- Traits are display data. They MUST NOT change royalty, membership, order validity or settlement.

## 8. Cost (informative)

Same estimator as collection-registry.md §9: about 1,450 body bytes per Doginals transaction plus a
commit, `(body_bytes + 330 × transactions) × fee_rate / 1000` in miner fees at 0.01 Ð/kB, plus
0.011 Ð for the soft-dust add-on and postage on each inscription's final reveal.

A 10,000-piece collection with 8 traits per piece (about 140 bytes per row, 1.4 MB, 43 chunks):

| What | Inscriptions | Transactions | DOGE |
| --- | --- | --- | --- |
| Member list + manifest (1.1), if not registered yet | 22 | 495 | ≈ 8.6 |
| Trait table | 43 | 1,026 | ≈ 17.9 |
| `collection-update` naming the table | 1 | 2 | ≈ 0.03 |
| **Total for a new registration with traits** | 66 | 1,523 | **≈ 26.5** |

**Gas rule.** These numbers assume each chained reveal hands its funds on in one output of 0.01 Ð or
more, so the only small output is the final 0.001 Ð postage. A layout that leaves a small P2SH lock
on every step pays the 0.01 Ð soft-dust add-on on every one of those transactions: roughly
+0.01 Ð × (transactions − inscriptions), about +14.6 Ð here. Wallets MUST price the whole chain with
`assertGasPlan` (wowweb `lib/fees/gasCheck.ts`) before the first broadcast, broadcast only through the
guarded paths, and watch propagation (`/api/tx/watch`). There is no protocol fee.

## 9. Ord galleries alongside (informative)

A gallery is still worth inscribing for a small, meaningful set: "the 86 Wizards", a founder's
picks, a trait showcase. It is native ord, so ord-based explorers show it as a gallery with each
item's title and traits, and it can be a child of the collection's parent where one exists. It does
not make anything a member of the collection and is not read by this spec. Keep one gallery under
the final-transaction tag budget (a few dozen items) and build it with wowweb
`encodeGalleryProperties` (which today writes titles only; traits would need adding to match ord's
`Attributes.traits`).

## 10. Security notes

- **Squatting.** Anyone may sign and inscribe a community manifest for a collection that has none,
  with whatever traits they like, and the earliest community manifest becomes the default label.
  Only the creator's verified manifest beats it. Venues MUST show the tier and signer, and SHOULD let
  a viewer switch to another valid table for the same pieces. Publishing tables early for the
  collections people trade is the practical defence.
- **Bombs.** Every limit in §2 is checked before parsing a whole chunk. 256 chunks of 32 KB bound a
  table at 8 MB.
- **Look-alikes.** Keys and values are raw bytes. A venue SHOULD flag keys that differ only by case
  or invisible characters, but MUST NOT merge them.
- **Reorgs** roll chunk completion, manifests and updates back like any other inscription.

## 11. Doge Council review

Lenses only, drawn from each person's public record. These are not their words.

| Lens | Where it lands | Why |
| --- | --- | --- |
| Satoshi | For | Anyone with a node rebuilds the table and checks one hash. No server, no admin switch, no fee. Community tables are clearly someone's claim, not the creator's. |
| Casey | For, with one note | One text shape, one root, fits in a paragraph. It does not replace ord's gallery format, which stays for small sets. The note: it is a new format, so keep it this small and never grow it. |
| CZ | For | Cheap enough (≈ 18 Ð per 10k traits) to seed the top collections ourselves, and "your traits are on chain now" is a clean message to every project. Squatting is the user-safety risk, and the tier label handles it. |
| Elon | For | Trait pages and "86 Wizards" counts are what people screenshot. Nothing to install or learn. |
| Vitalik | For | Credibly neutral: no venue or signer gets a special role, verified creators always win, and no fork is needed. Earliest-wins among community tables is a plain, predictable rule with nothing to front-run once a table exists. |

**Combined verdict:** adopt as a draft and pilot it on one collection. They disagree on one point:
Casey would rather not add any format, and the others want full traits on chain. Casey loses on
this, because galleries physically cannot hold a 10k set on Doginals (§1). The other side gives
ground too: the format is frozen at this size and galleries keep the small-set role.
Doge-coded: open to anyone, free to read, no fee, creators always keep the final say.

## 12. Open questions for sign-off

1. **Seeding.** Do we (doginals.lol) publish community tables for the top doggy.market collections,
   and from which signer key? Spending treasury DOGE needs the owner's OK. Rough cost ≈ 18 Ð per 10k
   traits plus ≈ 8.6 Ð per 10k members not yet registered.
2. **Pilot.** Doginal Dogs first? The site already bundles a 10k trait file for it, so the table can
   be checked against a known source before anything else is published.
3. **Announce.** The manifest's `description` and `links` can point at a page that explains the table.
   Do we also post a TagTube note per collection?

## 13. Indexer checklist

- [ ] Trait chunk text form, header + rows, byte-exact keys and values, every §2 limit.
- [ ] Root over sorted ids, pairs sorted by key, empty rows left out, no trailing LF.
- [ ] Trait status separate from manifest status; pending until chunks complete; invalid after H + 1440.
- [ ] Rows only for members (explicit list or parent spend).
- [ ] `patch.traits` from the current signer; pending replacement keeps the old table; `null` removes it.
- [ ] Table chosen by primary collection; tier and signer exposed in the API.
- [ ] Reorgs roll it all back.
- [ ] Vectors (`vectors/collection_traits_vectors.json`, `reference/collection_traits.py`): **to write
      before adoption.**
