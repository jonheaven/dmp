# ÐMP Exclusive Listing (draft)

**Status:** draft for review. Not adopted, not implemented, not yet tried on testnet. Optional: open listings stay the default,
and nothing in [compact-orders.md](compact-orders.md) changes. Today's indexers reject an order for this kind of address (§5.4
there allows other scripts only), so nobody can misread one.

## 1. The problem

On an open listing the seller signs only their own payout. Whoever builds the sale can leave out the royalty and the venue's
fee and keep that money. Indexers flag it (`royalty_ok`, `listing_fee_ok`); they cannot stop it.

An exclusive listing works like a listing with a realtor. For a limited time a sale also needs the **agent's** signature, and
the agent signs only a finished sale that pays everyone. The agent can be a marketplace, the creator, or anyone the seller picks.

- The agent **cannot take the dog**: every spend before the date needs the seller's signature too.
- A buyer **cannot leave the fees out**: that needs a new signature from the agent.
- The seller **gets the dog back alone** after a date fixed in the address, even if the agent has disappeared.
- The seller signs **once** and can go offline. Any venue may show the order and bring a buyer.

**What it does not do.** It covers sales made while the dog is at this address. It is not a royalty on every resale: the
buyer receives the dog at an ordinary address, and an owner can always deal privately. Dogecoin has no rule that follows a coin.

## 2. The address

A P2SH address of this script. `seller` and `agent` are two different compressed public keys (33 bytes).

```
OP_IF
    OP_2 <seller> <agent> OP_2 OP_CHECKMULTISIG
OP_ELSE
    <until> OP_CHECKLOCKTIMEVERIFY OP_DROP <seller> OP_CHECKSIG
OP_ENDIF
```

`until` is a block height, minimally encoded, from 3,464,751 (mainnet, where OP_CHECKLOCKTIMEVERIFY began) to 499,999,999.
Wallets SHOULD refuse one more than 90 days ahead unless the seller confirms it, and MUST show it as a date.

Before the dog is sent there, the seller's wallet MUST build the script itself from its own key, the agent's key and the date,
and compare the address. It MUST keep the script: **without it the dog cannot be spent by anyone.**

## 3. The order

The seller signs the ordinary compact order signature ([compact-orders.md](compact-orders.md) §5.2, hashtype `0x83`) with this
script as `scriptCode`. It locks the dog, and the seller's `net` at the same index. Price, royalty and fees are those of §4.1
there.

The order MAY be public. The seller's signature is not enough to spend the dog.

## 4. The sale

1. A venue builds the fill of compact-orders.md §8: the dog to the buyer, `net` to the seller, then the royalty, listing and
   settlement outputs. The buyer signs their inputs with `SIGHASH_ALL`.
2. The agent checks the **whole** transaction: the dog, with everything inscribed on that coin, goes to the buyer; the seller
   is paid what the order says; every fee the order declares is there, in full, to the right address.
3. The agent signs the dog's input with `SIGHASH_ALL` (`0x01`) and nothing else, and it can be sent.

The agent's hashtype MUST be `0x01`. With `0x83` it would leave out the other outputs, and the fees could be dropped again.
The agent MUST NOT publish a signature for an unfinished sale.

```
sale       OP_0 <seller sig, 0x83> <agent sig, 0x01> OP_1 <script>
take back  <seller sig, 0x01> OP_0 <script>        nLockTime >= until, input sequence below 0xffffffff
end early  OP_0 <seller sig, 0x01> <agent sig, 0x01> OP_1 <script>
```

## 5. What each side trusts the other with

| Who | Can | Cannot |
| --- | --- | --- |
| Agent | Refuse or be offline until the date. Sign a sale that skips someone's fee. Fill any order the seller signed for this coin, an old cheaper one included | Take the dog, or pay the seller less than an order they signed |
| Seller | Take the dog back after the date and sell it without fees | Sell around the agent before the date |
| Buyer or another venue | Ask for the agent's signature | Change or drop any output after it |

- **The agent keeps the promise, the chain keeps the agent honest with the seller.** A creator who doesn't trust a venue to pay
  royalties should be the agent, or check `royalty_ok` on what that venue signs.
- **Lowering a price** is a new order. **Raising it** is not safe until the coin moves, because the old signature still works
  with the agent's. Ending early and listing again is the way.
- **After the date** the seller's old signatures still work with the agent's until the dog moves. Wallets SHOULD remind the
  seller to take it back.
- **Refusals.** A venue SHOULD publish what it refuses to sign. The date is the seller's remedy, so shorter is safer.
- Moving the dog in and out costs a transaction each, and P2SH hides the script until the first order or spend shows it.

## 6. For indexers, if adopted

The script would be one more template in compact-orders.md §5.4, with the seller's key as the order key. A dog sent to such an
address has **not** been sold, and taking it back is not a sale. Venues show "exclusive with *agent* until *date*". The
fee flags work as they do today.

## 7. Open questions

1. Should the creator be able to be a second agent (seller, venue and creator all sign)? It protects royalties from the venue
   but adds someone who can be offline.
2. One maximum length for everyone, or a wallet warning as above?
3. How does a venue ask an agent for a signature? It needs a small common request format, or each agent invents one.
4. Testnet: a sale, a refused short sale, a take-back one block early and on time, and an early end.

## 8. Reference

`python3 reference/exclusive_listing.py check` builds the script and signs a sale, then tries to cheat it. It checks the
signatures and script rules itself; it is not Dogecoin Core, so it does not replace the testnet run.
