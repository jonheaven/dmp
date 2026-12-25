/** node --test book.test.mjs. No node, no network: the chain here is made up, and every signature on it is real. */
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { Book } from './book.mjs';
import { Core, IndexFiles, Shelf } from './core.mjs';
import { answer, compareBooks, serve } from './dmp-book.mjs';
import * as R from './rules.mjs';

const vectors = (name) => JSON.parse(readFileSync(new URL(`../vectors/${name}.json`, import.meta.url)));
const hex = (s) => Buffer.from(s, 'hex');
const net = R.NETWORKS.regtest;

// ---------- the shared vectors ----------

const V = vectors('dmp_binary_vectors');
const said = (f) => {
  try {
    return f();
  } catch (e) {
    return { result: 'void', reason: e.message };
  }
};

test('carriers and lock heights read as the shared vectors say', () => {
  for (const v of V.carrier) {
    const c = R.readCarrier(hex(v.spk_hex));
    const got = !c ? 'not-candidate' : !c.ok ? 'void' : c.version !== 1 ? 'unknown-version' : 'ok';
    assert.equal(got, v.expect.result, v.name);
    if (got === 'ok') assert.deepEqual([c.version, c.kind, c.body.toString('hex')], [v.expect.version, v.expect.kind, v.expect.body_hex], v.name);
  }
  for (const v of V.lock) assert.equal(R.lockHeight(v.lock, v.carrier_height), v.locktime);
});

test('asks: every shared vector', () => {
  for (const v of V.asks) {
    const coins = v.candidates.map((c) => ({ prev: R.innerId(c.txid), vout: c.vout, script: hex(c.script_hex) }));
    const got = said(() => {
      const ask = R.decodeAsk(R.readCarrier(hex(v.carrier_spk_hex)).body);
      const r = R.resolveAsk(ask, v.carrier_height, coins);
      return {
        result: 'ok', utxo: `${R.shownId(r.coin.prev)}:${r.coin.vout}`, pubkey: r.pubkey.toString('hex'), net: String(ask.net),
        slot: ask.slot, locktime: r.locktime, pending: r.pending, sighash: r.digest.toString('hex'),
      };
    });
    for (const [k, x] of Object.entries(got)) assert.deepEqual(x, v.expect[k], `${v.name} ${k}`);
    if (got.result === 'ok') {
      const ask = R.decodeAsk(R.readCarrier(hex(v.carrier_spk_hex)).body);
      const order = R.asOrder({
        utxo: got.utxo, net: ask.net, slot: ask.slot, locktime: got.locktime, payToAddress: R.addressOf(coins.at(-1).script, net), pubkey: got.pubkey,
        rs: ask.rs, time: v.carrier_ntime, inscription: v.expect.order.inscription_id,
      }, net);
      assert.deepEqual(order, v.expect.order, v.name);
    }
  }
});

test('bids: every shared vector', () => {
  for (const v of V.bids) {
    const carrier = R.readTx(hex(v.carrier_tx_hex));
    const out = R.readTx(hex(v.coin_tx_hex)).outputs[0];
    const dog = { prev: R.innerId(v.dog.txid), vout: v.dog.vout, value: BigInt(v.dog.value), script: hex(v.dog.script_hex) };
    const t = v.registry_terms;
    const got = said(() => {
      const bid = R.decodeBid(R.readCarrier(hex(v.carrier_spk_hex)).body);
      const coin = { ...R.bidCoin(carrier), value: BigInt(v.coin_value), script: out.script };
      const royalty = bid.royalty && t ? { amount: Math.floor((bid.price * t.royalty_bps) / 10_000), script: hex(t.script_hex ?? scriptOf(t.royalty_address)) } : null;
      const r = R.checkBid(bid, dog, coin, royalty);
      return { result: 'live', sighash: r.digest.toString('hex'), fill_tx_unsigned_hex: R.writeTx(r.fill).toString('hex'), buyer_script_sig_hex: r.buyerScript.toString('hex') };
    });
    assert.equal(got.result, v.expect.result === 'live' ? 'live' : 'void', v.name);
    for (const [k, x] of Object.entries(got).slice(1)) assert.equal(x, v.expect[k], `${v.name} ${k}`);
  }
});
function scriptOf(address) {
  const B58 = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz';
  let n = 0n;
  for (const c of address) n = n * 58n + BigInt(B58.indexOf(c));
  return R.payTo(hex(n.toString(16).padStart(50, '0')).subarray(1, 21)).toString('hex');
}

test('dogs land where the shared vectors say', () => {
  for (const v of vectors('dmp_v2_state_vectors').location) {
    let start = 0n;
    for (const i of v.inputs) {
      for (const d of i.inscriptions ?? []) {
        const got = R.landing(v.outputs.map((value) => ({ value: BigInt(value) })), start + BigInt(d.offset));
        const want = v.expect[d.id];
        if (want?.vout === undefined) assert.equal(got, null, v.name);
        else assert.deepEqual([got.vout, Number(got.offset)], [want.vout, want.offset], v.name);
      }
      start += BigInt(i.value);
    }
  }
});

test('the digest of a whole book matches the shared vectors', () => {
  for (const v of vectors('dmp_hardening_vectors').book_digest) {
    const rows = v.rows.map((r) => ({ ...r, inscription: r.listed_inscription_id, list: r.list_inscription_id }));
    assert.equal(R.bookDigest(v.height, v.block_hash, rows), v.digest, v.name);
  }
});

// ---------- a made-up chain ----------

const G1 = (k) => R.mix(k, 0n, null);
const person = (n) => {
  const secret = BigInt(n);
  const key = R.packKey(G1(secret));
  const script = R.payTo(R.hash160(key));
  return { secret, key, script, address: R.addressOf(script, net) };
};
function sign(secret, digest) {
  const z = BigInt(`0x${digest.toString('hex')}`) % R.N;
  const k = BigInt(`0x${createHash('sha256').update(digest).update(String(secret)).digest('hex')}`) % R.N;
  const r = G1(k)[0] % R.N;
  let s = (R.inverse(k, R.N) * (z + r * secret)) % R.N;
  if (s > R.N / 2n) s = R.N - s;
  return Buffer.concat([R.bytes32(r), R.bytes32(s)]);
}
const push = (b) => Buffer.concat([b.length > 75 ? Buffer.from([0x4c, b.length]) : Buffer.from([b.length]), b]);
const out = (value, who) => ({ value: BigInt(value), script: who.script ?? who });
const spend = (coin, sequence = 0xffffffff) => ({ prev: R.innerId(coin.txid), vout: coin.vout, script: coin.sig ?? push(Buffer.alloc(71, 7)), sequence });
const coinOf = (tx, vout = 0) => ({ txid: R.shownId(R.hash256(R.writeTx(tx))), vout, ...tx.outputs[vout] });
const make = (inputs, outputs, more = {}) => ({ version: 1, inputs: inputs.map((c) => spend(c)), outputs, locktime: 0, ...more });
const carrier = (data) => out(0, Buffer.concat([Buffer.from([0x6a]), push(data)]));
const u32 = (n) => {
  const b = Buffer.alloc(4);
  b.writeUInt32LE(n);
  return b;
};
const ordScript = (...pieces) => Buffer.concat([push(Buffer.from('ord')), ...pieces]);

function askData(coin, who, net_, { slot = 1, locktime = 0 } = {}) {
  const rs = sign(who.secret, R.askDigest(R.innerId(coin.txid), coin.vout, coin.script, slot, net_, locktime));
  const lock = Buffer.alloc(2);
  lock.writeUInt16LE(locktime % 65_536);
  return Buffer.concat([Buffer.from([0xd2, 0x11]), R.innerId(coin.txid).subarray(0, 6), Buffer.from([coin.vout, slot]), u32(net_ / R.UNIT), lock, rs]);
}
function bidData(dog, coin, who, price, flags = 0) {
  const d = { ...dog, prev: R.innerId(dog.txid) };
  const c = { ...coin, prev: R.innerId(coin.txid) };
  const fill = R.bidFill(d, c, price);
  fill.inputs[1].script = coin.script;
  const rs = sign(who.secret, R.hash256(Buffer.concat([R.writeTx(fill), u32(1)])));
  return Buffer.concat([Buffer.from([0xd2, 0x12]), d.prev.subarray(0, 6), Buffer.from([dog.vout]), u32(price / R.UNIT), Buffer.from([flags, 0, 0]), rs]);
}

const [seller, buyer, other, miner] = [11, 12, 13, 14].map(person);
const DOGE = 100_000_000;

/** Core, as far as this program can tell: the same few questions, answered from a list of blocks. */
class PretendCore {
  constructor() {
    this.blocks = [];
    this.byId = new Map();
    this.gone = new Set();
    this.fail = null;
    this.index = null;
    this.mine();
  }
  get height() {
    return this.blocks.length;
  }
  /** Add a block. `fork` makes a different block out of the same transactions. */
  mine(txs = [], fork = 0) {
    const h = this.height + 1;
    const base = {
      version: 1, locktime: 0, inputs: [{ prev: Buffer.alloc(32), vout: 0xffffffff, script: Buffer.from([4, ...u32(h * 1000 + fork)]), sequence: 0xffffffff }],
      outputs: Array.from({ length: 12 }, () => out(1000 * DOGE, miner)),
    };
    const all = [base, ...txs].map((t) => ({ ...R.readTx(R.writeTx(t)) }));
    const hash = createHash('sha256').update(`${this.blocks.at(-1)?.hash}${h}${all.map((t) => R.shownId(t.hash))}`).digest('hex');
    this.blocks.push({ hash, prev: this.blocks.at(-1)?.hash ?? '00', time: 1_790_000_000 + h * 60, txs: all });
    this.#learn(h);
    return coinOf(base);
  }
  drop(n) {
    this.blocks.length -= n;
    this.byId = new Map();
    this.gone = new Set();
    for (let h = 1; h <= this.height; h++) this.#learn(h);
  }
  #learn(height) {
    for (const tx of this.blocks[height - 1].txs) {
      this.byId.set(R.shownId(tx.hash), { tx, height });
      for (const i of tx.inputs) this.gone.add(R.coinKey(i.prev, i.vout));
    }
  }
  #get(prev) {
    const hit = this.byId.get(R.shownId(prev));
    if (!hit) throw Object.assign(new Error('No such mempool or blockchain transaction'), { code: -5 });
    return hit;
  }
  tip = async () => ({ chain: 'regtest', height: this.height, hash: this.blocks.at(-1).hash, pruned: false });
  hashAt = async (h) => this.blocks[h - 1].hash;
  block = async (hash) => this.blocks.find((b) => b.hash === hash);
  async tx(prev) {
    if (this.fail && --this.fail.after < 0) {
      this.fail = null;
      throw new Error('Core went away');
    }
    return this.#get(prev).tx;
  }
  unspent = async (prev, vout) => !this.gone.has(R.coinKey(prev, vout));
  heightOf = async (prev) => this.#get(prev).height;
}

const folders = [];
process.on('exit', () => folders.forEach((f) => rmSync(f, { recursive: true, force: true })));
const place = () => {
  folders.push(mkdtempSync(join(tmpdir(), 'dmp-book-')));
  return folders.at(-1);
};
const bookOn = (core, folder = place(), more = {}) => new Book({ core, net, folder, ...more });

/** A dog on its own coin, owned by `who`, and money to spend. */
function setUp(who = seller, value = 100_000) {
  const core = new PretendCore();
  const money = core.blocks[0].txs[0].outputs.map((o, vout) => ({ txid: R.shownId(core.blocks[0].txs[0].hash), vout, ...o }));
  const birth = make([{ ...money[0], sig: ordScript(Buffer.from([0x51]), push(Buffer.from('text/plain')), Buffer.from([0]), push(Buffer.from('wow'))) }], [out(value, who)]);
  core.mine([birth]);
  const dog = coinOf(birth);
  return { core, dog, id: `${dog.txid}i0`, money: money.slice(1) };
}
const post = (coin, data) => make([coin], [carrier(data), out(coin.value - 1_000_000n, coin)]);
/** The usual sale: the buyer's coin first, then the dog. */
const buy = (dog, coin, price, who = buyer, payee = seller) =>
  make([coin, dog], [out(coin.value - BigInt(price), who), out(price, payee), out(dog.value, who)]);
const open = (book) => book.asks.filter((a) => a.entered && !a.ended).map((a) => [a.dog, a.net]);
const states = (book) => book.listings().map((a) => book.status(a));

test('a listing, then its sale', async () => {
  const { core, dog, id, money } = setUp();
  core.mine([post(money[0], askData(dog, seller, 5 * DOGE))]);
  const book = bookOn(core);
  assert.equal(await book.follow(), true);
  assert.deepEqual(open(book), [[id, 5 * DOGE]]);
  const row = book.row(book.listings()[0]);
  assert.equal(row.seller, seller.address);
  assert.equal(row.order.utxo, `${dog.txid}:0`);
  assert.equal(row.order.pubkey, seller.key.toString('hex'));
  assert.equal(row.fillable, true);
  core.mine([buy(dog, money[1], 5 * DOGE)]);
  await book.follow();
  assert.deepEqual(states(book), ['settle_pending']);
  assert.equal(book.row(book.listings()[0]).buyer, buyer.address);
  for (let i = 0; i < 5; i++) core.mine();
  await book.follow();
  assert.deepEqual(states(book), ['settled']);
  assert.equal(book.allSales().length, 1);
});

test('a listing and its sale in the same block', async () => {
  const { core, dog, money } = setUp();
  core.mine([post(money[0], askData(dog, seller, 5 * DOGE)), buy(dog, money[1], 5 * DOGE)]);
  const book = bookOn(core);
  await book.follow();
  assert.deepEqual(open(book), []);
  assert.deepEqual(states(book), ['settle_pending']);
});

test('an ask after the dog moved in the same block, or in the very transaction that moves it, is void', async () => {
  const { core, dog, money } = setUp();
  const data = askData(dog, seller, 5 * DOGE);
  core.mine([make([dog], [out(100_000, other)]), post(money[0], data)]);
  const book = bookOn(core);
  await book.follow();
  assert.deepEqual(open(book), []);
  const two = setUp();
  two.core.mine([make([two.dog, two.money[0]], [out(100_000, seller), carrier(askData(two.dog, seller, 5 * DOGE))])]);
  const b2 = bookOn(two.core);
  await b2.follow();
  assert.deepEqual(open(b2), []);
  assert.match(b2.notes[0].why, /already moved/);
});

test('an ask in the same block as its dog\'s coin is void: the coin has to be older', async () => {
  const { core, dog, money } = setUp();
  const move = make([dog], [out(100_000, seller)]);
  core.mine([move, post(money[0], askData(coinOf(move), seller, 5 * DOGE))]);
  const book = bookOn(core);
  await book.follow();
  assert.deepEqual(open(book), []);
});

test('prices only go down on one coin, also inside one block, and an old ask played again changes nothing', async () => {
  const { core, dog, id, money } = setUp();
  const [five, nine, four] = [5, 9, 4].map((n) => askData(dog, seller, n * DOGE));
  core.mine([post(money[0], five), post(money[1], nine), post(money[2], four)]);
  core.mine([post(money[3], five), post(money[4], four)]);
  const book = bookOn(core);
  await book.follow();
  assert.deepEqual(open(book), [[id, 4 * DOGE]]);
  assert.deepEqual(book.asks.map((a) => a.ended?.kind), ['replaced', 'void', undefined, 'void', 'void']);
});

test('a sale stays a sale: the buyer lists the dog again at once, sells it, and both sales settle', async () => {
  const { core, dog, id, money } = setUp();
  const first = buy(dog, money[1], 5 * DOGE);
  const theirs = coinOf(first, 2);
  core.mine([post(money[0], askData(dog, seller, 5 * DOGE)), first]);
  core.mine([post(money[2], askData(theirs, buyer, 8 * DOGE))]);
  const book = bookOn(core);
  await book.follow();
  assert.deepEqual(open(book), [[id, 8 * DOGE]]);
  const second = buy(theirs, money[3], 8 * DOGE, other, buyer);
  core.mine([second]);
  core.mine([make([coinOf(second, 2)], [out(100_000, seller)])]); // and given away the block after
  await book.follow();
  assert.deepEqual(states(book), ['settle_pending']);
  for (let i = 0; i < 4; i++) core.mine();
  await book.follow();
  assert.deepEqual(states(book), ['settled']);
  assert.deepEqual(book.allSales().map((s) => [s.dog, s.seller, s.buyer]), [[id, seller.address, buyer.address], [id, buyer.address, other.address]]);
});

test('two inscriptions on one sat: it is one coin and one listing, under the older name', async () => {
  const { core, dog, id, money } = setUp();
  const again = make([{ ...dog, sig: ordScript(Buffer.from([0x51]), push(Buffer.from('text/plain')), Buffer.from([0]), push(Buffer.from('much'))) }, money[0]],
    [out(100_000, seller), out(money[0].value - 1_000_000n, miner)]);
  core.mine([again]);
  const both = coinOf(again);
  core.mine([post(money[1], askData(both, seller, 5 * DOGE))]);
  const book = bookOn(core);
  await book.follow();
  assert.deepEqual(open(book), [[id, 5 * DOGE]]);
  assert.equal('maybe_older_inscription' in book.row(book.asks[0]), false);
  core.mine([buy(both, money[2], 5 * DOGE)]);
  await book.follow();
  assert.equal(book.allSales().length, 1);
});

test('looking for an older one stops at the first inscription ever, or says that it had to stop', async () => {
  const { core, dog, id, money } = setUp();
  let coin = dog;
  let pay = money[0];
  const step = (sig) => {
    const tx = make([sig ? { ...coin, sig } : coin, pay], [out(100_000, seller), out(pay.value - 1_000_000n, miner)]);
    core.mine([tx]);
    [coin, pay] = [coinOf(tx), coinOf(tx, 1)];
  };
  for (let i = 0; i < 40; i++) step();
  step(ordScript(Buffer.from([0x51]), push(Buffer.from('text/plain')), Buffer.from([0]), push(Buffer.from('much'))));
  const newer = `${coin.txid}i0`;
  const prev = R.innerId(coin.txid);
  const look = (first, tx = core.tx.bind(core)) => {
    const book = bookOn(Object.assign(Object.create(core), { tx, heightOf: core.heightOf }));
    book.net = { ...net, first };
    return book.dogOn(prev, 0);
  };
  assert.deepEqual(await look(1), { state: 'found', inscription: id, offset: '0', oldest: true });
  assert.equal((await look(30)).inscription, newer, 'nothing before block 30 can be an inscription, so it does not go there');
  assert.equal((await look(30)).oldest, true);
  // A sat with a very long past.
  const long = R.shownId(dog.prev ?? R.innerId(dog.txid));
  const loop = async (p) => (R.shownId(p) === long ? { ...(await core.tx(prev)), inputs: [{ ...spend(dog), script: push(Buffer.alloc(71, 7)) }] } : core.tx(p));
  assert.deepEqual(await look(1, loop), { state: 'found', inscription: newer, offset: '0', oldest: false });
});

test('two timed asks that open at the same block: the first stands unless the second is cheaper', async () => {
  for (const [a, b, want] of [[5, 9, 5], [9, 5, 5]]) {
    const { core, dog, id, money } = setUp();
    core.mine([post(money[0], askData(dog, seller, a * DOGE, { locktime: 5 })), post(money[1], askData(dog, seller, b * DOGE, { locktime: 5 }))]);
    core.mine();
    core.mine();
    const book = bookOn(core);
    await book.follow();
    assert.deepEqual(open(book), [[id, want * DOGE]]);
  }
});

test('a bid and its sale in the same block', async () => {
  const { core, dog, id, money } = setUp();
  const a = fund(money[0], 6 * DOGE);
  const coin = coinOf(a);
  core.mine([a, post(coinOf(a, 1), bidData(dog, coin, buyer, 6 * DOGE)), accept(dog, coin, 6 * DOGE)]);
  const book = bookOn(core);
  await book.follow();
  assert.deepEqual(book.allSales().map((s) => [s.dog, s.buyer]), [[id, buyer.address]]);
});

test('a dog that comes back to its owner, is lost to the fee, or is sold for another price is not sold', async () => {
  for (const spend_ of [
    (d, m) => make([m, d], [out(m.value - 5n * BigInt(DOGE), seller), out(5 * DOGE, seller), out(100_000, seller)]),
    (d, m) => make([m, d], [out(m.value - 5n * BigInt(DOGE), buyer), out(5 * DOGE, seller)]),
    (d, m) => buy(d, m, 4 * DOGE),
    (d) => make([d], [out(100_000, buyer)]),
  ]) {
    const { core, dog, money } = setUp();
    core.mine([post(money[0], askData(dog, seller, 5 * DOGE))]);
    core.mine([spend_(dog, money[1])]);
    const book = bookOn(core);
    await book.follow();
    assert.deepEqual(states(book), ['cancelled']);
    assert.equal(book.allSales().length, 0);
  }
});

test('timed asks open at their block, not before, and a pending one dies when the dog moves', async () => {
  const { core, dog, id, money } = setUp();
  core.mine([post(money[0], askData(dog, seller, 9 * DOGE, { locktime: 5 })), post(money[1], askData(dog, seller, 7 * DOGE, { locktime: 7 }))]);
  const book = bookOn(core);
  await book.follow();
  assert.deepEqual(open(book), []);
  core.mine();
  await book.follow();
  assert.deepEqual(open(book), []);
  core.mine(); // block 5
  await book.follow();
  assert.deepEqual(open(book), [[id, 9 * DOGE]]);
  core.drop(1);
  await book.follow();
  assert.deepEqual(open(book), [], 'its block was undone, so it is not open yet');
  core.mine();
  await book.follow();
  assert.deepEqual(open(book), [[id, 9 * DOGE]]);
  core.mine([make([dog], [out(100_000, seller)])]); // block 6
  core.mine();
  await book.follow();
  assert.deepEqual(open(book), []);
  assert.deepEqual(book.asks.map((a) => a.ended.kind), ['moved', 'moved']);
});

test('undone blocks: the book is the same as one that never saw them', async () => {
  const { core, dog, money } = setUp();
  const ask = post(money[0], askData(dog, seller, 5 * DOGE));
  const lower = post(money[1], askData(dog, seller, 3 * DOGE));
  core.mine([ask]);
  const book = bookOn(core);
  await book.follow();
  const before = JSON.stringify([book.asks, book.digest()]);
  core.mine([lower]);
  core.mine([buy(dog, money[2], 3 * DOGE)]);
  await book.follow();
  assert.deepEqual(states(book), ['settle_pending']);
  core.drop(2);
  core.mine([], 1);
  core.mine([], 1);
  core.mine([], 1);
  await book.follow();
  assert.deepEqual(open(book).map((a) => a[1]), [5 * DOGE]);
  const fresh = bookOn(core);
  await fresh.follow();
  assert.deepEqual([book.asks, book.digest()], [fresh.asks, fresh.digest()]);
  assert.equal(JSON.stringify(book.asks), JSON.parse(before)[0] && JSON.stringify(JSON.parse(before)[0]));
  // The dog's spend was undone too, so it can be listed again at the same coin.
  core.mine([lower]);
  await book.follow();
  assert.deepEqual(open(book).map((a) => a[1]), [3 * DOGE]);
});

test('Core stopping in the middle of a block leaves nothing half done, and a restart goes on from the disk', async () => {
  const { core, dog, id, money } = setUp();
  core.mine([post(money[0], askData(dog, seller, 5 * DOGE)), post(money[1], askData(dog, seller, 4 * DOGE))]);
  const folder = place();
  for (let after = 0; after < 9; after++) {
    const book = bookOn(core, folder);
    core.fail = { after };
    await book.follow().catch((e) => assert.equal(e.message, 'Core went away'));
  }
  core.fail = null;
  const book = bookOn(core, folder);
  await book.follow();
  assert.deepEqual(open(book), [[id, 4 * DOGE]]);
  const again = bookOn(core, folder);
  assert.equal(again.height, core.height);
  core.mine([buy(dog, money[2], 4 * DOGE)]);
  await again.follow();
  assert.deepEqual(states(again), ['settle_pending']);
});

test('a dog that moved before this program began to read is not for sale', async () => {
  const { core, dog, money } = setUp();
  const data = askData(dog, seller, 5 * DOGE);
  core.mine([make([dog], [out(100_000, other)])]);
  for (let i = 0; i < 5; i++) core.mine();
  core.mine([post(money[0], data)]);
  const late = new Book({ core, net: { ...net, orders: 8 }, folder: place(), runUp: 1 });
  core.index = { find: () => [R.innerId(dog.txid)] };
  await late.follow();
  assert.deepEqual(open(late), []);
  assert.match(late.asks[0].ended.why, /spent before/);
});

test('an old coin: found in Core\'s files, or by asking elsewhere, and never on anybody\'s word', async () => {
  const { core, dog, id, money } = setUp();
  for (let i = 0; i < 5; i++) core.mine();
  core.mine([post(money[0], askData(dog, seller, 5 * DOGE))]);
  const late = (more) => new Book({ core, net: { ...net, orders: 8 }, folder: place(), runUp: 1, ...more });
  const blind = late();
  await blind.follow();
  assert.equal(blind.notes[0].kind, 'lost');
  const told = late({ elsewhere: async () => dog.txid });
  await told.follow();
  assert.deepEqual(open(told), [[id, 5 * DOGE]]);
  const lied = late({ elsewhere: async () => money[1].txid });
  await lied.follow();
  assert.deepEqual(open(lied), []);
  core.index = { find: (start) => [R.innerId(money[1].txid), R.innerId(dog.txid)].filter((p) => p.subarray(0, 6).equals(start)) };
  const own = late();
  await own.follow();
  assert.deepEqual(open(own), [[id, 5 * DOGE]]);
});

test('no dog, no listing; and dogs are followed through moves, offsets and big inscriptions', async () => {
  const { core, dog, id, money } = setUp();
  // A plain coin, listed.
  const plain = make([money[0]], [out(100_000, seller)]);
  // The dog moves twice, the second time to the middle of a coin.
  const one = make([dog], [out(100_000, other)]);
  const two = make([money[1], coinOf(one)], [out(money[1].value + 100_000n, seller)]);
  // An inscription over three transactions: named after the first, born in the last.
  const p1 = make([{ ...money[2], sig: ordScript(Buffer.from([0x53]), push(Buffer.from('text/plain')), Buffer.from([0x52]), push(Buffer.from('much'))) }], [out(9 * DOGE, seller)]);
  const p2 = make([{ ...coinOf(p1), sig: Buffer.concat([Buffer.from([0x51]), push(Buffer.from('very'))]) }], [out(8 * DOGE, seller)]);
  const p3 = make([{ ...coinOf(p2), sig: Buffer.concat([Buffer.from([0]), push(Buffer.from('wow')), push(Buffer.alloc(71, 9))]) }], [out(100_000, seller)]);
  core.mine([plain, one, two, p1, p2, p3]);
  core.mine([coinOf(plain), coinOf(two), coinOf(p3)].map((c, i) => post(money[3 + i], askData(c, seller, (i + 2) * DOGE))));
  const book = bookOn(core);
  await book.follow();
  assert.deepEqual(open(book), [[id, 3 * DOGE], [`${coinOf(p1).txid}i0`, 4 * DOGE]]);
  assert.equal(book.asks[0].offset, String(money[1].value));
  assert.match(book.notes[0].why, /no inscription/);
  // Unfinished: two pieces of three is not an inscription.
  const three = setUp();
  const half = make([{ ...three.money[0], sig: ordScript(Buffer.from([0x52]), push(Buffer.from('a/b')), Buffer.from([0x51]), push(Buffer.from('x'))) }], [out(100_000, seller)]);
  three.core.mine([half]);
  three.core.mine([post(three.money[1], askData(coinOf(half), seller, DOGE))]);
  const b3 = bookOn(three.core);
  await b3.follow();
  assert.deepEqual(open(b3), []);
});

test('a sweep: two dogs at two slots in one transaction', async () => {
  const { core, dog, money } = setUp();
  const birth = make([{ ...money[0], sig: ordScript(Buffer.from([0x51]), push(Buffer.from('a/b')), Buffer.from([0]), push(Buffer.from('2'))) }], [out(100_000, seller)]);
  core.mine([birth]);
  const dog2 = coinOf(birth);
  core.mine([post(money[1], askData(dog, seller, 5 * DOGE, { slot: 2 })), post(money[2], askData(dog2, seller, 6 * DOGE, { slot: 3 }))]);
  const [a, b] = [money[3], money[4]];
  const spare = a.value + b.value - 11n * BigInt(DOGE);
  core.mine([make([a, b, dog, dog2], [out(a.value, buyer), out(spare - a.value, buyer), out(5 * DOGE, seller), out(6 * DOGE, seller), out(200_000, buyer)])]);
  const book = bookOn(core);
  await book.follow();
  assert.deepEqual(states(book), ['settle_pending', 'settle_pending']);
});

/** Money for a bid: output 0 is the coin, output 1 pays for the carrier. */
const fund = (coin, price) => make([coin], [out(price + 1_000_000, buyer), out(2_000_000, buyer)]);
const accept = (dog, coin, price) => {
  const fill = R.bidFill({ ...dog, prev: R.innerId(dog.txid) }, { ...coin, prev: R.innerId(coin.txid) }, price);
  fill.inputs[0].script = push(Buffer.alloc(71, 7));
  fill.inputs[1].script = Buffer.concat([push(Buffer.concat([Buffer.alloc(70, 5), Buffer.from([1])])), push(buyer.key)]);
  return fill;
};

test('bids: live, then accepted; one accepted as a link; one whose money is spent; one with a royalty', async () => {
  const { core, dog, id, money } = setUp();
  const price = 6 * DOGE;
  const a = fund(money[0], price);
  const coin = coinOf(a);
  const data = bidData(dog, coin, buyer, price);
  core.mine([a, post(coinOf(a, 1), data)]);
  const book = bookOn(core);
  await book.follow();
  const [, before] = await answer(book, `/api/dmp/bids/${id}`, new URLSearchParams());
  assert.equal(before.bids[0].live, true);
  assert.equal(before.bids[0].price_koinu, String(price));
  const fill = R.readTx(hex(before.bids[0].fillTxHex));
  assert.equal(fill.outputs[1].value, BigInt(price));
  core.mine([accept(dog, coin, price)]);
  await book.follow();
  const [, after] = await answer(book, `/api/dmp/bids/${id}`, new URLSearchParams());
  assert.equal(after.bids[0].status, 'sold');
  assert.equal(book.allSales().length, 1, 'one sale, not two');
  assert.equal(book.allSales()[0].buyer, buyer.address);

  const link = setUp();
  const f = fund(link.money[0], price);
  link.core.mine([f]);
  link.core.mine([accept(link.dog, coinOf(f), price)]);
  // The same shape with a plain coin where the dog should be is only a payment.
  const f2 = fund(link.money[1], price);
  const plain = make([link.money[2]], [out(100_000, seller)]);
  link.core.mine([f2, plain]);
  link.core.mine([accept(coinOf(plain), coinOf(f2), price)]);
  const b2 = bookOn(link.core);
  await b2.follow();
  assert.deepEqual(b2.allSales().map((s) => [s.id, s.price]), [[`fill:${coinOf(accept(link.dog, coinOf(f), price)).txid}`, String(price)]]);

  const three = setUp();
  const g = fund(three.money[0], price);
  const h = fund(three.money[1], price);
  three.core.mine([g, h, post(coinOf(g, 1), bidData(three.dog, coinOf(g), buyer, price)), post(coinOf(h, 1), bidData(three.dog, coinOf(h), buyer, price, 1))]);
  three.core.mine([make([coinOf(g)], [out(price, buyer)])]);
  const b3 = bookOn(three.core);
  await b3.follow();
  const [, r3] = await answer(b3, `/api/dmp/bids/${three.id}`, new URLSearchParams());
  assert.deepEqual(r3.bids.map((b) => b.live), [false, false]);
  assert.deepEqual(r3.bids.map((b) => b.reason).sort(), ['it pays a collection royalty, which this program does not check', 'the coin behind the bid was spent']);
});

test('a stranger cannot list or bid with a signature that is not theirs', async () => {
  const { core, dog, money } = setUp();
  const f = fund(money[2], 6 * DOGE);
  core.mine([f, post(money[0], askData(dog, other, 5 * DOGE)), post(coinOf(f, 1), bidData(dog, coinOf(f), other, 6 * DOGE))]);
  const changed = askData(dog, seller, 5 * DOGE);
  changed[10] = 1; // a lower price than the one signed
  core.mine([post(money[1], changed)]);
  const book = bookOn(core);
  await book.follow();
  assert.equal(book.asks.length + book.bids.length, 0);
  assert.equal(book.notes.filter((n) => n.kind === 'refused').length, 3);
});

// ---------- against a second index, written the other way round ----------

/** Random numbers that are the same every run, so a failure can be looked at again. */
function dice(seed) {
  let s = seed;
  return (n) => {
    s = (Math.imul(s ^ (s >>> 15), 0x2c1b3c6d) + 0x9e3779b9) | 0;
    return ((s ^ (s >>> 13)) >>> 0) % n;
  };
}

/**
 * The book finds dogs by walking back from a coin. This one follows every dog forward from its birth, as a full index
 * does, keeps one listing per dog, and starts again from the first block each time. It shares only the reading of
 * transactions and signatures.
 */
function forward(core) {
  const [coins, dogs, listed, sales] = [new Map(), new Map(), new Map(), []];
  const name = (prev, vout) => `${R.shownId(prev)}:${vout}`;
  let timed = [];
  const enter = (a, h) => {
    // `dogs` is in order of birth, and sorting keeps that order for two on one sat: the oldest is first (§20.3).
    const on = [...dogs].filter(([, d]) => d.coin === a.coin).sort((x, y) => (x[1].at < y[1].at ? -1 : x[1].at > y[1].at ? 1 : 0));
    if (!on.length) return;
    const now = listed.get(on[0][0]);
    if (now?.open && now.coin === a.coin && (a.net > now.net || (a.sig === now.sig && a.slot === now.slot && a.locktime === now.locktime))) return;
    listed.set(on[0][0], { ...a, open: true, since: h });
  };
  core.blocks.forEach((block, n) => {
    const h = n + 1;
    const old = new Set(coins.keys());
    timed.filter((a) => a.locktime === h).forEach((a) => enter(a, h));
    timed = timed.filter((a) => a.locktime > h);
    for (const tx of block.txs) {
      const id = R.shownId(tx.hash);
      if (!R.isCoinbase(tx)) {
        let start = 0n;
        const moves = [];
        for (const [slot, i] of tx.inputs.entries()) {
          const from = name(i.prev, i.vout);
          for (const [dog, d] of dogs) if (d.coin === from) moves.push([dog, d, start + d.at, slot, from]);
          start += coins.get(from).value;
          coins.delete(from);
        }
        for (const [dog, d, sat, slot, from] of moves) {
          let left = sat;
          const vout = tx.outputs.findIndex((o) => (left < o.value ? true : ((left -= o.value), false)));
          const l = listed.get(dog);
          if (l?.open && l.coin === from) {
            const paid = tx.outputs[l.slot];
            const filled = slot === l.slot && paid?.value === BigInt(l.net) && paid.script.equals(l.script);
            l.open = false;
            if (filled && vout >= 0 && !tx.outputs[vout].script.equals(l.script)) sales.push([dog, l.id, id, l.net]);
          }
          if (vout < 0) dogs.delete(dog);
          else Object.assign(d, { coin: `${id}:${vout}`, at: left });
        }
        if (R.readReveal([tx.inputs[0].script]) === 'whole') dogs.set(`${id}i0`, { coin: `${id}:0`, at: 0n });
      }
      tx.outputs.forEach((o, vout) => coins.set(`${id}:${vout}`, o));
      const c = R.carrierOf(tx);
      if (c?.kind !== R.ASK) continue;
      const ask = R.decodeAsk(c.body);
      for (const [coin, o] of coins) {
        const [txid, vout] = coin.split(':');
        if (!old.has(coin) || Number(vout) !== ask.vout || !R.innerId(txid).subarray(0, 6).equals(ask.ref6)) continue;
        if (![...dogs.values()].some((d) => d.coin === coin)) continue;
        const locktime = R.lockHeight(ask.lock, h);
        const a = { id, coin, script: o.script, net: ask.net, slot: ask.slot, locktime, sig: ask.rs.toString('hex') };
        try {
          R.resolveAsk(ask, h, [{ prev: R.innerId(txid), vout: Number(vout), script: o.script }]);
        } catch {
          continue;
        }
        if (locktime > h) timed.push(a);
        else enter(a, h);
      }
    }
  });
  return { open: [...listed].filter(([, l]) => l.open).map(([dog, l]) => [dog, l.id, l.net]).sort(), sales: sales.sort() };
}

test('random chains: the book agrees with an index that works the other way round, through undone blocks (SEEDS=1-200 for more)', async () => {
  const people = [seller, buyer, other];
  const seen = { open: 0, sales: 0, voids: 0, undone: 0 };
  const [first, last] = (process.env.SEEDS ?? '1-12').split('-').map(Number);
  for (let seed = first; seed <= last; seed++) {
    const roll = dice(seed * 7919);
    const pick = (list) => list[roll(list.length)];
    const { core, money, dog } = setUp(pick(people));
    const book = bookOn(core);
    const asked = [];
    let tries = 0;
    let coins = [dog, ...money];
    const saved = [];
    const live = () => coins.filter((c) => people.some((p) => p.script.equals(c.script)));
    for (let n = 0; n < 14; n++) {
      saved.push(coins);
      const txs = [];
      const add = (tx) => {
        txs.push(tx);
        const spent = new Set(tx.inputs.map((i) => `${R.shownId(i.prev)}:${i.vout}`));
        coins = coins.filter((c) => !spent.has(`${c.txid}:${c.vout}`));
        tx.outputs.forEach((o, vout) => o.value && coins.push(coinOf(tx, vout)));
      };
      for (let k = roll(6); k > 0; k--) {
        const rich = coins.filter((c) => c.value > 100n * BigInt(DOGE));
        if (!rich.length) break;
        const pay = pick(rich);
        const what = roll(10);
        if (what < 1) {
          add(make([{ ...pay, sig: ordScript(Buffer.from([0x51]), push(Buffer.from('a/b')), Buffer.from([0]), push(Buffer.from([seed, n, k]))) }], [out(100_000, pick(people)), out(pay.value - 1_000_000n, pay)]));
        } else if (what < 6 && live().length) {
          const small = live().filter((x) => x.value < BigInt(DOGE)); // most likely to hold a dog
          const c = pick(small.length && roll(5) ? small : live());
          const who = people.find((p) => p.script.equals(c.script));
          const height = core.height + 1;
          const terms = [(1 + roll(9)) * DOGE, { slot: 1 + roll(2), locktime: roll(3) ? 0 : height - 2 + roll(6) }];
          const data = askData(c, who, ...terms);
          asked.push({ coin: c, data, net: terms[0], slot: terms[1].slot, who });
          add(post(pay, roll(5) ? data : pick(asked).data));
        } else if (what < 9 && asked.length) {
          const still = (x) => coins.find((c) => c.txid === x.coin.txid && c.vout === x.coin.vout);
          const a = (roll(4) && asked.findLast(still)) || pick(asked);
          const here = still(a);
          const lead = rich.filter((c) => c !== here).slice(0, a.slot);
          if (!here || lead.length < a.slot) continue;
          const total = lead.reduce((s, c) => s + c.value, 0n);
          const price = roll(6) ? a.net : a.net + 100_000;
          const front = a.slot === 1 ? [out(total - BigInt(price) - BigInt(roll(2) * 50_000), pick(people))] : [out(lead[0].value, pick(people)), out(total - lead[0].value - BigInt(price), pick(people))];
          add(make([...lead, here], [...front, out(price, a.who), out(here.value, pick(people))]));
        } else {
          const ins = [pay, ...(live().length ? [pick(live())] : [])].filter((c, i, l) => l.indexOf(c) === i);
          if (roll(2)) ins.reverse();
          const total = ins.reduce((s, c) => s + c.value, 0n);
          const first = pick([100_000n, 150_000n, total / 2n]);
          add(make(ins, [out(first, pick(people)), out(total - first - 1_000_000n, pick(people))]));
        }
      }
      core.mine(txs, ++tries);
      if (roll(3)) await book.follow();
      if (n > 3 && !roll(5)) {
        const back = 1 + roll(3);
        core.drop(back);
        n -= back;
        saved.length = n + 1;
        coins = saved.pop();
        saved.push(coins);
        coins = (() => {
          // The coins there were after block n: play the last kept block's transactions again on the ones before it.
          let now = saved[n];
          for (const t of core.blocks.at(-1).txs.slice(1)) {
            const gone = new Set(t.inputs.map((i) => `${R.shownId(i.prev)}:${i.vout}`));
            now = now.filter((c) => !gone.has(`${c.txid}:${c.vout}`)).concat(t.outputs.map((o, vout) => ({ txid: R.shownId(t.hash), vout, ...o })).filter((o) => o.value));
          }
          return now;
        })();
        seen.undone += back;
      }
    }
    await book.follow();
    const want = forward(core);
    const mine = book.asks.filter((a) => a.entered && !a.ended).map((a) => [a.dog, a.id, a.net]).sort();
    assert.deepEqual(mine, want.open, `seed ${seed}: open listings`);
    const sold = book.asks.filter((a) => a.ended?.kind === 'sold').map((a) => [a.dog, a.id, a.ended.txid, a.net]).sort();
    assert.deepEqual(sold, want.sales, `seed ${seed}: sales`);
    seen.open += mine.length;
    seen.sales += sold.length;
    seen.voids += book.notes.length + book.asks.filter((a) => a.ended?.kind === 'void').length;
  }
  for (const [k, v] of Object.entries(seen)) assert.ok(v >= (last - first + 1) / 2, `the random chains hardly tried ${k}: ${v}`);
});

// ---------- what it serves, and comparing ----------

test('it answers as other ÐMP indexes do, and only answers', async () => {
  const { core, dog, id, money } = setUp();
  core.mine([post(money[0], askData(dog, seller, 5 * DOGE))]);
  const book = bookOn(core);
  await book.follow();
  const server = await serve(book, { ready: true, tip: 3 }, { port: 0 });
  const at = `http://127.0.0.1:${server.address().port}`;
  const get = async (p) => (await fetch(at + p)).json();
  try {
    assert.equal((await get('/api/dmp')).height, 3);
    const { listings, total } = await get('/api/dmp/listings?status=active&include=order&sort=price_asc');
    assert.equal(total, 1);
    assert.equal(listings[0].order.inscription_id, id);
    assert.equal((await get(`/api/dmp/listing/${id}`)).price_koinu, String(5 * DOGE));
    assert.equal((await get('/api/dmp/listings?max_price_koinu=400000000')).total, 0);
    assert.equal((await get(`/api/dmp/listings?seller=${other.address}`)).total, 0);
    assert.equal((await fetch(`${at}/api/dmp/listings?sort=odd`)).status, 400);
    assert.equal((await fetch(`${at}/api/dmp/listing/nope`)).status, 404);
    assert.equal((await fetch(`${at}/api/dmp/listing/%`)).status, 400);
    assert.equal((await fetch(`${at}/api/dmp`, { method: 'POST' })).status, 405);
    assert.equal((await get('/api/dmp/activity?from_block=0')).events[0].list_id, book.asks[0].id);
    assert.equal((await get('/api/dmp/digest')).digest.length, 64);
    assert.match(await (await fetch(at)).text(), /order book/);
  } finally {
    server.close();
    server.closeAllConnections();
  }
});

test('comparing two books: agreement, and each way to disagree', async () => {
  const { core, dog, money } = setUp();
  core.mine([post(money[0], askData(dog, seller, 5 * DOGE)), post(money[1], askData(dog, seller, 9 * DOGE))]);
  const book = bookOn(core);
  await book.follow();
  const mine = book.row(book.listings()[0]);
  assert.deepEqual(compareBooks(book, [mine], 3), { block: 3, same: 1, different: [], onlyTheirs: [], onlyOurs: [] });
  // The mistake a program makes when two asks in one block do not see each other.
  const wrong = { ...mine, list_inscription_id: book.asks[1].id, price_koinu: String(9 * DOGE) };
  const r = compareBooks(book, [wrong], 3);
  assert.match(r.onlyTheirs[0].why, /cheaper signature/);
  assert.equal(r.onlyOurs[0].id, mine.list_inscription_id);
  assert.equal(compareBooks(book, [{ ...mine, price_koinu: '1' }], 3).different[0].fields[0][0], 'price');
  assert.equal(compareBooks(book, [], 2).onlyOurs.length, 0, 'an order newer than their book is not a disagreement');
});

// ---------- reading Core ----------

test('merge-mined blocks, also when the other chain writes SegWit data', () => {
  const tx = R.writeTx(make([{ txid: '11'.repeat(32), vout: 0, value: 1n, script: seller.script }], [out(1, buyer)]));
  const header = Buffer.alloc(80);
  header.writeInt32LE(0x620104);
  header.writeUInt32LE(1_790_000_000, 68);
  const segwit = Buffer.concat([tx.subarray(0, 4), Buffer.from([0, 1]), tx.subarray(4, -4), Buffer.from([1, 2, 5, 5]), tx.subarray(-4)]);
  assert.deepEqual(R.readTx(segwit).hash, R.hash256(tx), 'the id leaves the witness out');
  const proof = Buffer.concat([segwit, Buffer.alloc(32), Buffer.from([2]), Buffer.alloc(64), Buffer.alloc(4), Buffer.from([1]), Buffer.alloc(32), Buffer.alloc(84)]);
  const block = R.readBlock(Buffer.concat([header, proof, Buffer.from([2]), tx, tx]));
  assert.equal(block.txs.length, 2);
  assert.equal(block.time, 1_790_000_000);
  assert.equal(block.hash, R.shownId(R.hash256(header)));
  assert.throws(() => R.readBlock(Buffer.concat([header, proof, Buffer.from([2]), tx, tx, Buffer.from([0])])));
});

test('the whole program, from the command line, against something that talks like Core', async () => {
  const { core, dog, id, money } = setUp();
  core.mine([post(money[0], askData(dog, seller, 5 * DOGE))]);
  const raw = [];
  for (const b of core.blocks) {
    const header = Buffer.alloc(80);
    header.writeInt32LE(1);
    if (raw.length) R.innerId(raw.at(-1).hash).copy(header, 4);
    header.writeUInt32LE(b.time, 68);
    raw.push({ hash: R.shownId(R.hash256(header)), bytes: Buffer.concat([header, Buffer.from([b.txs.length]), ...b.txs.map((t) => R.writeTx(t))]) });
  }
  const asked = new Set();
  const bad = (code, message) => { throw { code, message }; };
  const answers = {
    getblockchaininfo: () => ({ chain: 'regtest', blocks: raw.length, bestblockhash: raw.at(-1).hash, pruned: false }),
    getblockhash: (h) => raw[h - 1]?.hash ?? bad(-8, 'Block height out of range'),
    getblock: (hash, verbose) => (verbose === false ? raw.find((b) => b.hash === hash).bytes.toString('hex') : bad(-1, 'JSON value is not a boolean as expected')),
    getblockheader: (hash) => ({ height: raw.findIndex((b) => b.hash === hash) + 1 }),
    getrawtransaction: (txid, verbose) => {
      const hit = core.byId.get(txid) ?? bad(-5, 'No such mempool or blockchain transaction');
      return verbose ? { blockhash: raw[hit.height - 1].hash } : R.writeTx(hit.tx).toString('hex');
    },
    gettxout: (txid, vout, waiting) => (waiting === false && !core.gone.has(R.coinKey(R.innerId(txid), vout)) ? { value: 1 } : null),
  };
  const rpc = createServer(async (req, res) => {
    const { method, params } = JSON.parse(Buffer.concat(await req.toArray()));
    asked.add(method);
    if (req.headers.authorization !== `Basic ${Buffer.from('__cookie__:secret').toString('base64')}`) return res.writeHead(401).end();
    try {
      res.end(JSON.stringify({ result: answers[method](...params), error: null }));
    } catch (error) {
      res.writeHead(500).end(JSON.stringify({ result: null, error }));
    }
  }).listen(0, '127.0.0.1');
  await once(rpc, 'listening');
  const folder = place();
  mkdirSync(join(folder, 'regtest'));
  writeFileSync(join(folder, 'dogecoin.conf'), `# mine\nserver=1\nrpcport=${rpc.address().port}\n`);
  writeFileSync(join(folder, 'regtest', '.cookie'), '__cookie__:secret');
  const run = (...more) => spawn(process.execPath, [new URL('./dmp-book.mjs', import.meta.url).pathname.replace(/^\/(\w:)/, '$1'), '--core', folder, '--keep', join(folder, 'notes'), '--chain', 'regtest', ...more]);
  const said_ = async (p, until) => {
    let text = '';
    for (const s of [p.stdout, p.stderr]) s.on('data', (d) => (text += d));
    for (let i = 0; i < 200 && !until.test(text) && p.exitCode === null; i++) await new Promise((done) => setTimeout(done, 50));
    return text;
  };
  const port = 20_000 + (process.pid % 20_000);
  const program = run('--port', String(port));
  try {
    const text = await said_(program, /Up to date/);
    assert.match(text, /Up to date at block 3: 1 dogs? for sale/);
    assert.doesNotMatch(text, /secret/);
    const base = `http://127.0.0.1:${port}/api/dmp`;
    assert.equal((await (await fetch(`${base}/listings?status=active`)).json()).listings[0].listed_inscription_id, id);
    // Its own answers, compared with a second copy of itself.
    const second = run('compare', base, '--keep', join(folder, 'second'));
    assert.match(await said_(second, /agree|do not match/), /1 orders are the same[^]*The two books agree/);
  } finally {
    program.kill();
    rpc.close();
    rpc.closeAllConnections();
  }
  assert.deepEqual([...asked].filter((m) => !(m in answers)), []);
});

test('it can only ask Core questions that change nothing', async () => {
  const core = new Core({ url: 'http://127.0.0.1:1/', login: () => 'a:b' });
  for (const m of ['sendrawtransaction', 'dumpprivkey', 'stop', 'sendtoaddress']) await assert.rejects(core.ask(m), /never calls/);
});

test('a shelf remembers, forgets the newest, and survives a torn write', () => {
  const folder = place();
  const s = new Shelf(folder, 'x', 32);
  const key = (n) => Buffer.concat([Buffer.from([7, 7]), Buffer.alloc(30, n)]);
  for (let h = 1; h <= 4; h++) s.add(key(h), h);
  s.save();
  s.add(key(5), 5);
  assert.deepEqual(s.find(Buffer.from([7, 7])).map((r) => r.height), [1, 2, 3, 4, 5]);
  assert.equal(s.find(Buffer.alloc(6, 3)).length, 0, 'a match in the middle of a row is not a match');
  writeFileSync(join(folder, 'x', '07'), Buffer.concat([readFileSync(join(folder, 'x', '07')), Buffer.alloc(9, 1)]));
  const again = new Shelf(folder, 'x', 32);
  again.cut(2);
  assert.deepEqual(again.find(key(2)).map((r) => r.height), [2]);
  assert.equal(again.find(key(3)).length, 0);
  assert.equal(readFileSync(join(folder, 'x', '07')).length, 72);
});

/** A LevelDB table as Core writes one: rows sharing the start of the key before, a restart every 16. */
function table(keys) {
  const varint = (n) => {
    const b = [];
    for (; n > 127; n = Math.floor(n / 128)) b.push((n & 127) | 128);
    return Buffer.from([...b, n]);
  };
  const block = (rows, every) => {
    const parts = [];
    const restarts = [];
    let [before, at] = [Buffer.alloc(0), 0];
    rows.forEach(([key, value], i) => {
      let same = 0;
      if (i % every) while (same < before.length && same < key.length && before[same] === key[same]) same++;
      else restarts.push(at);
      const row = Buffer.concat([varint(same), varint(key.length - same), varint(value.length), key.subarray(same), value]);
      parts.push(row);
      at += row.length;
      before = key;
    });
    return Buffer.concat([...parts, ...restarts.map(u32), u32(restarts.length)]);
  };
  const parts = [];
  let at = 0;
  const put = (b) => {
    const where = Buffer.concat([varint(at), varint(b.length)]);
    parts.push(b, Buffer.alloc(5));
    at += b.length + 5;
    return where;
  };
  const index = [];
  for (let i = 0; i < keys.length; i += 40) {
    const rows = keys.slice(i, i + 40).map((k) => [Buffer.concat([k, Buffer.alloc(8, 1)]), Buffer.from('position')]);
    index.push([rows.at(-1)[0], put(block(rows, 16))]);
  }
  const meta = put(block([[Buffer.from('x'), Buffer.from('y')]], 16));
  const foot = Buffer.alloc(48);
  Buffer.concat([meta, put(block(index, 1))]).copy(foot);
  foot.writeBigUInt64LE(0xdb4775248b80fb57n, 40);
  return Buffer.concat([...parts, foot]);
}

test('Core\'s own index files: every id is found by its first six bytes, and nothing else is', async () => {
  const folder = place();
  const ids = Array.from({ length: 1500 }, (_, i) => createHash('sha256').update(`tx${i}`).digest());
  const twin = Buffer.concat([ids[3].subarray(0, 6), Buffer.alloc(26, 9)]);
  ids.push(twin);
  const keys = ids.map((id) => Buffer.concat([Buffer.from('t'), id])).sort(Buffer.compare);
  writeFileSync(join(folder, '000001.ldb'), table(keys.filter((_, i) => i % 2)));
  writeFileSync(join(folder, '000002.ldb'), table([...keys.filter((_, i) => !(i % 2)), Buffer.from('zz')]));
  writeFileSync(join(folder, '000003.ldb'), table([Buffer.concat([Buffer.from('b'), ids[0]])]));
  writeFileSync(join(folder, '000004.ldb'), Buffer.from('not a table at all'));
  const files = new IndexFiles(folder);
  for (const id of [ids[0], ids[3], twin, ...ids.filter((_, i) => i % 50 === 7)]) {
    const got = (await files.find(id.subarray(0, 6))).map((b) => b.toString('hex')).sort();
    const want = ids.filter((x) => x.subarray(0, 6).equals(id.subarray(0, 6))).map((b) => b.toString('hex')).sort();
    assert.deepEqual(got, want);
  }
  assert.deepEqual(await files.find(Buffer.alloc(6, 0)), []);
  assert.deepEqual(await new IndexFiles(join(folder, 'missing')).find(Buffer.alloc(6)), []);
  // What it learned about each table is kept, and a table that Core replaced is let go.
  const kept = join(place(), 'tables.json');
  const one = new IndexFiles(folder);
  one.keep(kept);
  await one.find(ids[0].subarray(0, 6));
  writeFileSync(join(folder, '000005.ldb'), table(keys));
  rmSync(join(folder, '000001.ldb'));
  rmSync(join(folder, '000002.ldb'));
  const two = new IndexFiles(folder);
  two.keep(kept);
  for (const id of ids.slice(0, 4)) assert.ok((await two.find(id.subarray(0, 6))).some((b) => b.equals(id)));
});
