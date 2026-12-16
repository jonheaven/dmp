#!/usr/bin/env python3
"""ÐMP binary orders (compact-orders.md §18 framing, §20 asks and bids), written from the spec only.

Self-contained: hashlib + hmac and its own secp256k1 arithmetic. No dogex, wow, bitcoinjs or `ecdsa`.

  dmp_binary.py gen   <out.json>     regenerate vectors (deterministic: RFC 6979 nonces, fixed keys)
  dmp_binary.py check <vectors.json> verify every case against this implementation

TESTING TOOL. Keys are fixed small scalars, public by construction. It never broadcasts anything.
"""
import base64, hashlib, hmac, json, struct, sys

# ── secp256k1 ───────────────────────────────────────────────────────────────
P = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFC2F
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
     0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)

def _add(a, b):
    if a is None: return b
    if b is None: return a
    if a[0] == b[0] and (a[1] + b[1]) % P == 0: return None
    if a == b: l = 3 * a[0] * a[0] * pow(2 * a[1], -1, P) % P
    else: l = (b[1] - a[1]) * pow(b[0] - a[0], -1, P) % P
    x = (l * l - a[0] - b[0]) % P
    return (x, (l * (a[0] - x) - a[1]) % P)

def _mul(k, pt):
    r = None
    while k:
        if k & 1: r = _add(r, pt)
        pt = _add(pt, pt); k >>= 1
    return r

def compress(pt): return bytes([2 + (pt[1] & 1)]) + pt[0].to_bytes(32, "big")
def pub(d): return compress(_mul(d, G))

def _rfc6979(d, z):
    x, h = d.to_bytes(32, "big"), (z % N).to_bytes(32, "big")
    V, K = b"\x01" * 32, b"\x00" * 32
    K = hmac.new(K, V + b"\x00" + x + h, hashlib.sha256).digest(); V = hmac.new(K, V, hashlib.sha256).digest()
    K = hmac.new(K, V + b"\x01" + x + h, hashlib.sha256).digest(); V = hmac.new(K, V, hashlib.sha256).digest()
    while True:
        V = hmac.new(K, V, hashlib.sha256).digest()
        k = int.from_bytes(V, "big")
        if 1 <= k < N: return k
        K = hmac.new(K, V + b"\x00", hashlib.sha256).digest(); V = hmac.new(K, V, hashlib.sha256).digest()

def sign_rs(d, digest):
    """Low-S (r, s) over a 32-byte digest."""
    z = int.from_bytes(digest, "big")
    k = _rfc6979(d, z)
    r = _mul(k, G)[0] % N
    s = pow(k, -1, N) * (z + r * d) % N
    if s > N // 2: s = N - s
    return r, s

def recover(r, s, recid, digest):
    x = r + (recid >> 1) * N
    if x >= P: return None
    y2 = (pow(x, 3, P) + 7) % P
    y = pow(y2, (P + 1) // 4, P)
    if y * y % P != y2: return None
    if (y & 1) != (recid & 1): y = P - y
    z = int.from_bytes(digest, "big")
    ri = pow(r, -1, N)
    q = _add(_mul(s * ri % N, (x, y)), _mul((-z * ri) % N, G))
    return None if q is None else compress(q)

def der(r, s):
    def i(v):
        b = v.to_bytes(32, "big").lstrip(b"\x00") or b"\x00"
        if b[0] & 0x80: b = b"\x00" + b
        return b"\x02" + bytes([len(b)]) + b
    body = i(r) + i(s)
    return b"\x30" + bytes([len(body)]) + body

# ── hashing, scripts, addresses ─────────────────────────────────────────────
def sha256d(b): return hashlib.sha256(hashlib.sha256(b).digest()).digest()
def hash160(b): return hashlib.new("ripemd160", hashlib.sha256(b).digest()).digest()
def p2pkh(h20): return b"\x76\xa9\x14" + h20 + b"\x88\xac"
def p2pkh_hash(script):
    return script[3:23] if len(script) == 25 and script[:3] == b"\x76\xa9\x14" and script[23:] == b"\x88\xac" else None
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
def b58check(data):
    data = data + sha256d(data)[:4]
    n, out = int.from_bytes(data, "big"), ""
    while n: n, m = divmod(n, 58); out = B58[m] + out
    return "1" * (len(data) - len(data.lstrip(b"\x00"))) + out
def b58check_decode(s):
    n = 0
    for c in s: n = n * 58 + B58.index(c)
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    raw = b"\x00" * (len(s) - len(s.lstrip("1"))) + raw
    if sha256d(raw[:-4])[:4] != raw[-4:]: raise ValueError("bad checksum")
    return raw[:-4]
CHAINS = {"dogecoin": (0x1E, 0x16), "dogecoin-testnet": (0x71, 0xC4), "dogecoin-regtest": (0x6F, 0xC4)}
def address(script, chain):
    pkh, sh = CHAINS[chain]
    if p2pkh_hash(script): return b58check(bytes([pkh]) + script[3:23])
    if len(script) == 23 and script[:2] == b"\xa9\x14" and script[22] == 0x87: return b58check(bytes([sh]) + script[2:22])
    raise ValueError("not P2PKH/P2SH")
def address_script(addr, chain):
    d = b58check_decode(addr)
    pkh, sh = CHAINS[chain]
    if len(d) == 21 and d[0] == pkh: return p2pkh(d[1:])
    if len(d) == 21 and d[0] == sh: return b"\xa9\x14" + d[1:] + b"\x87"
    raise ValueError("address is not P2PKH/P2SH on this chain")

# ── transactions (legacy, no witness) ───────────────────────────────────────
def varint(n):
    if n < 0xFD: return bytes([n])
    if n <= 0xFFFF: return b"\xfd" + struct.pack("<H", n)
    return b"\xfe" + struct.pack("<I", n)
def ser_tx(t):
    b = struct.pack("<i", t["version"]) + varint(len(t["ins"]))
    for i in t["ins"]:
        b += i["prev"] + struct.pack("<I", i["vout"]) + varint(len(i["script"])) + i["script"] + struct.pack("<I", i["seq"])
    b += varint(len(t["outs"]))
    for o in t["outs"]:
        b += struct.pack("<Q", o["value"]) + varint(len(o["script"])) + o["script"]
    return b + struct.pack("<I", t["locktime"])
def txid_bytes(raw): return sha256d(raw)          # serialized (internal) order
def txid_hex(raw): return sha256d(raw)[::-1].hex()  # displayed order
def tx_in(prev, vout, seq=0xFFFFFFFF, script=b""): return dict(prev=prev, vout=vout, script=script, seq=seq)
def tx_out(value, script): return dict(value=value, script=script)

def sighash_all(t, index, script_code):
    c = dict(t, ins=[dict(i, script=(script_code if n == index else b"")) for n, i in enumerate(t["ins"])])
    return sha256d(ser_tx(c) + struct.pack("<I", 0x01))

def sighash_single_acp(t, index, script_code):
    i = t["ins"][index]
    outs = [tx_out(0xFFFFFFFFFFFFFFFF, b"") for _ in range(index)] + [t["outs"][index]]
    c = dict(version=t["version"], locktime=t["locktime"], ins=[dict(i, script=script_code)], outs=outs)
    return sha256d(ser_tx(c) + struct.pack("<I", 0x83))

def push(b):
    if len(b) <= 75: return bytes([len(b)]) + b
    if len(b) <= 255: return b"\x4c" + bytes([len(b)]) + b
    return b"\x4d" + struct.pack("<H", len(b)) + b

# ── §18 framing ─────────────────────────────────────────────────────────────
ACTIVATION = {"dogecoin": 6_510_000, "dogecoin-testnet": 0, "dogecoin-regtest": 0}
UNIT = 100_000
ASK, BID = 0x11, 0x12
PAYLOAD_LEN = {1: 78, 2: 78}

def carrier_script(data):
    return b"\x6a" + push(data)

def parse_carrier(script):
    """None = not a candidate; ("void", why); ("unknown-version", v); ("ok", version, kind, body)."""
    if script[:1] != b"\x6a" or len(script) < 2: return None
    op = script[1]
    if 1 <= op <= 75: n, start = op, 2
    elif op == 0x4C and len(script) >= 3: n, start = script[2], 3
    elif op == 0x4D and len(script) >= 4: n, start = struct.unpack("<H", script[2:4])[0], 4
    else: return None
    if len(script) < start + 1 or script[start] != 0xD2: return None
    data = script[start:start + n]
    if len(data) < n: return ("void", "truncated push")
    if len(script) != start + n: return ("void", "bytes after the push")
    if (op == 0x4C and n <= 75) or op == 0x4D: return ("void", "non-minimal push")
    if not 3 <= n <= 80: return ("void", "data must be 3..80 bytes")
    vk = data[1]
    if vk >> 4 != 1: return ("unknown-version", vk >> 4)
    return ("ok", vk >> 4, vk & 0x0F, data[2:])

# ── §20.2 common ────────────────────────────────────────────────────────────
def ref_matches(ref6, vout, prev_bytes, prev_vout):
    return prev_bytes[:6] == ref6 and prev_vout == vout

def parse_rs(b64):
    r, s = int.from_bytes(b64[:32], "big"), int.from_bytes(b64[32:], "big")
    if not (0 < r < N and 0 < s < N): raise ValueError("r or s out of range")
    if s > N // 2: raise ValueError("s must be low-S")
    return r, s

def recover_owner(r, s, digest, script):
    """Compressed key whose P2PKH is `script`, or None (§20.2 key recovery)."""
    h = p2pkh_hash(script)
    if h is None: return None
    for recid in range(4):
        q = recover(r, s, recid, digest)
        if q is not None and hash160(q) == h: return q
    return None

def lock_height(lock, carrier_height):
    if lock == 0: return 0
    base = max(0, carrier_height - 32768)
    return base + ((lock - base) % 65536)

def lock_field(L):
    return L % 65536

# ── §20.3 ask ───────────────────────────────────────────────────────────────
def decode_ask(body):
    if len(body) != 78: raise ValueError("ask payload must be 78 bytes")
    ref6, vout, slot = body[:6], body[6], body[7]
    net_units, lock = struct.unpack("<I", body[8:12])[0], struct.unpack("<H", body[12:14])[0]
    if slot == 0: raise ValueError("slot must be 1..255")
    if net_units == 0: raise ValueError("net must be > 0")
    r, s = parse_rs(body[14:78])
    return dict(ref6=ref6, vout=vout, slot=slot, net=net_units * UNIT, lock=lock, r=r, s=s)

def encode_ask(prev_bytes, vout, slot, net, L, r, s):
    assert net % UNIT == 0
    return bytes([0xD2, ASK]) + prev_bytes[:6] + bytes([vout, slot]) + struct.pack("<I", net // UNIT) \
        + struct.pack("<H", lock_field(L)) + r.to_bytes(32, "big") + s.to_bytes(32, "big")

def ask_template(prev_bytes, vout, owner_script, slot, net, L):
    ins = [tx_in(b"\x00" * 32, i, 0xFFFFFFFE) for i in range(slot)]
    ins.append(tx_in(prev_bytes, vout, 0xFFFFFFFF if L == 0 else 0xFFFFFFFE))
    outs = [tx_out(100_000, owner_script) for _ in range(slot)] + [tx_out(net, owner_script)]
    return dict(version=2, locktime=L, ins=ins, outs=outs)

def resolve_ask(body, carrier_height, candidates):
    """candidates: [{prev: bytes32, vout, script}] holding inscriptions. → dict or raises."""
    a = decode_ask(body)
    L = lock_height(a["lock"], carrier_height)
    for c in candidates:
        if not ref_matches(a["ref6"], a["vout"], c["prev"], c["vout"]): continue
        t = ask_template(c["prev"], c["vout"], c["script"], a["slot"], a["net"], L)
        digest = sighash_single_acp(t, a["slot"], c["script"])
        q = recover_owner(a["r"], a["s"], digest, c["script"])
        if q:
            return dict(a, prev=c["prev"], prevout_vout=c["vout"], script=c["script"], locktime=L, pubkey=q,
                        digest=digest, template=t, der=der(a["r"], a["s"]), pending=L > carrier_height)
    raise ValueError("no candidate outpoint verifies")

def equivalent_order(res, inscription_id, chain, ts):
    o = {"p": "dmp", "v": "2", "op": "list", "chain": chain, "inscription_id": inscription_id,
         "utxo": f"{res['prev'][::-1].hex()}:{res['prevout_vout']}", "price": str(res["net"]),
         "pay_to": address(res["script"], chain), "pubkey": res["pubkey"].hex(),
         "sig": (res["der"] + b"\x83").hex(), "ts": ts}
    if res["slot"] != 1: o["slot"] = res["slot"]
    if res["locktime"]: o["locktime"] = res["locktime"]
    return o

# ── §20.4 bid ───────────────────────────────────────────────────────────────
def decode_bid(body):
    if len(body) != 78: raise ValueError("bid payload must be 78 bytes")
    flags, reserved = body[11], body[12:14]
    if flags & 0xFE: raise ValueError("unknown flag bits")
    if reserved != b"\x00\x00": raise ValueError("reserved bytes must be 0")
    price_units = struct.unpack("<I", body[7:11])[0]
    if price_units == 0: raise ValueError("price must be > 0")
    r, s = parse_rs(body[14:78])
    return dict(ref6=body[:6], vout=body[6], price=price_units * UNIT, royalty_flag=bool(flags & 1), r=r, s=s)

def encode_bid(prev_bytes, vout, price, royalty_flag, r, s):
    return bytes([0xD2, BID]) + prev_bytes[:6] + bytes([vout]) + struct.pack("<I", price // UNIT) \
        + bytes([1 if royalty_flag else 0]) + b"\x00\x00" + r.to_bytes(32, "big") + s.to_bytes(32, "big")

def bid_coin(carrier):
    i0 = carrier["ins"][0]
    if i0["vout"] == 0: raise ValueError("carrier input 0 must spend an output with index > 0")
    return i0["prev"], 0

def bid_fill(dog, coin, price, royalty):
    """dog/coin: {prev, vout, value, script}; royalty: None or (script, amount)."""
    outs = [tx_out(dog["value"], coin["script"]), tx_out(price - (royalty[1] if royalty else 0), dog["script"])]
    if royalty: outs.append(tx_out(royalty[1], royalty[0]))
    return dict(version=2, locktime=0, ins=[tx_in(dog["prev"], dog["vout"]), tx_in(coin["prev"], coin["vout"])], outs=outs)

def royalty_for(bid, terms, chain):
    if not bid["royalty_flag"]: return None
    if not terms: raise ValueError("royalty flag set but the dog has no verified royalty terms")
    amount = bid["price"] * terms["royalty_bps"] // 10_000
    if amount == 0: raise ValueError("royalty rounds to 0")
    return (address_script(terms["royalty_address"], chain), amount)

def bid_live(body, dog, coin, terms, chain):
    """Serving rule §20.4 for one resolved dog candidate. Returns (fill tx, buyer key) or raises."""
    b = decode_bid(body)
    if not ref_matches(b["ref6"], b["vout"], dog["prev"], dog["vout"]): raise ValueError("ref does not match")
    if p2pkh_hash(coin["script"]) is None: raise ValueError("bid coin must be P2PKH")
    if coin["value"] < b["price"]: raise ValueError("coin below price")
    roy = royalty_for(b, terms, chain)
    if b["price"] - (roy[1] if roy else 0) < 100_000: raise ValueError("seller output below dust")
    if roy and roy[1] < 100_000: raise ValueError("royalty output below dust")
    t = bid_fill(dog, coin, b["price"], roy)
    digest = sighash_all(t, 1, coin["script"])
    q = recover_owner(b["r"], b["s"], digest, coin["script"])
    if q is None: raise ValueError("buyer signature does not verify")
    return t, q, digest

def link(data): return base64.urlsafe_b64encode(data).rstrip(b"=").decode()
def unlink(s): return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))

# ── vectors ─────────────────────────────────────────────────────────────────
CHAIN = "dogecoin-regtest"
SELLER, BUYER, OTHER, CREATOR = 11, 12, 13, 14

def _coinbase_like(outs, tag):
    return dict(version=1, locktime=0, ins=[tx_in(b"\x00" * 32, 0xFFFFFFFF, 0xFFFFFFFF, push(tag))], outs=outs)

def gen():
    sk, bk, ok, ck = pub(SELLER), pub(BUYER), pub(OTHER), pub(CREATOR)
    seller_s, buyer_s, other_s = p2pkh(hash160(sk)), p2pkh(hash160(bk)), p2pkh(hash160(ok))
    creator_addr = address(p2pkh(hash160(ck)), CHAIN)
    dog_parent = _coinbase_like([tx_out(100_000, seller_s), tx_out(5_000_000, seller_s)], b"dog")
    dog_raw = ser_tx(dog_parent); dog_prev = txid_bytes(dog_raw)
    dog_cand = dict(prev=dog_prev, vout=0, script=seller_s)
    H = 1000
    out = dict(spec="compact-orders.md §18, §20", network=CHAIN, unit_koinu=UNIT,
               generated_by="reference/dmp_binary.py gen",
               keys=dict(seller=sk.hex(), buyer=bk.hex(), other=ok.hex(), creator=ck.hex(),
                         note="private keys are the scalars 11, 12, 13, 14: test only"),
               dog=dict(parent_tx_hex=dog_raw.hex(), txid=txid_hex(dog_raw), vout=0, value=100_000,
                        script_hex=seller_s.hex(), inscription_id=f"{txid_hex(dog_raw)}i0"))

    def ask_case(name, slot=1, net=10 * 100_000_000, L=0, key=SELLER, H=H, cands=None, mutate=None, note=None, expect_ok=True):
        t = ask_template(dog_prev, 0, seller_s, slot, net, L)
        r, s = sign_rs(key, sighash_single_acp(t, slot, seller_s))
        data = encode_ask(dog_prev, 0, slot, net, L, r, s)
        if mutate: data = mutate(data)
        cands = cands or [dog_cand]
        c = dict(name=name, carrier_spk_hex=carrier_script(data).hex(), carrier_height=H, carrier_ntime=1_790_000_000,
                 candidates=[dict(txid=x["prev"][::-1].hex(), vout=x["vout"], script_hex=x["script"].hex()) for x in cands])
        if note: c["note"] = note
        try:
            k = parse_carrier(bytes.fromhex(c["carrier_spk_hex"]))
            if not k or k[0] != "ok": raise ValueError("carrier framing")
            res = resolve_ask(k[3], H, cands)
            c["expect"] = dict(result="ok", utxo=f"{res['prev'][::-1].hex()}:{res['prevout_vout']}", pubkey=res["pubkey"].hex(),
                               net=str(res["net"]), slot=res["slot"], locktime=res["locktime"], pending=res["pending"],
                               sighash=res["digest"].hex(), sig_der_hex=res["der"].hex(),
                               template_tx_hex=ser_tx(res["template"]).hex(),
                               order=equivalent_order(res, out["dog"]["inscription_id"], CHAIN, 1_790_000_000),
                               link=link(data))
        except ValueError as e:
            c["expect"] = dict(result="void", reason=str(e))
        assert (c["expect"]["result"] == "ok") == expect_ok, (name, c["expect"])
        return c

    decoy = dict(prev=dog_prev[:6] + b"\xee" * 26, vout=0, script=other_s)
    def high_s(d):
        s = int.from_bytes(d[48:80], "big"); return d[:48] + (N - s).to_bytes(32, "big")
    out["asks"] = [
        ask_case("ask-basic"),
        ask_case("ask-slot-3", slot=3),
        ask_case("ask-timed-pending", L=H + 60, note="lock > carrier height: pending until block L"),
        ask_case("ask-timed-already-open", L=H - 5),
        ask_case("ask-lock-wraps", L=6_553_605, H=6_553_590, note="L mod 65536 = 5, decoded across the 65536 boundary"),
        ask_case("ask-prefix-collision", cands=[decoy, dog_cand], note="decoy shares ref6 and vout; only the real outpoint verifies"),
        ask_case("ask-wrong-key", key=OTHER, expect_ok=False),
        ask_case("ask-high-s", mutate=high_s, expect_ok=False),
        ask_case("ask-slot-0", mutate=lambda d: d[:9] + b"\x00" + d[10:], expect_ok=False),
        ask_case("ask-net-0", mutate=lambda d: d[:10] + b"\x00\x00\x00\x00" + d[14:], expect_ok=False),
        ask_case("ask-short", mutate=lambda d: d[:-1], expect_ok=False, note="79 data bytes: wrong payload length"),
        ask_case("ask-no-candidate", cands=[decoy], expect_ok=False),
    ]

    # bids: tx A makes the coin at A:0, the carrier spends A:1
    price = 50 * 100_000_000
    a_tx = _coinbase_like([tx_out(price + 1_000_000, buyer_s), tx_out(2_000_000, buyer_s)], b"bidcoin")
    a_raw = ser_tx(a_tx); a_prev = txid_bytes(a_raw)
    coin = dict(prev=a_prev, vout=0, value=price + 1_000_000, script=buyer_s)
    dog = dict(prev=dog_prev, vout=0, value=100_000, script=seller_s)
    terms = dict(royalty_address=creator_addr, royalty_bps=500)

    def bid_case(name, flag=False, terms_sign=None, terms_check=None, carrier_vout=1, mutate=None, coin_value=None, expect_ok=True, note=None):
        roy = royalty_for(dict(price=price, royalty_flag=flag), terms_sign, CHAIN) if flag else None
        t = bid_fill(dog, coin, price, roy)
        r, s = sign_rs(BUYER, sighash_all(t, 1, buyer_s))
        data = encode_bid(dog_prev, 0, price, flag, r, s)
        if mutate: data = mutate(data)
        carrier = dict(version=2, locktime=0, ins=[tx_in(a_prev, carrier_vout)], outs=[tx_out(0, carrier_script(data)), tx_out(1_000_000, buyer_s)])
        c = dict(name=name, coin_tx_hex=a_raw.hex(), carrier_tx_hex=ser_tx(carrier).hex(), carrier_spk_hex=carrier_script(data).hex(),
                 dog=dict(txid=out["dog"]["txid"], vout=0, value=dog["value"], script_hex=seller_s.hex()),
                 registry_terms=terms_check)
        if note: c["note"] = note
        cv = dict(coin, value=coin_value) if coin_value is not None else coin
        # The coin's value as the serving node sees it (gettxout), which a case may set below the tx's.
        c["coin_value"] = cv["value"]
        try:
            k = parse_carrier(carrier_script(data))
            if not k or k[0] != "ok" or k[2] != 2: raise ValueError("carrier framing")
            prev, vout = bid_coin(carrier)
            if (prev, vout) != (coin["prev"], 0): raise ValueError("coin")
            fill, q, digest = bid_live(k[3], dog, cv, terms_check, CHAIN)
            c["expect"] = dict(result="live", coin=f"{a_prev[::-1].hex()}:0", buyer_pubkey=q.hex(), price=str(price),
                               royalty=str(roy[1]) if roy else "0", sighash=digest.hex(),
                               buyer_sig_der_hex=der(r, s).hex(), fill_tx_unsigned_hex=ser_tx(fill).hex(),
                               buyer_script_sig_hex=(push(der(r, s) + b"\x01") + push(q)).hex(),
                               miner_fee=str(cv["value"] - price))
        except ValueError as e:
            c["expect"] = dict(result="not-live", reason=str(e))
        assert (c["expect"]["result"] == "live") == expect_ok, (name, c["expect"])
        return c

    out["bids"] = [
        bid_case("bid-basic"),
        bid_case("bid-royalty", flag=True, terms_sign=terms, terms_check=terms, note="royalty output enforced by the buyer's SIGHASH_ALL"),
        bid_case("bid-royalty-terms-changed", flag=True, terms_sign=terms, terms_check=dict(terms, royalty_bps=750), expect_ok=False,
                 note="registry changed after signing: void, never pays a stale address"),
        bid_case("bid-royalty-no-terms", flag=True, terms_sign=terms, terms_check=None, expect_ok=False),
        bid_case("bid-carrier-spends-output-0", carrier_vout=0, expect_ok=False),
        bid_case("bid-reserved-nonzero", mutate=lambda d: d[:14] + b"\x01" + d[15:], expect_ok=False),
        bid_case("bid-coin-below-price", coin_value=price - 1, expect_ok=False),
    ]

    out["carrier"] = [dict(name=n, spk_hex=h, expect=e) for n, h, e in [
        ("ask-shape", "6a4c50d211" + "ab" * 78, dict(result="ok", version=1, kind=1, body_hex="ab" * 78)),
        ("unknown-kind", "6a03d21fff", dict(result="ok", version=1, kind=15, body_hex="ff")),
        ("unknown-version", "6a03d221ff", dict(result="unknown-version")),
        ("non-minimal-push", "6a4c03d211ff", dict(result="void")),
        ("trailing-opcode", "6a03d211ff00", dict(result="void")),
        ("truncated", "6a05d211ff", dict(result="void")),
        ("too-long", "6a4c51d211" + "ab" * 79, dict(result="void")),
        ("old-three-push-framing", "6a01d2010102ff00", dict(result="void")),
        ("d0-dune-untouched", "6a01d0010205aabbccddee", dict(result="not-candidate")),
    ]]
    for c in out["carrier"]:
        got = parse_carrier(bytes.fromhex(c["spk_hex"]))
        assert ("not-candidate" if got is None else got[0]) == c["expect"]["result"], c["name"]
    out["lock"] = [dict(lock=l, carrier_height=h, locktime=lock_height(l, h)) for l, h in
                   [(0, 1000), (1060, 1000), (5, 6_553_590), (65535, 6_553_605), (40000, 6_500_000)]]
    return out

def check(path):
    v = json.load(open(path, encoding="utf-8"))
    regen = gen()
    bad = [k for k in ("asks", "bids", "carrier", "lock") if v.get(k) != regen.get(k)]
    if bad: print("MISMATCH:", bad); sys.exit(1)
    print(f"ok: {len(v['asks'])} asks, {len(v['bids'])} bids, {len(v['carrier'])} carrier, {len(v['lock'])} lock cases")

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "gen":
        json.dump(gen(), open(sys.argv[2], "w", encoding="utf-8", newline="\n"), indent=1, ensure_ascii=False); print("wrote", sys.argv[2])
    elif len(sys.argv) == 3 and sys.argv[1] == "check":
        check(sys.argv[2])
    else:
        print(__doc__); sys.exit(2)
