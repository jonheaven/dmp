"""Test cases for ump.py and ump_index.py, and the signed transactions tools/ump-consensus runs through real node code."""
import copy, json, sys
import ump as U
from ump_index import Index, shown, txid

SELLER, BUYER, AGENT, CREATOR, VENUE, THIEF = 11, 12, 13, 14, 15, 16
T0 = 1_790_000_000


def coin(tag, value, script, vout=0): return dict(prev=U.sha256(tag.encode()), vout=vout, value=value, script=script)


def best(chain): return U.CHAINS[chain]["spends"][-1]


def fill(chain, item, ask, x, pays, buyer, dues, sigs=None, change=None, drop=None):
    """The canonical sale (UMP.md §5): buyer's coin, item, buyer's other coins. pays: buyer's coins, the first over the price."""
    n = ask["slot"] or 1
    assert n == 1 and pays[0]["value"] > ask["net"]
    t = dict(version=1, locktime=ask["locktime"], ins=[U.tx_in(c["prev"], c["vout"]) for c in pays], outs=[
        U.tx_out(pays[0]["value"] - ask["net"], buyer), U.tx_out(ask["net"], ask["pay_to"]), U.tx_out(item["value"], buyer)])
    t["ins"].insert(1, U.tx_in(item["prev"], item["vout"], U.NOT_FINAL if ask["locktime"] else U.FINAL))
    if ask["time"] is not None: t["time"] = ask["time"]
    t["outs"] += [U.tx_out(d["amount"], d["to"]) for d in dues if d["for"] != drop]
    if change: t["outs"].append(U.tx_out(change, buyer))
    coins = pays[:1] + [item] + pays[1:]
    finish(chain, t, coins, item, ask, x)
    return t, coins


def finish(chain, t, coins, item, ask, x, agent=AGENT, buyer=BUYER):
    for m, c in enumerate(coins):
        if c is not item:
            U.unlock(t, m, c["script"], buyer, U.sign64(c["script"], buyer, U.digest(chain, t, m, c, U.ALL, coins)), U.ALL)
    k = U.kind_of(item["script"])[0]
    if x:
        s = U.wire_sig(U.p2pkh(b"\0" * 20), U.sign64(b"", agent, U.digest(chain, t, 1, item, U.ALL, coins, x["script"])), U.ALL)
        U.unlock_exclusive(t, 1, item["script"], x, [ask["sig"], s])
    elif k == "p2pkh": t["ins"][1]["script"] = U.push(ask["sig"]) + U.push(ask["key"])
    else: t["ins"][1]["witness"] = [ask["sig"], ask["key"]] if k == "p2wpkh" else [ask["sig"]]


def make_ask(chain, item, net, x=None, locktime=0, time=None, slot=None, d=SELLER):
    slot = (0 if U.is_witness(item["script"]) else 1) if slot is None else slot
    t, n = U.ask_tx(chain, item, slot, net, locktime, time, x)
    m = U.digest(chain, t, n, item, U.SINGLE_ACP, code=x and x["script"])
    return U.encode(U.ASK, prev=item["prev"], vout=item["vout"], slot=slot, net=net, lock=U.lock_field(locktime), sig=U.sign64(b"" if x else item["script"], d, m))


def make_bid(chain, item, c, price, terms=None, time=None, d=BUYER, x=None):
    t = U.bid_tx(chain, item, c, price, terms and (terms[0], price * terms[1] // 10_000), time, x)
    return U.encode(U.BID, prev=item["prev"], vout=item["vout"], price=price, royalty=bool(terms), sig=U.sign64(c["script"], d, U.digest(chain, t, 1, c, U.ALL, [item, c])))


def body(script): return U.carrier_of(dict(outs=[U.tx_out(0, script)]))


def try_(f, *a):
    try: return f(*a)
    except U.Void as e: return f"void: {e}"


def signed_sales(chain):
    """Every kind of sale on one chain, with ways to cheat it. → [(name, tx, coins, should a node take it)], orders."""
    c, unit, out, orders = U.CHAINS[chain], U.CHAINS[chain]["min_output"], [], []
    net, height = 1000 * unit, 60_000_000
    time = T0 if c.get("tx_time") else None
    roy = (U.key_script(best(chain), CREATOR), 500)
    for k in c["spends"]:
        s, b = U.key_script(k, SELLER), U.key_script(k, BUYER)
        item = coin(f"{chain} {k} item", 10 * unit, s)
        order = make_ask(chain, item, net, time=time)
        ask = U.read_ask(chain, U.decode(*body(order)), height, time, item)
        due = U.dues(chain, net, roy)
        pays = [coin("p1", net + 5 * unit, b), coin("p2", 100 * unit, b, 1)]
        t, cs = fill(chain, item, ask, None, pays, b, due)
        out.append((f"{k} listing sold", t, cs, True))
        bad = copy.deepcopy(t); bad["outs"][1]["value"] -= 1
        finish(chain, bad, cs, item, ask, None)
        out.append((f"{k} listing sold for 1 less", bad, cs, False))
        late = make_ask(chain, item, net, locktime=height + 9, time=time)
        la = U.read_ask(chain, U.decode(*body(late)), height, time, item)
        t2, cs = fill(chain, item, la, None, pays, b, due)
        out.append((f"{k} timed listing sold", t2, cs, True))
        early = copy.deepcopy(t2); early["locktime"] -= 1
        finish(chain, early, cs, item, la, None)
        out.append((f"{k} timed listing sold a block early", early, cs, False))
        pay = coin("bid coin", net + 20 * unit, b)
        bid = make_bid(chain, item, pay, net, roy, time)
        t3 = U.read_bid(chain, U.decode(*body(bid)), item, pay, roy, time)
        U.unlock(t3, 1, b, BUYER, U.decode(*body(bid))["sig"], U.ALL)
        U.unlock(t3, 0, s, SELLER, U.sign64(s, SELLER, U.digest(chain, t3, 0, item, U.ALL, [item, pay])), U.ALL)
        out.append((f"{k} bid accepted", t3, [item, pay], True))
        cut = copy.deepcopy(t3); cut["outs"].pop(); cut["outs"][1]["value"] = net
        U.unlock(cut, 0, s, SELLER, U.sign64(s, SELLER, U.digest(chain, cut, 0, item, U.ALL, [item, pay])), U.ALL)
        out.append((f"{k} bid accepted without its royalty", cut, [item, pay], False))
        orders += [dict(name=f"{k} ask", carrier=order.hex(), item=hexed(item), net=str(net)), dict(name=f"{k} timed ask", carrier=late.hex(), item=hexed(item), net=str(net)),
                   dict(name=f"{k} bid", carrier=bid.hex(), item=hexed(item), coin=hexed(pay), price=str(net))]
    if c["exclusive_from"] is None: return out, orders
    until = max(c["exclusive_from"], 100_000)
    x = U.decode(*body(U.encode(U.EXCLUSIVE, seller=U.pub(SELLER), agent=U.pub(AGENT), until=until, fee_bps=250)))
    for s in U.exclusive_scripts(chain, x):
        k, b = U.kind_of(s)[0], U.key_script("p2pkh", BUYER)
        item = coin(f"{chain} {k} exclusive", 10 * unit, s)
        order = make_ask(chain, item, net, x)
        ask = U.read_ask(chain, U.decode(*body(order)), height, None, item, x)
        due = U.dues(chain, net, roy, x=x)
        pays = [coin("p1", net + 5 * unit, b), coin("p2", 100 * unit, b, 1)]
        t, cs = fill(chain, item, ask, x, pays, b, due)
        out.append((f"{k} exclusive listing sold", t, cs, True))
        cheat = copy.deepcopy(t); cheat["outs"] = [o for o in cheat["outs"] if o["script"] != roy[0]]
        for m, z in enumerate(cs):
            if z is not item: U.unlock(cheat, m, z["script"], BUYER, U.sign64(z["script"], BUYER, U.digest(chain, cheat, m, z, U.ALL, cs)), U.ALL)
        out.append((f"{k} exclusive: royalty dropped after the agent signed", cheat, cs, False))
        alone = copy.deepcopy(t); finish(chain, alone, cs, item, ask, x, agent=THIEF)
        out.append((f"{k} exclusive: sold without the agent", alone, cs, False))
        for name, lock, ok in (("taken back after the date", until, True), ("taken back a block early", until - 1, False)):
            w = dict(version=1, locktime=lock, ins=[U.tx_in(item["prev"], item["vout"], U.NOT_FINAL)], outs=[U.tx_out(9 * unit, U.key_script("p2pkh", SELLER))])
            sg = U.wire_sig(U.p2pkh(b"\0" * 20), U.sign64(b"", SELLER, U.digest(chain, w, 0, item, U.ALL, [item], x["script"])), U.ALL)
            U.unlock_exclusive(w, 0, s, x, [sg])
            out.append((f"{k} exclusive: {name}", w, [item], ok))
        orders.append(dict(name=f"{k} exclusive ask", carrier=order.hex(), item=hexed(item), net=str(net), terms=U.encode(U.EXCLUSIVE, **{q: x[q] for q in ("seller", "agent", "until", "fee_bps")}).hex()))
    return out, orders


def hexed(c): return dict(txid=shown(c["prev"]), vout=c["vout"], value=str(c["value"]), script=c["script"].hex())


def consensus_cases():
    rows = []
    for chain in U.CHAINS:
        for name, t, coins, ok in signed_sales(chain)[0]:
            rows.append(dict(chain=chain, name=name, ok=ok, tx=U.ser_tx(t).hex(), coins=[[str(c["value"]), c["script"].hex()] for c in coins]))
    return rows


# ── a small made-up chain, told block by block ────────────────────────────────────────────────
class Chain:
    def __init__(self, chain, starts=0):
        self.chain, self.height, self.n, self.told = chain, 1_000, 0, []
        self.royalty = (U.key_script(best(chain), CREATOR), 500)
        self.ix = Index(chain, {"cats": dict(members={"cat1i0", "cat2i0", "cat3i0"}, royalty=self.royalty)}, starts)
        self.time = U.CHAINS[chain].get("tx_time")

    def tx(self, ins, outs, sign=True, **k):
        t = dict(version=1, locktime=0, ins=[U.tx_in(c["prev"], c["vout"]) for c, _ in ins], outs=outs, **k)
        if self.time: t.setdefault("time", T0 + self.height)
        cs = [c for c, _ in ins]
        for m, (c, d) in enumerate(ins):
            if sign and d: U.unlock(t, m, c["script"], d, U.sign64(c["script"], d, U.digest(self.chain, t, m, c, U.ALL, cs)), U.ALL)
        return t

    def mint(self, value, script):
        self.n += 1
        return dict(version=1, locktime=0, ins=[U.tx_in(U.sha256(b"mint%d" % self.n), 0)], outs=[U.tx_out(value, script)], **({"time": T0} if self.time else {}))

    def block(self, *txs, items=()):
        self.height += 1
        prev = self.ix.blocks[-1]["hash"] if self.ix.blocks else ""
        self.told.append(dict(height=self.height, prev=prev, time=T0 + 60 * self.height, txs=list(txs), items=list(items),
                              hash=U.sha256((prev + "".join(shown(txid(t)) for t in txs) + str(self.height)).encode()).hex()))
        self.ix.apply(self.told[-1])

    def coin(self, t, v=0): return dict(prev=txid(t), vout=v, value=t["outs"][v]["value"], script=t["outs"][v]["script"])


def story(chain):
    """Lists, reprices, sells without the royalty, pays it later, bids, auctions, an exclusive sale. → (index, facts)."""
    w, unit, k, facts = Chain(chain), U.CHAINS[chain]["min_output"], best(chain), {}
    s, b, venue = U.key_script(k, SELLER), U.key_script(k, BUYER), U.key_script("p2pkh", VENUE)
    creator, get = w.royalty[0], lambda p, q=None: w.ix.answer(p, q)[1]
    item = lambda i: get("/item/" + i)  # noqa: E731
    fee = lambda d: w.mint(3 * unit, U.key_script(k, d))  # noqa: E731
    cats = [w.mint(10 * unit, s) for _ in range(3)]
    small = [fee(SELLER) for _ in range(8)]
    money = [w.mint(5000 * unit, b) for _ in range(6)]
    w.block(*cats, *small, *money, items=[dict(id=f"cat{n + 1}i0", txid=txid(t), vout=0, offset=0) for n, t in enumerate(cats)])
    now = lambda: {"time": T0 + w.height + 1} if w.time else {}  # noqa: E731
    say = lambda script, m: w.tx([(w.coin(small[m]), SELLER)], [U.tx_out(0, script)], **now())  # noqa: E731
    one, two, three = map(w.coin, cats)
    price = lambda c, net, m, **a: say(make_ask(chain, c, net, time=now().get("time"), **a), m)  # noqa: E731

    w.block(price(one, 1000 * unit, 0), price(two, 1500 * unit, 1))
    w.block(price(one, 800 * unit, 2), say(U.encode(U.FEE, prev=two["prev"], vout=0, fee_bps=200, to=venue), 3))
    m = get("/market/cats")
    facts["floor"], facts["listed"] = m["floor"], m["listed"]
    facts["venue due"] = item("cat2i0")["listing"]["dues"]
    w.block(price(one, 900 * unit, 4))
    facts["a higher price while the lower one still works"] = item("cat1i0")["listing"]["price"]

    # cat1 sells, and the buyer leaves the royalty out
    a = w.ix.live_ask((one["prev"], 0))
    pays = [w.coin(money[0])]
    due = U.dues(chain, a["net"], w.royalty)
    t, _ = fill(chain, one, a, None, pays, b, due, drop="royalty")
    w.block(t)
    before = w.ix.digest()
    facts["unpaid after the sale"] = item("cat1i0")["unpaid"]
    facts["still the buyer's"] = item("cat1i0")["owner"] == U.address(chain, b)
    # half of it is paid, by anybody, then the rest is let go by the creator
    half = due[0]["amount"] // 2
    note = U.encode(U.PAID, sale=txid(t), input=1)
    w.block(w.tx([(w.coin(money[1]), BUYER)], [U.tx_out(half, creator), U.tx_out(0, note)]))
    facts["left after paying half"] = get("/unpaid/cat1i0")["total"]
    mine = w.mint(3 * unit, creator)
    w.block(mine)
    w.block(w.tx([(w.coin(small[5]), SELLER)], [U.tx_out(0, note)]))
    facts["somebody else can't let it go"] = get("/unpaid/cat1i0")["total"]
    w.block(w.tx([(w.coin(mine), CREATOR)], [U.tx_out(0, note)]))
    facts["left after the creator let it go"] = get("/unpaid/cat1i0")["total"]
    # the creator approves a manifest; an approval of something not on the chain yet says nothing
    paper, pen = w.mint(3 * unit, b), w.mint(3 * unit, creator)
    name = shown(txid(paper)) + "i0"
    ink = w.mint(3 * unit, creator)
    w.block(ink)
    early = w.tx([(w.coin(ink), CREATOR)], [U.tx_out(0, U.encode(U.APPROVE, item=name))])
    w.block(early)
    w.block(paper, pen, items=[dict(id=name, txid=txid(paper), vout=0, offset=0)])
    w.block(w.tx([(w.coin(pen), CREATOR)], [U.tx_out(0, U.encode(U.APPROVE, item=name))]))
    facts["approved by"] = [U.address(chain, who) for _, who in w.ix.approvals.get(name, [])] == [U.address(chain, creator)]

    # an auction on cat3, with a bid too low, and one accepted with its royalty
    w.block(say(U.encode(U.AUCTION, prev=three["prev"], vout=0, reserve=100 * unit, span=10, raise_bps=500, raise_min=0, extend=5, early=True), 6))
    split = w.tx([(w.coin(money[2]), BUYER)], [U.tx_out(400 * unit, b), U.tx_out(2 * unit, b), U.tx_out(2 * unit, b)])
    w.block(split)
    pay = w.coin(split)
    stamp = now()
    w.block(w.tx([(w.coin(split, 1), BUYER)], [U.tx_out(0, make_bid(chain, three, pay, 50 * unit, w.royalty, stamp.get("time")))], **stamp))
    stamp = now()
    w.block(w.tx([(w.coin(split, 2), BUYER)], [U.tx_out(0, make_bid(chain, three, pay, 300 * unit, w.royalty, stamp.get("time")))], **stamp))
    z = get("/auctions")["auctions"][0]
    facts["auction"] = [z["counted"], z["top"] and z["top"]["price"], z["open"]]
    top = w.ix.live_bids((three["prev"], 0))[0]
    done = w.ix._live_bid((three["prev"], 0), top)
    U.unlock(done, 1, b, BUYER, top["sig"], U.ALL)
    U.unlock(done, 0, s, SELLER, U.sign64(s, SELLER, U.digest(chain, done, 0, three, U.ALL, [three, pay])), U.ALL)
    w.block(done)
    facts["bid sale"] = {q: v for q, v in get("/sales?item=cat3i0")["events"][-1].items() if q in ("how", "price", "dues")}
    facts["nothing unpaid on it"] = item("cat3i0")["unpaid"]

    # cat2 is only moved: that is no sale, and its listing ends
    moved = w.tx([(two, SELLER)], [U.tx_out(two["value"], U.key_script(k, THIEF))])
    w.block(moved)
    facts["a plain move"] = [item("cat2i0")["listing"], get("/sales?item=cat2i0")["events"], get("/activity?item=cat2i0")["events"][-1]["event"]]
    if U.CHAINS[chain]["exclusive_from"]:
        x = dict(seller=U.pub(THIEF), agent=U.pub(AGENT), until=max(5_000, U.CHAINS[chain]["exclusive_from"]), fee_bps=300)
        terms = U.decode(*body(U.encode(U.EXCLUSIVE, **x)))
        held = w.tx([(w.coin(moved), THIEF)], [U.tx_out(two["value"], U.exclusive_scripts(chain, terms)[0])])
        w.block(held, say(U.encode(U.EXCLUSIVE, **x), 7))
        c = w.coin(held)
        f = fee(SELLER)
        w.block(f)
        w.block(w.tx([(w.coin(f), SELLER)], [U.tx_out(0, make_ask(chain, c, 700 * unit, terms, d=THIEF))]))
        q = item("cat2i0")["listing"]
        facts["exclusive"] = [q["price"], q["total"], [d["for"] for d in q["dues"]], q["exclusive"]["until"]]
        a = w.ix.live_ask((c["prev"], 0))
        t, _ = fill(chain, c, a, terms, [w.coin(money[3])], b, U.dues(chain, a["net"], w.royalty, x=terms))
        w.block(t)
        facts["exclusive sold, nothing owed"] = [get("/sales?item=cat2i0")["events"][-1]["how"], item("cat2i0")["unpaid"]]
    # undone back to the first sale and told again, it is the same index
    ix, end = copy.deepcopy(w.ix), [w.ix.digest(), w.ix.owed, w.ix.events]
    while ix.height > 1_005: ix.undo()
    facts["undone to the first sale"] = [ix.digest() == before, ix.unpaid("cat1i0") == facts["unpaid after the sale"]]
    for bl in w.told[ix.height - 1_000:]: ix.apply(bl)
    facts["told again"] = [ix.digest(), ix.owed, ix.events] == end
    return w.ix, facts


def start_cases():
    """An order counts from the chain's start height on. One that came before never does, and has to be sent again."""
    out = []
    for starts in (1_002, 1_003, 1_004):
        w = Chain("doge", starts); s = U.key_script("p2pkh", SELLER)
        cat, a, b = w.mint(10**8, s), w.mint(10**7, s), w.mint(10**7, s)
        w.block(cat, a, b, items=[dict(id="cat1i0", txid=txid(cat), vout=0, offset=0)])
        seen = []
        for coin_, net in ((a, 10**9), (b, 2 * 10**9)):
            w.block(w.tx([(w.coin(coin_), SELLER)], [U.tx_out(0, make_ask("doge", w.coin(cat), net))]))
            x = w.ix.live_ask((txid(cat), 0)); seen.append(x and str(x["net"]))
        out.append([starts, seen])
    return dict(orders_at=[1_002, 1_003], price_after_each=out, starts={c: p["starts"] for c, p in U.CHAINS.items()})


def bundle_case():
    """A worthless item in front of a collection's piece on the same coin hides neither its royalty nor what is unpaid on it."""
    w, s, b = Chain("doge"), U.key_script("p2pkh", SELLER), U.key_script("p2pkh", BUYER)
    coin_, note, money, more = w.mint(10**8, s), w.mint(10**7, s), w.mint(5 * 10**9, b), w.mint(10**7, b)
    w.block(coin_, note, money, more, items=[dict(id="junki0", txid=txid(coin_), vout=0, offset=0), dict(id="cat1i0", txid=txid(coin_), vout=0, offset=1000)])
    c = w.coin(coin_)
    w.block(w.tx([(w.coin(note), SELLER)], [U.tx_out(0, make_ask("doge", c, 10**9))]))
    first = w.ix.answer("/listing/junki0")[1]
    t, _ = fill("doge", c, w.ix.live_ask((c["prev"], 0)), None, [w.coin(money)], b, U.dues("doge", 10**9, w.royalty), drop="royalty")
    w.block(t)
    again = dict(prev=txid(t), vout=2, value=10**8, script=b)
    w.block(w.tx([(w.coin(more), BUYER)], [U.tx_out(0, make_ask("doge", again, 10**9, d=BUYER))]))
    then = w.ix.answer("/listing/junki0")[1]
    return dict(named=first["item"], also=first["also_on_coin"], dues=[[d["for"], d["amount"]] for d in first["dues"]],
                unpaid_when_listed_again=[[u["item"], u["for"], u["left"]] for u in then["unpaid"]],
                shown_with_unpaid_none=len(w.ix.answer("/listings?unpaid=none")[1]["listings"]))


def spent_bid_case():
    """A bid whose coin was already spent when it came: it counts, and it can't win."""
    w, s, b = Chain("doge"), U.key_script("p2pkh", SELLER), U.key_script("p2pkh", BUYER)
    item, note, m1, m2 = w.mint(10**7, s), w.mint(10**7, s), w.mint(10**10, b), w.mint(10**10, b)
    w.block(item, note, m1, m2, items=[dict(id="cat1i0", txid=txid(item), vout=0, offset=0)])
    c, out = w.coin(item), []
    w.block(w.tx([(w.coin(note), SELLER)], [U.tx_out(0, U.encode(U.AUCTION, prev=c["prev"], vout=0, reserve=10**8, span=50, raise_bps=0, raise_min=0, extend=0, early=False))]))
    for m, price, spend in ((m1, 2 * 10**9, False), (m2, 3 * 10**9, True)):
        a = w.tx([(w.coin(m), BUYER)], [U.tx_out(price + 10**7, b), U.tx_out(10**7, b)])
        w.block(a)
        k, two = w.coin(a), w.coin(a, 1)
        if spend: w.block(w.tx([(k, BUYER)], [U.tx_out(price, b)]))
        w.block(w.tx([(two, BUYER)], [U.tx_out(0, make_bid("doge", c, k, price))]))
        z = w.ix.answer("/auctions")[1]["auctions"][0]
        out.append([z["counted"], z["top"]["price"], len(w.ix.answer("/bids/cat1i0")[1]["bids"])])
    return out


def offer_case():
    """Offers on a whole collection (UMP.md §6.1): who may make one, what is shown, and a sale from a signed bid that was never on the chain."""
    w, s, b, th = Chain("doge"), U.key_script("p2pkh", SELLER), U.key_script("p2pkh", BUYER), U.key_script("p2pkh", THIEF)
    cats, other, facts = "ab" * 32 + "i0", "cd" * 32 + "i7", {}
    w.ix.collections = {cats: dict(members={"cat1i0", "cat2i0"}, royalty=w.royalty)}
    one, two, money = w.mint(10**7, s), w.mint(10**7, s), w.mint(10**11, b)
    w.block(one, two, money, items=[dict(id=f"cat{n + 1}i0", txid=txid(t), vout=0, offset=0) for n, t in enumerate((one, two))])
    a = w.tx([(w.coin(money), BUYER)], [U.tx_out(501 * 10**8, b)] + [U.tx_out(10**7, b) for _ in range(5)] + [U.tx_out(10**7, th), U.tx_out(10**7, b)])
    w.block(a)
    pay, one, two = w.coin(a), w.coin(one), w.coin(two)

    def say(v, order, d=BUYER): w.block(w.tx([(w.coin(a, v), d)], [U.tx_out(0, order)]))
    def seen(): return [[o["price"], o["to_seller"], o["signed_for"], o["other_offers_on_coin"]] for o in w.ix.answer("/offers/" + cats)[1]["offers"]]
    offer = lambda c, dogs, r=True: U.encode(U.OFFER, collection=c, price=dogs * 10**8, royalty=r)  # noqa: E731
    facts["order"] = offer(cats, 500).hex()
    say(6, offer(cats, 400), THIEF)
    facts["sent by somebody who doesn't own the coin"] = seen()
    say(1, offer(cats, 502))
    facts["more than the coin is worth"] = seen()
    say(2, offer(cats, 500))
    facts["an offer"] = seen()
    say(3, offer(other, 500, False))
    facts["with one on a collection that isn't verified"] = [seen(), len(w.ix.answer("/offers")[1]["offers"])]
    say(4, offer(cats, 450))
    facts["a newer one takes its place"] = seen()
    say(5, make_bid("doge", two, pay, 450 * 10**8, w.royalty))
    facts["with a signed bid on the chain for cat2"] = seen()
    facts["on the market page"] = w.ix.answer("/market/" + cats)[1]["best_offer"]["price"]
    # cat1's owner was handed a signed bid, and accepts it
    d = U.decode(*body(make_bid("doge", one, pay, 450 * 10**8, w.royalty)))
    t = U.read_bid("doge", d, one, pay, w.royalty)
    U.unlock(t, 1, b, BUYER, d["sig"], U.ALL)
    U.unlock(t, 0, s, SELLER, U.sign64(s, SELLER, U.digest("doge", t, 0, one, U.ALL, [one, pay])), U.ALL)
    before = w.ix.answer("/offers")[1]["offers"]
    w.block(t)
    facts["sold"] = [[e["how"], e["item"], e["price"]] for e in w.ix.answer("/sales")[1]["events"]]
    facts["the coin is spent: offers and bids are over"] = [seen(), w.ix.answer("/bids/cat2i0")[1]["bids"]]
    facts["events"] = [[e["event"], e["price"]] for e in w.ix.answer("/activity?collection=" + cats)[1]["events"]]
    say(7, offer(cats, 300))
    facts["one that comes after its coin is spent"] = seen()
    w.ix.undo()
    w.ix.undo()
    facts["undone"] = w.ix.answer("/offers")[1]["offers"] == before
    raw = body(offer(cats, 500))[1]
    facts["void"] = [[n, try_(lambda r=r: U.decode(U.OFFER, r)["price"])] for n, r in (
        ("price 0", raw[:34] + bytes(4) + raw[38:]), ("an unknown flag", raw[:38] + b"\x02"), ("a byte short", raw[:-1]), ("a byte more", raw + b"\0"))]
    return facts


def split_cases():
    """Two items on one coin, and the seller keeps one: only what leaves the seller is sold and owes."""
    out = []
    for kept in ("junki0", "cat1i0", None):
        w, s, b = Chain("doge"), U.key_script("p2pkh", SELLER), U.key_script("p2pkh", BUYER)
        coin_, note, money = w.mint(10**8, s), w.mint(10**7, s), w.mint(2 * 10**9, b)
        w.block(coin_, note, money, items=[dict(id="junki0", txid=txid(coin_), vout=0, offset=0), dict(id="cat1i0", txid=txid(coin_), vout=0, offset=5 * 10**7)])
        c, m = w.coin(coin_), w.coin(money)
        w.block(w.tx([(w.coin(note), SELLER)], [U.tx_out(0, make_ask("doge", c, 10**9))]))
        a = w.ix.live_ask((c["prev"], 0))
        shown_in = [r["item"] for r in w.ix.answer("/market/cats")[1]["listings"]]   # named by the junk, listed with the cats too
        halves = [U.tx_out(5 * 10**7, s if kept == i else b) for i in ("junki0", "cat1i0")]
        t = dict(version=1, locktime=0, ins=[U.tx_in(m["prev"], 0), U.tx_in(c["prev"], 0)], outs=[U.tx_out(10**9, b), U.tx_out(10**9, s)] + halves)
        finish("doge", t, [m, c], c, a, None)
        w.block(t)
        e = [e for e in w.ix.answer("/sales")[1]["events"]]
        out.append(dict(kept=kept, listed_with_cats=shown_in, sold=[x["items"] for x in e], found=len(w.ix.answer("/sales?item=cat1i0")[1]["events"]), unpaid={i: w.ix.answer("/unpaid/" + i)[1]["total"] for i in ("junki0", "cat1i0")}))
    return out


def void_cases():
    chain, s = "btc", U.key_script("p2tr", SELLER)
    item = coin("void item", 546, s)
    good = make_ask(chain, item, 100_000)
    b = bytearray(body(good)[1])

    def read(raw, ch=chain, it=item): return try_(lambda: str(U.read_ask(ch, U.decode(U.ASK, bytes(raw)), 1, None, it)["net"]))

    def poke(at, v): c = bytearray(b); c[at:at + len(v)] = v; return c
    wj = coin("wojak", 10_000_000, U.key_script("p2wpkh", SELLER))
    sent = lambda raw: "order" if U.carrier_of(dict(outs=[U.tx_out(0, raw)])) else "no order"  # noqa: E731
    data = good[2:] if good[1] <= 75 else good[3:]
    return [
        ["the order itself", read(b)],
        ["price changed", read(poke(8, U.struct.pack("<I", U.pack32(90_000))))],
        ["price written the long way", read(poke(8, U.struct.pack("<I", 1 << 28 | 10_000)))],
        ["price 0", read(poke(8, b"\0\0\0\0"))],
        ["a slot on a SegWit coin", read(poke(7, b"\x01"))],
        ["opening block changed", read(poke(12, b"\x05\0"))],
        ["another coin", read(poke(0, b"\0"))],
        ["one signature byte changed", read(poke(77, bytes([b[77] ^ 1])))],
        ["for a coin of another value", read(b, it=dict(item, value=547))],
        ["a SegWit coin where SegWit never activated", read(body(make_ask("wjk", wj, 10_000_000))[1], "wjk", wj)],
        ["the script as sent", sent(good)],
        ["a byte after it", sent(good + b"\0")],
        ["a longer push than needed", sent(b"\x6a\x4d" + U.struct.pack("<H", len(data)) + data)],
        ["a push that says more than there is", sent(good[:-1])],
        ["version 2", sent(good.replace(b"\xd2\x11", b"\xd2\x21", 1))],
        ["fee over the cap", try_(lambda: U.decode(U.FEE, item["prev"][:6] + b"\0" + U.struct.pack("<HB", 2001, 0) + b"\1" * 20)["fee_bps"])],
        ["seller as own agent", try_(lambda: U.exclusive_script(U.pub(1), U.pub(1), 100, 0).hex())],
    ]


def gen():
    chains = {}
    for c in U.CHAINS:
        sales, orders = signed_sales(c)
        chains[c] = dict(orders=orders, addresses=[[k, U.address(c, U.key_script(k, SELLER))] for k in U.CHAINS[c]["spends"]],
                         sales=[dict(name=n, ok=ok, txid=shown(txid(t))) for n, t, _, ok in sales])
    amounts = [0, 1, 546, 2**28 - 1, 2_684_354_600, 420_690_000_000, 10**18]
    return dict(spec="UMP.md (draft)", note="Test keys are 11 to 16. tools/ump-consensus runs each sale through node code.",
                amounts=[[str(a), U.pack32(a), str(U.amount32(U.pack32(a)))] for a in amounts], void=void_cases(), start=start_cases(), bundle=bundle_case(), split=split_cases(), spent_bid=spent_bid_case(), offers=offer_case(), chains=chains,
                stories={c: story(c)[1] for c in ("doge", "btc", "lky", "wjk", "kot")})


def main(argv):
    if len(argv) == 3 and argv[1] == "gen":
        json.dump(gen(), open(argv[2], "w", encoding="utf-8", newline="\n"), indent=1); return 0
    if len(argv) == 3 and argv[1] == "check":
        want, got = json.load(open(argv[2], encoding="utf-8")), json.loads(json.dumps(gen()))
        rows = [(f"{a} {b}", want[a][b] == got[a][b]) for a in ("chains", "stories") for b in want[a]] + [(k, want[k] == got[k]) for k in ("amounts", "void", "start", "bundle", "split", "spent_bid", "offers")]
        for name, ok in rows:
            if not ok: print("DIFFERS:", name)
        print(f"{sum(ok for _, ok in rows)}/{len(rows)} groups ok"); return 0 if all(ok for _, ok in rows) else 1
    if len(argv) == 3 and argv[1] == "cases": json.dump(consensus_cases(), open(argv[2], "w", newline="\n")); return 0
    if len(argv) == 4 and argv[1] == "read":
        d = bytes.fromhex(argv[3]); o = body(b"\x6a" + U.push(d))
        print(json.dumps({k: v.hex() if isinstance(v, bytes) else v for k, v in U.decode(*o).items()} if o else "not a UMP order")); return 0
    if argv[1:] == ["chains"]:
        for k, c in U.CHAINS.items(): print(f"{k:11} {c['name']:20} {' '.join(c['spends']):18} exclusive: {'yes' if c['exclusive_from'] else 'no ':4} index: {c['inscriptions'] or 'none known'}")
        return 0
    print(U.__doc__); return 2
