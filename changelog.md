# Changelog

ÐMP's history is in [archive/changelog.md](archive/changelog.md).

## Draft (2026-12-26)

- **Logo** (2 January 2027), in [brand/](brand/README.md).
- **Orders are version 1** (`d2 1k`). ÐMP never launched, so this is still its first version. Draft orders written as `d2 2k` don't count.
- **Offers on a whole collection** (UMP.md §6.1): the new kind 8, a 41-byte notice that one coin stands behind bids on many items, so every market can show it. New call `/offers`.
- **ÐMP becomes UMP**, one protocol for the whole family of chains, Dogecoin included. Nobody but its authors and testers used ÐMP, so there is no second
  format to support. The old version is in [archive/](archive/README.md).
- **Start height on Dogecoin: 6,516,000** (27 December 2026), for tests with real items. ÐMP ends there. Test networks are open; other chains have none yet.
- **Every operation run on a real Dogecoin Core**, on a private chain with real inscriptions (`tools/regtest_doge.py`). Give it the address of
  your own index and it compares every answer with the reference index, block by block.
- **Auctions:** a bid counts if it verifies when it comes; that its coin is unspent matters only for winning. An index no longer needs every coin of the chain.
- **Several items on one coin:** only those that leave the seller are sold and owe fees, and a sale names all of them (`items`). A bundle is listed
  in the collection of each of its items.
- **Closed a loophole:** a worthless item in front of a good one on the same coin hid its royalty and its unpaid fees.
- **[WHY.md](WHY.md)**: the reason for each decision, what else was considered, and what it costs.
- **UMP.md stands alone**: item movement, timed asks and auctions are written out in it.
- **Collections on every chain** ([collection-registry.md](collection-registry.md)): a creator approves a manifest with a small transaction, the new kind 7,
  in place of a Dogecoin signed message.
- **[UMP.md](UMP.md)**: the 80-byte order, on 21 networks. SegWit and Taproot, amounts that fit any coin's price, and one rule for the price:
  the lowest one signed that still works.
- **Exclusive listings** (§7) and **unpaid fees** (§9).
- **[INDEX-API.md](INDEX-API.md)** and a working index.
- **[Collection traits](collection-traits.md)**: a real 10,000-piece list in 72 KB.
