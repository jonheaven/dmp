# Why UMP is the way it is

Every big decision, what else we could have done, and what it costs us. If you think one is wrong, [open an issue](https://github.com/jonheaven/ump/issues) with
the case it gets wrong. The rules themselves are in [UMP.md](UMP.md).

## Which chains

### Why can't a Doginal sell on Litecoin?

Because a Doginal is a particular piece of Dogecoin. Litecoin doesn't know it exists. People mean one of three things by the question:

| | |
| --- | --- |
| **Move it to Litecoin** | Not possible. You can lock the original and issue a stand-in, and then the buyer owns a promise by whoever holds the real one. Bridges that do this have been robbed many times |
| **Show it on a Litecoin market** | Yes. Any site can read Dogecoin's book. The sale still happens on Dogecoin, for DOGE |
| **Pay for it in LTC** | Possible with a swap, but it is a different kind of trade (next question) |

### Why no cross-chain swaps?

A UMP sale is one transaction: everything happens or nothing does. The seller signs once and can go offline. A swap needs several transactions on two chains with
deadlines, both people have to be there to finish it, and either can lock up the other's coins and walk away.

There is an easier way to the same result: change LTC to DOGE first, then buy as usual. A market can put both behind one button, and the seller, the listing and
UMP stay the same. Swaps could be an add-on one day, if people who trade with UMP ask for them.

### Why these chains, and not Ethereum or Solana?

UMP works by signing one input and one output of a transaction. Chains with accounts and contracts have no such thing, and they already have ways to do this.
A chain fits if it has Bitcoin's kind of transactions and `SINGLE | ANYONECANPAY` signatures.

### Doesn't Bitcoin already have this?

It has parts of it. Most markets there keep their own private book. The nearest thing to an open one is [OpenOrdex](https://github.com/orenyomtov/openordex), which
shares signed listings over Nostr: free to post, but kept by relay servers, which can drop them. We found no standard that keeps the listings on Bitcoin itself. If you know one, tell us.

A private book can also go away with its company. Magic Eden [closed its Bitcoin market in March 2026](https://nftnewstoday.com/2026/03/02/magic-eden-pivots-sunsetting-bitcoin-and-evm-support-to-focus-on-solana-and-igaming/).

### Isn't it too expensive on Bitcoin?

Sometimes. A listing is about 205 vB, so:

| Fee rate | One listing | In dollars, at $49,302 for 1 BTC |
| --- | --- | --- |
| 1 sat/vB, the normal rate on 26 December 2026 | 205 sats | $0.10 |
| 50 sat/vB, a busy time | 10,250 sats | $5 |

Raising a price or cancelling takes another transaction. That is fine for an item worth hundreds of dollars, and a bad deal for one worth five when blocks are full.

### So does it make sense on every chain?

It *works* on all of them. It makes the most sense where a transaction costs almost nothing and no big market is in place.

| | |
| --- | --- |
| **Best fit** | Dogecoin, and cheap chains with inscriptions and few markets: Pepecoin, Bellscoin, Luckycoin, Junkcoin and others like them. Litecoin and DigiByte are cheap too |
| **For the pricier items** | Bitcoin. Its markets are established and fees jump. We don't expect to replace them |
| **Not yet** | Kotia and ARCADE, until somebody indexes inscriptions there |

Supporting Bitcoin costs little, because Litecoin, DigiByte and others need the same SegWit and Taproot code. We start with Dogecoin, and a chain where nobody uses UMP does no harm to the rest.

### Why one format, and not one for each chain?

So that supporting a second chain is a small job. Everything that differs is a row in [chains.json](chains/chains.json).
**The cost:** the format can only use what all of them have, and a few chains get less. Wojakcoin and Kotia have no exclusive listings.

## The order book

### Why put listings on the chain at all?

A listing in a company's database is shown by that company, for as long as it likes. When the Doginals market split between two companies, a listing on one wasn't
on the other. On the chain there is one book that every market can read and nobody can edit.
**The cost:** every listing costs a transaction, and everybody can see it. On a chain with high fees that matters for cheap items.

### Can't a market just share listings with an API, or by private message?

It can, and a signature sent privately works just as well. That is outside UMP: the point here is a book anybody can rebuild from the chain. Only listings on the
chain are in it.

### Why 80 bytes in an OP_RETURN, and not an inscription?

One small transaction instead of two, nothing left behind for nodes to keep, and 80 bytes is what ordinary nodes have long passed on. A signature is 64 bytes, which
leaves 16 for the item, the price and the rest.
**The cost:** no room for text, and prices have eight digits.

### Why is an item named with only 6 bytes?

The full name takes 36, which doesn't fit. The signature covers the full name, so a wrong match fails the check. Two coins that share the 6 bytes can't make an
order sell the wrong item.

### Why is the price the lowest one ever signed?

Because that is the truth. An old signature works until the item moves, and anybody can use it. An index that shows only the newest price would show 100 while
somebody buys for 50. **The cost:** raising a price takes a move of the item.

### Why is moving the item the only way to cancel?

It is the only cancel the chain enforces. A "cancelled" note would make a listing look gone while its signature still works.

### Why are bids backed by a real coin?

So that a bid can be accepted at once, without asking the bidder again. The coin stays at the bidder's own address, and spending it withdraws the bid. Nobody holds it for them.

### Why isn't an offer on a whole collection a real bid?

Because the chain can't tell a collection's item from an empty coin. A signature that said "any item of this collection" could be filled with nothing, and the money would be gone.
So the money is always behind bids that each name one item, and the offer is a small public notice that those bids exist, or will be signed.

| Instead we could have | Why not |
| --- | --- |
| Put a bid for every item on the chain | Firm for everybody, but about 0.01 Ð each on Dogecoin: 100 Ð for 10,000 items. A bid also ends when its item moves |
| Pack all the bids into one inscription | By our estimate 8 to 9 Ð for 10,000, a second way to write orders, and it goes stale the same way |
| Lock the money with an agent who checks the item | Works, but the agent could take the money |
| Leave offers to each market | Then only that market's visitors see them, which is what UMP is meant to end |

**The cost:** where no bid is signed, the buyer can back out. That is why it must be shown as a promise, and why an owner can simply list at that price instead of waiting.

## Fees and royalties

### Why don't you enforce royalties?

Nobody can on every sale. An owner can always give an item away and be paid some other way, on any chain. We would rather say so than promise it.
What UMP does instead:

- **Exclusive listings** make fees unavoidable for that listing, because the agent signs only a sale that pays them.
- **Bids** that include the royalty can't be accepted without paying it.
- **Open listings** show the fees, and what a sale skips is counted.

### Why count unpaid fees if you can't collect them?

It makes skipping them visible and gives each market the choice: show it, collect it with the next sale, or refuse the item. The idea came from ARCADE's community.

### Why does the unpaid fee stay with the item, and not the person who skipped it?

A new wallet is free, so a tally on wallets would catch nobody. **The cost is real:** a later buyer may see a balance they didn't make. That is why it must be shown
before they buy, why anybody can pay it, why the one who is owed can let it go, and why it never blocks a sale by itself.

### Why doesn't UMP make a sale with skipped fees invalid?

The chain has already moved the item and the money. An index that calls the old owner the owner would just be wrong.

### Can a market still list something exclusively?

Yes, and in public. The listing is on the chain for everyone to see, and the sale needs the market's signature until a date the seller picked. The agent can't take the item or pay
the seller less. **The cost:** until that date the agent can refuse, so pick one you trust to answer. After it, the seller can take the item back alone.

### Why a cap on fees?

An unlimited fee is a way to trick people. We picked 20% for a market or agent and
25% for a creator: high enough not to get in anybody's way, low enough that a wallet can't be tricked into signing away the sale.

## Collections

### Why does a creator approve with a transaction, and not a signed message?

Each chain signs messages in its own way, and Taproot and SegWit addresses in others again. A transaction works the same everywhere and the network has already
checked it. We also looked at using the inscription's own transaction and dropped it: on some chains its signature doesn't cover the content.
**The cost:** the creator pays for one small transaction.

### Who decides which collection is the real one?

The chain. A collection is `verified` when its creator holds or made its parent, or inscribed more than half of it. Everything else is `community`, and its
royalty is never owed. No list of ours or anybody's can change that.
**The cost:** some old collections, minted straight to their buyers, can't be verified this way.

## The council

We put every decision to five points of view. **These are our own questions, asked the way we think these people would ask them from what they have said in
public. None of them took part, saw this, or agreed to anything.**

| Decision | Satoshi Nakamoto | Casey Rodarmor | CZ | Vitalik Buterin | Elon Musk |
| --- | --- | --- | --- | --- | --- |
| Each sale stays on one chain | For | For: the item *is* that chain | **Doubts:** people want to pay with what they hold | For: bridges are the weak point | **Doubts:** the button should just work |
| Listings on the chain | For | For, if they stay small | For | For | For |
| Lowest signed price wins | For: it's what the signature says | For | **Doubts:** sellers will be surprised | For | For |
| No promise to enforce royalties | For | For | For, if fees are shown | For: don't promise what you can't check | For |
| Unpaid fees stay with the item | **Against:** a debt the chain doesn't know | **Doubts:** marks a clean item | For: markets need it | **Doubts:** the next owner did nothing | For, if it's one line |
| Exclusive listings | For: the seller gets out by date | For | For | For, if the agent can't take the item | For |
| Collection offers as a notice | For: it's called a promise, and money only follows a signature | For: 41 bytes | **Doubts:** wants every offer firm | For, if it's kept apart from real bids | For: one offer, every market |
| Approval by a transaction | For | For | **Doubts:** one more step | For: same proof everywhere | **Doubts:** one more step |
| Dropping ÐMP | For | For: one format | For | For, while nobody depends on it | For |
| The name | For | For | For | For | **Doubts:** nobody knows "UTXO" |

**Where they disagree, and who won**

- **Paying with another coin.** CZ and Elon are right about the button and lose on the protocol: a market changes the coins first, and the listing stays simple.
- **Unpaid fees.** The closest call. CZ wins on having the tally, because markets would otherwise each keep their own. Satoshi, Casey and Vitalik win on its limits: it never
  makes a sale invalid, never changes an owner, adds no interest, must be shown *before* anybody buys, and can be let go.
- **Collection offers.** CZ is right that a firm offer is better, and loses: making it firm for every item costs far more or needs somebody to hold the money. Signed bids give it wherever
  the buyer wants it.
- **The lowest price.** CZ's worry stays: wallets MUST warn a seller who lists again at a higher price without moving the item (UMP.md §10).
- **One more step for creators.** Satoshi and Vitalik win: a proof that works the same on every chain is worth one small transaction, once per collection.
- **The name.** Elon loses the name and wins how it's explained: say "UMP", then what it does.

**What would change our minds:** buyers staying away from items because of somebody else's unpaid fee; agents refusing to sign; or people asking for swaps after
real sales are happening.

## The project

### Why a start height?

Everybody's book starts empty at the same block, and ÐMP ends there. While UMP is a draft it also lets us fix a rule: set a later height, and no test order is left over that
means something else. It started at once on Dogecoin because only sales on the real network show whether it works. **The cost:** a tester may have to list again. Other chains have none yet, because a date without a wallet and an index means nothing.

### Why drop ÐMP instead of supporting both?

Nobody but its authors and testers used it. Two formats for one job would have to be explained and tested for ever. It is kept in [archive/](archive/README.md).

### Why "UTXO Marketplace Protocol"?

It says what it is: for chains with UTXOs, for markets, and a protocol rather than a company. "Doginals" in the old name left out every other chain.
**The cost:** few people know what a UTXO is, so say "UMP" and explain it as the same market rules on every chain.

### Is there a token, or a fee to UMP?

No. You pay the miners, the seller, and whatever royalty and market fee you were shown.

### Who controls it?

Nobody once it is in use: the rules are public domain, and an order is valid because the chain and the signature say so. While it is a draft, Jon Heaven decides, in public, in this
repo.

### Does it work today?

It is a draft. 374 signed sales and attempts to cheat went through node code with the right result ([how](UMP.md#11-how-it-was-checked)), and no sale has happened
on a live network. An older ÐMP listing was sold on Dogecoin in October 2026.
