/**
 * The order book: every binary ask and bid on the chain, and what became of it. Blocks go in one at a time, in order.
 *
 * Each record remembers the block it arrived in and the block it ended in, and nothing is ever overwritten. So undoing
 * a block (§10) is only: forget what arrived after it, and un-end what ended after it.
 */
import { mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { Shelf } from './core.mjs';
import {
  addressOf, ASK, asOrder, BID, bidCoin, bidFillShape, bookDigest, carrierOf, checkBid, coinKey, decodeAsk, decodeBid,
  endsReveal, innerId, isCoinbase, landing, ownerOf, readReveal, resolveAsk, shownId, writeTx,
} from './rules.mjs';

/** Blocks read before the first one that can hold an order, to learn the names of coins made just before it. */
const RUN_UP = 10_000;
/** How far back this program can undo. Dogecoin has never undone anything near this many blocks. */
const MARKS = 500;
/** Transactions read while looking for the dog on one coin. A dog is normally found within a handful. */
const TRACE = 400;
/** And while making sure there is no older one on the same koinu, which can mean going back years (ADR-043). */
const TRACE_OLDER = 2_000;
const NOTES = 5_000;
const FORMAT = 2;

const spentKey = (prev, vout) => Buffer.concat([prev.subarray(0, 11), Buffer.from([vout])]);
const MAYBE = 'an older inscription may share its koinu: too far back to tell';
const utxo = (c) => `${c.txid}:${c.vout}`;
const pass = (e) => {
  if (e.code === -5) return null; // Core knows no such transaction
  throw e;
};

export class Book {
  /** `elsewhere(carrierId)` may name an ask's coin when Core's files do not have it yet. Its answer is checked. */
  constructor({ core, net, folder, elsewhere = null, runUp = RUN_UP }) {
    Object.assign(this, { core, net, folder, elsewhere });
    this.start = Math.max(1, net.orders - runUp);
    mkdirSync(folder, { recursive: true });
    this.ids = new Shelf(folder, 'ids', 32);
    this.spent = new Shelf(folder, 'spent', 12);
    this.file = join(folder, 'book.json');
    let saved = null;
    try {
      saved = JSON.parse(readFileSync(this.file, 'utf8'));
    } catch {
      // First run.
    }
    if (saved?.format !== FORMAT || saved.chain !== net.chain) saved = null;
    this.asks = saved?.asks ?? [];
    this.bids = saved?.bids ?? [];
    this.sales = saved?.sales ?? [];
    this.notes = saved?.notes ?? [];
    this.marks = saved?.marks ?? [];
    this.ids.cut(this.height);
    this.spent.cut(this.height);
    this.#watch();
  }

  get height() {
    return this.marks.at(-1)?.height ?? this.start - 1;
  }

  save() {
    this.ids.save();
    this.spent.save();
    const { asks, bids, sales, notes, marks } = this;
    writeFileSync(`${this.file}.new`, JSON.stringify({ format: FORMAT, chain: this.net.chain, marks, asks, bids, sales, notes }));
    renameSync(`${this.file}.new`, this.file);
  }

  // ---------- following the chain ----------

  /** Read every block up to Core's newest. `tell(height, tip)` is called now and then. Returns true when it is there. */
  async follow(tell = () => {}) {
    const tip = await this.core.tip();
    while (this.marks.length) {
      const { height, hash } = this.marks.at(-1);
      if (height <= tip.height && (await this.core.hashAt(height)) === hash) break;
      this.undo(height - 1);
      if (!this.marks.length) this.undo(-1); // deeper than we remember: start again
    }
    let next = null;
    const get = async (h) => this.core.block(await this.core.hashAt(h));
    for (let h = this.height + 1; h <= tip.height; h++) {
      const block = await (next ?? get(h));
      next = h < tip.height ? get(h + 1) : null;
      next?.catch(() => {}); // seen when it is awaited
      if (this.marks.length && block.prev !== this.marks.at(-1).hash) return false; // the chain changed under us
      await this.apply(h, block);
      if (h % 500 === 0) {
        this.save();
        tell(h, tip.height);
      }
    }
    await this.settle();
    this.sealed = this.digest(); // worked out between blocks, never in the middle of one
    this.save();
    const now = await this.core.tip();
    return now.hash === this.marks.at(-1)?.hash;
  }

  async apply(height, block) {
    try {
      const gone = new Set();
      const at = { height, time: block.time };
      const due = this.asks.filter((a) => !a.entered && !a.ended && a.locktime <= height);
      due.sort((a, b) => a.locktime - b.locktime || a.height - b.height || a.index - b.index);
      for (const ask of due) this.#enter(ask, at);
      for (const [index, tx] of block.txs.entries()) {
        if (!isCoinbase(tx)) await this.#spends(tx, at, gone);
        if (height < this.net.orders) continue;
        const carrier = carrierOf(tx);
        if (carrier?.kind === ASK) await this.#ask(tx, carrier.body, index, at, gone);
        if (carrier?.kind === BID) await this.#bid(tx, carrier.body, index, at, gone);
        const first = tx.inputs[0].script;
        if (first.length > 60 && first.subarray(0, 5).includes('ord') && first.includes('"dmp"')) {
          this.#note(tx, at, 'inscribed', 'an order written as an inscription, which this program does not read');
        }
      }
      for (const tx of block.txs) this.ids.add(tx.hash, height);
      for (const tx of block.txs) for (const i of tx.inputs) if (i.vout < 256) this.spent.add(spentKey(i.prev, i.vout), height);
      this.marks.push({ height, hash: block.hash, time: block.time });
      if (this.marks.length > MARKS) this.marks.shift();
    } catch (e) {
      this.undo(height - 1); // half a block is worse than none
      throw e;
    }
  }

  /** Forget every block above `height`. */
  undo(height) {
    const kept = (list) => list.filter((r) => r.height <= height);
    this.asks = kept(this.asks);
    this.bids = kept(this.bids);
    this.sales = kept(this.sales);
    this.notes = kept(this.notes);
    this.marks = kept(this.marks);
    for (const r of [...this.asks, ...this.bids]) {
      if (r.ended?.height > height) r.ended = null;
      if (r.entered?.height > height) r.entered = null;
    }
    this.ids.cut(height);
    this.spent.cut(height);
    this.#watch();
  }

  /** At the tip, look again at coins that were already spent when we first asked, and whose spend never went by. */
  async settle() {
    const { hash } = await this.core.tip();
    if (hash !== this.marks.at(-1)?.hash) return;
    const doubt = [...this.asks, ...this.bids].filter((r) => !r.sure && !r.ended);
    const seen = [];
    for (const r of doubt) {
      const live = (await this.core.unspent(innerId(r.txid), r.vout)) && (!r.coin || (await this.core.unspent(innerId(r.coin.txid), 0)));
      seen.push([r, live]);
    }
    if ((await this.core.tip()).hash !== hash) return;
    for (const [r, live] of seen) {
      if (live) r.sure = true;
      else this.#end(r, r, 'void', { why: 'its coin was spent before the first block this program read' });
    }
  }

  // ---------- records ----------

  #watch() {
    this.watched = new Map();
    for (const r of [...this.asks, ...this.bids]) if (!r.ended) this.#see(r);
  }
  #see(r) {
    for (const c of [r, ...(r.coin ? [{ ...r.coin, vout: 0 }] : [])]) {
      const key = coinKey(innerId(c.txid), c.vout);
      const list = this.watched.get(key);
      if (list) list.add(r);
      else this.watched.set(key, new Set([r]));
    }
  }
  #end(r, { height, time }, kind, more = {}) {
    r.ended = { height, time, kind, ...more };
  }
  #note(tx, { height }, kind, why) {
    this.notes.push({ height, id: shownId(tx.hash), kind, why });
    if (this.notes.length > NOTES * 1.1) this.notes = this.notes.slice(-NOTES);
  }

  #current(coin) {
    return this.asks.find((a) => a.entered && !a.ended && a.txid === coin.txid && a.vout === coin.vout);
  }

  /** §6.1: the newest ask for a coin is the price, but it can never be above one that can still be filled. */
  #enter(ask, at) {
    const now = this.#current(ask);
    if (now && now.rs === ask.rs && now.slot === ask.slot && now.locktime === ask.locktime) {
      return this.#end(ask, at, 'void', { why: 'ask already current' });
    }
    if (now && ask.net > now.net) return this.#end(ask, at, 'void', { why: 'relist price is above a still-fillable cheaper signature' });
    if (now) this.#end(now, at, 'replaced', { by: ask.id });
    ask.entered = { height: at.height, time: at.time };
  }

  // ---------- which coin does an order mean? ----------

  /** Coins that could be the one named, each with the block it was made in when that is already known. */
  async *#named(ref6, vout, carrierId) {
    const tried = new Set();
    const coin = async (prev, height) => {
      const id = shownId(prev);
      if (tried.has(id)) return null;
      tried.add(id);
      const tx = await this.core.tx(prev).catch(pass);
      const out = tx?.outputs[vout];
      return out && { prev: Buffer.from(prev), vout, value: out.value, script: out.script, height };
    };
    for (const { key, height } of this.ids.find(ref6)) {
      const c = await coin(key, height);
      if (c) yield c;
    }
    for (const prev of (await this.core.index?.find(ref6)) ?? []) {
      const c = await coin(prev, null);
      if (c) yield c;
    }
    const told = carrierId && (await this.elsewhere?.(carrierId).catch(() => null));
    if (told && /^[0-9a-f]{64}$/.test(told)) {
      const prev = innerId(told);
      const c = prev.subarray(0, 6).equals(ref6) ? await coin(prev, null) : null;
      if (c) yield c;
    }
  }

  /** Was this coin made in an earlier block, and not spent before now? `sure` is false when only the tip can tell. */
  async #standing(coin, height, gone) {
    const made = coin.height ?? (await this.core.heightOf(coin.prev));
    if (made === null || made >= height) throw new Error('the coin was not in an earlier block');
    if (this.#gone(coin, gone)) throw new Error('the dog had already moved');
    return this.core.unspent(coin.prev, coin.vout);
  }
  #gone = (coin, gone) => gone.has(coinKey(coin.prev, coin.vout)) || this.spent.find(spentKey(coin.prev, coin.vout)).length > 0;

  async #ask(tx, body, index, at, gone) {
    let ask;
    try {
      ask = decodeAsk(body);
    } catch (e) {
      return this.#note(tx, at, 'refused', e.message);
    }
    const id = shownId(tx.hash);
    let any = false;
    for await (const coin of this.#named(ask.ref6, ask.vout, id)) {
      any = true;
      let hit;
      try {
        hit = resolveAsk(ask, at.height, [coin]);
      } catch {
        continue;
      }
      const found = await this.#admit(coin, at, gone, tx);
      if (!found) return;
      const record = {
        id, height: at.height, index, time: at.time, ...found,
        net: ask.net, slot: ask.slot, locktime: hit.locktime, pubkey: hit.pubkey.toString('hex'), rs: ask.rs.toString('hex'),
        entered: null, ended: null,
      };
      this.asks.push(record);
      if (!hit.pending) this.#enter(record, at);
      if (!record.ended) this.#see(record);
      return;
    }
    if (any) this.#note(tx, at, 'refused', 'no candidate outpoint verifies');
    else this.#note(tx, at, 'lost', `no coin found whose id starts ${ask.ref6.toString('hex')}`);
  }

  /** The checks an ask and a bid share: the coin stands, and there is a dog on it. Null (and a note) when not. */
  async #admit(coin, at, gone, tx) {
    let sure;
    try {
      sure = await this.#standing(coin, at.height, gone);
    } catch (e) {
      if (e.constructor !== Error) throw e; // Core's trouble, not the order's
      this.#note(tx, at, 'refused', e.message);
      return null;
    }
    const dog = await this.dogOn(coin.prev, coin.vout);
    if (dog.state === 'none') {
      this.#note(tx, at, 'refused', 'there is no inscription on that coin');
      return null;
    }
    if (dog.oldest === false) this.#note(tx, at, 'unchecked', MAYBE);
    return {
      txid: shownId(coin.prev), vout: coin.vout, value: String(coin.value), script: coin.script.toString('hex'), sure,
      dog: dog.inscription, offset: dog.offset, oldest: dog.oldest,
    };
  }

  async #bid(tx, body, index, at, gone) {
    let bid;
    let coin;
    try {
      bid = decodeBid(body);
      coin = bidCoin(tx);
    } catch (e) {
      return this.#note(tx, at, 'refused', e.message);
    }
    const made = await this.core.tx(coin.prev);
    coin = { ...coin, ...made.outputs[0] };
    if (this.#gone(coin, gone)) return this.#note(tx, at, 'refused', 'the coin behind the bid was already spent');
    let why = null;
    for await (const dog of this.#named(bid.ref6, bid.vout, null)) {
      if (!bid.royalty) {
        try {
          checkBid(bid, dog, coin);
        } catch (e) {
          why = e.message;
          continue;
        }
      }
      const found = await this.#admit(dog, at, gone, tx);
      if (!found) return;
      const record = {
        id: shownId(tx.hash), height: at.height, index, time: at.time, ...found,
        sure: found.sure && (await this.core.unspent(coin.prev, 0)),
        coin: { txid: shownId(coin.prev), value: String(coin.value), script: coin.script.toString('hex') },
        price: bid.price, royalty: bid.royalty, data: `d212${body.toString('hex')}`, ended: null,
      };
      this.bids.push(record);
      this.#see(record);
      return;
    }
    this.#note(tx, at, why ? 'refused' : 'lost', why ?? `no coin found whose id starts ${bid.ref6.toString('hex')}`);
  }

  // ---------- what a spend does ----------

  async #spends(tx, at, gone) {
    const touched = new Set();
    for (const i of tx.inputs) {
      const key = coinKey(i.prev, i.vout);
      gone.add(key);
      for (const r of this.watched.get(key) ?? []) touched.add(r);
      this.watched.delete(key);
    }
    let accepted = false;
    for (const r of touched) {
      if (r.ended) continue;
      const where = this.#input(tx, r);
      if (where < 0) {
        this.#end(r, at, 'coin_spent', { txid: shownId(tx.hash) }); // a bid whose money went elsewhere
        continue;
      }
      const lands = await this.#lands(tx, where, r.offset);
      const buyer = lands && addressOf(lands.script, this.net);
      const sold = Boolean(buyer) && !ownerOf(lands.script).hash.equals(ownerOf(Buffer.from(r.script, 'hex')).hash);
      const deal = r.coin ? this.#input(tx, { ...r.coin, vout: 0 }) >= 0 : r.entered && this.#fills(tx, r, where);
      if (sold && deal) this.#end(r, at, 'sold', { txid: shownId(tx.hash), buyer });
      else this.#end(r, at, 'moved', { txid: shownId(tx.hash) });
      if (sold && deal && r.coin) accepted = true;
    }
    if (!accepted && at.height >= this.net.fills) await this.#recognise(tx, at);
  }

  #input(tx, { txid, vout }) {
    const prev = innerId(txid);
    return tx.inputs.findIndex((i) => i.vout === vout && i.prev.equals(prev));
  }

  /** §8.2 and §20.3: the dog in the signed slot, and the signed output beside it. Nothing else counts. */
  #fills(tx, ask, where) {
    const out = tx.outputs[ask.slot];
    return where === ask.slot && Boolean(out) && out.value === BigInt(ask.net) && out.script.toString('hex') === ask.script;
  }

  async #lands(tx, input, offset) {
    let sat = BigInt(offset ?? 0);
    for (const i of tx.inputs.slice(0, input)) sat += (await this.core.tx(i.prev)).outputs[i.vout].value;
    const to = landing(tx.outputs, sat);
    return to && tx.outputs[to.vout];
  }

  /** §20.4 "Recognised bid fills": an accepted bid that was never published, only sent as a link. */
  async #recognise(tx, at) {
    const shape = bidFillShape(tx);
    if (!shape) return;
    const [{ prev, vout }] = tx.inputs;
    const from = (await this.core.tx(prev)).outputs[vout];
    if (!from.script.equals(shape.seller) || !ownerOf(from.script)) return;
    const dog = await this.dogOn(prev, vout);
    if (dog.state === 'none') return;
    if (dog.state === 'unknown') return this.#note(tx, at, 'unchecked', 'looks like an accepted bid, but the coin was too old to trace');
    if (BigInt(dog.offset) >= tx.outputs[0].value) return;
    if (!dog.oldest) this.#note(tx, at, 'unchecked', MAYBE);
    if (shape.royalty) return this.#note(tx, at, 'unchecked', 'looks like an accepted bid with a royalty, which this program does not check');
    this.sales.push({
      id: `fill:${shownId(tx.hash)}`, height: at.height, time: at.time, txid: shownId(tx.hash), dog: dog.inscription, price: String(shape.price),
      seller: addressOf(from.script, this.net), buyer: addressOf(tx.outputs[0].script, this.net),
    });
  }

  // ---------- is there a dog on that coin? ----------

  /**
   * Walk back through the transactions that made this coin until one of them is an inscription's birth (§8.1).
   * { state: 'found', inscription, offset, oldest } | 'none' (every sat goes back to a miner, or to before the first
   * inscription) | 'unknown' (gave up looking).
   *
   * Nearest first, so a dog that moved ten times is found in about ten steps whatever else is on the coin. Then only its
   * own sat is followed further back, because an older inscription there is the one the order names (§20.3).
   * `oldest` is false when that search was cut short.
   */
  async dogOn(prev, vout) {
    const tx = await this.core.tx(prev);
    const queue = [{ prev, vout, from: 0n, to: tx.outputs[vout].value, at: 0n, steps: 0 }];
    let best = null;
    let left = TRACE;
    const answer = (oldest) => (best
      ? { state: 'found', inscription: best.id, offset: String(best.at), oldest }
      : { state: oldest ? 'none' : 'unknown', inscription: null, offset: null });
    while (queue.length) {
      const part = queue.shift();
      if (best && part.at > best.at) continue; // at the same place is the same sat, further back
      if (left <= 0) return answer(false);
      if (part.steps % 16 === 15 && (await this.#beforeAll(part.prev))) continue;
      let t = await this.core.tx(part.prev);
      left--;
      if (isCoinbase(t)) continue;
      let start = t.outputs.slice(0, part.vout).reduce((n, o) => n + o.value, part.from);
      let end = start + part.to - part.from;
      const birth = start === 0n ? await this.#bornIn(t) : null;
      if (birth) {
        if (!best) left = TRACE_OLDER;
        best = { id: `${shownId(birth.hash)}i0`, at: part.at };
        t = birth;
        [start, end] = [0n, 1n];
      }
      let sat = 0n;
      for (const i of t.inputs) {
        if (sat >= end) break;
        const { value } = (await this.core.tx(i.prev)).outputs[i.vout];
        left--;
        const lo = start > sat ? start : sat;
        const hi = end < sat + value ? end : sat + value;
        if (lo < hi) queue.push({ prev: i.prev, vout: i.vout, from: lo - sat, to: hi - sat, at: part.at + lo - start, steps: part.steps + 1 });
        sat += value;
      }
    }
    return answer(true);
  }

  /** Was this transaction mined before the first inscription there ever was? */
  async #beforeAll(prev) {
    if (this.net.first <= 1) return false;
    const height = await this.core.heightOf(prev);
    return height !== null && height < this.net.first;
  }

  /** The transaction an inscription completed here is named after, or null. A big one runs over many: it is the first (§8.1). */
  async #bornIn(tx) {
    const scripts = [tx.inputs[0].script];
    if (readReveal(scripts) === 'whole') return tx;
    if (!endsReveal(scripts[0])) return null;
    for (let t = tx, n = 0; n < 5_000; n++) {
      t = await this.core.tx(t.inputs[0].prev);
      if (isCoinbase(t)) return null;
      const { script } = t.inputs[0];
      scripts.unshift(script);
      const head = readReveal([script]);
      if (head) return head === 'part' && readReveal(scripts) === 'whole' ? t : null;
      if (!script.length || (script[0] > 8 && (script[0] < 81 || script[0] > 96))) return null; // a plain payment
    }
    return null;
  }

  // ---------- reading the book ----------

  status(ask) {
    if (!ask.ended) return 'listed';
    if (ask.ended.kind !== 'sold') return 'cancelled';
    return this.height - ask.ended.height + 1 >= 6 ? 'settled' : 'settle_pending';
  }

  /** The newest ask for each dog, as every ÐMP index serves it (../implementation-guide.md §11). */
  listings() {
    const latest = new Map();
    for (const a of this.asks) {
      if (!a.entered || a.ended?.kind === 'void' || a.ended?.kind === 'replaced') continue;
      const before = latest.get(a.dog ?? utxo(a));
      if (!before || a.entered.height > before.entered.height || (a.entered.height === before.entered.height && a.index > before.index)) {
        latest.set(a.dog ?? utxo(a), a);
      }
    }
    return [...latest.values()];
  }

  row(a, order = true) {
    const seller = addressOf(Buffer.from(a.script, 'hex'), this.net);
    const status = this.status(a);
    const sold = a.ended?.kind === 'sold' ? a.ended : null;
    return {
      fillable: status === 'listed' && a.sure, listed_inscription_id: a.dog, list_inscription_id: a.id, seller, price_koinu: String(a.net),
      currency: 'DOGE', status, block_height: a.entered.height, timestamp: a.entered.time, expiry: null,
      settlement_txid: sold?.txid ?? null, buyer: sold?.buyer ?? null, version: '2', seller_net_koinu: String(a.net),
      ...(a.dog && !a.oldest && { maybe_older_inscription: true }),
      cancel_kind: status === 'cancelled' ? 'moved' : null, cancel_txid: status === 'cancelled' ? a.ended.txid : null,
      ...(order && {
        order: asOrder({
          utxo: utxo(a), net: a.net, slot: a.slot, locktime: a.locktime, payToAddress: seller, pubkey: a.pubkey,
          rs: Buffer.from(a.rs, 'hex'), time: a.time, inscription: a.dog,
        }, this.net),
      }),
    };
  }

  /** Every sale this program saw: filled asks, accepted bids, and accepted bids that were only ever links. */
  allSales() {
    const seller = (r) => addressOf(Buffer.from(r.script, 'hex'), this.net);
    return [
      ...[...this.asks, ...this.bids].filter((r) => r.ended?.kind === 'sold').map((r) => ({
        id: r.id, height: r.ended.height, time: r.ended.time, txid: r.ended.txid, dog: r.dog, price: String(r.net ?? r.price), seller: seller(r), buyer: r.ended.buyer,
      })),
      ...this.sales,
    ].sort((a, b) => a.height - b.height || (a.id < b.id ? -1 : 1));
  }

  /** A bid as an index serves it. A live one carries the whole sale, unsigned by the seller, ready to check and sign. */
  async bidRow(b) {
    const row = {
      carrier_txid: b.id, inscription_id: b.dog, dog_outpoint: utxo(b), coin_outpoint: `${b.coin.txid}:0`, price_koinu: String(b.price),
      royalty: b.royalty, data_hex: b.data, block_height: b.height, timestamp: b.time,
      status: { sold: 'sold', moved: 'dog_moved' }[b.ended?.kind] ?? 'open',
      sale_txid: b.ended?.kind === 'sold' ? b.ended.txid : null, sale_height: b.ended?.kind === 'sold' ? b.ended.height : null, buyer: b.ended?.buyer ?? null,
    };
    const no = (reason) => ({ ...row, live: false, reason });
    if (b.ended) return no(b.ended.kind === 'coin_spent' ? 'the coin behind the bid was spent' : `bid ${row.status}`);
    if (b.royalty) return no('it pays a collection royalty, which this program does not check');
    const dog = { prev: innerId(b.txid), vout: b.vout, value: BigInt(b.value), script: Buffer.from(b.script, 'hex') };
    const coin = { prev: innerId(b.coin.txid), vout: 0, value: BigInt(b.coin.value), script: Buffer.from(b.coin.script, 'hex') };
    if (!(await this.core.unspent(dog.prev, dog.vout)) || !(await this.core.unspent(coin.prev, 0))) return no('a coin it needs was just spent');
    const { fill, pubkey, buyerScript } = checkBid(decodeBid(Buffer.from(b.data, 'hex').subarray(2)), dog, coin);
    return { ...row, live: true, fillTxHex: writeTx(fill).toString('hex'), buyerScriptSigHex: buyerScript.toString('hex'), buyerPubkey: pubkey.toString('hex'), royaltyKoinu: '0' };
  }

  digest() {
    const tip = this.marks.at(-1);
    const open = this.asks.filter((a) => a.entered && !a.ended && a.dog);
    return tip && {
      height: tip.height, hash: tip.hash, count: open.length,
      digest: bookDigest(tip.height, tip.hash, open.map((a) => ({ inscription: a.dog, list: a.id, utxo: utxo(a), price: a.net, net: a.net }))),
    };
  }
}
