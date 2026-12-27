/**
 * The rules of ÐMP binary orders (../compact-orders.md §8, §18, §19, §20), and the bytes they are written in.
 *
 * Nothing here reads a file or asks a node: bytes in, answer out. It was written from the spec, not translated from
 * another index, so that two programs that disagree point at a mistake in one of them. Checked by `book.test.mjs`
 * against `../vectors/dmp_binary_vectors.json`. Public domain (CC0).
 */
import { createHash } from 'node:crypto';

// ---------- networks ----------

export const NETWORKS = {
  // `first`: no inscription is older than this block. `orders`, `fills`: where §20 starts to count.
  main: { chain: 'dogecoin', p2pkh: 0x1e, p2sh: 0x16, port: 22555, folder: '', first: 4_600_000, orders: 6_500_600, fills: 6_501_000 },
  test: { chain: 'dogecoin-testnet', p2pkh: 0x71, p2sh: 0xc4, port: 44555, folder: 'testnet3', first: 1, orders: 1, fills: 1 },
  regtest: { chain: 'dogecoin-regtest', p2pkh: 0x6f, p2sh: 0xc4, port: 18332, folder: 'regtest', first: 1, orders: 1, fills: 1 },
};

// ---------- bytes and hashes ----------

const sha256 = (b) => createHash('sha256').update(b).digest();
export const hash256 = (b) => sha256(sha256(b));
export const hash160 = (b) => createHash('ripemd160').update(sha256(b)).digest();
/** The id people see is the hash backwards. */
export const shownId = (hash) => Buffer.from(hash).reverse().toString('hex');
export const innerId = (id) => Buffer.from(id, 'hex').reverse();

const B58 = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz';
function base58check(body) {
  const all = Buffer.concat([body, hash256(body).subarray(0, 4)]);
  let n = BigInt(`0x${all.toString('hex')}`);
  let out = '';
  for (; n; n /= 58n) out = B58[Number(n % 58n)] + out;
  for (const b of all) {
    if (b) break;
    out = `1${out}`;
  }
  return out;
}

export const payTo = (hash) => Buffer.concat([Buffer.from([0x76, 0xa9, 0x14]), hash, Buffer.from([0x88, 0xac])]);
/** Whose script is this? `hash` is what ÐMP compares (§8.1 "Owner"). Null for anything but P2PKH and P2SH. */
export function ownerOf(script) {
  if (script.length === 25 && script[0] === 0x76 && script[1] === 0xa9 && script[2] === 0x14 && script[23] === 0x88 && script[24] === 0xac) {
    return { kind: 'p2pkh', hash: script.subarray(3, 23) };
  }
  if (script.length === 23 && script[0] === 0xa9 && script[1] === 0x14 && script[22] === 0x87) return { kind: 'p2sh', hash: script.subarray(2, 22) };
  return null;
}
export function addressOf(script, net) {
  const o = ownerOf(script);
  return o && base58check(Buffer.concat([Buffer.from([net[o.kind]]), o.hash]));
}

// ---------- transactions and blocks ----------

class Reader {
  constructor(bytes) {
    this.bytes = bytes;
    this.at = 0;
  }
  take(n) {
    if (this.at + n > this.bytes.length) throw new Error('cut short');
    return this.bytes.subarray(this.at, (this.at += n));
  }
  u32() {
    return this.take(4).readUInt32LE();
  }
  count() {
    const n = this.take(1)[0];
    if (n < 0xfd) return n;
    if (n === 0xfd) return this.take(2).readUInt16LE();
    if (n === 0xfe) return this.u32();
    return Number(this.take(8).readBigUInt64LE());
  }
}

function transaction(r) {
  const from = r.at;
  const version = r.take(4).readInt32LE();
  // The other chain's coinbase in a merge-mined block can carry SegWit data: a 0 where the inputs would be counted,
  // then a flag. Core reads it so, and the id leaves that part out.
  const witness = r.bytes[r.at] === 0 && r.bytes[r.at + 1] === 1;
  if (witness) r.take(2);
  const inputs = [];
  for (let n = r.count(); n > 0; n--) {
    inputs.push({ prev: r.take(32), vout: r.u32(), script: r.take(r.count()), sequence: r.u32() });
  }
  const outputs = [];
  for (let n = r.count(); n > 0; n--) outputs.push({ value: r.take(8).readBigUInt64LE(), script: r.take(r.count()) });
  const plain = r.at;
  if (witness) for (const _ of inputs) for (let n = r.count(); n > 0; n--) r.take(r.count());
  const locktime = r.u32();
  const bytes = witness
    ? Buffer.concat([r.bytes.subarray(from, from + 4), r.bytes.subarray(from + 6, plain), r.bytes.subarray(r.at - 4, r.at)])
    : r.bytes.subarray(from, r.at);
  return { hash: hash256(bytes), size: r.at - from, version, inputs, outputs, locktime };
}

/** A transaction from its bytes. `hash` is its id in the order the chain uses; `shownId(hash)` is the one people see. */
export function readTx(bytes) {
  const r = new Reader(bytes);
  const tx = transaction(r);
  if (r.at !== bytes.length) throw new Error('bytes left over');
  return tx;
}

/** A block from its bytes. A merge-mined block carries the other chain's proof between its header and its transactions. */
export function readBlock(bytes) {
  const r = new Reader(bytes);
  const header = r.take(80);
  if (header.readInt32LE() & 0x100) {
    transaction(r); // the other chain's coinbase
    r.take(32);
    r.take(32 * r.count());
    r.take(4);
    r.take(32 * r.count());
    r.take(4 + 80);
  }
  const txs = [];
  for (let n = r.count(); n > 0; n--) txs.push(transaction(r));
  if (r.at !== bytes.length) throw new Error('bytes left over');
  return { hash: shownId(hash256(header)), prev: shownId(header.subarray(4, 36)), time: header.readUInt32LE(68), txs };
}

/** One name for a coin, as the chain writes it: 32 bytes of id, then the output number. */
export const coinKey = (prev, vout) => `${prev.toString('latin1')}${vout}`;
export const isCoinbase = (tx) => tx.inputs[0].vout === 0xffffffff && tx.inputs[0].prev.every((b) => b === 0);

const size = (n) => {
  if (n < 0xfd) return Buffer.from([n]);
  const b = Buffer.alloc(n <= 0xffff ? 3 : 5);
  b[0] = n <= 0xffff ? 0xfd : 0xfe;
  if (n <= 0xffff) b.writeUInt16LE(n, 1);
  else b.writeUInt32LE(n, 1);
  return b;
};
const u32 = (n) => {
  const b = Buffer.alloc(4);
  b.writeUInt32LE(n);
  return b;
};
const u64 = (n) => {
  const b = Buffer.alloc(8);
  b.writeBigUInt64LE(BigInt(n));
  return b;
};
export function writeTx({ version, inputs, outputs, locktime }) {
  return Buffer.concat([
    u32(version),
    size(inputs.length),
    ...inputs.flatMap((i) => [i.prev, u32(i.vout), size(i.script?.length ?? 0), i.script ?? Buffer.alloc(0), u32(i.sequence)]),
    size(outputs.length),
    ...outputs.flatMap((o) => [u64(o.value), size(o.script.length), o.script]),
    u32(locktime),
  ]);
}

// ---------- secp256k1: which key made this signature? ----------

const P = 2n ** 256n - 2n ** 32n - 977n;
export const N = 0xfffffffffffffffffffffffffffffffebaaedce6af48a03bbfd25e8cd0364141n;
const G = [
  0x79be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798n,
  0x483ada7726a3c4655da4fbfc0e1108a8fd17b448a68554199c47d08ffb10d4b8n,
  1n,
];
const mod = (a, m) => {
  const r = a % m;
  return r < 0n ? r + m : r;
};
export function inverse(a, m) {
  let [r0, r1, s0, s1] = [mod(a, m), m, 1n, 0n];
  while (r1) {
    const q = r0 / r1;
    [r0, r1, s0, s1] = [r1, r0 - q * r1, s1, s0 - q * s1];
  }
  return mod(s0, m);
}
function power(a, e) {
  let out = 1n;
  for (; e; e >>= 1n, a = (a * a) % P) if (e & 1n) out = (out * a) % P;
  return out;
}
// Points are [X, Y, Z] standing for (X/Z², Y/Z³), so only the last step needs a division. Null is "nowhere".
function twice(p) {
  if (!p || !p[1]) return null;
  const [x, y, z] = p;
  const yy = (y * y) % P;
  const s = (4n * x * yy) % P;
  const m = (3n * x * x) % P;
  const x3 = mod(m * m - 2n * s, P);
  return [x3, mod(m * (s - x3) - 8n * yy * yy, P), (2n * y * z) % P];
}
function plus(p, q) {
  if (!p || !q) return p ?? q;
  const zp = (p[2] * p[2]) % P;
  const zq = (q[2] * q[2]) % P;
  const u = (p[0] * zq) % P;
  const s = (((p[1] * zq) % P) * q[2]) % P;
  const h = mod(q[0] * zp - u, P);
  const r = mod(((q[1] * zp) % P) * p[2] - s, P);
  if (!h) return r ? null : twice(p);
  const hh = (h * h) % P;
  const hhh = (hh * h) % P;
  const v = (u * hh) % P;
  const x = mod(r * r - hhh - 2n * v, P);
  return [x, mod(r * (v - x) - s * hhh, P), (((h * p[2]) % P) * q[2]) % P];
}
/** a·G + b·Q as [x, y], or null. */
export function mix(a, b, q) {
  const both = plus(G, q);
  let out = null;
  for (let i = 255n; i >= 0n; i--) {
    out = twice(out);
    const pick = (((a >> i) & 1n) << 1n) | ((b >> i) & 1n);
    if (pick) out = plus(out, pick === 3n ? both : pick === 2n ? G : q);
  }
  if (!out) return null;
  const z = inverse(out[2], P);
  const zz = (z * z) % P;
  return [(out[0] * zz) % P, (((out[1] * zz) % P) * z) % P];
}
export const bytes32 = (n) => Buffer.from(n.toString(16).padStart(64, '0'), 'hex');
const big = (b) => BigInt(`0x${b.toString('hex')}`);
export const packKey = ([x, y]) => Buffer.concat([Buffer.from([y & 1n ? 3 : 2]), bytes32(x)]);

/** §20.2 key recovery: the compressed key that made `rs` over `digest` and hashes to `owner`, or null. */
export function recoverOwner(rs, digest, owner) {
  const r = big(rs.subarray(0, 32));
  const s = big(rs.subarray(32));
  const z = big(digest) % N;
  const back = inverse(r, N);
  for (const x of [r, r + N]) {
    if (x >= P) break;
    const square = (x * x * x + 7n) % P;
    const y = power(square, (P + 1n) / 4n);
    if ((y * y) % P !== square) continue;
    for (const side of [y, P - y]) {
      const q = mix(mod(-z * back, N), (s * back) % N, [x, side, 1n]);
      if (!q) continue;
      const key = packKey(q);
      if (hash160(key).equals(owner)) return key;
    }
  }
  return null;
}

/** The strict DER form of `r ‖ s`: one number, one spelling. */
export function der(rs) {
  const part = (b) => {
    let i = 0;
    while (i < 31 && !b[i]) i++;
    const v = b[i] & 0x80 ? Buffer.concat([Buffer.from([0]), b.subarray(i)]) : b.subarray(i);
    return Buffer.concat([Buffer.from([2, v.length]), v]);
  };
  const body = Buffer.concat([part(rs.subarray(0, 32)), part(rs.subarray(32))]);
  return Buffer.concat([Buffer.from([0x30, body.length]), body]);
}

// ---------- the carrier (§18) ----------

export const ASK = 1;
export const BID = 2;
export const UNIT = 100_000;
export const DUST = 100_000;
const SEQ_FINAL = 0xffffffff;

/** What an output script is to ÐMP: null when it is not ours, else { ok, version, kind, body } or { ok: false }. */
export function readCarrier(script) {
  if (script[0] !== 0x6a || script.length < 2) return null;
  const op = script[1];
  const wide = { 0x4c: 1, 0x4d: 2, 0x4e: 4 }[op] ?? 0;
  if (!op || (op > 75 && !wide)) return null;
  const at = 2 + wide;
  if (script[at] !== 0xd2) return null;
  const data = script.subarray(at);
  const length = wide ? (script.length >= at ? script.readUIntLE(2, wide) : -1) : op;
  const minimal = length <= 75 ? !wide : wide === 1;
  if (!minimal || length !== data.length || length < 3 || length > 80) return { ok: false };
  return { ok: true, version: data[1] >> 4, kind: data[1] & 15, body: data.subarray(2) };
}

/** The order a transaction carries: only its first OP_RETURN is read (§8.3). */
export function carrierOf(tx) {
  const out = tx.outputs.find((o) => o.script[0] === 0x6a);
  const c = out && readCarrier(out.script);
  return c?.ok && c.version === 1 ? c : null;
}

function signature(b) {
  const r = big(b.subarray(0, 32));
  const s = big(b.subarray(32));
  if (!r || !s) throw new Error('r and s must be non-zero');
  if (r >= N || s >= N) throw new Error('r or s out of range');
  if (s > N / 2n) throw new Error('s must be low-S');
  return Buffer.from(b);
}

/** §20.3. Throws with the reason when the payload is void. */
export function decodeAsk(body) {
  if (body.length !== 78) throw new Error('ask payload must be 78 bytes');
  if (!body[7]) throw new Error('slot must be 1..255');
  const units = body.readUInt32LE(8);
  if (!units) throw new Error('net must be > 0');
  return { ref6: Buffer.from(body.subarray(0, 6)), vout: body[6], slot: body[7], net: units * UNIT, lock: body.readUInt16LE(12), rs: signature(body.subarray(14)) };
}

/** §20.4. */
export function decodeBid(body) {
  if (body.length !== 78) throw new Error('bid payload must be 78 bytes');
  if (body[11] & 0xfe) throw new Error('unknown flag bits');
  if (body[12] || body[13]) throw new Error('reserved bytes must be 0');
  const units = body.readUInt32LE(7);
  if (!units) throw new Error('price must be > 0');
  return { ref6: Buffer.from(body.subarray(0, 6)), vout: body[6], price: units * UNIT, royalty: Boolean(body[11] & 1), rs: signature(body.subarray(14)) };
}

/** §20.3: the block a timed ask opens at. 16 bits name one block within half a turn of the carrier. */
export function lockHeight(lock, carrierHeight) {
  if (!lock) return 0;
  const base = Math.max(0, carrierHeight - 32_768);
  return base + ((lock - (base % 65_536) + 65_536) % 65_536);
}

// ---------- what an ask signs (§5.1, §5.2) ----------

/**
 * The hash the seller signed. The type is SIGHASH_SINGLE|ANYONECANPAY, which covers the dog's input, the one output
 * that pays the seller, and the locktime. The outputs before it are blanked, so only how many there are is signed.
 */
export function askDigest(prev, vout, script, slot, net, locktime) {
  const blank = { value: 0xffffffffffffffffn, script: Buffer.alloc(0) };
  return hash256(Buffer.concat([
    writeTx({
      version: 2,
      inputs: [{ prev, vout, script, sequence: locktime ? 0xfffffffe : SEQ_FINAL }],
      outputs: [...Array(slot).fill(blank), { value: net, script }],
      locktime,
    }),
    u32(0x83),
  ]));
}

/**
 * §20.2: which of these coins did the ask's signer sell? `coins` are { prev, vout, script }. A six-byte name can fit
 * more than one coin, but the signature is over the whole name, so it fits one at most.
 */
export function resolveAsk(ask, carrierHeight, coins) {
  const locktime = lockHeight(ask.lock, carrierHeight);
  for (const coin of coins) {
    const owner = ownerOf(coin.script);
    if (coin.vout !== ask.vout || owner?.kind !== 'p2pkh' || !coin.prev.subarray(0, 6).equals(ask.ref6)) continue;
    const digest = askDigest(coin.prev, coin.vout, coin.script, ask.slot, ask.net, locktime);
    const pubkey = recoverOwner(ask.rs, digest, owner.hash);
    if (pubkey) return { coin, pubkey, digest, locktime, pending: locktime > carrierHeight };
  }
  throw new Error('no candidate outpoint verifies');
}

/** §20.3 "Equivalent compact order": the ask as wallets already read orders. */
export function asOrder({ utxo, net, slot, locktime, payToAddress, pubkey, rs, time, inscription }, net_) {
  return {
    p: 'dmp', v: '2', op: 'list', chain: net_.chain, inscription_id: inscription, utxo, price: String(net), pay_to: payToAddress,
    pubkey, sig: `${der(rs).toString('hex')}83`, ts: time,
    ...(slot !== 1 && { slot }),
    ...(locktime && { locktime }),
  };
}

// ---------- bids (§20.4) ----------

/** The coin a bid is backed by: output 0 of the transaction that the carrier's first input spends. */
export function bidCoin(carrier) {
  const [i] = carrier.inputs;
  if (!i.vout) throw new Error('carrier input 0 must spend an output with index > 0');
  return { prev: i.prev, vout: 0 };
}

/** The one transaction that fills a bid. `royalty` is { script, amount } or null. */
export const bidFill = (dog, coin, price, royalty = null) => ({
  version: 2,
  locktime: 0,
  inputs: [dog, coin].map((c) => ({ prev: c.prev, vout: c.vout, sequence: SEQ_FINAL })),
  outputs: [
    { value: dog.value, script: coin.script },
    { value: BigInt(price - (royalty?.amount ?? 0)), script: dog.script },
    ...(royalty ? [{ value: BigInt(royalty.amount), script: royalty.script }] : []),
  ],
});

/** Is this bid good for this dog and this coin (both unspent, which the caller checks)? Throws with the reason. */
export function checkBid(bid, dog, coin, royalty = null) {
  if (dog.vout !== bid.vout || !dog.prev.subarray(0, 6).equals(bid.ref6)) throw new Error('ref does not match');
  const buyer = ownerOf(coin.script);
  if (buyer?.kind !== 'p2pkh') throw new Error('bid coin must be P2PKH');
  if (coin.value < BigInt(bid.price)) throw new Error('coin below price');
  if (bid.royalty && !royalty) throw new Error('royalty flag set but the dog has no verified royalty terms');
  if (bid.royalty && !royalty.amount) throw new Error('royalty rounds to 0');
  if (bid.price - (royalty?.amount ?? 0) < DUST) throw new Error('seller output below dust');
  if (royalty && royalty.amount < DUST) throw new Error('royalty output below dust');
  const fill = bidFill(dog, coin, bid.price, royalty);
  const signed = { ...fill, inputs: fill.inputs.map((i, at) => (at === 1 ? { ...i, script: coin.script } : i)) };
  const digest = hash256(Buffer.concat([writeTx(signed), u32(1)]));
  const pubkey = recoverOwner(bid.rs, digest, buyer.hash);
  if (!pubkey) throw new Error('buyer signature does not verify');
  const sig = Buffer.concat([der(bid.rs), Buffer.from([1])]);
  const buyerScript = Buffer.concat([Buffer.from([sig.length]), sig, Buffer.from([pubkey.length]), pubkey]);
  return { fill, digest, pubkey, buyerScript };
}

/**
 * §20.4 "Recognised bid fills": does this transaction have the shape of an accepted bid? Reads the transaction alone,
 * so a bid that was only ever a link still counts. The caller checks that input 0 held a dog, that `seller` is the
 * script it sat on, and that it lands on output 0. `royalty` is true for the three-output form, whose royalty needs the
 * collection registry to check.
 */
export function bidFillShape(tx) {
  if (tx.version !== 2 || tx.locktime || tx.inputs.length !== 2 || tx.outputs.length < 2 || tx.outputs.length > 3) return null;
  if (tx.inputs.some((i) => i.sequence !== SEQ_FINAL)) return null;
  const s = tx.inputs[1].script;
  const key = s.length > 1 && s[0] < 76 ? 1 + s[0] : 0;
  if (!key || s[s[0]] !== 1 || (s[key] !== 33 && s[key] !== 65) || s.length !== key + 1 + s[key]) return null;
  const buyer = hash160(s.subarray(key + 1));
  if (!tx.outputs[0].script.equals(payTo(buyer)) || tx.outputs[1].script.equals(payTo(buyer))) return null;
  return { seller: tx.outputs[1].script, price: tx.outputs[1].value, royalty: tx.outputs.length === 3 };
}

// ---------- where a dog goes (§8.1) ----------

/** The output that the sat at `at` (counted over all inputs) lands on, or null when it is lost to the fee. */
export function landing(outputs, at) {
  let start = 0n;
  for (const [vout, o] of outputs.entries()) {
    if (at < start + o.value) return { vout, offset: at - start };
    start += o.value;
  }
  return null;
}

// ---------- inscriptions, as ord-dogecoin reads them ----------

/** ord-dogecoin's push reader, with its reading of long pushes kept as it is: every index has to agree with it. */
export function readPushes(script) {
  const out = [];
  for (let i = 0; i < script.length; ) {
    const op = script[i];
    if (op >= 81 && op <= 96) {
      out.push(Buffer.from([op - 80]));
      i++;
      continue;
    }
    if (op > 78) return null;
    const head = op === 76 ? 2 : op === 77 ? 3 : op === 78 ? 5 : 1;
    if (i + head > script.length) return null;
    const n = op === 76 ? script[i + 1]
      : op === 77 ? script[i + 1] * 256 + 77
      : op === 78 ? script[i + 3] * 2 ** 24 + script[i + 2] * 65_536 + script[i + 1] * 256 + 78
      : op;
    if (i + head + n > script.length) return null;
    out.push(script.subarray(i + head, i + head + n));
    i += head + n;
  }
  return out;
}
const number = (b) => (b.length > 8 ? null : b.reduce((n, x, i) => n + x * 256 ** i, 0));

/** 'whole', 'part' or null for the input scripts of a chain of reveals, oldest first. */
export function readReveal(scripts) {
  let list = readPushes(scripts[0]);
  if (!list || list.length < 3 || list[0].toString('latin1') !== 'ord') return null;
  let left = number(list[1]);
  if (!left) return null;
  let i = 3;
  for (let s = 0; ; ) {
    while (left && i + 1 < list.length && number(list[i]) === left - 1) {
      left--;
      i += 2;
    }
    if (!left) return s === scripts.length - 1 ? 'whole' : null;
    if (++s >= scripts.length) return 'part';
    list = readPushes(scripts[s]);
    if (!list || list.length < 2 || number(list[0]) !== left - 1) return null;
    i = 0;
  }
}

/** Could this script be the last piece of a reveal that began in an earlier transaction? */
export function endsReveal(script) {
  const first = script[0];
  if (!script.length || (first > 8 && (first < 81 || first > 96))) return false; // most scripts begin with a signature
  const list = readPushes(script);
  if (!list || list.length < 2) return false;
  let left = number(list[0]);
  if (left === null) return false;
  for (let i = 0; i + 1 < list.length && number(list[i]) === left; i += 2, left--) if (!left) return true;
  return false;
}

// ---------- comparing two books (§19) ----------

/** One hash for a whole open book. `rows` are { inscription, list, utxo, price, net }. A binary ask is never directed. */
export function bookDigest(height, hash, rows) {
  const lines = rows
    .map((r) => Buffer.from(`${r.inscription}\t${r.list}\t${r.utxo}\t${r.price}\t${r.net}\t${r.mode ?? 'public'}\n`))
    .sort(Buffer.compare);
  return sha256(Buffer.concat([Buffer.from(`dmp-book-v1\n${height}\n${hash}\n${lines.length}\n`), ...lines])).toString('hex');
}
