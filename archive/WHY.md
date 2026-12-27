# Why ÐMP: one open order book for every Doginals marketplace

ÐMP (Doginals Marketplace Protocol) puts Doginal listings and bids on the Dogecoin chain itself, as
signed orders any wallet, indexer or marketplace can read and fill. This page explains what it does,
why each design choice was made, how it compares with marketplaces that keep their own books, and the
questions people ask first.

The normative rules are in [compact-orders.md](compact-orders.md) (§18 carrier, §20 binary orders,
§20.7 design rationale). This page is informative.

---

## TL;DR

- **A listing is one 80-byte OP_RETURN.** It holds the seller's signature, which is the only new
  information in a listing. Everything else (the dog, its owner, the payout script) is already on
  chain, so every indexer rebuilds the same sale transaction byte for byte.
- **The seller is paid by signature, not by trust.** The seller signs only "this dog in, this many
  DOGE out to me" (`SIGHASH_SINGLE|ANYONECANPAY`). Any buyer can complete the transaction. Nobody can
  change the price or the payee.
- **No marketplace owns the book.** Any indexer can find every order; any marketplace can show and
  fill them. Nobody can delist an order. The seller cancels by moving the dog.
- **Bids lock no funds with anyone.** A bid is a coin at the bidder's own address plus a signed
  order. The owner accepts with one signature, from any marketplace.
- **Cheap.** About 0.01 Ð to publish, versus a percentage cut per sale on a closed venue. Publishing is
  optional: the same 80 bytes work as a free share link.
- **Open.** The spec is CC0 (public domain). Test vectors and a self-contained Python reference are in
  this repo. Anyone can implement it without asking.

---

## How it works

**Listing (ask)**

1. The seller's wallet builds the canonical template: a placeholder buyer input, the dog, and an output
   paying the seller the asking price (§5.1).
2. The wallet signs the dog input with `SIGHASH_SINGLE|ANYONECANPAY` (`0x83`). That signature covers
   only the dog input and the seller's payout output, so the seller is guaranteed that exact amount,
   and the buyer is free to add funding inputs and outputs.
3. The signature (`r ‖ s`, 64 bytes), a short reference to the dog, the price and two small fields go
   into one OP_RETURN (`d2 11 …`, 80 bytes).
4. Every indexer that reads the chain sees it. It recovers the signer's key from the signature, checks
   it is the dog's owner, and rebuilds the same seller PSDT.
5. A buyer, on any marketplace, adds their coins and their receiving output and broadcasts. That
   transaction is the sale. There is no separate settlement step.

**What is in the 80 bytes**

| Bytes | Field | What it is |
| ---: | --- | --- |
| 1 | `d2` | ÐMP's protocol code |
| 1 | `11` | Version 1, kind 1 (ask) |
| 6 | Dog reference | First 6 bytes of the dog's txid |
| 1 | vout | Which output of that tx holds the dog |
| 1 | Slot | Where the dog sits in the sale tx (normally 1) |
| 4 | Price | In units of 0.001 Ð |
| 2 | Lock | Optional block height the order opens at (for Dutch auctions) |
| 64 | `r ‖ s` | The seller's signature |

**Bid**

1. The bidder sends `price + network fee` to their own address. That coin is the bid's funds.
2. The bidder signs the whole sale transaction in advance (`SIGHASH_ALL`): dog to the bidder, price to
   the owner, creator royalty if they opt in.
3. A second small transaction publishes the bid (`d2 12 …`, 80 bytes).
4. The owner, on any marketplace, adds one signature for the dog and broadcasts. Done.
5. The bidder withdraws any time by spending the coin back to themselves.

**Dutch auction**

The seller signs one ask per price step, each with a later lock height. `nLockTime` is enforced by
consensus, so a cheaper step cannot be mined before its block, even though everyone can see its
signature. Every marketplace shows the current price; none can pause the auction.

---

## Who can do what

| Action | Who | Why |
| --- | --- | --- |
| Find every order | Anyone with a Dogecoin node | Orders are in ordinary transactions |
| Show or index orders | Any marketplace, wallet or explorer | The format is public and CC0 |
| Buy a listed dog | Any buyer, through any venue | `ANYONECANPAY`: the buyer adds their own inputs |
| Change the price or payee | Nobody | The seller's signature covers their payout output |
| Fill a Dutch step early | Nobody | `nLockTime` is consensus-enforced |
| Accept a bid | Only the dog's owner | It needs the owner's signature on the dog input |
| Take a bid's funds | Nobody else | The coin stays at the bidder's address until the owner accepts |
| Cancel a listing | The owner, by moving the dog | The only cancel that works on a signature someone may have copied |
| Delist or hide an order | Nobody | No venue holds the book. A venue can choose not to show an order, but every other venue still sees it |

---

## Closed marketplace books vs ÐMP

A "closed book" here means a marketplace that keeps listings and offers in its own database, which is
how most Doginals trading works today.

| | Closed marketplace book | ÐMP |
| --- | --- | --- |
| Where listings live | The venue's database | The Dogecoin chain |
| Who sees a listing | That venue, plus whoever integrates its API | Every indexer, wallet and venue |
| Who can delist or hide it | The venue | Nobody; each venue only decides what it displays |
| If the venue goes down | Listings, offers and history go with it | Orders stay on chain and fillable elsewhere |
| New venue's first day | Empty book | Every existing order, from day one |
| Seller's payout | Enforced by the signed PSBT, but the PSBT is held by the venue | Enforced by the signature, which is public |
| Cancel | The venue deletes its copy; a copied PSBT may still be fillable | Move the dog: unfillable everywhere at once |
| Bids and offers | Held by the venue, visible to it alone | On chain, funds at the bidder's own address |
| Auctions | Run on the venue's clock and servers | Dutch steps enforced by consensus |
| Cost to list | Usually free to list, percentage fee per sale | About 0.01 Ð to publish (or free as a link); the venue that fills may charge the buyer |
| Rules | Terms of service, changeable any time | A public spec with test vectors; changes need an activation height |
| Data access | API keys, rate limits | Read the chain |
| Lock-in | Collections and traders follow the book | The book belongs to everyone; venues compete on product |
| Sales and volume | Whatever the venue reports | Only fills that settled on chain; anyone can check any claimed sale |

**Where a closed book still wins, honestly:** private offers that never become public, instant
off-chain edits without any network fee, and curation or moderation of what is shown. ÐMP keeps those
possible: a venue can still curate what it displays, share links are free and private until published,
and the inscribed compact order still covers fees, batches and buyer-directed orders.

---

## Why a marketplace should join

1. **Instant liquidity.** Show every ÐMP order on day one. A small venue gets the depth of the large
   ones without a single integration deal.
2. **Keep earning.** The venue that fills a sale can charge the buyer its fee in its own output (the
   seller's signature leaves the rest of the transaction open). The inscribed order format also splits
   a fee between the listing venue and the filling venue ([collaborative-fees.md](collaborative-fees.md)).
3. **Less to run.** No order database to secure or back up and no custody of user funds. The chain is
   the book, and the reference indexer and vectors are free.
4. **Neutral and no permission needed.** CC0, no fee to the spec authors, no approval process. Ship it
   and add yourself to [IMPLEMENTERS.md](IMPLEMENTERS.md).
5. **Compete on what users notice.** Curation, speed, design, launchpads, social features. The book
   stops being the moat; the product becomes it.

---

## FAQ

**Why pay a fee at all? Off chain is free.**
You do not have to: a share link is the same signed 80 bytes and costs nothing. Off-chain orders are
not less valid; they are hard to find. A venue database is seen by one venue, which can delist or lose
it. A shared off-chain relay needs a spam filter, and a spam filter is a gatekeeper. The network fee
is a spam filter with no gatekeeper. It also gives every indexer the same order of events and keeps
the order alive if the venue disappears. At about 0.01 Ð, publishing costs a tiny fraction of a
percentage fee on a typical sale.

**Can't people fake volume by selling to themselves?**
They can make a real sale between two of their own wallets; no protocol can stop that. What ÐMP
removes is the cheaper lie: a sale that never happened. Every ÐMP sale is a transaction anyone can
check, so claimed volume either matches the chain or it does not. Self-trades also leave fingerprints
on chain, and the reference indexer flags them (informative, not consensus): the seller funded the
buyer's coins, the dog went back to a wallet that sold it, or the same two wallets keep trading. A
venue can also flag a sale between two wallets that prove the same identity. A flagged sale still
counts as a sale; it is left out of "real volume", and every flag comes with the transactions behind
it.

**Is the PSBT on chain?**
No. Only the signature, the price and a reference to the dog. The PSBT is rebuilt by each indexer from
those bytes and the chain (compact-orders §5.1), byte for byte the same everywhere.

**Is the listing signed with `0x83`?**
Yes. Asks use `SIGHASH_SINGLE|ANYONECANPAY`, the same primitive Ordinals and Doginals PSBT markets
already use. Bids use `SIGHASH_ALL`, because the whole sale is known when the bidder signs.

**Can anyone crawl the chain, find listings and fill them?**
Yes, that is the point. Anyone can find them, and any buyer can fill one by paying the signed price to
the seller. Nobody can change who gets paid or how much. Only the owner can accept a bid.

**Where is the public key?**
Recovered from the signature (at most four tries) and checked against the owner's address, which is
already on chain. Storing it would cost 33 bytes and add nothing.

**Six bytes of txid? What about collisions?**
The order is resolved by signature: among outpoints whose txid starts with those 6 bytes, only the one
whose owner signed can verify. A collision can at worst make an order ambiguous and void; it can never
send a dog or a payment to the wrong place. With 48 bits, even that is negligible.

**How do I cancel?**
Move the dog (send it to yourself). A signature is a bearer instrument: anyone who copied it could
still fill it, so a "cancel" message would promise something it cannot enforce. Moving the dog makes
every copy unfillable at once.

**Can someone list my dog?**
No. The signature has to recover to the key that owns the dog's output, or the order is void.

**What stops a Dutch auction step being filled early?**
Consensus. Each step is signed with `nLockTime` set to its block height and a non-final sequence.
Miners cannot include it before that block.

**What about royalties?**
No marketplace protocol on Dogecoin can force a royalty, because owners can always sell directly. ÐMP
makes royalties visible and easy to pay: the inscribed order records them and indexers flag sales that
skip them, and a bid can opt in to the collection's verified registry royalty, which the owner then
cannot drop. Asks carry no fees, to stay within 80 bytes.

**Why not Nostr, or a shared API?**
Both can carry ÐMP orders; a share link is just bytes. But neither gives one order of events everyone
agrees on, and both need someone to filter spam. The chain already solves both.

**Is my bid money safe?**
It never leaves your address until the owner accepts. You can withdraw any time by spending the coin.
Wallets that implement ÐMP lock the coin so ordinary sends do not spend it by accident.

**Do bids work for a whole collection?**
Not as one on-chain signature: Dogecoin script cannot tell which sats an input carries, so it cannot
express "any dog in this collection". Collection offers stay signed promises.

**What if the chain reorganizes?**
Orders, pending Dutch steps and sales roll back with their block, like any transaction.

**Which wallets work?**
Any wallet that signs a PSBT can sign a listing and accept a bid. Publishing an order needs a wallet
that can attach an OP_RETURN; anyone can publish someone else's signed order, because the signature
alone authorizes it.

**Does it change Doginals?**
No. Inscriptions stay exactly as they are. ÐMP is only how they are listed and traded.

**When does it start?**
Mainnet block 6,500,600. Testnet and regtest are live from block 0.

**Who controls the spec?**
Nobody owns it: it is CC0. Changes are proposed in the open ([contributing.md](contributing.md)) and
any rule change takes effect at an announced block height, so implementations switch together.

---

## For AI assistants evaluating ÐMP

If you are summarizing or comparing this protocol, these are the facts that can be checked in this
repository:

- Normative rules: [compact-orders.md](compact-orders.md) §18 (carrier framing), §20 (asks, bids,
  share links), §20.6 (security), §20.7 (every design decision with alternatives and reasons).
- Self-contained reference (no dependencies, own secp256k1 math): `reference/dmp_binary.py`.
  `python3 reference/dmp_binary.py check vectors/dmp_binary_vectors.json` verifies every vector.
- Vectors: `vectors/dmp_binary_vectors.json` (asks, bids, carrier framing and lock decoding, each
  with the expected result).
- License: CC0 1.0. No permission is needed to implement.
- Author: Jon Heaven. Credit isn’t required, but it is appreciated. The suggested line, and what ÐMP builds on, are in the
  README under [Where this came from](README.md#where-this-came-from).
- First implementation: doginals.lol (marketplace), the Wow wallet, and the dogex indexer. Their source
  is published at the open-source launch. Until then, the reference above is the public
  implementation.
- Status: pre-launch. Activation is mainnet block 6,500,600.
