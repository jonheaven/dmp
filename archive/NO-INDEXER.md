# Use ÐMP without running an indexer

You can show, buy, list, bid on and track ÐMP orders from a dApp, a wallet or a bot without running
an indexer. You read orders from any indexer that serves the read profile
([implementation-guide §11.1–§11.2](implementation-guide.md#11-api-surface)) and check every order
against the chain yourself before you sign. dogex serves the profile for free at:

```text
https://dogex.command.dog/api/dmp
```

`GET` that URL and it lists every path below. CORS is open and no key is needed.

**The one rule: the indexer finds, you check.** An indexer can hide a listing. It can't change one, as
long as you do the checks in [step 3](#3-check-before-you-sign). Skip them and you're trusting the
indexer with your coins.

## 1. Read the market

| You want | Call |
|---|---|
| Live listings, cheapest first, with signed orders | `GET /listings?status=active&sort=price_asc&include=order&limit=50` |
| Listings in one collection | `…&collection_id=<parent inscription id>` (or `dns`, `handles`, `dogemaps`, `dogebars`) |
| A price range | `…&min_price_koinu=100000000&max_price_koinu=500000000` |
| One seller's listings | `…&seller=<address>` |
| One listing and its order | `GET /listing/{inscription_id}` (404 = not listed) |
| What changed since block N | `GET /activity?from_block=N&limit=500` (see [§5](#5-stay-in-sync-bots-and-aggregators)) |
| Bids on a dog | `GET /bids/{inscription_id}` |
| Auctions | `GET /auctions?state=live` · `GET /auction/{inscription_id}` |
| Sales | `GET /sales?collection=<parent id>` · `GET /sales/{inscription_id}` |
| A share link or 80-byte order | `GET /order/{code}` |

Prices are whole koinu (1 Ð = 100,000,000 koinu), sent as strings. `include=order` saves you one
`/listing/{id}` call per row.

## 2. Get what you need to check

| You need | Call |
|---|---|
| The dog's parent transaction (to rebuild the seller's template) | `GET /api/tx/{txid}/raw`, or any node. Check that it hashes to `txid`; then the source doesn't matter. |
| Where the dog sits now | `GET /api/doginals/inscription/{id}`, plus a second source if you have one |
| Whether the coin is unspent | any node's `gettxout`, or `GET /owner-check/{inscription_id}` |
| dogex's opinion of an order | `POST /verify-order {order}`. This is a second opinion. Run your own checks too. |
| The canonical seller PSDT | `GET /psdt/{inscription_id}` |

The Python library does steps 1–2 for you: `pydoge.indexer.DogexClient` has `dmp_listings`,
`dmp_listing`, `dmp_activity`, `dmp_bids` and `dmp_verify_order`. The TypeScript code is in
`wowweb` (`lib/dmp-binary-order.ts`, the compact-order fill builder).

## 3. Check before you sign

Do all of these on your side, every time (ADR-018):

1. **Rebuild the seller's template** from the dog's parent transaction and verify `order.sig` over it
   (compact-orders §4–§5). If it doesn't verify, the order is fake.
2. **The dog is still at `order.utxo`**, by your own lookup, not only the indexer's.
3. **Sign only your own inputs, with `SIGHASH_ALL`.** Never sign anything an API hands you without
   decoding it first.
4. **The finished fill pays `order.pay_to` exactly the signed output** (§8), every fee the order
   declares, and puts the dog on your output by ord FIFO (§8.1).
5. **The total leaving your wallet is what you expected**: price + declared fees + network fee. Change
   comes back to you.
6. **Gas Rule**: the fill pays `ceil(bytes × 0.01 Ð/kB)` plus 0.01 Ð for each spendable output under
   0.01 Ð. Outputs under 0.001 Ð never relay.

`POST /buy/prepare {listInscriptionId, buyerAddress, buyerReceiveAddress}` builds an unsigned fill
for you. It's a convenience: decode it and run checks 3–6 before you sign.

## 4. Write: list, bid, buy, cancel

All writes are transactions you sign yourself. Nobody else ever holds your key.

| Action | What you sign | Spec |
|---|---|---|
| Buy | A fill of the compact order. `SIGHASH_ALL` on your inputs. | §8 |
| List | The seller template, signed `0x83` (`SINGLE\|ANYONECANPAY`). Publish it as a binary ask (one 80-byte OP_RETURN) or an inscribed compact order. | §4, §18, §20 |
| Bid | Lock a coin at your own address and sign the canonical fill. | §20.4 |
| Cancel a listing | Move the dog to your own address. That kills every old signature on it. | §8.2 |
| Cancel a bid | Spend the locked coin. | §20.4 |

Broadcast through `POST /api/tx/broadcast`. It refuses a transaction that would be stuck for paying
too little. Then confirm peers took it with `GET /api/tx/{txid}/status` (`propagation`). "In one
mempool" proves nothing. A sale is final after 6 confirmations.

`GET /binary/status` tells you whether binary orders count at the next block.

## 5. Stay in sync (bots and aggregators)

`GET /activity?from_block=N` returns `list`, `auction` and `settle` events from block N on, oldest
first. Every `list` event carries the order's **status now**, so a listing that was later cancelled or
moved shows that. A page always ends on a whole block. When `truncated` is true, ask again from
`next_from_block`.

Cancels and moves have no event of their own. Every few minutes, reconcile your copy against
`/listings?status=active`. Treat anything under 6 confirmations as reversible.

## 6. Bots: the L1-safe way to let a bot use your Dogecoin

Dogecoin has no covenants. No script can say "this key may spend 10 Ð a day". **On L1, the only
hard limit on a key is the coins it controls.** So the safe design keeps the bot's money and your
money in different places, and lets the chain enforce the boundary.

Here's the ladder, safest first:

| The bot needs to | Use | Worst case if the bot or its machine is compromised |
|---|---|---|
| Pay, tip, or pay for API calls | **A Ðrip tab** (ADR-023, ADR-025; `pydoge-mcp`). You fund a two-key tab with an expiry and a pre-signed refund. The bot taps within caps set on its machine, not by the model. | It loses at most what's left in the tab. Whatever it doesn't spend comes back to you when the tab closes. |
| Buy, list or bid on ÐMP | **An allowance key** (below) | It loses at most the allowance and anything it holds right now. |
| Anything else | Nothing. Don't give a bot your seed, your main WIF, or a server-side "bot wallet". | Everything you own. |

### The allowance key

1. **A separate key.** Make the bot its own key. If you derive it from your wallet's seed, use a
   **hardened** account path outside the range wallets hand out for ordinary accounts (Wow uses
   `m/44'/3'/(7000+N)'/0/0` for bot N). A leaked hardened child key reveals nothing
   about your other accounts. A non-hardened child plus your xpub reveals your whole wallet, so never
   use one. Your wallet can sweep the bot's account at any time without asking the bot. That's
   your kill switch.
2. **Fund only the budget.** Top it up in small amounts instead of one big deposit. The balance is the cap.
3. **Purchases land with you, not the bot.** Set `buyerReceiveAddress` to your own wallet so bought
   dogs never sit on the bot's key.
4. **Caps in code, not in the model.** Set a maximum price per item, a maximum spend per day, and a
   collection allowlist in config the bot can't change. If an LLM drives the bot, it never sees the
   key, and no tool takes or returns one (the `pydoge-mcp` pattern).
5. **Sighash allowlist.** Sign `SIGHASH_ALL` for your own coins, and `0x83` only for your own listing
   templates. Refuse every other type before the key is touched (`pydoge.sighash_policy` does this).
6. **Check every order** ([step 3](#3-check-before-you-sign)). Never price from the indexer alone.
   A hostile indexer can hide cheap listings so the floor looks higher. Your price cap is what
   protects you, not the indexer's floor.
7. **Gas Rule, guarded broadcast, watch propagation.** No raw `sendrawtransaction` path.

### What a bot's open orders can cost you

- **A listing** stays fillable by anyone at its price until the dog moves. To reprice, move the dog
  (one transaction), then list again. Never list below what you'd accept.
- **A bid** locks a coin. Any holder can accept it while the coin is unspent. Your exposure is the
  sum of your locked coins, so keep bids inside the allowance. Cancel by spending the coin.
- **Two buyers, one listing:** the first fill mined wins. The other is dropped by the network and its
  coins stay unspent. No money is lost, but the bot should say "missed" rather than retry blindly.

### Rate limits

dogex is free up to a rate limit. A bot that needs more can pay per call from its Ðrip tab (x402,
ADR-025), so its API spend has a hard ceiling too. Every client gets the same terms. There's no
private lane for bots.

## Serve the profile yourself

The quickest way is [book/](book/): one command beside your own Dogecoin Core, and you have the binary listings and bids
from the chain itself. It doesn't read inscribed orders, auctions or collections.

Running your own indexer? Serve the same paths ([implementation-guide §11.2](implementation-guide.md#112-dapp-read-profile))
and every dApp and bot written against dogex works with yours by changing one base URL.
