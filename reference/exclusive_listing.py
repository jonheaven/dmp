#!/usr/bin/env python3
"""Reference code for exclusive-listing.md (draft).

  exclusive_listing.py check                                    # sign a sale, then try to cheat it
  exclusive_listing.py script <seller key> <agent key> <until>  # the script and its mainnet address

A small evaluator for this one script, not Dogecoin Core. Test keys only: it holds and asks for no real key.
Needs `ecdsa`, like collection_registry.py."""
from __future__ import annotations

import copy
import hashlib
import os
import struct
import sys

import ecdsa
from ecdsa.util import sigdecode_der, sigencode_der_canonize

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from collection_registry import b58check, hash160  # noqa: E402

ALL, SINGLE_ACP = 0x01, 0x83
CLTV_START, HEIGHT_MAX = 3_464_751, 499_999_999
CURVE = ecdsa.SECP256k1


def height_bytes(n: int) -> bytes:
    """Minimal script number, little endian with a sign bit."""
    out = n.to_bytes((n.bit_length() + 7) // 8, "little")
    return out + b"\0" if out[-1] & 0x80 else out


def script(seller: bytes, agent: bytes, until: int) -> bytes:
    for k in (seller, agent):
        if len(k) != 33:
            raise ValueError("keys are 33 bytes, compressed")
        ecdsa.VerifyingKey.from_string(k, curve=CURVE)  # raises when it is not on the curve
    if seller == agent:
        raise ValueError("the agent must be somebody else")
    if not CLTV_START <= until <= HEIGHT_MAX:
        raise ValueError("until is out of range")
    h = height_bytes(until)
    return (b"\x63\x52\x21" + seller + b"\x21" + agent + b"\x52\xae\x67"
            + bytes([len(h)]) + h + b"\xb1\x75\x21" + seller + b"\xac\x68")


def cs(n: int) -> bytes:
    return bytes([n]) if n < 0xFD else b"\xfd" + struct.pack("<H", n)


def digest(tx: dict, i: int, code: bytes, hashtype: int) -> bytes:
    """Legacy signature hash for the two hashtypes used here."""
    def txin(n: int, s: bytes) -> bytes:
        txid, vout, seq = tx["in"][n]
        return bytes.fromhex(txid)[::-1] + struct.pack("<I", vout) + cs(len(s)) + s + struct.pack("<I", seq)

    def txout(o: tuple) -> bytes:
        return struct.pack("<Q", o[0]) + cs(len(o[1])) + o[1]

    if hashtype == ALL:
        ins = [txin(n, code if n == i else b"") for n in range(len(tx["in"]))]
        outs = [txout(o) for o in tx["out"]]
    elif hashtype == SINGLE_ACP:
        if i >= len(tx["out"]):
            raise ValueError("no output at the signed index")
        ins = [txin(i, code)]
        outs = [b"\xff" * 8 + b"\0"] * i + [txout(tx["out"][i])]
    else:
        raise ValueError("hashtype")
    raw = (struct.pack("<i", 2) + cs(len(ins)) + b"".join(ins) + cs(len(outs)) + b"".join(outs)
           + struct.pack("<II", tx["locktime"], hashtype))
    return hashlib.sha256(hashlib.sha256(raw).digest()).digest()


def sign(key: ecdsa.SigningKey, tx: dict, i: int, code: bytes, hashtype: int) -> bytes:
    d = digest(tx, i, code, hashtype)
    return key.sign_digest_deterministic(d, hashlib.sha256, sigencode_der_canonize) + bytes([hashtype])


def sig_ok(pub: bytes, sig: bytes, tx: dict, i: int, code: bytes) -> bool:
    try:
        return ecdsa.VerifyingKey.from_string(pub, curve=CURVE).verify_digest(
            sig[:-1], digest(tx, i, code, sig[-1]), sigdecode_der)
    except (ecdsa.BadSignatureError, ecdsa.der.UnexpectedDER, ValueError, IndexError):
        return False


def spend_ok(tx: dict, i: int, seller: bytes, agent: bytes, until: int, sigs: list, sale: bool, block: int) -> bool:
    """Would this input be valid in `block`? `sale` picks the OP_IF side."""
    code = script(seller, agent, until)
    final = tx["locktime"] < block or all(s == 0xFFFFFFFF for _, _, s in tx["in"])
    if not final:
        return False
    if sale:
        return len(sigs) == 2 and sig_ok(seller, sigs[0], tx, i, code) and sig_ok(agent, sigs[1], tx, i, code)
    return (len(sigs) == 1 and until <= tx["locktime"] <= HEIGHT_MAX and tx["in"][i][2] != 0xFFFFFFFF
            and sig_ok(seller, sigs[0], tx, i, code))


def agent_accepts(tx: dict, i: int, dog: tuple, net: tuple, dues: list) -> bool:
    """§4 step 2 for one dog at offset 0 of its coin. dog: (outpoint txid, vout, value, buyer's script).
    net and each of dues: (koinu, script). Inputs and outputs before the dog must be the same total, so it
    lands at the start of the buyer's output (compact-orders.md §8.1); tx["values"] are the input values."""
    txid, vout, value, buyer = dog
    outs = list(tx["out"])
    if tx["in"][i][:2] != (txid, vout) or tx["values"][i] != value or i >= len(outs) or outs[i] != net:
        return False
    start, at = sum(tx["values"][:i]), 0
    for n, (v, s) in enumerate(outs):
        if at == start and n != i:
            if s != buyer:
                return False
            break
        at += v
    else:
        return False
    rest = [o for m, o in enumerate(outs) if m not in (i, n)]
    for due in dues:  # one output each, so one payment never counts twice
        hit = next((o for o in rest if o[1] == due[1] and o[0] >= due[0]), None)
        if hit is None:
            return False
        rest.remove(hit)
    return True


def check() -> int:
    key = lambda n: ecdsa.SigningKey.from_string(bytes([n]) * 32, curve=CURVE)  # noqa: E731
    pub = lambda k: k.get_verifying_key().to_string("compressed")  # noqa: E731
    pay = lambda n: b"\x76\xa9\x14" + bytes([n]) * 20 + b"\x88\xac"  # noqa: E731
    S, A, X = key(1), key(2), key(3)
    s, a = pub(S), pub(A)
    until, now = 6_600_000, 6_550_000
    code = script(s, a, until)
    doge = 100_000_000
    net, royalty, fee = (93 * doge, pay(1)), (5 * doge, pay(5)), (2 * doge, pay(6))
    dog = ("aa" * 32, 0, 100_000, pay(9))
    # canonical layout (compact-orders.md §8.2): out[0] + out[1] equal in[0], so the dog starts out[2]
    sale = {"locktime": 0,
            "in": [("bb" * 32, 0, 0xFFFFFFFF), (dog[0], dog[1], 0xFFFFFFFF), ("bb" * 32, 1, 0xFFFFFFFF)],
            "values": [93 * doge + 200_000, dog[2], 8 * doge],
            "out": [(200_000, pay(9)), net, (100_000, pay(9)), royalty, fee]}
    order = sign(S, sale, 1, code, SINGLE_ACP)
    cosign = sign(A, sale, 1, code, ALL)
    ok = lambda tx, sigs, isale=True, block=now: spend_ok(tx, 1, s, a, until, sigs, isale, block)  # noqa: E731

    def change(**kw):
        tx = copy.deepcopy(sale)
        tx.update(kw)
        return tx

    no_royalty = change(out=sale["out"][:3] + [fee])
    short = change(out=sale["out"][:3] + [(1, pay(5)), fee])
    seller_short = change(out=[sale["out"][0], (doge, pay(1))] + sale["out"][2:])
    stolen = change(out=sale["out"][:2] + [(100_000, pay(7))] + sale["out"][3:])
    late = lambda lock: change(locktime=lock, **{"in": [(t, v, 0xFFFFFFFE) for t, v, _ in sale["in"]]},  # noqa: E731
                               out=[(100_000, pay(1)), (100_000, pay(1))])
    back, early = late(until), late(until - 1)
    weak = sign(A, sale, 1, code, SINGLE_ACP)
    dues = [royalty, fee]
    cases = [
        ("the finished sale", ok(sale, [order, cosign]), True),
        ("the seller's order alone", ok(sale, [order]), False),
        ("somebody else signs as the agent", ok(sale, [order, sign(X, sale, 1, code, ALL)]), False),
        ("the agent alone, signing twice", ok(sale, [cosign, cosign]), False),
        ("royalty dropped after the agent signed", ok(no_royalty, [order, cosign]), False),
        ("royalty cut to 1 koinu", ok(short, [order, cosign]), False),
        ("dog sent to somebody else after signing", ok(stolen, [order, cosign]), False),
        ("agent signs a sale that underpays the seller",
         ok(seller_short, [order, sign(A, seller_short, 1, code, ALL)]), False),
        ("why 0x01: with 0x83 from the agent the royalty can be dropped", ok(no_royalty, [order, weak]), True),
        ("seller takes it back after the date", ok(back, [sign(S, back, 1, code, ALL)], False, until + 1), True),
        ("... one block too soon", ok(back, [sign(S, back, 1, code, ALL)], False, until), False),
        ("... with an earlier locktime", ok(early, [sign(S, early, 1, code, ALL)], False, until + 1), False),
        ("agent tries the seller's way out", ok(back, [sign(A, back, 1, code, ALL)], False, until + 1), False),
        ("both end it early", ok(stolen, [sign(S, stolen, 1, code, ALL), sign(A, stolen, 1, code, ALL)]), True),
        ("agent's check: finished sale", agent_accepts(sale, 1, dog, net, dues), True),
        ("agent's check: no royalty", agent_accepts(no_royalty, 1, dog, net, dues), False),
        ("agent's check: royalty too small", agent_accepts(short, 1, dog, net, dues), False),
        ("agent's check: seller underpaid", agent_accepts(seller_short, 1, dog, net, dues), False),
        ("agent's check: one payment for two dues to one address",
         agent_accepts(sale, 1, dog, net, [royalty, (doge, pay(5)), fee]), False),
        ("agent's check: dog to somebody else", agent_accepts(stolen, 1, dog, net, dues), False),
    ]
    bad = [name for name, got, want in cases if got != want]
    for name in bad:
        print("FAIL", name)
    print(f"{len(cases) - len(bad)}/{len(cases)} cases ok")
    return 1 if bad else 0


def main(argv: list) -> int:
    if argv[1:] == ["check"]:
        return check()
    if len(argv) == 5 and argv[1] == "script":
        code = script(bytes.fromhex(argv[2]), bytes.fromhex(argv[3]), int(argv[4]))
        print(code.hex())
        print(b58check(bytes([0x16]) + hash160(code)))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
