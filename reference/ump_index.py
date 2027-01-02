#!/usr/bin/env python3
"""A whole UMP index in one file (INDEX-API.md): feed it blocks, ask it what a marketplace needs.

  ump_index.py demo [port]      # a made-up chain with listings, bids and an unpaid royalty, served on 127.0.0.1

It keeps everything in memory. A real index keeps the same tables in a database; INDEX-API.md §5 names them. New
inscriptions come from the chain's inscription index, in block["items"]; from there this follows them itself."""
import copy, hashlib, json, os, struct, sys
from urllib.parse import parse_qs, unquote, urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ump as U

KEEP = 100          # blocks that can be undone
MOST_IDS, MOST_ROWS = 500, 500
BASE = "/ump/v1/"
STATE = ("coins", "made", "at", "where", "names", "asks", "bids", "venue", "auctions", "exclusive", "owed", "approvals", "offers", "events", "blocks", "refs")


def txid(t): return U.sha256d(U.ser_tx(t, witness=False))
def shown(b): return b[::-1].hex()


class Index:
    def __init__(self, chain, collections=None, starts=None):
        """collections: {id: {"members": set of item ids, "royalty": None or (script, bps)}}, verified ones only.
        starts: the first block whose orders count, for tests; else the chain's own (UMP.md §2)."""
        self.starts = U.CHAINS[chain]["starts"] if starts is None else starts
        self.chain, self.collections = chain, collections or {}
        self.coins = {}      # (txid, vout) -> {prev, vout, value, script}: every unspent coin
        self.made = {}       # the same, spent ones too: what a bid is checked against when it comes
        self.at = {}         # coin -> [(age, item, offset)]: what sits on it, oldest first
        self.where = {}      # item -> coin
        self.names = {}      # item -> age
        self.refs = {}       # (first 6 bytes, vout) -> coins that hold an item
        self.asks, self.bids, self.venue, self.auctions = {}, {}, {}, {}   # by coin
        self.exclusive = {}  # coin script -> terms
        self.owed = {}       # item -> [balances]
        self.approvals = {}  # item -> [(height, script)]: who approved a manifest, for collection_registry.py
        self.offers = {}     # coin that pays -> {collection: offer}
        self.events, self.blocks, self.undo_log = [], [], []

    # ── following the chain ──
    @property
    def height(self): return self.blocks[-1]["height"] if self.blocks else -1

    def apply(self, block):
        """block: {height, hash, prev, time, txs, items}. Items revealed: {id, txid, vout, offset}."""
        if self.blocks and (block["prev"], block["height"]) != (self.blocks[-1]["hash"], self.height + 1):
            raise ValueError("not the next block: undo first")
        self.undo_log = self.undo_log[1 - KEEP:] + [copy.deepcopy({k: getattr(self, k) for k in STATE})]
        self.blocks.append({k: block[k] for k in ("height", "hash", "time")})
        born = {}
        for i in block.get("items", []): born.setdefault(i["txid"], []).append(i)
        for n, t in enumerate(block["txs"]):
            me = txid(t)
            first = self.coins.get((t["ins"][0]["prev"], t["ins"][0]["vout"])) if t["ins"] else None
            order = U.carrier_of(t) if self.open else None
            self._move(t, me, order)
            for i in born.get(me, []):
                self.names[i["id"]] = len(self.names)
                self._put(i["id"], (me, i["vout"]), i["offset"])
            if order: self._order(t, me, order, first)

    @property
    def open(self): return self.starts is not None and self.height >= self.starts

    def undo(self):
        for k, v in self.undo_log.pop().items(): setattr(self, k, v)

    def _event(self, kind, item, **more):
        h = self.height
        n = self.events[-1]["n"] + 1 if self.events and self.events[-1]["height"] == h else 0
        more.setdefault("items", [item])
        self.events.append(dict(height=h, n=n, event=kind, item=item, collection=self.collection(item), **more))

    def _put(self, item, coin, offset):
        self.where[item] = coin
        self.at.setdefault(coin, []).append((self.names[item], item, offset))
        self.at[coin].sort()
        self.refs.setdefault((coin[0][:6], coin[1]), set()).add(coin)

    def named(self, coin):
        """The item an order on this coin is called by: lowest offset, then oldest."""
        return min(self.at[coin], key=lambda r: (r[2], r[0]))[1]

    def collection(self, item):
        return next((c for c, v in sorted(self.collections.items()) if item in v["members"]), None)

    def royalty(self, item):
        c = self.collection(item)
        return self.collections[c]["royalty"] if c else None

    def owing(self, coin, sold=None):
        """(item, royalty): of everything on the coin (or of what was sold from it), the one with the highest royalty, so that a worthless item in front of
        a good one hides nothing (UMP.md §8). The first by name order when equal."""
        rows = [i for _, _, i in sorted((o, age, i) for age, i, o in self.at[coin] if sold is None or i in sold)]
        best = max(rows, key=lambda i: (self.royalty(i) or (b"", 0))[1])
        return best, self.royalty(best)

    def _move(self, t, me, order):
        spent, start, base = [], 0, []
        for i in t["ins"]:
            c = self.coins.get((i["prev"], i["vout"]))
            spent.append(c); base.append(start); start += c["value"] if c else 0
        landed, sales = {}, []
        for n, c in enumerate(spent):
            key = c and (c["prev"], c["vout"])
            if key not in self.at: continue
            for _, item, offset in self.at[key]:
                left = base[n] + offset
                for v, o in enumerate(t["outs"]):
                    if left < o["value"]: landed[item] = (v, left); break
                    left -= o["value"]
        for v, o in enumerate(t["outs"]):
            self.coins[(me, v)] = self.made[(me, v)] = dict(prev=me, vout=v, value=o["value"], script=o["script"])
        for n, c in enumerate(spent):
            if not c: continue
            key = (c["prev"], c["vout"])
            self.coins.pop(key, None)
            self.offers.pop(key, None)
            if key not in self.at: continue
            item, held = self.named(key), self.at[key]
            sale = self._sale(t, n, c, key, item, landed, spent)
            had = key in self.asks or key in self.auctions
            for table in (self.at, self.asks, self.bids, self.venue, self.auctions): table.pop(key, None)
            self.refs[(key[0][:6], key[1])].discard(key)
            for _, i, _ in held:
                self.where.pop(i, None)
                if i in landed: self._put(i, (me, landed[i][0]), landed[i][1])
            if sale: sales.append(sale)
            elif had: self._event("cancel", item, txid=shown(me))
        pay, who = [], None
        if order and order[0] == U.PAID:
            try: p = U.decode(*order)
            except U.Void: p = None
            if p: who, pay = self._balances(p)
        if not sales and not pay: return
        done, after = U.settle(t, sales, pay)
        for s, paid in zip(sales, done):
            self._event("sale", s["item"], items=s["items"], txid=shown(me), input=s["input"], how=s["how"], price=s["price"],
                        seller=s["seller"], buyer=s["buyer"], dues=paid)
            for d in paid:
                if d["paid"] < d["amount"]:
                    self.owed.setdefault(s["owes"], []).append(dict(sale=me, input=s["input"], to=d["to"], left=d["amount"] - d["paid"],
                                                                   amount=d["amount"], height=self.height, **{"for": d["for"]}))
        for old, new in zip(pay, after):
            if new["left"] < old["left"]:
                self._event("fee_paid", who, sale=shown(old["sale"]), to=old["to"], paid=old["left"] - new["left"], left=new["left"], txid=shown(me))
                old["left"] = new["left"]

    def _balances(self, p):
        for item, rows in self.owed.items():
            hit = [r for r in rows if (r["sale"], r["input"]) == (p["sale"], p["input"]) and r["left"]]
            if hit: return item, hit
        return None, []

    def _sale(self, t, n, c, key, item, landed, spent):
        """What this spend of an item's coin sold it for, or None when it was no sale."""
        x = self.exclusive.get(c["script"])
        pay = U.payout(c["script"], x)
        # what leaves the seller is sold; what comes back to them, or is lost to the miner, is not
        sold = [i for _, _, i in sorted((o, age, i) for age, i, o in self.at[key]) if i in landed and t["outs"][landed[i][0]]["script"] not in (c["script"], pay)]
        if not sold: return None
        item, to = sold[0], t["outs"][landed[sold[0]][0]]["script"]
        (owes, roy), venue = self.owing(key, sold), self.venue.get(key)
        base = dict(item=item, items=sold, owes=owes, input=n, seller_out=n, seller=pay, buyer=to)
        for a in self.asks.get(key, []):
            if U.ask_filled_by(t, c, a) == n:
                return dict(base, how="ask", price=a["net"], dues=U.dues(self.chain, a["net"], roy, venue, x))
        if not self.open: return None
        # a bid: only the exact shape a bidder signs (UMP.md §6)
        o = t["outs"]
        if (n or len(t["ins"]) != 2 or len(o) not in (2, 3) or t["version"] != 1 or t["locktime"] or not spent[1]
                or any(i["seq"] != U.FINAL for i in t["ins"])): return None
        signed = U.sender(dict(t, ins=[t["ins"][1]]), spent[1])
        if not signed or o[0] != U.tx_out(c["value"], signed) or o[1]["script"] != pay: return None
        if any(i not in landed or landed[i][0] for _, i, _ in self.at[key]): return None
        price = o[1]["value"] + (o[2]["value"] if len(o) == 3 else 0)
        if len(o) == 3 and not (roy and o[2] == U.tx_out(price * roy[1] // 10_000, roy[0])): return None
        return dict(base, seller_out=1, how="bid", price=price, dues=U.dues(self.chain, price, roy))

    # ── orders ──
    def _coin(self, d, owner=None):
        hits = [c for c in self.refs.get((d["ref"], d["vout"]), ()) if owner is None or self.coins[c]["script"] == owner]
        return sorted(hits)

    def _order(self, t, me, order, first):
        try:
            d = U.decode(*order)
            self._apply_order(order[0], d, t, me, first)
        except U.Void:
            pass

    def _apply_order(self, kind, d, t, me, first):
        h, when = self.height, t.get("time")
        if kind == U.EXCLUSIVE:
            for s in U.exclusive_scripts(self.chain, d): self.exclusive.setdefault(s, d)
        elif kind == U.ASK:
            for key in self._coin(d):
                c = self.coins[key]
                try: a = U.read_ask(self.chain, d, h, when, c, self.exclusive.get(c["script"]))
                except U.Void: continue
                if any(o["sig"] == a["sig"] for o in self.asks.get(key, [])): return
                self.asks.setdefault(key, []).append(dict(a, height=h, carrier=me))
                self._event("ask", self.named(key), net=a["net"], locktime=a["locktime"], txid=shown(me))
                return
        elif kind == U.BID:
            i = t["ins"][0]
            pays = (i["prev"], 0)
            if not i["vout"] or pays not in self.made: return
            for key in self._coin(d):
                b = dict(d, coin=pays, time=when, height=h, carrier=me)
                if not self._bid(key, b): continue
                self.bids.setdefault(key, []).append(b)
                item, a = self.named(key), self.auctions.get(key)
                if a: self._count(a, b)
                self._event("bid", item, price=b["price"], bidder=self.made[pays]["script"], txid=shown(me))
                return
        elif kind == U.OFFER:
            i = t["ins"][0]
            pays = (i["prev"], 0)
            if not first or not i["vout"] or pays not in self.made: return
            U.read_offer(self.chain, d, self.made[pays], U.sender(t, first))
            self.offers.setdefault(pays, {})[d["collection"]] = dict(d, height=h, carrier=me)      # a newer one takes its place
            n = self.events[-1]["n"] + 1 if self.events and self.events[-1]["height"] == h else 0
            self.events.append(dict(height=h, n=n, event="offer", item=None, items=[], collection=d["collection"], price=d["price"],
                                    bidder=first["script"], txid=shown(me)))
        elif kind in (U.AUCTION, U.FEE):
            who = U.sender(t, first) if first else None
            keys = self._coin(d, who) if who else []
            if len(keys) != 1: return
            table = self.auctions if kind == U.AUCTION else self.venue
            if keys[0] in table: return          # the first terms stand until the item moves
            if kind == U.FEE: table[keys[0]] = (d["to"], d["fee_bps"]); self._event("venue_fee", self.named(keys[0]), to=d["to"], fee_bps=d["fee_bps"], txid=shown(me))
            else:
                table[keys[0]] = dict(d, end=h + d["span"], counted=[], height=h, carrier=me)
                self._event("auction", self.named(keys[0]), reserve=d["reserve"], end=h + d["span"], txid=shown(me))
        elif kind == U.APPROVE:
            who = U.sender(t, first) if first else None
            if who and d["item"] in self.names:   # only something already on the chain can be approved
                self.approvals.setdefault(d["item"], []).append((h, who))
                self._event("approve", d["item"], by=who, txid=shown(me))
        elif kind == U.PAID:                      # the one who is owed may also let it go
            item, rows = self._balances(d)
            who = U.sender(t, first) if first else None
            for r in rows:
                if r["to"] == who and r["left"]:
                    self._event("fee_waived", item, sale=shown(r["sale"]), to=who, left=0, txid=shown(me)); r["left"] = 0

    def _count(self, a, b):
        if b["height"] > a["end"] or b["price"] < a["reserve"]: return
        top = max((c["price"] for c in a["counted"]), default=None)
        a["counted"].append(b)
        step = 0 if top is None else top + max(-(-top * a["raise_bps"] // 10_000), a["raise_min"], 1)
        if a["extend"] and b["height"] > a["end"] - a["extend"] and b["price"] >= step: a["end"] = b["height"] + a["extend"]

    def _live_bid(self, key, b): return self._bid(key, b) if b["coin"] in self.coins else None

    def _bid(self, key, b):
        """The sale a bid signs, if it is valid; its coin may be spent already (UMP.md §6)."""
        if key not in self.at: return None
        c = self.coins[key]
        try: return U.read_bid(self.chain, b, c, self.made[b["coin"]], self.owing(key)[1], b["time"], self.exclusive.get(c["script"]))
        except U.Void: return None

    # ── what is for sale ──
    def live_ask(self, key):
        """The lowest price the seller has signed that can be filled now. Older signatures still work, so it is the price."""
        ready = [a for a in self.asks.get(key, []) if a["locktime"] <= self.height]
        return min(ready, key=lambda a: a["net"]) if ready else None

    def live_bids(self, key):
        rows = [b for b in self.bids.get(key, []) if self._live_bid(key, b)]
        return sorted(rows, key=lambda b: -b["price"])

    def listed(self):
        rows = []
        for key in self.asks:
            a = self.live_ask(key)
            if a: rows.append((a["net"], self.named(key), key))
        return sorted(rows)

    def digest(self):
        """One hash for the whole book: two indexes with the same one show the same listings."""
        lines = sorted(f"{shown(k[0])}:{k[1]} {i} {net}" for net, i, k in self.listed())
        return hashlib.sha256("\n".join(lines).encode()).hexdigest()

    # ── answers ──
    def _addr(self, script):
        try: return U.address(self.chain, script)
        except ValueError: return None

    def _dues(self, rows): return [{"for": d["for"], "to": self._addr(d["to"]), "script": d["to"].hex(), "amount": str(d["amount"]),
                                    **({"paid": str(d["paid"])} if "paid" in d else {})} for d in rows]

    def unpaid(self, item):
        return [{"for": r["for"], "to": self._addr(r["to"]), "script": r["to"].hex(), "amount": str(r["amount"]), "left": str(r["left"]),
                 "sale": shown(r["sale"]), "input": r["input"], "height": r["height"]} for r in self.owed.get(item, []) if r["left"]]

    def unpaid_on(self, key): return [dict(u, item=i) for _, i, _ in self.at[key] for u in self.unpaid(i)]

    def listing(self, key):
        a, c = self.live_ask(key), self.coins[key]
        if not a: return None
        item, x = self.named(key), self.exclusive.get(c["script"])
        due, unpaid = U.dues(self.chain, a["net"], self.owing(key)[1], self.venue.get(key), x), self.unpaid_on(key)
        return {"item": item, "collection": self.collection(item), "also_on_coin": [i for _, i, _ in self.at[key] if i != item],
                "price": str(a["net"]), "dues": self._dues(due), "total": str(a["net"] + sum(d["amount"] for d in due)),
                "unpaid": unpaid, "unpaid_total": str(sum(int(u["left"]) for u in unpaid)),
                "seller": self._addr(a["pay_to"]), "height": a["height"], "carrier": shown(a["carrier"]),
                "exclusive": x and {"agent": x["agent"].hex(), "until": x["until"], "fee_bps": x["fee_bps"], "script": x["script"].hex()},
                "fill": {"coin": {"txid": shown(key[0]), "vout": key[1], "value": str(c["value"]), "script": c["script"].hex()},
                         "input_index": a["slot"] or None, "version": 1, "locktime": a["locktime"],
                         "sequence": U.NOT_FINAL if a["locktime"] else U.FINAL, "time": a["time"],
                         "seller_output": {"value": str(a["net"]), "script": a["pay_to"].hex()},
                         "signature": a["sig"].hex(), "key": a["key"].hex()}}

    def bid_row(self, key, b):
        c = self.coins[b["coin"]]
        return {"item": self.named(key), "price": str(b["price"]), "bidder": self._addr(c["script"]), "height": b["height"],
                "royalty": b["royalty"], "carrier": shown(b["carrier"]),
                "accept": {"tx": U.ser_tx(self._live_bid(key, b), witness=False).hex(), "bidder_signature": U.wire_sig(c["script"], b["sig"], U.ALL).hex(),
                           "coin": {"txid": shown(b["coin"][0]), "vout": b["coin"][1], "value": str(c["value"]), "script": c["script"].hex()}}}

    def live_offers(self, collection=None):
        """Offers on verified collections whose coin is unspent, highest first, then oldest. A promise, not a bid (UMP.md §6.1)."""
        rows = [(-o["price"], o["height"], shown(o["carrier"]), coin, c) for coin, by in self.offers.items() for c, o in by.items()
                if coin in self.coins and c in self.collections and collection in (None, c) and (not o["royalty"] or self.collections[c]["royalty"])]
        return [self.offer_row(coin, c) for *_, coin, c in sorted(rows)]

    def offer_row(self, coin, collection):
        o, c = self.offers[coin][collection], self.coins[coin]
        r = self.collections[collection]["royalty"]
        cut = o["price"] * r[1] // 10_000 if o["royalty"] else 0
        signed = sorted(self.named(k) for k, rows in self.bids.items() if any(self.collection(i) == collection for _, i, _ in self.at[k])
                        and any(b["coin"] == coin and b["price"] >= o["price"] and self._live_bid(k, b) for b in rows))
        return {"collection": collection, "price": str(o["price"]), "royalty": o["royalty"], "to_seller": str(o["price"] - cut), "bidder": self._addr(c["script"]),
                "height": o["height"], "carrier": shown(o["carrier"]), "coin": {"txid": shown(coin[0]), "vout": coin[1], "value": str(c["value"])},
                "signed_for": signed[:MOST_IDS], "other_offers_on_coin": sum(x != collection for x in self.offers[coin])}

    def auction_row(self, key):
        a = self.auctions[key]
        live = [b for b in a["counted"] if self._live_bid(key, b)]
        top = max(live, key=lambda b: b["price"]) if live else None
        return {"item": self.named(key), "reserve": str(a["reserve"]), "end": a["end"], "open": self.height < a["end"],
                "counted": len(a["counted"]), "top": top and self.bid_row(key, top)}

    def item(self, i):
        key = self.where.get(i)
        if not key: return {"item": i, "known": i in self.names, "listing": None, "best_bid": None, "auction": None, "unpaid": self.unpaid(i)}
        c, main, bids = self.coins[key], self.named(key), self.live_bids(key)
        return {"item": i, "known": True, "named_by": main, "collection": self.collection(i), "owner": self._addr(c["script"]),
                "coin": {"txid": shown(key[0]), "vout": key[1], "value": str(c["value"]), "script": c["script"].hex()},
                "listing": self.listing(key), "best_bid": self.bid_row(key, bids[0]) if bids else None,
                "auction": self.auction_row(key) if key in self.auctions else None, "unpaid": self.unpaid(i)}

    def about(self, e, q):
        """Whether an event is about the item or collection asked for. A sale can be of several items at once."""
        return (("item" not in q or q["item"] in e["items"])
                and ("collection" not in q or e["collection"] == q["collection"] or any(self.collection(i) == q["collection"] for i in e["items"])))

    def event_row(self, e):
        out = {}
        for k, v in e.items():
            if k == "dues": v = self._dues(v)
            elif isinstance(v, bytes): v = self._addr(v)
            elif k in ("price", "net", "reserve", "paid", "left"): v = str(v)
            out[k] = v
        return out

    def _listings(self, q):
        rows = self.listed()
        if "collection" in q: rows = [r for r in rows if any(self.collection(i) == q["collection"] for _, i, _ in self.at[r[2]])]   # all of the coin is for sale
        if "seller" in q: rows = [r for r in rows if self._addr(self.live_ask(r[2])["pay_to"]) == q["seller"]]
        if q.get("unpaid") == "none": rows = [r for r in rows if not self.unpaid_on(r[2])]
        whole = rows
        if q.get("after"):
            net, _, i = q["after"].partition(":")
            rows = [r for r in rows if (r[0], r[1]) > (int(net), i)]
        n = min(int(q.get("limit", 50)), MOST_ROWS)
        page = rows[:max(n, 1)]
        return whole, {"listings": [self.listing(r[2]) for r in page], "next": f"{page[-1][0]}:{page[-1][1]}" if len(rows) > len(page) else None}

    def answer(self, path, body=None):
        """(status, JSON) for a path under /ump/v1/{chain}."""
        u = urlsplit(path)
        q = {k: v[-1] for k, v in parse_qs(u.query).items()}
        part = [unquote(p) for p in u.path.strip("/").split("/")]
        tip = self.blocks[-1] if self.blocks else {"height": -1, "hash": "", "time": 0}
        head = {"chain": self.chain, "height": tip["height"], "block": tip["hash"]}
        try:
            what, one = part[0], part[1] if len(part) > 1 else None
            if what == "status":
                return 200, dict(head, time=tip["time"], name=U.CHAINS[self.chain]["name"], starts=self.starts, open=self.open, digest=self.digest(), listed=len(self.listed()))
            if what == "market":
                if one and one not in self.collections: return 404, dict(head, error="unknown collection")
                rows, page = self._listings(dict(q, **({"collection": one} if one else {})))
                r = self.collections[one]["royalty"] if one else None
                offers = self.live_offers(one) if one else []
                sales = [e for e in self.events if e["event"] == "sale" and self.about(e, {"collection": one} if one else {})]
                return 200, dict(head, collection=one, members=len(self.collections[one]["members"]) if one else None,
                                 royalty=r and {"to": self._addr(r[0]), "bps": r[1]}, listed=len(rows),
                                 floor=str(rows[0][0]) if rows else None, best_offer=offers[0] if offers else None, sales=len(sales), volume=str(sum(e["price"] for e in sales)),
                                 recent_sales=[self.event_row(e) for e in sales[:-11:-1]], **page)
            if what == "listings": return 200, dict(head, **self._listings(q)[1])
            if what == "items":
                ids = (body or {}).get("ids") if isinstance(body, dict) else None
                if not isinstance(ids, list) or not 1 <= len(ids) <= MOST_IDS or not all(isinstance(i, str) for i in ids):
                    return 400, dict(head, error=f"send {{\"ids\": [1 to {MOST_IDS} item ids]}}")
                return 200, dict(head, items=[self.item(i) for i in ids])
            if what == "item" and one: return 200, dict(head, **self.item(one))
            if what == "listing" and one:
                r = self.listing(self.where[one]) if one in self.where else None
                return (200, dict(head, **r)) if r else (404, dict(head, error="not listed"))
            if what == "bids":
                keys = [self.where[one]] if one in self.where else [] if one else list(self.bids)
                rows = [self.bid_row(k, b) for k in keys for b in self.live_bids(k)]
                if "bidder" in q: rows = [r for r in rows if r["bidder"] == q["bidder"]]
                rows.sort(key=lambda r: (-int(r["price"]), r["item"]))
                return 200, dict(head, bids=rows[:MOST_ROWS])
            if what == "offers":
                rows = self.live_offers(one)
                if "bidder" in q: rows = [r for r in rows if r["bidder"] == q["bidder"]]
                return 200, dict(head, offers=rows[:MOST_ROWS])
            if what == "auctions": return 200, dict(head, auctions=sorted((self.auction_row(k) for k in self.auctions), key=lambda a: (a["end"], a["item"]))[:MOST_ROWS])
            if what == "unpaid":
                rows = [dict(u, item=i) for i in ([one] if one else sorted(self.owed)) for u in self.unpaid(i)]
                if "to" in q: rows = [r for r in rows if r["to"] == q["to"]]
                return 200, dict(head, unpaid=rows[:MOST_ROWS], total=str(sum(int(r["left"]) for r in rows)))
            if what in ("activity", "sales"):
                h, _, n = q.get("after", "").partition(":")
                start = int(q.get("from_block", 0))
                at = (int(h), int(n or 0)) if h else (start, -1)
                rows = [e for e in self.events if (e["height"], e["n"]) > at and (what == "activity" or e["event"] == "sale") and self.about(e, q)]
                page = rows[:max(1, min(int(q.get("limit", 100)), MOST_ROWS))]
                # always a cursor: with no rows and none given, everything up to the tip was read
                seen = f"{page[-1]['height']}:{page[-1]['n']}" if page else q.get("after") or f"{max(tip['height'], start - 1)}:999999"
                return 200, dict(head, events=[self.event_row(e) for e in page], next=seen, more=len(rows) > len(page))
            if what == "block" and one:
                b = next((b for b in self.blocks if b["height"] == int(one)), None)
                return (200, dict(head, **{"at": b["height"], "hash": b["hash"]})) if b else (404, dict(head, error="no such block here"))
        except ValueError:
            return 400, dict(head, error="bad request")
        return 404, dict(head, error="unknown call")


def serve(indexes, port):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class H(BaseHTTPRequestHandler):
        def _go(self, body=None):
            chain, _, rest = self.path[len(BASE):].partition("/") if self.path.startswith(BASE) else ("", "", "")
            ix = indexes.get(chain)
            code, out = ix.answer("/" + rest, body) if ix else (404, {"error": "unknown chain", "chains": sorted(indexes)})
            tag = f'"{out.get("block", "")}"'
            if code == 200 and body is None and self.headers.get("If-None-Match") == tag: code, raw = 304, b""
            else: raw = json.dumps(out).encode()
            self._send(code, raw, ("ETag", tag))

        def _send(self, code, raw=b"", *more):
            self.send_response(code)
            for k, v in (("Content-Type", "application/json"), ("Content-Length", str(len(raw))), ("Cache-Control", "no-cache"),
                         ("Access-Control-Allow-Origin", "*"), ("Access-Control-Expose-Headers", "ETag"), *more): self.send_header(k, v)
            self.end_headers(); self.wfile.write(raw)

        def do_OPTIONS(self):       # a browser asks this first, before a JSON POST or an If-None-Match from another site
            self._send(200, b"", ("Access-Control-Allow-Methods", "GET, POST, OPTIONS"),
                       ("Access-Control-Allow-Headers", "Content-Type, If-None-Match"), ("Access-Control-Max-Age", "86400"))

        def do_GET(self): self._go()

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n > 100_000: self.close_connection = True; return self._send(413, b'{"error": "too long"}')
            try: body = json.loads(self.rfile.read(n))
            except ValueError: return self._send(400, b'{"error": "not JSON"}')
            self._go(body)

        def log_message(self, *a): pass
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()


if __name__ == "__main__":
    if sys.argv[1:2] != ["demo"]: sys.exit(__doc__)
    from ump_vectors import story
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 8211
    ready = {c: story(c)[0] for c in ("doge", "btc")}
    for ix in ready.values():       # to the block where one item is for sale and another was sold without its royalty
        while ix.height > 1_005: ix.undo()
    print(f"http://127.0.0.1:{port}{BASE}btc/market/cats", flush=True)
    serve(ready, port)
