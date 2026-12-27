# ÐMP Collection Traits (draft registry revision 1.4)

**Status:** draft, not adopted, not implemented. Needs the owner's sign-off before any indexer
reads it or any wallet writes it. **Activation:** a mainnet block height set at adoption (testnet and
regtest from 0). A `traits` object or `patch.traits` in an op before that height is ignored.

Vectors: [`vectors/collection_traits_vectors.json`](vectors/collection_traits_vectors.json),
checked by [`reference/collection_traits.py`](reference/collection_traits.py).

Backward compatible: it adds optional fields to registry manifests (collection-registry.md) that
older indexers ignore (MUST-005). Nothing about members, slugs, tiers or update chains changes: a
manifest's member list and its update head resolve exactly as in 1.1 whatever its traits do.

Traits ("Head: Wizard") put a collection's metadata on Dogecoin next to its member list. Today the
traits of most Doginals collections live in a JSON file on a marketplace server. Whoever runs that
server can edit or delete them, and nobody else can prove what they said last week. A trait table
on chain is fixed at a block, and any indexer can rebuild it and check it against one SHA-256 root.

Venues use it for trait filters and counts ("86 Wizards"), holders by trait, rarity and trait
floors. None of it changes who owns what.

**In short, for a creator.** Your member list is on chain once (collection-registry.md). The traits go next to it as a
short label list and one character per piece and trait, in plain text. For a real 10,000-piece collection that is 72 KB
and about 1 Ð (§8). Nothing is inscribed again and no piece moves. `pack` in the reference code turns a marketplace's JSON file into
the chunks, and `unpack` gives the JSON back, checked against the root (§9).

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
gallery item is a 32-byte txid plus CBOR framing plus its traits (about 40 bytes before traits, and
brotli does not shrink txids), so a gallery fits a few dozen pieces at best. A 10,000-piece
collection would need hundreds of galleries, and wonky-ord, the indexer most Doginals venues run,
skips trailing tags entirely. Galleries stay the right tool for small curated sets (§9.1). They cannot
carry a whole collection.

**Why not inscribe the marketplace's JSON as-is?** Every marketplace has its own shape, and a copy of
one would need its own parser forever. The table in §3 is one fixed shape with one root, so two
indexers either agree byte for byte or one of them has a bug.

**Why not compress it?** We measured. For the real 10,000-piece collection in §8, codes (§3.2) take 72 KB as text and
34 KB deflated, which saves about 0.5 Ð once. Ids are the bulk of a registration and are random, so no compressor
helps them. In return every reader would need the same decompressor and limits against bombs, and nobody could read a
chunk by eye. Short codes do nearly all of the work, and a person can decode them with the chunk alone.

## 2. Terms and limits

Terms are as in collection-registry.md §1 (manifest, chunk, canonical id, H, position, signer).
**Installing op** of a table: the manifest or `collection-update` that named it.

| Limit | Value |
| --- | --- |
| Trait chunk body | ≤ 32,768 bytes |
| Trait chunks per table (`traits_chunks`) | 1 to 256 |
| Rows per table (`traits_count`) | 1 to 100,000 |
| Rows per chunk | at least 1 |
| Keys per chunk, `#` included | 1 to 64 |
| Key | 1 to 64 bytes |
| Value | 0 to 128 bytes (0 means "no value for this key") |
| Labels per key in a code chunk | 1 to 4,095 |
| Id chunks per table (`traits_ids`) | 1 to 256 |
| Piece number (`#`) | 0 to 999,999,999 |
| Chunk window | every chunk complete by block **H + 1440**, H being the block of the installing op |

**Bytes.** A chunk body MUST be strict UTF-8 (RFC 3629: no overlong forms, no surrogates, nothing past
U+10FFFF). A decoding error makes the chunk malformed; decoders MUST NOT substitute U+FFFD. Keys and
values MUST NOT contain any of these code points:

- C0 controls U+0000–U+001F (this covers TAB, LF and CR) and DEL U+007F;
- C1 controls U+0080–U+009F;
- U+2028, U+2029 (line and paragraph separators);
- bidi controls U+202A–U+202E and U+2066–U+2069;
- U+FEFF (which is also forbidden anywhere else in the body).

Keys and values are compared and hashed as raw bytes: no case folding, no Unicode normalization, no
trimming. `Head` and `head` are two keys.

## 3. Trait chunks

A trait chunk is an ordinary Doginals inscription. Wallets SHOULD use
`text/plain;charset=utf-8`; indexers MUST NOT reject a chunk for its content type.

There are two forms. A body that starts with the bytes `#codes` is a **code chunk** (§3.2); any other is read as a
**row chunk** (§3.1). Both say the same thing and give the same root, and one table may use both. Wallets SHOULD write
code chunks. Row chunks suit a handful of pieces, or one that is meant to be read by itself.

### 3.1 Row chunks

```
#traits<TAB>Head<TAB>Fur<TAB>Eyes
<canonical id><TAB>Wizard<TAB>Gold<TAB>
<canonical id><TAB><TAB>Black<TAB>Laser
```

**Splitting.** Split the body into lines on the byte `0x0A` only. One `0x0A` at the very end of the
body is allowed and does not start a line; any empty line (including a second trailing `0x0A`) makes
the chunk malformed. Split each line into fields on the byte `0x09` only, keeping empty fields.
Nothing else separates lines or fields: language helpers such as Python's `splitlines()` or a bare
`split()` MUST NOT be used, because they split on other characters or drop empty fields.

- **Line 1, the header**: first field exactly `#traits`, then one field per key. At least one key;
  keys in one header are unique and non-empty.
- **Every other line, a row**: first field a canonical id, then exactly one field per header key, in
  header order. An empty field means the piece has no value for that key. At least one row.
- A row whose fields are all empty is allowed. It counts toward `traits_count`, but everywhere else it
  is the same as no row: the root leaves it out (§4) and §7 skips it.

Each chunk carries its own header, so chunks are read independently and two chunks may list
different keys.

A trait chunk is **malformed** when it breaks any rule in §2 or this section: size, UTF-8, forbidden
code points, splitting, a missing or bad header, a row with the wrong number of fields, a non-canonical
id, a key or value over its limit, no rows, or the same id twice in the chunk.

A trait chunk cannot be read as a member chunk (it starts with `#`, which the member text form
rejects) or as an op (it is not JSON), and a member chunk has no `#traits` header. Like a member
chunk, a trait chunk is a payload, not an op. Indexers MUST NOT treat it as an intent. The same chunk
MAY be named by several tables.

### 3.2 Code chunks

A code chunk leaves the ids out. They are already on chain in member chunks (collection-registry.md §3), which the
`traits` object names in `traits_ids` (§5). The **id list** is those chunks' ids, in the order `traits_ids` names the
chunks and, inside each, in the order they are written. The first id is at position 0.

```
#codes<TAB>0
#<TAB>1-3
Head<TAB>Crown<TAB>Wizard
201
Fur<TAB>Black<TAB>Gold
120
```

These three rows say: piece 1 has Head Wizard and Fur Black, piece 2 has Fur Gold and no Head, piece 3 has Head Crown and
no Fur.

Lines and fields are split as in §3.1. Then:

- **Line 1**: `#codes`, then the position of the chunk's first row: canonical decimal, 0 to 99,999. Row *r* of the chunk
  is the piece at that position plus *r*.
- **An optional numbers line** (§3.3), only here.
- **Two lines for each key.** The first is the key, then its labels: at least one, each 1 to 128 bytes, no two the same.
  The second is the codes, one for each row.
- **A code** is the label's place in that line, counted from 1; `0` means no value. It is written in base 64 with these
  digits, first is 0 and last is 63: `0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_`. With 63 labels or
  fewer a code is **one** digit. With more, **every** code in that line is **two**, the larger place first.
- At least one key or a numbers line. All of them have the same number of rows, at least one. Keys are unique, and none
  but the numbers line is `#`.

A code chunk is **malformed** when it breaks any of these rules or a limit of §2, has a code past the last label, a
character that is not a digit, or an odd number of digits where codes take two. A label nobody uses is allowed.

Each chunk carries its own labels, so any one can be decoded with nothing but the id list.

**Order.** Publishers SHOULD write their member chunks in the order of the pieces' numbers and use the same chunks for
`members_chunks`, where order does not matter, and `traits_ids`, where it does. **New pieces go at the end:** add an id
chunk and a code chunk, and every older chunk stays as it is.

### 3.3 Piece numbers

The key `#` holds a piece's number, the 123 of "Doge #123". Its value is canonical decimal, 0 to 999,999,999. In a row
chunk it is a key like any other, and any other value makes the chunk malformed. In a code chunk it has a line of its own:
`#`, then numbers or ranges `a-b` with `a < b`, in row order. `1-4000<TAB>4002` numbers 4,001 rows and skips 4001.

Numbers are pairs like any other, so the root covers them. Two pieces of one table cannot have the same number (§6). A
collection whose numbers repeat leaves them out. `#` is not a trait: venues show it as the number and leave it out of
trait lists, counts and rarity.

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

Any valid `collection` manifest MAY carry, at the top level:

```json
"traits": {
  "traits_root": "<64 lowercase hex>",
  "traits_count": "10000",
  "traits_ids": ["<member chunk inscription id>", "…"],
  "traits_chunks": ["<trait chunk inscription id>", "…"],
  "piece_name": "Doge #{n}",
  "source_sha256": "<64 lowercase hex>"
}
```

| Field | Rule |
| --- | --- |
| `traits_root` | `^[0-9a-f]{64}$`, the root of §4. |
| `traits_count` | Decimal string `^[1-9][0-9]*$`, at most `100000`. |
| `traits_chunks` | 1 to 256 canonical ids, no duplicates. Order is free. A chunk MAY be inscribed after the installing op, inside the window. |
| `traits_ids` | Optional; needed when any trait chunk is a code chunk. 1 to 256 canonical ids of member chunks, no duplicates. **Order matters** (§3.2). They MAY be anybody's member chunks, and need not be the manifest's own. The window applies to them too. |
| `piece_name` | Optional. Text of at most 128 bytes under the §2 character rules, with `{n}` in it. A piece with a number is shown under this name with every `{n}` replaced by it. A piece with a value for the key `Name` shows that value instead. |
| `source_sha256` | Optional. SHA-256 of the file the table was made from, so anybody who still has that file can compare. It proves nothing about who made the file or whether it was right. |

`traits` sits outside `criteria` because it never decides membership. It is covered by the manifest
`sig` like every other key (collection-registry.md §8). A `traits` object that breaks this table is
`invalid` (`traits_malformed`) at once. That never makes the manifest invalid.

### 5.1 Updates

A `collection-update` (collection-registry.md §7) MAY carry `patch.traits`: either an object as in
§5, or `null`.

**Traits never decide whether an update is accepted.** Acceptance, the head and `supersedes` follow
collection-registry.md §7 alone. An update with a malformed `patch.traits` is still accepted and
still moves the head; only its table is invalid.

Each manifest has at most one **current** table and at most one **pending** table:

| Accepted update carries | Effect |
| --- | --- |
| `patch.traits` object (valid or malformed) | It becomes the pending table, cancelling any older pending one. The current table stays. |
| `patch.traits: null` | The current table is removed and any pending one is cancelled, at once. |
| no `traits` key | Nothing changes. |

When a pending table resolves `valid`, it becomes current. When it resolves `invalid`, the current
table stays. A table named directly by a root manifest starts as that manifest's pending table.
`patch.criteria` and `patch.traits` in the same update are independent: neither waits for the other.

## 6. Resolution

A table's status starts `pending`. An indexer re-evaluates it whenever a referenced chunk completes,
and at least once after block H + 1440 of its installing op.

1. A malformed `traits` object: `invalid` (`traits_malformed`), at once.
2. Any referenced chunk, those in `traits_ids` included, not complete by H + 1440: `invalid` (`traits_chunk_missing`).
3. Once every chunk is complete, checked in this order, first failure wins:
   - any chunk malformed, or one in `traits_ids` that is no member chunk: `invalid` (`traits_chunk_invalid`);
   - the same id twice in the id list: `invalid` (`traits_duplicate`);
   - a row of a code chunk past the end of the id list: `invalid` (`traits_position`). Without `traits_ids` the list is
     empty, so that is every code chunk;
   - the same id in two rows, or the same number (§3.3) on two ids: `invalid` (`traits_duplicate`,
     `traits_number_duplicate`);
   - total rows ≠ `traits_count`: `invalid` (`traits_count_mismatch`);
   - root of the table ≠ `traits_root`: `invalid` (`traits_root_mismatch`);
   - else `valid`.

The outcome depends only on the `traits` object, chunk bytes and chunk completion heights, so every
indexer reaches the same status at the same height. `valid` and `invalid` are final for that table.

**Membership is not checked.** A table may hold rows for ids that are not members of its manifest. Such
rows are inert: when a venue reads a piece's traits it uses only manifests whose member set, in force
at that height, contains the piece (§7). Validity never depends on membership, because membership can
change (list replacement, collection-registry.md §7.1), can include pieces inscribed later (parent
mode), and in parent mode is allowed to differ between indexers (spec.md §9). This also lets one table
serve a collection and its sub-collections. An id in the id list with no row is the same: allowed, and not counted.

**Implementation.** Chunks never change once complete. Indexers SHOULD cache each chunk's parse result
by chunk id, so a table that reuses existing chunks costs a merge, not a re-parse. Otherwise anyone
can point cheap updates at the same 8 MB of chunks over and over. Member chunks (collection-registry.md
§3) have the same exposure and the same remedy. A numbers line can say 100,000 rows in a few bytes: check its size
before writing the range out, and stop a table at 100,000 rows.

## 7. Which traits a piece shows

For a piece X at a given height, the **candidates** are the current tables of every valid, unretired
manifest whose member set at that height contains X and whose table has at least one non-empty
value for X (an all-empty row is not a row here, because the root does not commit to it). The piece's
traits come from the first candidate in this order:

1. tables on `verified` manifests before tables on `community` manifests (collection-registry.md §5);
2. then the earliest **installing op** by position.

Ranking by the installing op, not the manifest, means a community publisher who rewrites a table with
`patch.traits` moves to the back of the line for it. If the preferred manifest has no table, or no row
for X, the next candidate is used. A venue showing one specific manifest uses that manifest's table.

- Venues MUST label community traits as community traits and name the signer of the installing op.
  They SHOULD let a viewer switch to another candidate table.
- **Counts and rarity** ("86 Wizards", "0.86%") are computed by the venue over the members it shows.
  This spec defines no rarity score. Venues SHOULD say which table and which member list a count uses.
- Traits are display data. They MUST NOT change royalty, membership, order validity or settlement.

## 8. Cost (informative)

**Measured with `pack`** on the published list of a real collection, Doginal Mini Doges (10,000 pieces, 13 MB of JSON),
2026-12-26:

| What | Size | DOGE |
| --- | --- | --- |
| Traits as code chunks | 72 KB | ≈ 0.9 |
| The same traits as row chunks | | ≈ 16.9 |
| Ids: the member list, inscribed once for both | 670 KB | ≈ 8.6 |

So a full registration with traits is about 9.5 Ð plus the manifest, and traits for a collection whose list is on chain
are about 1 Ð. The rest of this section prices row chunks.

Same estimator as collection-registry.md §9 (`reference/collection_registry.py` `estimate_cost`):
about 1,450 body bytes per Doginals transaction plus a commit,
`(body_bytes + 330 × transactions) × fee_rate / 1000` in miner fees at 0.01 Ð/kB, plus 0.011 Ð for the
soft-dust add-on and postage on each inscription's final reveal.

A 10,000-piece collection with 8 traits per piece, as row chunks (about 140 bytes per row, 1.4 MB, 43 chunks):

| What | Inscriptions | Transactions | DOGE |
| --- | --- | --- | --- |
| Trait table | 43 | 1,026 | ≈ 17.9 |
| New registration: member list + manifest carrying `traits` | 22 | 495 | ≈ 8.6 |
| **New registration with traits** | **65** | **1,521** | **≈ 26.5** |
| Or, for a collection already registered: `collection-update` naming the table | 1 | 2 | ≈ 0.03 |

**Gas rule.** These numbers assume each chained reveal hands its funds on in one output of 0.01 Ð or
more, so the only small output is the final 0.001 Ð postage. A layout that leaves a small P2SH lock
on every step pays the 0.01 Ð soft-dust add-on on every one of those transactions: roughly
+0.01 Ð × (transactions − inscriptions), about +14.6 Ð here. Wallets MUST price the whole chain with
`assertGasPlan` (wowweb `lib/fees/gasCheck.ts`) before the first broadcast, broadcast only through the
guarded paths, and watch propagation (`/api/tx/watch`). There is no protocol fee.

## 9. Bringing an old collection on chain (informative)

`reference/collection_traits.py pack metadata.json out/` reads the JSON most marketplaces use, writes the id chunks, the
code chunks and the `traits` object, reads them back, and prints the price. `unpack out/` prints JSON again:

```json
{ "id": "<inscription id>", "number": 123, "name": "Doge #123", "attributes": [{ "trait_type": "Head", "value": "Wizard" }] }
```

- **Nothing is guessed or cleaned up.** What cannot be written exactly stops it, naming the piece: a trait listed twice, a
  line break in a value, a missing id, a `number` on some pieces and not on others. The publisher decides, not the tool.
- Numbers and `true` / `false` become their JSON text. `null` and `""` mean no value.
- Names that follow the number become `piece_name`. Otherwise every name is kept whole under the key `Name`.
- A code chunk of only empty rows is written with a label nobody uses (§3.2): `-<TAB>-`, then a `0` for each row.
- **Compare before you sign.** The root proves nobody changed the table after it was published. It cannot say the
  marketplace's file was right. Creators should check it against their own files, and sign it with the wallet that makes
  the manifest `verified` where they still have it (collection-registry.md §5).

**From ARCADE.** ARCADE's `arcade-collection` format came first with traits as value numbers beside each id. A root and
its parts turn into this table directly: `id` is the id, `number` is `#`, and each value index is looked up in the part's
`values`. The two differ in what is stored once: here the ids are not repeated, because the member list already has them.

## 9.1 Ord galleries alongside (informative)

A gallery is still worth inscribing for a small, meaningful set: "the 86 Wizards", a founder's
picks, a trait showcase. It is native ord, so ord-based explorers show it as a gallery with each
item's title and traits, and it can be a child of the collection's parent where one exists. It does
not make anything a member of the collection and is not read by this spec. Keep one gallery under
the final-transaction tag budget (a few dozen items) and build it with wowweb
`encodeGalleryProperties` (which today writes titles only; traits would need adding to match ord's
`Attributes.traits`).

## 10. Security notes

- **Squatting.** Anyone may sign and inscribe a community manifest for a collection that has none,
  with whatever traits they like, and the earliest community table becomes the default. A creator's
  verified manifest beats it, but many old collections can never be verified: pieces minted straight
  to buyers, with no parent and no majority inscriber (collection-registry.md §5). For those the first
  community publisher keeps the default for as long as they do not rewrite it (§7). Venues MUST show
  the tier and signer and SHOULD let viewers switch tables. Publishing honest tables early for the
  collections people trade is the practical defence.
- **Whose key publishes.** `member_inscriber` verification counts whoever inscribed most of the pieces,
  which can be a launchpad or studio address. A venue that seeds community tables MUST sign them with a
  key that inscribed none of the pieces, so its own claims never show as "the creator's".
- **Bombs.** Every limit in §2 is checked while reading a chunk, before keeping its rows. 256 chunks of
  32 KB bound a table at 8 MB; caching by chunk id (§6) bounds repeated work.
- **Look-alikes.** Control, separator and bidi characters are forbidden (§2). A venue SHOULD still flag
  keys that differ only by case or by visually similar characters, but MUST NOT merge them.
- **Reorgs** roll chunk completion, manifests, updates and table status back like any other inscription.

## 11. Doge Council review

Written for revision 1.3, before code chunks.

Lenses only, drawn from each person's public record. These are not their words.

| Lens | Where it lands | Why |
| --- | --- | --- |
| Satoshi | For | Anyone with a node rebuilds the table and checks one hash. Status depends only on bytes and heights, never on who checks when. No server, no admin switch, no fee. Community tables are clearly someone's claim, not the creator's. |
| Casey | For, with one note | One text shape, one root, fits in a paragraph. It does not replace ord's gallery format, which stays for small sets. The note: it is a new format, so keep it this small and never grow it. |
| CZ | For | About 18 Ð for 10,000 pieces with 8 traits each is cheap enough to seed the top collections ourselves, and "your traits are on chain now" is a clean message to every project. Squatting is the user-safety risk; tier labels and a separate seeding key handle it. |
| Elon | For | Trait pages and "86 Wizards" counts are what people screenshot. Nothing to install or learn. |
| Vitalik | For | Credibly neutral: no venue or signer gets a special role, verified creators always win, no fork is needed. Ranking by installing op means nobody can squat early and swap the data later. |

**Combined verdict:** adopt as a draft and pilot it on one collection. They disagree on one point:
Casey would rather not add any format, and the others want full traits on chain. Casey loses on
this, because galleries physically cannot hold a 10k set on Doginals (§1). The other side gives
ground too: the format is frozen at this size and galleries keep the small-set role.
Doge-coded: open to anyone, free to read, no fee, creators always keep the final say.

## 12. Open questions for sign-off

1. **Two forms.** Is one enough? Row chunks cost about 18 times as much for a full set. They stay in this draft because
   they were in 1.3 and read well for a few pieces. Nothing has been published in either form, so one can still go.
2. **Seeding.** Do we (doginals.lol) publish community tables for the top doggy.market collections?
   They must be signed by a key that inscribed none of the pieces (§10), not the studio inscriber.
   Spending treasury DOGE needs the owner's OK. Rough cost ≈ 1 Ð per 10,000 pieces with code chunks,
   plus ≈ 8.6 Ð per 10,000 members not yet registered.
3. **Pilot.** Doginal Dogs first? The site already bundles a 10,000-row trait file for it, so the table
   can be checked against a known source before anything else is published.
4. **Activation height.** Picked at adoption, after vectors and the dogex reader exist.
5. **Announce.** The manifest's `description` and `links` can point at a page that explains the table.
   Do we also post a TagTube note per collection?

## 13. Indexer checklist

- [ ] Rules only from the activation height.
- [ ] Strict UTF-8; forbidden code points; split on `0x0A` and `0x09` only, keeping empty fields; one
      optional trailing LF; header + at least one row; every §2 limit.
- [ ] Code chunks: position, numbers line, labels, one or two digits by the number of labels, equal rows in every line.
- [ ] The id list in `traits_ids` order; no id twice, no row past its end, no number twice.
- [ ] `#` shown as the number, never as a trait.
- [ ] Root over sorted ids, pairs sorted by key, empty rows left out, no trailing LF.
- [ ] Table status from the `traits` object, chunk bytes and completion heights only; no membership check.
- [ ] `patch.traits` never affects update acceptance; current / pending / `null` as in §5.1.
- [ ] Piece traits from candidates: verified first, then earliest installing op; fall through when a
      table has no row.
- [ ] Chunk parse results cached by chunk id.
- [ ] Tier and installing-op signer exposed in the API.
- [ ] Reorgs roll it all back.
- [ ] `python3 reference/collection_traits.py check vectors/collection_traits_vectors.json` passes
      against your outputs (chunk-parse reason names are informative; only malformed or not counts).
