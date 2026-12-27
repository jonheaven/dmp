# UMP: UTXO Marketplace Protocol (draft)

One open order book format for inscriptions, for every chain that works like Bitcoin. Each chain has its own book, and a sale happens on one
chain, in that chain's coin: UMP is not a bridge or a swap. It is Jon Heaven's
[ÐMP](archive/README.md), which was for Dogecoin only, adapted to the whole family.

**Status:** draft, 2026-12-26. No sale has been made with it yet. On Dogecoin it starts at block 6,516,000, for testing (§2). It is
ÐMP under a name that fits every chain. ÐMP's draft orders, all from before block 6,516,000, don't count.

**In short.** A seller signs "this coin in, this much paid to me" and puts the signature on the chain in one 80-byte
OP_RETURN. Anybody can read it, check it, and finish the sale. There is no company, server, token or contract in the middle.
The same 80 bytes work on all 21 networks in [chains/chains.json](chains/chains.json), for old, SegWit and Taproot
addresses.

| You are building | Read |
| --- | --- |
| A market or a bot | [INDEX-API.md](INDEX-API.md): the calls, and what to check before a buyer signs |
| An index | §3 to §9, then INDEX-API.md §5. `reference/ump_index.py` is a small working one |
| A wallet | §3 to §7 |

Why each rule is the way it is: [WHY.md](WHY.md).

## 1. What it promises

| | |
| --- | --- |
| The seller is paid the price they signed, or nothing moves | the chain enforces it |
| A royalty in a bid that includes it | the chain enforces it |
| Royalty and agent's fee on an exclusive listing (§7) | the agent enforces it by not signing; the chain enforces what the agent signed |
| Royalty and venue fee on an open listing | **not enforced.** What was skipped is counted, shown, and can be paid later (§9) |

Nobody can enforce a fee on every resale for ever: an owner can always give a coin away and be paid some other way.

## 2. Chains

A chain is a row in `chains/chains.json`, and the rules below are the same on all of them. A new chain needs a row, not a
new protocol.

| Chains | Items can sit at | Notes |
| --- | --- | --- |
| Bitcoin, Litecoin, DigiByte, Bellscoin, Junkcoin | P2PKH, P2WPKH (SegWit), P2TR (Taproot) | |
| Dogecoin, Pepecoin, Flopcoin, Shibacoin | P2PKH | |
| Luckycoin | P2PKH | signatures hash a 32-byte chain id first (`sighash_prefix`) |
| Wojakcoin | P2PKH | SegWit and timelocks never activated. A SegWit output there can be spent by **anybody**; never list or accept one. No exclusive listings |
| Kotia | P2PKH | transactions carry a signed time (§4.4). No exclusive listings. No inscription index known |
| ARCADE | P2PKH | no inscription index known |

Test networks: Dogecoin, Bitcoin testnet4, Litecoin testnet4, Pepecoin, DigiByte, ARCADE, and the Pepecoin and Litecoin
regtests.

**Where an item is.** The chain's inscription rules say where it first is: an output, and an offset in its value. From there it moves first in, first
out. If the coin is input `i` and the item at offset `o` in it, then `x = (values of inputs 0 to i−1) + o`, and it lands in the first output where the
values of all outputs up to and including it are more than `x`. Outputs of value 0 hold nothing. If there is none, it went to the miner and is no longer
followed here. Several items on one coin move each by its own offset. An index that is missing an input's value MUST stop, not guess.

An item at any other kind of address (wrapped
SegWit, multisig) is moved to one of these first.

**When it starts.** `starts` in chains.json is the first block whose orders count. An order in an earlier block never counts, also not later: send it again.

| | Starts at block |
| --- | --- |
| Dogecoin | **6,516,000**, 27 December 2026 |
| Test networks | 0: try it now |
| The others | not set. Whoever brings UMP to a chain proposes a height once a wallet and an index there are ready |

**While this is a draft, Dogecoin is a test with real items.** If a rule has to change, a new and later start height is set and everything before it stops counting: list again.
Use cheap items. Once the draft label is gone, the height and the rules stay.
A start height decides what an index shows. It can't stop a signature: from the moment it is public, anybody can use it (§10).

## 3. Orders

### 3.1 The carrier

An order is the **first** OP_RETURN of a transaction, exactly `6a <push> d2 <1k> <body>`: one push in its shortest form, 3 to
80 bytes, nothing after it. `d2` is ÐMP's code, `1` this version, `k` the kind. Anything else is not an order. An order
that breaks a rule below is **void**: it is skipped and changes nothing.

| k | Kind | Body |
| --- | --- | --- |
| 1 | Ask | `ref 6 · vout 1 · slot 1 · net 4 · lock 2 · signature 64` |
| 2 | Bid | `ref 6 · vout 1 · price 4 · flags 1 · 0000 · signature 64` |
| 3 | Auction | `ref 6 · vout 1 · reserve 4 · span 2 · raise_bps 2 · raise_min 2 · extend 1 · flags 1` |
| 4 | Exclusive terms | `seller key 33 · agent key 33 · until 4 · fee_bps 2` |
| 5 | Venue fee | `ref 6 · vout 1 · fee_bps 2 · address kind 1 · hash 20 or 32` |
| 6 | Unpaid fee | `sale txid 32 · input 2` |
| 7 | Approval | `inscription's txid 32 · index 2` |
| 8 | Collection offer | `manifest's txid 32 · index 2 · price 4 · flags 1` |

Numbers are little endian. `ref` is the first 6 bytes of the item's coin's txid as transactions write it, `vout` its
output. The order is for the coin with that start that holds an item and for which the signature verifies; the signature
covers the whole name, so a clash of 6 bytes can void an order and never redirect one. An order sells the coin with
**everything on it**, and is named by the item at the lowest offset, the oldest if several are there.

### 3.2 Amounts

One coin's smallest unit is worth a thousand of another's, so amounts carry their own scale. Four bytes: the top 4 bits are
`e`, the other 28 are `m`, and the amount is `m × 10^e` base units (two bytes: 4 and 12). Eight digits, from 1 satoshi to more than any chain
has. Only the smallest `e` that fits is valid, so each amount has one form. Over 2^63 − 1 is void.

### 3.3 Signatures

64 bytes. P2PKH and P2WPKH: ECDSA `r ‖ s`, low-S; the key is recovered from it and must hash to the coin's script. P2TR:
the BIP340 signature by the output key. The kind of address says which, so nothing in the order has to.

### 3.4 Orders without a signature

Kinds 3 and 5 speak for the item's owner, and kind 7 for a creator ([collection-registry.md §5](collection-registry.md#5-approval)). Kinds 3 and 5 count only if the transaction's **input 0** spent a coin with exactly the item's script and
signed with SIGHASH_ALL (`01`, or a 64-byte Taproot signature). The network has then already checked who sent them. Kind 7 counts
for whoever sent it that way. Kind 8 speaks for the owner of the coin that pays (§6.1), in the same way. For all of them, a coin that is P2PKH shows exactly `<signature> <33-byte key>`.

## 4. What is signed

1. **Version 1** transactions. Hash types `83` (SINGLE | ANYONECANPAY) for asks and `01` (ALL) for bids.
2. **P2PKH and P2SH**: the original signature hash, after `sighash_prefix` where the chain has one. **P2WPKH and P2WSH**:
   BIP143. **P2TR**: BIP341, key path, no annex.
3. **Time.** On a chain with `tx_time`, the order's transaction has the same time as its carrier. Kotia takes a transaction only if
   its coins are no newer than that, so a buyer needs coins from before the ask. Bids don't have this problem.

## 5. Asks

The seller signs input `k` (the item's coin) and output `k` (`net` to `pay_to`, the item's own address).

- **`slot`.** The original signature hash covers `k`, so P2PKH and P2SH write it: 1 to 255, normally 1. SegWit and Taproot don't cover it: `slot`
  is 0 there, and the sale may use any input.
- **`lock`.** 0, or the low 16 bits of the block `L` from which the ask can be filled. With `H` the carrier's block and `B = max(0, H − 32768)`, `L` is the
  one height from `B` to `B + 65535` with those low bits. The ask is shown from block `L`, and can be mined in the next. `L` is the transaction's locktime, with sequence `fffffffe`; else locktime 0 and sequence `ffffffff`.
  Several, each cheaper and later, make a falling price that nobody can fill early.
- `net` is at least the chain's `min_output`.

**The price is the lowest one the seller has signed for that coin and that can be filled now.** A signature works until the
coin moves, so a higher one published later changes nothing. To raise a price or cancel, move the item.

**The sale.** Any transaction that spends the coin at input `k`, pays output `k`, and leaves at least one item of the coin with somebody else. The items that leave the
seller are sold; one that comes back to the seller, or goes to the miner, is not, and owes nothing. The
usual shape, which keeps the item at the start of its new coin:

```
in   0 buyer's coin (more than net)   1 the item          2… buyer's other coins
out  0 what is left of coin 0         1 net → seller      2 the item → buyer (same value)   3… royalty, fees, change
```

A buyer's wallet MUST check that every item on the coin lands on its own output, and spend no coin that holds one.

## 6. Bids and auctions

A bid is the whole sale, signed by the bidder. `A:0` is the coin that pays, where the carrier's input 0 spends an output of
`A` that isn't output 0.

```
in   0 the item     1 A:0
out  0 the item's value → A:0's address     1 price − royalty → seller     2 royalty (flag 1 only)
```

All sequences final, locktime 0, what is over is the miner's. Flag 1 pays the verified royalty (§8) in force; if that changes
the bid is no longer valid. The owner accepts by signing input 0 with `01`. A bid is live while both coins are unspent and
it verifies. One coin may back many bids; the first sale ends the rest. A sale in this shape counts whether or not
the bid was on the chain.

**An auction** is a promise by the owner about the bids on a coin. It ends at the carrier's block plus `span`, which is at least 1;
a bid counts if it verified when it came, in time, and at least `reserve`; a counted bid in the last `extend` blocks that beats the top by
`max(⌈top × raise_bps / 10000⌉, raise_min, 1)` moves the end to `extend` blocks after itself; flag 1 allows accepting early. The first
terms for a coin stand until it moves. `raise_bps` is at most 10,000.

- **Which bids count** is settled when each one arrives and doesn't change later: it verifies, by the end as it stands then, at least `reserve`, for the coin's full name.
  Whether its coin is still unspent isn't asked here (an index would need every coin of the chain to know), only when a winner is named.
- **The winner** is the highest counted bid that is still live after the end; of two equal ones, the earlier. A bidder can withdraw by spending their coin, and the
  next one leads.
- **Nobody is forced.** The owner still has to sign the winning bid, and may sell or move the item instead. The chain decides the sale; an index only says
  whether the owner kept the terms.

**Miner fees.** A bid's fee is fixed when it is signed. On a chain where fees jump, bid coins should hold some extra, or
the seller can speed the sale up by spending their output.

### 6.1 Offers on a whole collection

"500 for any item of this collection." The chain can't see which coins hold an item, so no single signature can say that safely: a seller could hand over
an empty coin and take the money. A bid therefore always names one item. An offer (kind 8) is a **notice** that one coin stands behind bids on many. It moves nothing.

- It names the collection by its manifest. The coin is `A:0`, as in a bid: the carrier's input 0 spends an output of `A` that isn't output 0, has **exactly
  the script of `A:0`**, and is signed as in §3.4. So nobody can offer with somebody else's coin.
- It counts if `A:0` is worth at least `price`, and is at a kind of address that can hold an item here. `price` is at least `min_output`. Flag 1: the royalty
  comes out of the price, as in a bid. Other flags are void.
- A newer offer from the same coin for the same collection takes its place. It ends when the coin is spent, which is how to withdraw it. As with bids, whether
  the coin is unspent is asked when the offer is shown, not when it comes.
- It is shown while the collection is `verified`, and with flag 1 only if there is a royalty.

**How an owner takes it:**

1. **There is a signed bid for the item**: accept it, as in §6. The buyer can be offline. It may be on the chain, or handed over by the buyer or any market as the
   80 bytes of the bid followed by the txid of `A` (32 bytes, as transactions write it). Check it like any bid. Its sale counts the same.
2. **There is none**: list the item for what the offer leaves the seller. The buyer's wallet can fill that ask, and so can anybody else. The seller is paid the same.

**An offer is a promise, not a bid.** The buyer can stay away or spend the coin. An index and a market MUST show it apart from bids, never as an item's best bid, and say which items have a
signed bid and how many other offers the coin stands behind. A lower offer doesn't undo a bid signed at a higher price: only spending the coin does.
A bid also ends when its item moves, so a wallet that wants its offer to stay ready signs again for the new coin.

## 7. Exclusive listings

Like a listing with a realtor. For a limited time a sale also needs the **agent's** signature: a market, the creator, or
whoever the seller picks. The item moves to a P2SH address (or P2WSH, where SegWit is active) of this script:

```
<fee_bps, 2 bytes> OP_DROP
OP_IF    OP_2 <seller> <agent> OP_2 OP_CHECKMULTISIG
OP_ELSE  <until> OP_CHECKLOCKTIMEVERIFY OP_DROP <seller> OP_CHECKSIG
OP_ENDIF
```

`until` is a block height, minimally pushed, from the chain's `exclusive_from`. `fee_bps` is at most 2,000. Both are in the address, so nobody can
change them later. A kind 4 order publishes the terms, and must come before the ask.

- The ask is an ordinary ask with this script as script code, signed by `seller`; `pay_to` is P2PKH of the seller's key.
- **It is on the chain for everyone to see**, and any market can bring the buyer. The seller's signature alone moves nothing.
- The agent's fee is `net × fee_bps / 10000`, on top of `net`, to P2PKH of the agent's key. Whoever brought the buyer adds their own output, and the buyer sees it before signing.
- The agent checks the finished sale (item to the buyer, `net`, royalty, fee) and signs with `01`, **never `83`**, which would leave the other outputs open.
- Sale: `OP_0 <seller sig> <agent sig> OP_1 <script>`. From `until` the seller alone: `<sig> OP_0 <script>`. In a P2WSH
  witness the same items, with the byte `01` for OP_1 and an empty one for OP_0.

| Who | Can | Cannot |
| --- | --- | --- |
| Agent | refuse until the date; fill any price the seller ever signed for this coin; sign a sale that skips the royalty | take the item, or pay the seller less than they signed |
| Seller | take the item back from `until`, and then sell without fees | go around the agent before |
| Buyer, other markets | ask the agent to sign | change or drop an output after |

A creator who doesn't trust a market with the royalty should be the agent. Wallets MUST build the script themselves, compare the
address, keep the script (**without it the item is lost**), show `until` as a date, and warn above 90 days.

## 8. Royalties and venue fees

- **Royalty**: the address and `royalty_bps` (at most 2,500) of the item's **verified** collection
  ([collection-registry.md](collection-registry.md)). One claimed by anybody else is never owed. The creator
  approves it with a kind 7 order, the same way on every chain.
- **Several items on one coin**: the royalty is that of the sold item with the highest `royalty_bps`, the first in the order of §3.1 if equal, and what is left unpaid belongs to that item. A
  worthless item in front of a good one hides nothing.
- **Venue fee**: kind 5, set by the owner for one coin, at most 2,000 bps. The first stands until the coin moves. Not used on exclusive listings, which name their fee.

Each is `⌊price × bps / 10000⌋`; an amount under the chain's `min_output` can't be sent and is not owed. **On an ask the buyer pays them on top of
`net`. In a bid the royalty comes out of the price.** Markets MUST show the price, each fee and the total before the buyer signs.

## 9. Unpaid fees

An open listing can be filled without its fees. The sale is real and the buyer owns the item. What was skipped is added up, by the same rules everywhere,
from the chain alone.

**A balance opens** when an item is sold (§5 or §6) and an output is missing or short. For each sale in the transaction, in input order, and each fee it
owes (royalty, then agent, then venue):

- owed: as in §8, by the terms in force at that block. The royalty counts for asks and bids; the venue fee for asks;
- paid: what the transaction's outputs give that address, not counting the outputs that pay sellers, and **no output counted twice**;
- the rest is the balance: `{item, sale txid, input, for, to, left}`.

**It belongs to the item**, not to a wallet, because a new wallet is free.

**It is paid** by any transaction, from anybody, with a kind 6 order naming the sale and input, and outputs to the address owed. Part payments count. If that
transaction is itself a sale, its own fees are counted first. So a market can add the old balance to the next sale and be done.

**It is let go** when a kind 6 order comes from the address that is owed (§3.4).

**What an index must do:** keep balances through every later sale and move, undo them with their block, and give those of every item on the coin with its
listing.

**What a market must do:** show the balance *before* anybody buys, saying which sale left it. A later owner may have done nothing wrong.

**What a market may do:** refuse to list the item until it is paid, collect it with the next sale, or only show it. This is each market's own rule. UMP
never makes a sale invalid, never changes an owner, and adds no interest.

**What it can't see:** a sale that was never listed, a private deal, a price paid partly elsewhere. A plain move is never treated as a sale. This makes skipping fees cost something. It is not a lock.

## 10. Safety

- **A signature is a bearer order.** Anyone can fill any price ever signed for a coin until it moves. Wallets MUST say so, and warn when an item with an old, cheaper signature is listed again.
- **The index can be wrong or leave things out. It can't forge an order**, if the buyer's wallet rebuilds the hash and checks the signature itself.
- **Waiting sales can be replaced.** On chains with replaceable transactions, somebody can outbid the fee of a sale that isn't mined. The seller is paid the same; the first buyer isn't. An exclusive listing prevents it, because the agent signs one buyer's sale.
- **Two orders with one name can't exist**: every rule is checked against the coin's full name and value.
- **Shibacoin**: some miners' old software refuses about 1 good signature in 250. Wallets should sign again with another nonce (see ARCADE's `oldtables.rs`).
- Litecoin and Junkcoin: an item sent into the private side chain (MWEB) is lost to the index.

## 11. How it was checked

- `reference/ump.py` and `reference/ump_index.py`: Python, nothing to install. `python3 reference/ump.py check vectors/ump_vectors.json`.
- `tools/ump-consensus` ran **374 signed transactions on 21 networks**, all with the expected result: listings, timed listings, bids and
  exclusive listings for each kind of address, and attempts to cheat each one. 18 of them are judged by Bitcoin Core's consensus library with that chain's rules, the two ARCADE networks by
  ARCADE's own script code. Kotia's 6 are checked by ARCADE's wallet code only, which is not Kotia's node.
- `tools/regtest_doge.py`: **every operation on a private chain with a real Dogecoin Core 1.14.9** that relays only standard transactions: listings, repricing, cancelling, timed and falling
  prices, bids, withdrawals, auctions, royalties, venue fees, unpaid fees paid and let go, and exclusive listings. 47 checks, 10 of them things the node must refuse.
- `tools/fuzz_index.py`: the index was fed 886 blocks of random and hostile transactions on Dogecoin, Bitcoin, Litecoin and Luckycoin: no crash, and taking blocks back and applying them again gave the same state.
- Not done: collection offers (§6.1) on a real node, only in the reference index; a sale on any live network, relay rules of the nodes of chains other than Dogecoin, a second index written by somebody else.

## 12. What still needs work

Before the draft label goes, in this order. Done means shown with a transaction, a test or a second program, not only written down.

| | What | Where it stands |
| --- | --- | --- |
| 1 | **A real sale**: ask, fill, bid, exclusive listing, unpaid fee paid | All of it works on a private Dogecoin chain. Nothing sent to a live network |
| 2 | **What nodes relay**, not only accept in a block: fees, sizes, dust, the exclusive script | Dogecoin Core 1.14.9: done, except the lowest fee that works. Other chains: needs each one's own node |
| 3 | **Collections joined to the index** | The approval, the rules and the royalty are tested apart. The index is still *given* the verified collections; it must work them out from the blocks |
| 4 | **A second index by somebody else**, compared by `digest` at each block | None. Until then a wrong reading of this text could go unseen |
| 5 | **A wallet** that signs asks, checks everything on the coin, and warns about old signatures | None |
| 6 | **Asking an agent to sign** an exclusive sale | No shared way yet. Each agent would invent one |
| 7 | **A review by an outsider** who knows Bitcoin scripts | None. So far: the author's side, and automatic reviews |
| 8 | **An index that can run for years**: a database, fast lookups, limits on spam | The one here keeps everything in memory |

Can wait: Kotia's node and who indexes inscriptions on Kotia and ARCADE; public mints ([ÐMP had a draft](archive/drop-rules.md)); traits, which don't affect a sale.

## 13. Where it comes from

Ordinals (Casey Rodarmor), Doginals (apezord), OpenOrdex's seller signature, and ÐMP ([README](README.md#where-this-came-from)). Chain
facts from ARCADE's source. Exclusive listings and the unpaid balance came out of a talk in ARCADE's community, where people
asked for a market that works like a realtor and for a tally of fees owed. CC0.
