# Testing Plan

This project is now in active implementation mode.

The goal of testing is simple: multiple independent indexers should be able to read chain data alone and converge on the same ÐMP market state.

## Where To Test

- Preferred: Dogecoin testnet if inscription tooling is available.
- Fallback: low-value mainnet testing with intentionally small DOGE amounts.
- Use throwaway wallets and test inscriptions where possible.

## Basic Process

1. Create or obtain low-value test inscriptions.
2. Inscribe ÐMP ops in a known order.
3. Record txids, inscription ids, timestamps, and expected final state.
4. Run at least two independent indexers against the same chain data.
5. Compare whether both indexers reach the same active listings, offers, auctions, settlements, and provenance-gap flags.

## Suggested Test Cases

### 1. Fixed-Price Listing

- Inscribe `list`
- Verify listing becomes active
- Spend inscription UTXO without settle
- Verify auto-invalidation

### 2. Auction - time_based

- Inscribe `auction` with `auction_mode = time_based`
- Add multiple bids
- Settle only after expiry
- Verify winner and final state

### 3. Auction - seller_can_accept_early

- Inscribe `auction` with `auction_mode = seller_can_accept_early`
- Add bid before expiry
- Settle before expiry
- Verify indexers accept the early settlement

### 4. Auction - no_early_accept

- Inscribe `auction` with `auction_mode = no_early_accept`
- Attempt pre-expiry settle
- Verify indexers reject it
- Settle after expiry and confirm valid result

### 5. Private Offer Negotiation

- Inscribe `offer`
- Inscribe `counteroffer`
- Inscribe `accept`
- Inscribe `decline` on a separate branch if needed
- Verify only one terminal negotiation path remains valid

### 6. Settlement With PSDT/PSBT Workflow

- Keep PSBT/PSDT transport off-protocol
- Broadcast final Dogecoin settlement transaction
- Inscribe `settle` with `settlement_txid`
- Verify indexers validate settlement against the confirmed transaction

### 7. Collection Manifest

- Inscribe `collection`
- If applicable, inscribe `collection-update`
- Verify collection signature rules and membership handling match across indexers

### 8. Raw Transfer / Provenance Gap

- Move inscription ownership without valid ÐMP settlement path
- Verify indexers flag `provenance_gap`
- Confirm both indexers report the same gap state

### 9. Binary orders: several things in one block

Orders apply in chain order inside a block too (compact-orders §6.1, §20.2). Indexes get these wrong when they read
their stored state and not what the block has already changed:

- A listing and its sale in one block: the dog is sold, not for sale.
- Two asks for one dog in one block: the second counts only if it isn't dearer than the first.
- Two timed asks that open at the same block: same rule.
- A bid and its sale in one block: sold to that bidder.
- A dog moved, then an ask for the coin it left, in one block: void.
- A dog moved, then an ask for the coin it moved to, in one block: void. The coin has to be from an earlier block (§20.2).

### 10. What the buyer does next

A sale is settled at 6 confirmations of the sale itself (§8.2). Each of these within those 6 blocks changes nothing:

- the buyer moves the dog;
- the buyer lists it again;
- the dog is sold a second time. Both sales are kept.

### 11. Two inscriptions on one koinu

An ask means "the inscription at the lowest offset on the outpoint" (§20.3). A second inscription made on a koinu that
already holds one gives two at the same offset. The order means the **oldest** (ADR-043, 2026-12-25). The coin, the price
and the sale are the same either way; only the name in the book differs. Check all three:

- the newer one is made straight on top of the older: the older is named;
- the dog moves several times in between: still the older;
- a newer inscription at a *lower* offset than an old one: the lower offset is named, whatever its age.

`book/book.test.mjs` runs these on made-up chains. `node book/dmp-book.mjs compare <index>` compares two live books.

## Expected Outcome

Successful testing means:

- independent indexers converge on the same market state
- settlement validity matches on-chain transaction reality
- provenance-gap detection is consistent
- collection and negotiation behavior is deterministic

If two independent implementations disagree, treat that as a spec or implementation bug and resolve it before broader production rollout.