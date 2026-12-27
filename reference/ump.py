#!/usr/bin/env python3
"""UMP reference code (UMP.md): orders for inscriptions on every chain in chains/chains.json.

  ump.py check vectors/ump_vectors.json     # recompute every test case
  ump.py gen vectors/ump_vectors.json       # write them again
  ump.py read <chain> <hex of the data>     # what an order says
  ump.py chains                             # the chains and what works on each

Standard library only. Pure functions: it never touches the network. The signing here is for test keys; it is not
constant time, so never use it with a real key."""
import copy, hashlib, json, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from keys import (P, N, G, _add, _mul, compress, sign_rs, recover, der, push, varint, lock_height, lock_field,
                        b58check, b58check_decode)

HERE = os.path.dirname(os.path.abspath(__file__))
CHAINS = json.load(open(os.path.join(HERE, "..", "chains", "chains.json"), encoding="utf-8"))["chains"]
CODE, VERSION = 0xD2, 1
ASK, BID, AUCTION, EXCLUSIVE, FEE, PAID, APPROVE, OFFER = 1, 2, 3, 4, 5, 6, 7, 8
SINGLE_ACP, ALL = 0x83, 0x01
MAX_FEE_BPS, MAX_ROYALTY_BPS, MAX_AMOUNT = 2_000, 2_500, 2**63 - 1
FINAL, NOT_FINAL = 0xFFFFFFFF, 0xFFFFFFFE


class Void(ValueError):
    """An order that says nothing: indexers skip it."""


# ── hashes ────────────────────────────────────────────────────────────────────────────────────
def sha256(b): return hashlib.sha256(b).digest()
def sha256d(b): return sha256(sha256(b))
def tagged(tag, b): t = sha256(tag.encode()); return sha256(t + t + b)


def _ripemd160(data):
    """For systems whose OpenSSL has it switched off."""
    r1 = [*range(16), 7, 4, 13, 1, 10, 6, 15, 3, 12, 0, 9, 5, 2, 14, 11, 8, 3, 10, 14, 4, 9, 15, 8, 1, 2, 7, 0, 6, 13, 11,
          5, 12, 1, 9, 11, 10, 0, 8, 12, 4, 13, 3, 7, 15, 14, 5, 6, 2, 4, 0, 5, 9, 7, 12, 2, 10, 14, 1, 3, 8, 11, 6, 15, 13]
    r2 = [5, 14, 7, 0, 9, 2, 11, 4, 13, 6, 15, 8, 1, 10, 3, 12, 6, 11, 3, 7, 0, 13, 5, 10, 14, 15, 8, 12, 4, 9, 1, 2, 15,
          5, 1, 3, 7, 14, 6, 9, 11, 8, 12, 2, 10, 0, 4, 13, 8, 6, 4, 1, 3, 11, 15, 0, 5, 12, 2, 13, 9, 7, 10, 14, 12, 15,
          10, 4, 1, 5, 8, 7, 6, 2, 13, 14, 0, 3, 9, 11]
    s1 = [11, 14, 15, 12, 5, 8, 7, 9, 11, 13, 14, 15, 6, 7, 9, 8, 7, 6, 8, 13, 11, 9, 7, 15, 7, 12, 15, 9, 11, 7, 13, 12,
          11, 13, 6, 7, 14, 9, 13, 15, 14, 8, 13, 6, 5, 12, 7, 5, 11, 12, 14, 15, 14, 15, 9, 8, 9, 14, 5, 6, 8, 6, 5, 12,
          9, 15, 5, 11, 6, 8, 13, 12, 5, 12, 13, 14, 11, 8, 5, 6]
    s2 = [8, 9, 9, 11, 13, 15, 15, 5, 7, 7, 8, 11, 14, 14, 12, 6, 9, 13, 15, 7, 12, 8, 9, 11, 7, 7, 12, 7, 6, 15, 13, 11,
          9, 7, 15, 11, 8, 6, 6, 14, 12, 13, 5, 14, 13, 13, 7, 5, 15, 5, 8, 11, 14, 14, 6, 14, 6, 9, 12, 9, 12, 5, 15, 8,
          8, 5, 12, 9, 12, 5, 14, 6, 8, 13, 6, 5, 15, 13, 11, 11]
    M = 0xFFFFFFFF
    f = [lambda x, y, z: x ^ y ^ z, lambda x, y, z: (x & y) | (~x & z), lambda x, y, z: (x | ~y) ^ z,
         lambda x, y, z: (x & z) | (y & ~z), lambda x, y, z: x ^ (y | ~z)]
    k1, k2 = [0, 0x5A827999, 0x6ED9EBA1, 0x8F1BBCDC, 0xA953FD4E], [0x50A28BE6, 0x5C4DD124, 0x6D703EF3, 0x7A6D76E9, 0]
    rol = lambda x, n: ((x & M) << n | (x & M) >> (32 - n)) & M  # noqa: E731
    h = [0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476, 0xC3D2E1F0]
    data += b"\x80" + b"\0" * ((55 - len(data)) % 64) + struct.pack("<Q", 8 * len(data))
    for at in range(0, len(data), 64):
        x = struct.unpack("<16I", data[at:at + 64])
        a, b = list(h), list(h)
        for j in range(80):
            for v, r, s, k, g in ((a, r1, s1, k1, j // 16), (b, r2, s2, k2, 4 - j // 16)):
                t = rol(v[0] + f[g](v[1], v[2], v[3]) + x[r[j]] + k[j // 16], s[j]) + v[4]
                v[:] = [v[4], t & M, v[1], rol(v[2], 10), v[3]]
        h = [(h[(i + 1) % 5] + a[(i + 2) % 5] + b[(i + 3) % 5]) & M for i in range(5)]
    return struct.pack("<5I", *h)


def hash160(b):
    try:
        return hashlib.new("ripemd160", sha256(b)).digest()
    except ValueError:
        return _ripemd160(sha256(b))


# ── Schnorr signatures (BIP340) ───────────────────────────────────────────────────────────────
def lift_x(x):
    y2 = (pow(x, 3, P) + 7) % P
    y = pow(y2, (P + 1) // 4, P)
    return None if x >= P or y * y % P != y2 else (x, y if y % 2 == 0 else P - y)


def schnorr_sign(d, msg):
    q = _mul(d, G)
    if q[1] % 2: d = N - d
    x = q[0].to_bytes(32, "big")
    t = (d ^ int.from_bytes(tagged("BIP0340/aux", b"\0" * 32), "big")).to_bytes(32, "big")
    k = int.from_bytes(tagged("BIP0340/nonce", t + x + msg), "big") % N
    r = _mul(k, G)
    if r[1] % 2: k = N - k
    rx = r[0].to_bytes(32, "big")
    e = int.from_bytes(tagged("BIP0340/challenge", rx + x + msg), "big") % N
    return rx + ((k + e * d) % N).to_bytes(32, "big")


def schnorr_ok(x, msg, sig):
    q, r, s = lift_x(int.from_bytes(x, "big")), int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big")
    if q is None or r >= P or s >= N: return False
    e = int.from_bytes(tagged("BIP0340/challenge", sig[:32] + x + msg), "big") % N
    R = _add(_mul(s, G), _mul(N - e, q))
    return R is not None and R[1] % 2 == 0 and R[0] == r


# ── scripts and addresses ─────────────────────────────────────────────────────────────────────
def p2pkh(h): return b"\x76\xa9\x14" + h + b"\x88\xac"
def p2sh(h): return b"\xa9\x14" + h + b"\x87"
def witness_program(v, h): return bytes([0x50 + v if v else 0, len(h)]) + h


def kind_of(s):
    if len(s) == 25 and s[:3] == b"\x76\xa9\x14" and s[23:] == b"\x88\xac": return "p2pkh", s[3:23]
    if len(s) == 23 and s[:2] == b"\xa9\x14" and s[22:] == b"\x87": return "p2sh", s[2:22]
    if len(s) == 22 and s[:2] == b"\x00\x14": return "p2wpkh", s[2:]
    if len(s) == 34 and s[:2] == b"\x00\x20": return "p2wsh", s[2:]
    if len(s) == 34 and s[:2] == b"\x51\x20": return "p2tr", s[2:]
    return "other", b""


def script_of(kind, h):
    return {"p2pkh": p2pkh, "p2sh": p2sh, "p2wpkh": lambda x: witness_program(0, x), "p2wsh": lambda x: witness_program(0, x),
            "p2tr": lambda x: witness_program(1, x)}[kind](h)


B32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"


def _polymod(vals):
    c = 1
    for v in vals:
        b, c = c >> 25, (c & 0x1FFFFFF) << 5 ^ v
        for i, g in enumerate((0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)):
            if b >> i & 1: c ^= g
    return c


def _hrp(h): return [ord(c) >> 5 for c in h] + [0] + [ord(c) & 31 for c in h]


def _bits(data, a, b, pad):
    acc = n = 0; out = []
    for v in data:
        acc, n = acc << a | v, n + a
        while n >= b: n -= b; out.append(acc >> n & (1 << b) - 1)
    if pad and n: out.append(acc << (b - n) & (1 << b) - 1)
    if not pad and (n >= a or acc & (1 << n) - 1): raise ValueError("bad padding")
    return out


def address(chain, script):
    c, (k, h) = CHAINS[chain], kind_of(script)
    if k == "p2pkh": return b58check(bytes([c["p2pkh"]]) + h)
    if k == "p2sh": return b58check(bytes([c["p2sh"][0]]) + h)
    if k != "other" and c["bech32"] and "p2tr" in c["spends"]:
        v = 1 if k == "p2tr" else 0
        d = [v] + _bits(h, 8, 5, True)
        m = _polymod(_hrp(c["bech32"]) + d + [0] * 6) ^ (0x2BC830A3 if v else 1)
        return c["bech32"] + "1" + "".join(B32[x] for x in d + [m >> 5 * (5 - i) & 31 for i in range(6)])
    raise ValueError("no address for this script on this chain")


def script_from_address(chain, a):
    c = CHAINS[chain]
    if c["bech32"] and "p2tr" in c["spends"] and a.lower().startswith(c["bech32"] + "1") and a in (a.lower(), a.upper()):
        d = [B32.index(x) for x in a.lower()[len(c["bech32"]) + 1:]]
        if len(d) < 8 or _polymod(_hrp(c["bech32"]) + d) != (0x2BC830A3 if d[0] else 1): raise ValueError("bad address")
        h = bytes(_bits(d[1:-6], 5, 8, False))
        if (d[0], len(h)) not in ((0, 20), (0, 32), (1, 32)): raise ValueError("unknown kind of address")
        return witness_program(d[0], h)
    d = b58check_decode(a)
    if len(d) == 21 and d[0] == c["p2pkh"]: return p2pkh(d[1:])
    if len(d) == 21 and d[0] in c["p2sh"]: return p2sh(d[1:])
    raise ValueError("not an address of this chain")


# ── transactions and what a signature covers (§4) ─────────────────────────────────────────────
def tx_in(prev, vout, seq=FINAL): return dict(prev=prev, vout=vout, seq=seq, script=b"", witness=[])
def tx_out(value, script): return dict(value=value, script=script)
def ser_out(o): return struct.pack("<Q", o["value"]) + varint(len(o["script"])) + o["script"]
def ser_point(i): return i["prev"] + struct.pack("<I", i["vout"])


def ser_tx(t, witness=True):
    w = witness and any(i["witness"] for i in t["ins"])
    b = struct.pack("<i", t["version"]) + (struct.pack("<I", t["time"]) if t.get("time") is not None else b"")
    b += (b"\x00\x01" if w else b"") + varint(len(t["ins"]))
    for i in t["ins"]: b += ser_point(i) + varint(len(i["script"])) + i["script"] + struct.pack("<I", i["seq"])
    b += varint(len(t["outs"])) + b"".join(map(ser_out, t["outs"]))
    if w:
        for i in t["ins"]: b += varint(len(i["witness"])) + b"".join(varint(len(x)) + x for x in i["witness"])
    return b + struct.pack("<I", t["locktime"])


def digest(chain, t, n, coin, hashtype, coins=None, code=None):
    """The 32 bytes input n signs. coin: {value, script}. coins: every input's coin (Taproot with ALL).
    code: the script behind a P2SH or P2WSH coin."""
    k, h = kind_of(coin["script"])
    i, single = t["ins"][n], hashtype == SINGLE_ACP
    if hashtype not in (SINGLE_ACP, ALL): raise Void("hash type")
    if single and n >= len(t["outs"]): raise Void("no output at the signed index")
    outs = [t["outs"][n]] if single else t["outs"]
    if k == "p2tr":
        b = b"\0" + bytes([hashtype]) + struct.pack("<iI", t["version"], t["locktime"])
        if not single:
            b += sha256(b"".join(map(ser_point, t["ins"]))) + sha256(b"".join(struct.pack("<Q", c["value"]) for c in coins))
            b += sha256(b"".join(varint(len(c["script"])) + c["script"] for c in coins))
            b += sha256(b"".join(struct.pack("<I", x["seq"]) for x in t["ins"])) + sha256(b"".join(map(ser_out, outs)))
        b += b"\0"
        b += ser_point(i) + struct.pack("<Q", coin["value"]) + varint(len(coin["script"])) + coin["script"] \
            + struct.pack("<I", i["seq"]) + sha256(ser_out(outs[0])) if single else struct.pack("<I", n)
        return tagged("TapSighash", b)
    if k in ("p2wpkh", "p2wsh"):
        code = p2pkh(h) if k == "p2wpkh" else code
        b = struct.pack("<i", t["version"])
        b += b"\0" * 64 if single else sha256d(b"".join(map(ser_point, t["ins"]))) \
            + sha256d(b"".join(struct.pack("<I", x["seq"]) for x in t["ins"]))
        b += ser_point(i) + varint(len(code)) + code + struct.pack("<QI", coin["value"], i["seq"])
        return sha256d(b + sha256d(b"".join(map(ser_out, outs))) + struct.pack("<II", t["locktime"], hashtype))
    code = coin["script"] if k == "p2pkh" else code
    if single:
        ins = [dict(i, script=code)]
        outs = [tx_out(2**64 - 1, b"")] * n + outs
    else:
        ins = [dict(x, script=code if m == n else b"") for m, x in enumerate(t["ins"])]
    pre = bytes.fromhex(CHAINS[chain].get("sighash_prefix", ""))
    return sha256d(pre + ser_tx(dict(t, ins=ins, outs=outs), witness=False) + struct.pack("<I", hashtype))


def signer_ok(sig, msg, script, key=None):
    """64 signature bytes against an owner's script (or one known key). Returns the key, or None."""
    k, h = kind_of(script)
    if key is None and k == "p2tr": return h if schnorr_ok(h, msg, sig) else None
    r, s = int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big")
    if not (0 < r < N and 0 < s <= N // 2): return None
    for n in range(4):
        q = recover(r, s, n, msg)
        if q is not None and (q == key if key else k in ("p2pkh", "p2wpkh") and hash160(q) == h): return q
    return None


# ── amounts (§3.2) ────────────────────────────────────────────────────────────────────────────
def _amount(v, bits):
    e, m = v >> bits, v & (1 << bits) - 1
    if e and m * 10 < 1 << bits: raise Void("amount not in its shortest form")
    if m * 10**e > MAX_AMOUNT: raise Void("amount too big")
    return m * 10**e


def _pack(a, bits):
    for e in range(16):
        if a % 10**e: break
        if a // 10**e < 1 << bits: return e << bits | a // 10**e
    raise ValueError(f"{a} has too many digits for an order")


def amount32(v): return _amount(v, 28)
def pack32(a): return _pack(a, 28)
def amount16(v): return _amount(v, 12)
def pack16(a): return _pack(a, 12)


# ── the carrier and its kinds (§3) ────────────────────────────────────────────────────────────
def carrier(kind, body): return b"\x6a" + push(bytes([CODE, VERSION << 4 | kind]) + body)


def carrier_of(t):
    """(kind, body) of a transaction's first OP_RETURN when it is a UMP order, else None."""
    s = next((o["script"] for o in t["outs"] if o["script"][:1] == b"\x6a"), b"")
    if len(s) < 4: return None
    at, n = (2, s[1]) if s[1] <= 75 else (3, s[2]) if s[1] == 0x4C and s[2] > 75 else (0, 0)
    d = s[at:]
    if not at or len(d) != n or not 3 <= n <= 80 or d[0] != CODE or d[1] >> 4 != VERSION: return None
    return d[1] & 15, d[2:]


def _need(ok, why):
    if not ok: raise Void(why)


def decode(kind, b):
    size = {ASK: 78, BID: 78, AUCTION: 19, EXCLUSIVE: 72, PAID: 34, APPROVE: 34, OFFER: 39}
    if kind == FEE:
        _need(len(b) in (30, 42), "length")
        bps, k = struct.unpack("<H", b[7:9])[0], b[9]
        _need(1 <= bps <= MAX_FEE_BPS, "fee"); _need(k < 5, "address kind")
        name = ("p2pkh", "p2sh", "p2wpkh", "p2wsh", "p2tr")[k]
        _need(len(b) == (30 if k < 3 else 42), "length")
        return dict(ref=b[:6], vout=b[6], fee_bps=bps, to=script_of(name, b[10:]))
    _need(kind in size, "unknown kind"); _need(len(b) == size[kind], "length")
    if kind == ASK:
        net = amount32(struct.unpack("<I", b[8:12])[0]); _need(net, "price is 0")
        return dict(ref=b[:6], vout=b[6], slot=b[7], net=net, lock=struct.unpack("<H", b[12:14])[0], sig=b[14:])
    if kind == BID:
        price = amount32(struct.unpack("<I", b[7:11])[0]); _need(price, "price is 0")
        _need(b[11] < 2 and b[12:14] == b"\0\0", "unknown flags")
        return dict(ref=b[:6], vout=b[6], price=price, royalty=bool(b[11]), sig=b[14:])
    if kind == AUCTION:
        reserve, span, bps, least = struct.unpack("<IHHH", b[7:17])
        _need(span, "span is 0"); _need(bps <= 10_000 and b[18] < 2, "terms")
        return dict(ref=b[:6], vout=b[6], reserve=amount32(reserve), span=span, raise_bps=bps, raise_min=amount16(least),
                    extend=b[17], early=bool(b[18]))
    if kind == EXCLUSIVE:
        until, fee = struct.unpack("<IH", b[66:])
        return dict(seller=b[:33], agent=b[33:66], until=until, fee_bps=fee, script=exclusive_script(b[:33], b[33:66], until, fee))
    if kind in (APPROVE, OFFER):
        name = f"{b[31::-1].hex()}i{struct.unpack('<H', b[32:34])[0]}"
        if kind == APPROVE: return dict(item=name)
        price = amount32(struct.unpack("<I", b[34:38])[0]); _need(price, "price is 0"); _need(b[38] < 2, "unknown flags")
        return dict(collection=name, price=price, royalty=bool(b[38]))
    return dict(sale=b[:32], input=struct.unpack("<H", b[32:])[0])


def encode(kind, **a):
    ref = lambda: a["prev"][:6] + bytes([a["vout"]])  # noqa: E731
    if kind == ASK: b = ref() + bytes([a["slot"]]) + struct.pack("<IH", pack32(a["net"]), a.get("lock", 0)) + a["sig"]
    elif kind == BID: b = ref() + struct.pack("<IBH", pack32(a["price"]), int(a["royalty"]), 0) + a["sig"]
    elif kind == AUCTION: b = ref() + struct.pack("<IHHHBB", pack32(a["reserve"]), a["span"], a["raise_bps"], pack16(a["raise_min"]), a["extend"], int(a["early"]))
    elif kind == EXCLUSIVE: b = a["seller"] + a["agent"] + struct.pack("<IH", a["until"], a["fee_bps"])
    elif kind == FEE:
        k, h = kind_of(a["to"])
        b = ref() + struct.pack("<HB", a["fee_bps"], ("p2pkh", "p2sh", "p2wpkh", "p2wsh", "p2tr").index(k)) + h
    elif kind in (APPROVE, OFFER):
        t, n = a["item" if kind == APPROVE else "collection"].split("i"); b = bytes.fromhex(t)[::-1] + struct.pack("<H", int(n))
        if kind == OFFER: b += struct.pack("<IB", pack32(a["price"]), int(a["royalty"]))
    else: b = a["sale"] + struct.pack("<H", a["input"])
    decode(kind, b)
    return carrier(kind, b)


# ── exclusive listings (§7) ───────────────────────────────────────────────────────────────────
def exclusive_script(seller, agent, until, fee_bps):
    for k in (seller, agent): _need(k[0] in (2, 3) and lift_x(int.from_bytes(k[1:], "big")), "not a key")
    _need(seller != agent, "seller is the agent"); _need(fee_bps <= MAX_FEE_BPS, "fee")
    _need(17 <= until < 500_000_000, "until")
    h = until.to_bytes((until.bit_length() + 7) // 8, "little")
    if h[-1] & 0x80: h += b"\0"
    return (b"\x02" + struct.pack("<H", fee_bps) + b"\x75\x63\x52\x21" + seller + b"\x21" + agent + b"\x52\xae\x67"
            + bytes([len(h)]) + h + b"\xb1\x75\x21" + seller + b"\xac\x68")


def exclusive_scripts(chain, x):
    """The coin scripts that hold an item under these terms: P2SH, and P2WSH where SegWit is active."""
    c = CHAINS[chain]
    if c["exclusive_from"] is None or x["until"] < c["exclusive_from"]: return []
    return [p2sh(hash160(x["script"]))] + ([witness_program(0, sha256(x["script"]))] if "p2wpkh" in c["spends"] else [])


def payout(script, x=None):
    """Where the seller is paid: the item's own address, or the seller's key for an exclusive listing."""
    return p2pkh(hash160(x["seller"])) if x else script


# ── asks and bids (§5, §6) ────────────────────────────────────────────────────────────────────
def spendable(chain, script, x=None):
    k = kind_of(script)[0]
    return script in exclusive_scripts(chain, x) if x else k in CHAINS[chain]["spends"]


def is_witness(script): return kind_of(script)[0] in ("p2wpkh", "p2wsh", "p2tr")


def ask_tx(chain, coin, slot, net, locktime=0, time=None, x=None):
    """What a seller signs. coin: {prev, vout, value, script}."""
    k = 0 if is_witness(coin["script"]) else slot
    t = dict(version=1, locktime=locktime, ins=[tx_in(b"\0" * 32, n) for n in range(k)],
             outs=[tx_out(0, b"")] * k + [tx_out(net, payout(coin["script"], x))])
    t["ins"].append(tx_in(coin["prev"], coin["vout"], NOT_FINAL if locktime else FINAL))
    if CHAINS[chain].get("tx_time"): t["time"] = time
    return t, k


def read_ask(chain, a, height, time, coin, x=None):
    """An ask against the coin it names. Returns the listing, or raises Void. height, time: the carrier's."""
    s = coin["script"]
    _need(coin["prev"][:6] == a["ref"] and coin["vout"] == a["vout"], "another coin")
    _need(spendable(chain, s, x), "this kind of address cannot list here")
    _need((a["slot"] == 0) == is_witness(s), "slot")
    _need(a["net"] >= CHAINS[chain]["min_output"], "price under the chain's smallest output")
    locktime = lock_height(a["lock"], height)
    t, n = ask_tx(chain, coin, a["slot"], a["net"], locktime, time, x)
    q = signer_ok(a["sig"], digest(chain, t, n, coin, SINGLE_ACP, code=x and x["script"]), s, x and x["seller"])
    _need(q, "signature")
    return dict(net=a["net"], slot=a["slot"], locktime=locktime, key=q, time=t.get("time"), pay_to=payout(s, x),
                sig=wire_sig(s, a["sig"], SINGLE_ACP))


def wire_sig(script, sig, hashtype):
    """The signature as a transaction carries it."""
    body = sig if kind_of(script)[0] == "p2tr" else der(int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big"))
    return body + bytes([hashtype])


def ask_filled_by(t, coin, ask):
    """Input index of the item when t is a sale of this ask, else None."""
    for n, i in enumerate(t["ins"]):
        if (i["prev"], i["vout"]) == (coin["prev"], coin["vout"]):
            ok = ask["slot"] in (0, n) and n < len(t["outs"]) and t["outs"][n] == tx_out(ask["net"], ask["pay_to"])
            return n if ok else None
    return None


def bid_tx(chain, item, coin, price, royalty=None, time=None, x=None):
    """The whole sale a bidder signs. royalty: None or (script, amount)."""
    outs = [tx_out(item["value"], coin["script"]), tx_out(price - (royalty[1] if royalty else 0), payout(item["script"], x))]
    t = dict(version=1, locktime=0, ins=[tx_in(item["prev"], item["vout"]), tx_in(coin["prev"], coin["vout"])],
             outs=outs + ([tx_out(royalty[1], royalty[0])] if royalty else []))
    if CHAINS[chain].get("tx_time"): t["time"] = time
    return t


def read_bid(chain, b, item, coin, terms=None, time=None, x=None):
    """A bid with the coin that pays for it. terms: (script, bps) of the item's verified royalty."""
    least = CHAINS[chain]["min_output"]
    _need(item["prev"][:6] == b["ref"] and item["vout"] == b["vout"], "another coin")
    _need(spendable(chain, item["script"], x) and spendable(chain, coin["script"]), "kind of address")
    _need(coin["value"] >= b["price"], "the coin is worth less than the bid")
    roy = None
    if b["royalty"]:
        _need(terms, "no verified royalty")
        roy = (terms[0], b["price"] * terms[1] // 10_000)
        _need(roy[1] >= least, "royalty under the chain's smallest output")
    _need(b["price"] - (roy[1] if roy else 0) >= least, "price under the chain's smallest output")
    t = bid_tx(chain, item, coin, b["price"], roy, time, x)
    q = signer_ok(b["sig"], digest(chain, t, 1, coin, ALL, [item, coin]), coin["script"])
    _need(q, "signature")
    return t


def read_offer(chain, d, coin, signed):
    """An offer on a collection against the coin that backs it. signed: who sent the carrier (sender). Raises Void."""
    _need(signed is not None and signed == coin["script"], "not sent by the coin's owner")
    _need(spendable(chain, coin["script"]), "kind of address")
    _need(d["price"] >= CHAINS[chain]["min_output"], "price under the chain's smallest output")
    _need(coin["value"] >= d["price"], "the coin is worth less than the offer")


def sender(t, coin):
    """The script that signed all of t with input 0, or None (§3.4)."""
    i, (k, _) = t["ins"][0], kind_of(coin["script"])
    if k == "p2pkh":
        s = i["script"]
        ok = not i["witness"] and len(s) > 10 and s[0] <= 73 and len(s) == s[0] + 35 and s[s[0]] == ALL and s[s[0] + 1] == 33
    elif k == "p2wpkh": ok = not i["script"] and len(i["witness"]) == 2 and i["witness"][0][-1:] == b"\x01"
    elif k == "p2tr": ok = not i["script"] and len(i["witness"]) == 1 and (len(i["witness"][0]) == 64 or len(i["witness"][0]) == 65 and i["witness"][0][64] == ALL)
    else: ok = False
    return coin["script"] if ok else None


# ── fees and unpaid balances (§8, §9) ─────────────────────────────────────────────────────────
def dues(chain, price, royalty=None, venue=None, x=None):
    """What a sale owes besides the seller: [{for, to, amount}]. royalty, venue: (script, bps)."""
    out = []
    agent = (p2pkh(hash160(x["agent"])), x["fee_bps"]) if x else None
    for what, d in (("royalty", royalty), ("agent", agent), ("venue", None if x else venue)):
        a = price * d[1] // 10_000 if d else 0
        if a >= CHAINS[chain]["min_output"]: out.append({"for": what, "to": d[0], "amount": a})
    return out


def settle(t, sales, payment=None):
    """What each sale in t left unpaid. sales: [{seller_out: index, dues: [...]}] in input order.
    payment: balances [{to, left}] of an earlier sale that t also names. Every output counts once, sales first.
    Returns (dues of each sale with `paid`, payment with `left` lowered)."""
    used, have = {s["seller_out"] for s in sales}, {}
    for n, o in enumerate(t["outs"]):
        if n not in used: have[o["script"]] = have.get(o["script"], 0) + o["value"]

    def take(to, want):
        got = min(want, have.get(to, 0)); have[to] = have.get(to, 0) - got
        return got
    done = [[dict(d, paid=take(d["to"], d["amount"])) for d in s["dues"]] for s in sales]
    return done, [dict(b, left=b["left"] - take(b["to"], b["left"])) for b in payment or []]


# ── test keys ─────────────────────────────────────────────────────────────────────────────────
def pub(d): return compress(_mul(d, G))


def key_script(kind, d):
    if kind != "p2tr": return script_of(kind, hash160(pub(d)))
    return witness_program(1, _mul(tweaked(d), G)[0].to_bytes(32, "big"))


def tweaked(d):
    q = _mul(d, G)
    return ((d if q[1] % 2 == 0 else N - d) + int.from_bytes(tagged("TapTweak", q[0].to_bytes(32, "big")), "big")) % N


def sign64(script, d, msg):
    if kind_of(script)[0] == "p2tr": return schnorr_sign(tweaked(d), msg)
    r, s = sign_rs(d, msg)
    return r.to_bytes(32, "big") + s.to_bytes(32, "big")


def unlock(t, n, script, d, sig64, hashtype):
    w = wire_sig(script, sig64, hashtype)
    k = kind_of(script)[0]
    if k == "p2pkh": t["ins"][n]["script"] = push(w) + push(pub(d))
    else: t["ins"][n]["witness"] = [w, pub(d)] if k == "p2wpkh" else [w]


def unlock_exclusive(t, n, script, x, sigs):
    """sigs: [seller, agent] for a sale, [seller] to take the item back."""
    if is_witness(script): t["ins"][n]["witness"] = ([b""] + sigs + [b"\x01"] if len(sigs) == 2 else sigs + [b""]) + [x["script"]]
    else: t["ins"][n]["script"] = (b"\x00" + b"".join(map(push, sigs)) + b"\x51" if len(sigs) == 2 else push(sigs[0]) + b"\x00") + push(x["script"])


if __name__ == "__main__":
    import ump_vectors
    sys.exit(ump_vectors.main(sys.argv))
