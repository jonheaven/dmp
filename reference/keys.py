"""secp256k1, base58 and script pushes for ump.py. Standard library only. The signing is for test keys: it is not
constant time, so never use it with a real key."""
import hashlib, hmac, struct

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

# ── encodings ───────────────────────────────────────────────────────────────
def sha256d(b): return hashlib.sha256(hashlib.sha256(b).digest()).digest()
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

def varint(n):
    if n < 0xFD: return bytes([n])
    if n <= 0xFFFF: return b"\xfd" + struct.pack("<H", n)
    return b"\xfe" + struct.pack("<I", n)

def push(b):
    if len(b) <= 75: return bytes([len(b)]) + b
    if len(b) <= 255: return b"\x4c" + bytes([len(b)]) + b
    return b"\x4d" + struct.pack("<H", len(b)) + b

# ── the lock of an ask (UMP.md §5) ───────────────────────────────────────────
def lock_height(lock, carrier_height):
    if lock == 0: return 0
    base = max(0, carrier_height - 32768)
    return base + ((lock - base) % 65536)

def lock_field(L):
    return L % 65536
