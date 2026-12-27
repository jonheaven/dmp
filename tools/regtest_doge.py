"""Every UMP operation on a private Dogecoin chain, sent to a real Dogecoin Core that relays only standard transactions.

  python3 tools/regtest_doge.py <folder with dogecoind> <empty folder for its data>
  python3 tools/regtest_doge.py <the same two> http://127.0.0.1:8080/ump/v1/doge     # and compare your own index with it

Your index follows the node at http://ump:test@127.0.0.1:28555. After every block it must give the answers the reference index gives,
without verified collections. The items are real inscriptions.

Test keys only. After each block the reference index reads the same block from the node, and both must agree."""
import base64, json, os, struct, subprocess, sys, time, urllib.error, urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "reference"))
import ump as U
import ump_vectors as V
from ump_index import Index, shown, txid

BIN, DATA = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
OTHER = sys.argv[3].rstrip("/") if len(sys.argv) > 3 else None
PORT, D, FEE = 28555, 10**8, 5 * 10**6           # RPC port, one DOGE, a generous miner fee
S, B, A, C, VEN, T = V.SELLER, V.BUYER, V.AGENT, V.CREATOR, V.VENUE, V.THIEF
U.CHAINS["doge"]["exclusive_from"] = 1_351       # a private chain is short; CHECKLOCKTIMEVERIFY is on from this block
pk = lambda d: U.key_script("p2pkh", d)  # noqa: E731
results, sizes = [], []


def rpc(method, *params):
    r = urllib.request.Request(f"http://127.0.0.1:{PORT}/", json.dumps(dict(id=1, method=method, params=params)).encode(),
                               {"Authorization": "Basic " + base64.b64encode(b"ump:test").decode()})
    try: a = json.load(urllib.request.urlopen(r, timeout=60))
    except urllib.error.HTTPError as e: a = json.load(e)
    if a["error"]: raise RuntimeError(a["error"]["message"])
    return a["result"]


def parse(raw):
    at = 0

    def take(n): nonlocal at; at += n; return raw[at - n:at]
    def num(): n = take(1)[0]; return n if n < 253 else int.from_bytes(take({253: 2, 254: 4, 255: 8}[n]), "little")
    t = dict(version=struct.unpack("<i", take(4))[0], ins=[], outs=[])
    for _ in range(num()):
        i = U.tx_in(take(32), struct.unpack("<I", take(4))[0]); i["script"] = take(num()); i["seq"] = struct.unpack("<I", take(4))[0]; t["ins"].append(i)
    for _ in range(num()): v = struct.unpack("<Q", take(8))[0]; t["outs"].append(U.tx_out(v, take(num())))
    t["locktime"] = struct.unpack("<I", take(4))[0]
    assert at == len(raw); return t


def check(name, ok, note=""):
    results.append(ok); print("PASS" if ok else "FAIL", name, note, flush=True)


def send(name, t):
    raw = U.ser_tx(t)
    try: got = rpc("sendrawtransaction", raw.hex())
    except RuntimeError as e: check(name, False, f"node said: {e}"); return t
    assert got == shown(txid(t)); sizes.append((name, len(raw))); return t


def refused(name, t, *why):
    try: rpc("sendrawtransaction", U.ser_tx(t).hex()); check(name, False, "the node took it")
    except RuntimeError as e: check(name, not why or any(w in str(e) for w in why), f"({e})")


def c(t, v=0): return dict(prev=txid(t), vout=v, value=t["outs"][v]["value"], script=t["outs"][v]["script"])


def tx(ins, outs, locktime=0):
    t = dict(version=1, locktime=locktime, ins=[U.tx_in(k["prev"], k["vout"]) for k, _ in ins], outs=outs)
    for n, (k, d) in enumerate(ins): U.unlock(t, n, k["script"], d, U.sign64(k["script"], d, U.digest("doge", t, n, k, U.ALL)), U.ALL)
    return t


def local(a):
    """An address as the private chain writes it."""
    n = 0
    for x in a: n = n * 58 + "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz".index(x)
    raw = n.to_bytes(25, "big"); return U.b58check({0x1e: b"\x6f", 0x16: b"\xc4"}[raw[0]] + raw[1:21])


def localized(v, key=None):
    if isinstance(v, dict): return {k: localized(x, k) for k, x in v.items()}
    if isinstance(v, list): return [localized(x, key) for x in v]
    return local(v) if key in ("to", "seller", "buyer", "bidder", "owner", "by") and v else v


class Net:
    def __init__(self): self.ix, self.plain, self.born, self.ids, self.same, self.apart = None, None, [], {}, 0, []

    def mine(self, n=1, each=True):
        """Mines n blocks and compares after every one. each=False: only after the last, for a chain that has to grow past another first."""
        for _ in range(n if each else 1):
            for h in rpc("generate", 1 if each else n): self.read(h)
            if OTHER: self.compare()

    def compare(self):
        """Asks both indexes the same things, once the other has read the last block."""
        def get(q, body=None):
            r = urllib.request.Request(OTHER + q, body and json.dumps(body).encode(), {"Content-Type": "application/json"})
            try: return json.load(urllib.request.urlopen(r, timeout=20))
            except urllib.error.HTTPError as e: return json.load(e)
        tip = self.plain.blocks[-1]["hash"]
        for _ in range(600):
            try:
                if get("/status").get("block") == tip: break
            except OSError: pass
            time.sleep(0.1)
        else: raise SystemExit("the other index does not follow")
        ids = list(self.ids.values()); near = max(0, self.plain.height - 3)
        asks = [(q, None) for q in ("/status", "/market", "/listings?limit=2", "/listings?unpaid=none", "/auctions", "/bids", "/unpaid", "/sales?limit=500", f"/activity?after={near}:0", "/activity?limit=500")]
        for q, body in asks + ([("/items", dict(ids=ids))] if ids else []) + [(f"/{p}/{i}", None) for i in ids[-2:] for p in ("listing", "bids", "unpaid")]:
            want, got = localized(self.plain.answer(q, body)[1]), get(q, body)
            if want == got: self.same += 1
            elif len(self.apart) < 3: self.apart.append(q); print("DIFFERENT", q, "\n  reference:", json.dumps(want, sort_keys=True)[:1500], "\n  the other:", json.dumps(got, sort_keys=True)[:1500], flush=True)
            else: self.apart.append(q)

    def read(self, h):
        b = rpc("getblock", h)
        txs = [parse(bytes.fromhex(rpc("getrawtransaction", x))) for x in b["tx"]]
        names = {txid(t) for t in txs}
        for ix in (self.ix, self.plain): ix.apply(dict(height=b["height"], hash=h, prev=b["previousblockhash"], time=b["time"], txs=txs, items=[i for i in self.born if i["txid"] in names]))

    @property
    def height(self): return rpc("getblockcount")
    def ask(self, q, body=None): return self.ix.answer(q, body)[1]
    def item(self, i): return self.ask("/item/" + self.ids[i])




def main():
    os.makedirs(DATA, exist_ok=True)
    node = subprocess.Popen([os.path.join(BIN, "dogecoind"), "-regtest", f"-datadir={DATA}", "-txindex", "-acceptnonstdtxn=0", "-listen=0", "-dnsseed=0",
                             "-connect=0", "-rpcuser=ump", "-rpcpassword=test", f"-rpcport={PORT}", "-printtoconsole=0"])
    try:
        for _ in range(120):
            try: rpc("getblockcount"); break
            except Exception: time.sleep(0.25)
        run()
    finally:
        try: rpc("stop")
        except Exception: node.terminate()
        node.wait(60)
    print(f"{sum(results)}/{len(results)} passed on", "Dogecoin Core 1.14.9 regtest, standard transactions only")
    big = {}
    for n, z in sizes: big.setdefault(n.split(":")[0], z)
    print("bytes:", big)
    return 0 if all(results) else 1


def run():
    for _ in range(15): rpc("generate", 100)
    w = Net()
    w.ix = Index("doge", {"cats": dict(members=set(), royalty=(pk(C), 500))}, starts=0)
    w.plain = Index("doge", {}, starts=0)
    addr = lambda d: U.b58check(b"\x6f" + U.kind_of(pk(d))[1])  # noqa: E731
    # money: many coins of 20 DOGE for everybody, big ones for the buyer
    ids = [rpc("sendtoaddress", addr(d), n) for d, n in ((S, 2000), (B, 90000), (C, 200), (T, 200), (A, 200))]
    h = rpc("generate", 1)[0]
    w.read(h)
    purses = {}
    for d, i, n, each in zip((S, B, C, T, A), ids, (60, 60, 8, 8, 8), (20 * D, 1200 * D, 20 * D, 20 * D, 20 * D)):
        t = parse(bytes.fromhex(rpc("getrawtransaction", i)))
        k = next(c(t, v) for v, o in enumerate(t["outs"]) if o["script"] == pk(d))
        purses[d] = send("setup", tx([(k, d)], [U.tx_out(each, pk(d))] * n + [U.tx_out(k["value"] - n * each - 10 * D, pk(d))]))
    w.mine()
    used = {d: 0 for d in purses}

    def coin(d): used[d] += 1; return c(purses[d], used[d] - 1)

    def say(name, d, script):
        k = coin(d); return send(name, tx([(k, d)], [U.tx_out(0, script), U.tx_out(k["value"] - FEE, pk(d))]))

    def give(name, d=S, postage=D // 10, royal=False, mine=True):
        """A real inscription: a coin locked to a script that drops the content, then the transaction that shows it."""
        k = coin(d); lock = b"\x21" + U.pub(d) + b"\xad" + b"\x75" * 5 + b"\x51"; home = b"\xa9\x14" + U.hash160(lock) + b"\x87"
        a = send("inscription: commit", tx([(k, d)], [U.tx_out(postage + FEE, home), U.tx_out(k["value"] - postage - 2 * FEE, pk(d))]))
        t = dict(version=1, locktime=0, ins=[U.tx_in(txid(a), 0)], outs=[U.tx_out(postage, pk(d))])
        sig = U.wire_sig(pk(d), U.sign64(b"", d, U.digest("doge", t, 0, c(a), U.ALL, code=lock)), U.ALL)
        t["ins"][0]["script"] = U.push(b"ord") + b"\x51" + U.push(b"text/plain") + b"\x00" + U.push(name.encode()) + U.push(sig) + U.push(lock)
        send("inscription: reveal", t); w.ids[name] = i = shown(txid(t)) + "i0"
        if royal: w.ix.collections["cats"]["members"].add(i)
        w.born.append(dict(id=i, txid=txid(t), vout=0, offset=0))
        if mine: w.mine()
        return c(t)

    def ask(k, net, d=S, x=None, locktime=0): return V.make_ask("doge", k, net, x, locktime, d=d)

    def buy(k, a, x=None, drop=None, dues=None):
        roy = w.ix.owing((k["prev"], k["vout"]))[1] if dues is None else None; ven = w.ix.venue.get((k["prev"], k["vout"]))
        due = U.dues("doge", a["net"], roy, ven, x) if dues is None else dues
        p = [coin(B), coin(B)]; paid = sum(z["amount"] for z in due if z["for"] != drop)
        return V.fill("doge", k, a, x, p, pk(B), due, change=p[1]["value"] - paid - FEE, drop=drop)

    def live(k): return w.ix.live_ask((k["prev"], k["vout"]))

    def offer(name, k, price, d=B, roy=None, extra=FEE):
        """The two transactions of a bid: the coin, then the order spending its second output. Returns the coin and the order."""
        z = coin(d); a = send(name + ": its coin", tx([(z, d)], [U.tx_out(price + extra, pk(d)), U.tx_out(2 * FEE, pk(d)), U.tx_out(z["value"] - price - extra - 3 * FEE, pk(d))]))
        o = V.make_bid("doge", k, c(a), price, roy, d=d)
        send(name + ": the order", tx([(c(a, 1), d)], [U.tx_out(0, o), U.tx_out(FEE, pk(d))]))
        return c(a), o

    def accept(k, bid, d=S, bidder=B, roy=None):
        z, o = bid; b = U.decode(*V.body(o)); t = U.read_bid("doge", b, k, z, roy)
        U.unlock(t, 1, z["script"], bidder, b["sig"], U.ALL); U.unlock(t, 0, k["script"], d, U.sign64(k["script"], d, U.digest("doge", t, 0, k, U.ALL)), U.ALL)
        return t
    last = lambda i: w.ask(f"/sales?item={w.ids[i]}")["events"][-1:]  # noqa: E731
    owner = lambda i: w.ix.coins[w.ix.where[w.ids[i]]]["script"]  # noqa: E731

    print("\nRound 1: listings")
    k = give("dog1"); say("ask", S, ask(k, 10 * D)); w.mine()
    check("1 the listing shows", w.item("dog1")["listing"]["price"] == str(10 * D))
    t, cs = buy(k, live(k)); cheat = dict(t, outs=[dict(o) for o in t["outs"]]); cheat["outs"][1]["value"] -= 1; cheat["ins"] = [dict(i) for i in t["ins"]]
    V.finish("doge", cheat, cs, k, live(k), None); refused("1 a buyer paying 1 koinu less is refused", cheat, "script-verify", "mandatory")
    send("sale", t); w.mine(); check("1 sold: the item is the buyer's and the seller is paid", owner("dog1") == pk(B) and last("dog1")[0]["price"] == str(10 * D) and w.item("dog1")["listing"] is None)
    k = give("dog2")
    for net, want in ((10, 10), (8, 8), (9, 8)):
        say("ask", S, ask(k, net * D)); w.mine(); check(f"2 listed at {net}: the price shows {want}", w.item("dog2")["listing"]["price"] == str(want * D))
    old = live(k); moved = send("cancel", tx([(k, S), (coin(S), S)], [U.tx_out(k["value"], pk(S)), U.tx_out(19 * D, pk(S))])); w.mine()
    check("3 moved: the listing is gone", w.item("dog2")["listing"] is None and not last("dog2"))
    refused("3 the old signature no longer buys it", buy(k, old, dues=[])[0], "issing inputs", "inputs-spent")
    k = give("dog3"); L = w.height + 4; say("ask", S, ask(k, 30 * D, locktime=L)); say("ask", S, ask(k, 20 * D, locktime=L + 4)); w.mine()
    check("4 a timed listing doesn't show early", w.item("dog3")["listing"] is None)
    early = U.read_ask("doge", U.decode(*V.body(ask(k, 30 * D, locktime=L))), w.height, None, k)
    refused("4 and can't be bought early", buy(k, early, dues=[])[0], "non-final")
    w.mine(L - w.height); check("4 the first step shows at its block", w.item("dog3")["listing"]["price"] == str(30 * D))
    w.mine(4); check("4 the price falls at the second", w.item("dog3")["listing"]["price"] == str(20 * D))
    send("timed sale", buy(k, live(k))[0]); w.mine(); check("4 sold at the second step", last("dog3")[0]["price"] == str(20 * D))
    k = give("tiny", postage=D // 1000); say("ask", S, ask(k, 5 * D)); w.mine(); send("sale of an item on 0.001 DOGE", buy(k, live(k))[0]); w.mine()
    check("  an item on the smallest coin sells too", owner("tiny") == pk(B))

    print("\nRound 2: bids")
    k = give("dog5"); b = offer("bid", k, 50 * D); w.mine(); check("5 the bid shows on an unlisted item", w.item("dog5")["best_bid"]["price"] == str(50 * D))
    send("bid accepted", accept(k, b)); w.mine(); check("5 accepted: a bid sale", last("dog5")[0]["how"] == "bid" and owner("dog5") == pk(B))
    k = give("dog6"); b = offer("bid", k, 50 * D); w.mine(); send("withdraw", tx([(b[0], B)], [U.tx_out(50 * D, pk(B))])); w.mine()
    check("6 withdrawn: the bid is gone", w.item("dog6")["best_bid"] is None); refused("6 and can't be accepted", accept(k, b), "issing inputs", "inputs-spent")
    k1, k2 = give("dog7a"), give("dog7b"); b1 = offer("bid", k1, 40 * D); o2 = V.make_bid("doge", k2, b1[0], 40 * D)
    # the second order on the same coin has to spend another output of the coin's own transaction
    src = next(t for t in [parse(bytes.fromhex(rpc("getrawtransaction", shown(b1[0]["prev"]))))]); z = c(src, 2)
    send("bid", tx([(z, B)], [U.tx_out(0, o2), U.tx_out(z["value"] - FEE, pk(B))])); w.mine()
    check("7 one coin, bids on two items", all(w.item(i)["best_bid"] for i in ("dog7a", "dog7b")))
    send("bid accepted", accept(k1, b1)); w.mine(); check("7 the first sale ends the other", w.item("dog7b")["best_bid"] is None); refused("7 which can't be accepted", accept(k2, (b1[0], o2)), "issing inputs", "inputs-spent")

    print("\nRound 3: auctions")
    terms = lambda k, early, span=6: U.encode(U.AUCTION, prev=k["prev"], vout=k["vout"], reserve=20 * D, span=span, raise_bps=500, raise_min=0, extend=3, early=early)  # noqa: E731
    k = give("dog8"); say("auction", S, terms(k, False)); w.mine(); end = w.ask("/auctions")["auctions"][0]["end"]
    offer("bid", k, 10 * D); b1 = offer("bid", k, 30 * D); w.mine(); z = w.ask("/auctions")["auctions"][0]
    check("8 a bid under the reserve doesn't count", z["counted"] == 1 and z["top"]["price"] == str(30 * D))
    w.mine(end - w.height - 1); b2 = offer("bid", k, 40 * D); w.mine(); z = w.ask("/auctions")["auctions"][0]; check("8 a late bid moves the end", z["end"] == end + 3 and z["top"]["price"] == str(40 * D), f"{end} -> {z['end']}")
    send("withdraw", tx([(b2[0], B)], [U.tx_out(40 * D, pk(B))])); w.mine(); check("9 the top bidder withdraws, the next one leads", w.ask("/auctions")["auctions"][0]["top"]["price"] == str(30 * D))
    w.mine(5); check("8 the auction closes", w.ask("/auctions")["auctions"][0]["open"] is False)
    send("bid accepted", accept(k, b1)); w.mine(); check("8 the owner accepts the winner", last("dog8")[0]["price"] == str(30 * D) and not w.ask("/auctions")["auctions"])
    for early in (True, False):
        n = f"dog9{early}"; k = give(n); say("auction", S, terms(k, early)); w.mine(); b = offer("bid", k, 25 * D); w.mine(); send("bid accepted", accept(k, b)); w.mine()
        check(f"9 accepted early, {'as the terms allow' if early else 'against the terms: still a sale, the chain decides'}", last(n)[0]["price"] == str(25 * D))

    print("\nRound 4: fees")
    give("manifest", C); name = w.ids["manifest"]
    say("approval", C, U.encode(U.APPROVE, item=name)); w.mine(); check("10 the creator approves a manifest", [x for _, x in w.ix.approvals[name]] == [pk(C)])
    k = give("royal1", royal=True); say("ask", S, ask(k, 100 * D)); w.mine(); send("sale with a royalty", buy(k, live(k))[0]); w.mine()
    check("10 sold with its royalty: nothing owed", last("royal1")[0]["dues"][0]["paid"] == str(5 * D) and not w.item("royal1")["unpaid"])
    k = give("royal2", royal=True); say("ask", S, ask(k, 100 * D)); w.mine(); t = send("sale", buy(k, live(k), drop="royalty")[0]); w.mine()
    check("11 sold without it: 5 DOGE unpaid, still the buyer's", w.ask("/unpaid/" + w.ids["royal2"])["total"] == str(5 * D) and owner("royal2") == pk(B))
    note = U.encode(U.PAID, sale=txid(t), input=1)
    for half in (3 * D, 0):
        z = coin(B); send("unpaid fee paid", tx([(z, B)], [U.tx_out(5 * D // 2, pk(C)), U.tx_out(0, note), U.tx_out(z["value"] - 5 * D // 2 - FEE, pk(B))])); w.mine()
        check(f"11 half paid: {'half left' if half else 'nothing left'}", w.ask("/unpaid/" + w.ids["royal2"])["total"] == str(5 * D // 2 if half else 0))
    k = give("royal3", royal=True); say("ask", S, ask(k, 100 * D)); w.mine(); t = send("sale", buy(k, live(k), drop="royalty")[0]); w.mine(); note = U.encode(U.PAID, sale=txid(t), input=1)
    say("unpaid fee", T, note); w.mine(); check("11 a stranger can't let it go", w.ask("/unpaid/" + w.ids["royal3"])["total"] == str(5 * D))
    say("unpaid fee", C, note); w.mine(); check("11 the creator can", w.ask("/unpaid/" + w.ids["royal3"])["total"] == "0")
    k = give("royal4", royal=True); say("venue fee", S, U.encode(U.FEE, prev=k["prev"], vout=0, fee_bps=200, to=pk(VEN))); say("ask", S, ask(k, 100 * D)); w.mine()
    check("12 royalty and venue fee both show", [(d["for"], d["amount"]) for d in w.item("royal4")["listing"]["dues"]] == [("royalty", str(5 * D)), ("venue", str(2 * D))])
    b = offer("bid", k, 60 * D, roy=(pk(C), 500)); w.mine(); t = accept(k, b, roy=(pk(C), 500)); cut = dict(t, outs=[dict(o) for o in t["outs"][:2]], ins=[dict(i) for i in t["ins"]]); cut["outs"][1]["value"] = 60 * D
    U.unlock(cut, 0, k["script"], S, U.sign64(k["script"], S, U.digest("doge", cut, 0, k, U.ALL)), U.ALL); refused("12 a bid's royalty can't be cut out", cut, "script-verify", "mandatory")
    send("bid with royalty accepted", t); w.mine(); check("12 the bid sale paid it", last("royal4")[0]["dues"][0]["paid"] == str(3 * D) and not w.item("royal4")["unpaid"])
    k1, k2, z = give("junk", mine=False), give("good", royal=True), coin(S)
    t = send("two items on one coin", tx([(k1, S), (k2, S), (z, S)], [U.tx_out(D // 5, pk(S)), U.tx_out(z["value"] - FEE, pk(S))])); w.mine()
    say("ask", S, ask(c(t), 100 * D)); w.mine(); q = w.item("junk")["listing"]; check("12 a junk item in front hides no royalty", q["also_on_coin"] == [w.ids["good"]] and q["dues"][0]["amount"] == str(5 * D))

    print("\nRound 5: exclusive listings")
    def held(name, days):
        x = dict(seller=U.pub(S), agent=U.pub(A), until=w.height + days, fee_bps=250); terms = U.decode(*V.body(U.encode(U.EXCLUSIVE, **x)))
        k = give(name, royal=name == "excl1"); z = coin(S); home = U.exclusive_scripts("doge", terms)[0]
        t = send("into an exclusive listing", tx([(k, S), (z, S)], [U.tx_out(k["value"], home), U.tx_out(z["value"] - FEE, pk(S))])); say("exclusive terms", S, U.encode(U.EXCLUSIVE, **x)); w.mine(); return c(t), terms
    k, x = held("excl1", 40); say("ask", S, ask(k, 100 * D, x=x)); w.mine(); q = w.item("excl1")["listing"]
    check("13 listed in public, with both fees", [d["for"] for d in q["dues"]] == ["royalty", "agent"] and q["exclusive"]["until"] == x["until"])
    t, cs = buy(k, live(k), x); alone = dict(t, ins=[dict(i) for i in t["ins"]]); V.finish("doge", alone, cs, k, live(k), x, agent=T); refused("13 no sale without the agent", alone, "script-verify", "mandatory")
    cut = dict(t, ins=[dict(i) for i in t["ins"]], outs=[dict(o) for o in t["outs"]]); cut["outs"][3]["value"] -= D
    for n, z in enumerate(cs):
        if z is not k: U.unlock(cut, n, z["script"], B, U.sign64(z["script"], B, U.digest("doge", cut, n, z, U.ALL)), U.ALL)
    refused("13 the royalty can't be lowered after the agent signed", cut, "script-verify", "mandatory")
    send("exclusive sale", t); w.mine(); check("13 sold with the agent: nothing owed", owner("excl1") == pk(B) and not w.item("excl1")["unpaid"] and [d["paid"] for d in last("excl1")[0]["dues"]] == [str(5 * D), str(5 * D // 2)])
    k, x = held("excl2", 8)

    def back(lock):
        z = coin(S); t = dict(version=1, locktime=lock, ins=[U.tx_in(k["prev"], k["vout"], U.NOT_FINAL), U.tx_in(z["prev"], z["vout"])], outs=[U.tx_out(k["value"], pk(S)), U.tx_out(z["value"] - FEE, pk(S))])
        U.unlock_exclusive(t, 0, k["script"], x, [U.wire_sig(pk(S), U.sign64(b"", S, U.digest("doge", t, 0, k, U.ALL, code=x["script"])), U.ALL)])
        U.unlock(t, 1, z["script"], S, U.sign64(z["script"], S, U.digest("doge", t, 1, z, U.ALL)), U.ALL); return t
    refused("13 the seller can't take it back before the date", back(x["until"]), "non-final"); refused("13 nor by writing an earlier date", back(w.height - 1), "script-verify", "Locktime")
    w.mine(x["until"] - w.height); send("taken back", back(x["until"])); w.mine(); check("13 after the date the seller takes it back alone", owner("excl2") == pk(S) and not last("excl2"))

    print("\nTaking blocks back")
    a, tip = w.ix.digest(), w.height
    events = json.dumps(w.ix.events, default=str); hashes = [rpc("getblockhash", tip - n) for n in range(29, -1, -1)]
    for _ in hashes: w.ix.undo(); w.plain.undo()
    for h in hashes: w.read(h)
    check("30 blocks undone and read again: the same index", w.ix.digest() == a and json.dumps(w.ix.events, default=str) == events)

    if OTHER:       # the same for the other index, by the node itself: 12 blocks replaced by 13 others that hold the same transactions
        rpc("invalidateblock", hashes[-12])
        for ix in (w.ix, w.plain):
            while ix.height > tip - 12: ix.undo()
        w.mine(13, each=False); check("12 blocks replaced: both follow", not w.apart)
        check(f"the other index gave the same {w.same} answers", not w.apart, f"different: {sorted(set(w.apart))[:12]}" if w.apart else "")


if __name__ == "__main__": sys.exit(main())
