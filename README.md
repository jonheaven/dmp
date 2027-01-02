<picture>
  <source media="(prefers-color-scheme: dark)" srcset="brand/ump-logo-dark.svg">
  <img alt="UMP logo" src="brand/ump-logo-light.svg" width="160">
</picture>

# UMP: UTXO Marketplace Protocol

**Created by Jon Heaven. Born on Dogecoin, and being proven there first. Open to every chain like it.**

**The same open market for inscriptions, on each chain that works like Bitcoin.** A listing is 80 bytes on the chain itself, signed by the seller. Every market
can show it, anybody can fill it, and nobody can take it down.

UMP is [ÐMP](archive/README.md), Jon Heaven's Doginals Marketplace Protocol, adapted to the whole family: Bitcoin, Litecoin, Dogecoin, Pepecoin, DigiByte,
Bellscoin, Junkcoin, Luckycoin, Flopcoin, Shibacoin, Wojakcoin, Kotia and ARCADE.

> **Status: draft.** Tested with 374 signed sales and cheating attempts on 21 networks ([how](UMP.md#11-how-it-was-checked)), but no sale on a live network
> yet. On Dogecoin it starts at block **6,516,000**, 27 December 2026, so that it can be tested with real
> items. Use cheap ones: the rules can still change.

## How a sale works

1. The seller signs "this item in, this much paid to me" and puts that signature on the chain.
2. Every index finds it and checks it. The price is what the seller signed.
3. A buyer adds their coins and sends it. The item and the money change hands in one transaction, or not at all.

**Each sale stays on one chain.** A Doginal is sold on Dogecoin, for DOGE. A Litecoin inscription is sold on Litecoin, for LTC. UMP is not a bridge: it
doesn't move items between chains, or take one chain's coin for another chain's item. What is shared is the format, so a market that supports one chain
can add the others.

To cancel, the seller moves the item. No company, contract, server or token is in the middle.

## What it does about fees

- **Open listings:** anybody can fill them. Royalties and market fees are shown and added, and **what a sale skips is counted against the item** for all
  to see until it is paid or let go ([§9](UMP.md#9-unpaid-fees)).
- **Exclusive listings:** like a realtor. A market or the creator signs each sale too, so the fees can't be dropped ([§7](UMP.md#7-exclusive-listings)).

## Start here

| You are building | Read |
| --- | --- |
| **Nothing yet, and you have questions** | [WHY.md](WHY.md): why it works this way, and what each choice costs |
| **A market or a bot** | [INDEX-API.md](INDEX-API.md): one call per page, and what to check before a buyer signs |
| **An index** | [UMP.md](UMP.md), then [INDEX-API.md §5](INDEX-API.md#5-running-one) |
| **A wallet** | [UMP.md](UMP.md) §3 to §7 |
| **A collection** | [collection-registry.md](collection-registry.md), then [collection-traits.md](collection-traits.md) |

```bash
python3 reference/ump_index.py demo                      # a small working index on a made-up chain
curl http://127.0.0.1:8211/ump/v1/btc/market/cats

python3 reference/ump.py check vectors/ump_vectors.json  # Python 3, nothing to install
python3 reference/collection_registry.py check vectors/collection_registry_vectors.json
python3 reference/collection_traits.py check vectors/collection_traits_vectors.json
```

| Folder | |
| --- | --- |
| [chains/](chains/chains.json) | What differs from chain to chain. A new chain is a new row |
| [reference/](reference/) | The rules as code, and a working index |
| [vectors/](vectors/) | Test cases with the right answers, for your own code |
| [tools/ump-consensus/](tools/ump-consensus/) | Runs every signed sale through node code |
| [archive/](archive/README.md) | ÐMP's drafts: the same protocol when it was for Dogecoin only. Don't build on them |

## Where this came from

**The idea is Jon Heaven's.** Doginals live on a chain nobody owns, but the markets for them were run by companies, each with its own private book. When the
market split between Doge Labs and Doggy Market, a listing on one wasn't on the other. ÐMP was the answer: put the listings on Dogecoin, so there is one book.
Jon came to it from what was happening on Dogecoin, without knowing what had been done for Bitcoin Ordinals, and studied that later.

| Date (UTC) | |
| --- | --- |
| 31 August 2026 | First public version of ÐMP |
| 24 October 2026 | First ÐMP 1.0 listing filled on mainnet: 6.9 Ð, block 6,427,853, transaction `11a4847a75fc211ec297be8f5312144515b376266b09e912d5c0c771a24cb44e` |
| 16 December 2026 | A whole listing in 80 bytes |
| 26 December 2026 | ÐMP becomes UMP, for every chain |

It builds on:

- **Ordinals**, by Casey Rodarmor, and **[Doginals](https://github.com/apezord/doginals)**, by apezord.
- **The seller's signature**, which Ordinals and Doginals markets already used. [OpenOrdex](https://github.com/orenyomtov/openordex) published it as open
  source for Bitcoin in February 2023. ÐMP put it on the chain.
- **Order books on a chain**: [Counterparty](https://github.com/CounterpartyXCP/counterparty-core) and
  [Dogeparty](https://github.com/DogepartyXDP/Documentation), for their own tokens.
- **ARCADE**, whose source has the facts of all these chains in one place, and whose community asked for the realtor and the fee tally.

If something here started with you and we missed it, [open an issue](https://github.com/jonheaven/ump/issues).

## Author and license

Jon Heaven: GitHub [@jonheaven](https://github.com/jonheaven), X [@jontype](https://x.com/jontype). [CC0](LICENSE): no permission or credit needed. A line is
appreciated:

```text
Order book: UMP by Jon Heaven, https://github.com/jonheaven/ump
```
