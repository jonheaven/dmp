/**
 * Everything read from outside the program: your Dogecoin Core, its index files, and this program's own small lists.
 *
 * Core is only ever read. `ALLOWED` is every question this program can ask it: none of them can spend, sign or send.
 */
import { closeSync, existsSync, mkdirSync, openSync, readdirSync, readFileSync, readSync, fstatSync, ftruncateSync, writeFileSync, writeSync } from 'node:fs';
import { homedir, platform } from 'node:os';
import { join } from 'node:path';
import { hash256, readBlock, readTx } from './rules.mjs';

const ALLOWED = new Set(['getblockchaininfo', 'getblockhash', 'getblock', 'getblockheader', 'getrawtransaction', 'gettxout']);

// ---------- finding Core ----------

export function defaultFolder() {
  if (platform() === 'win32') return join(process.env.APPDATA ?? join(homedir(), 'AppData', 'Roaming'), 'Dogecoin');
  if (platform() === 'darwin') return join(homedir(), 'Library', 'Application Support', 'Dogecoin');
  return join(homedir(), '.dogecoin');
}

/** dogecoin.conf as a plain list of settings. The first value wins, as in Core. */
export function readConf(folder) {
  const out = {};
  const file = join(folder, 'dogecoin.conf');
  if (!existsSync(file)) return out;
  for (const line of readFileSync(file, 'utf8').split(/\r?\n/)) {
    const m = /^\s*([^#=\s]+)\s*=\s*(.*?)\s*$/.exec(line);
    if (m && !(m[1] in out)) out[m[1]] = m[2];
  }
  return out;
}

// ---------- asking Core ----------

export class CoreError extends Error {}

export class Core {
  #calls = 0;
  #cache = new Map();
  #cached = 0;

  /** `login()` gives "user:password". It is read again when Core refuses it, because Core writes a new one each start. */
  constructor({ url, login, folder }) {
    this.url = url;
    this.login = login;
    this.index = folder ? new IndexFiles(join(folder, 'blocks', 'index')) : null;
  }

  async ask(method, ...params) {
    if (!ALLOWED.has(method)) throw new Error(`this program never calls ${method}`);
    for (let again = 0; ; again++) {
      let res;
      try {
        res = await fetch(this.url, {
          method: 'POST',
          headers: { authorization: `Basic ${Buffer.from(this.login()).toString('base64')}`, 'content-type': 'application/json' },
          body: JSON.stringify({ jsonrpc: '1.0', id: ++this.#calls, method, params }),
          signal: AbortSignal.timeout(60_000),
        });
      } catch (e) {
        throw new CoreError(`Dogecoin Core did not answer at ${this.url} (${e.cause?.code ?? e.message})`);
      }
      if (res.status === 401 && !again) continue;
      if (res.status === 401) throw new CoreError('Dogecoin Core refused the login in its own folder');
      const text = await res.text();
      let body;
      try {
        body = JSON.parse(text);
      } catch {
        // Core answers in plain words when too many programs are asking at once.
        if (again > 5) throw new CoreError(`Dogecoin Core is busy: ${text.slice(0, 100)}`);
        await new Promise((done) => setTimeout(done, 500 * (again + 1)));
        continue;
      }
      if (body.error) throw Object.assign(new CoreError(`${method}: ${body.error.message}`), { code: body.error.code });
      return body.result;
    }
  }

  async tip() {
    const { chain, blocks, bestblockhash, pruned } = await this.ask('getblockchaininfo');
    return { chain, height: blocks, hash: bestblockhash, pruned };
  }
  hashAt = (height) => this.ask('getblockhash', height);

  /** `false` asks for the raw block. 1.14.0 to 1.14.6 know no other way to say it. */
  async block(hash) {
    const block = readBlock(Buffer.from(await this.ask('getblock', hash, false), 'hex'));
    if (block.hash !== hash) throw new CoreError('Dogecoin Core gave a different block than the one asked for');
    return block;
  }

  /** A transaction, checked against its id. `prev` is the id as the chain writes it. Kept for a while: traces overlap. */
  async tx(prev) {
    const id = Buffer.from(prev).reverse().toString('hex');
    const kept = this.#cache.get(id);
    if (kept) {
      this.#cache.delete(id);
      this.#cache.set(id, kept);
      return kept;
    }
    const raw = Buffer.from(await this.ask('getrawtransaction', id, 0), 'hex');
    if (!hash256(raw).equals(prev)) throw new CoreError('Dogecoin Core gave a different transaction than the one asked for');
    const tx = readTx(raw);
    this.#cache.set(id, tx);
    this.#cached += raw.length;
    for (const [old, t] of this.#cache) {
      if (this.#cached < 48e6) break;
      this.#cache.delete(old);
      this.#cached -= t.size;
    }
    return tx;
  }

  /** Is this coin still unspent in the newest block? */
  unspent = async (prev, vout) => Boolean(await this.ask('gettxout', Buffer.from(prev).reverse().toString('hex'), vout, false));

  /** The block a transaction is in, or null while it is only waiting. */
  async heightOf(prev) {
    const id = Buffer.from(prev).reverse().toString('hex');
    const { blockhash } = await this.ask('getrawtransaction', id, 1);
    return blockhash ? (await this.ask('getblockheader', blockhash)).height : null;
  }
}

// ---------- Core's own list of transactions ----------

/**
 * An order names its dog's coin by the first six bytes of a 32-byte id, and Core has no way to ask "which ids start
 * with these bytes?". Its index files do: with `txindex=1` they hold every id in order (LevelDB tables, not
 * compressed). This reads them, one small piece at a time, and never writes. Core can be running.
 *
 * It may miss an id Core has not written out yet, and it may give one that was undone. Both are safe: what it finds is
 * only a guess at a name, and the seller's signature fits the right one alone.
 */
export class IndexFiles {
  #tables = new Map();
  #notes = null;

  constructor(folder) {
    this.folder = folder;
  }

  /** Remember the first and last key of each table here. A full node has over ten thousand, and they never change. */
  keep(file) {
    this.#notes = file;
    try {
      const saved = JSON.parse(readFileSync(file, 'utf8'));
      if (saved.folder !== this.folder) return;
      for (const [name, at, size, first, last] of saved.tables) {
        this.#tables.set(name, { index: { at, size }, first: Buffer.from(first, 'hex'), last: Buffer.from(last, 'hex') });
      }
    } catch {
      // Not there yet.
    }
  }
  #save() {
    if (!this.#notes) return;
    const tables = [...this.#tables].map(([name, t]) => [name, t.index.at, t.index.size, t.first.toString('hex'), t.last.toString('hex')]);
    writeFileSync(this.#notes, JSON.stringify({ folder: this.folder, tables }));
  }

  #names() {
    try {
      return readdirSync(this.folder).filter((f) => /\.(ldb|sst)$/.test(f));
    } catch {
      return [];
    }
  }

  #open(name) {
    const fd = openSync(join(this.folder, name), 'r');
    const read = (at, n) => {
      const b = Buffer.alloc(n);
      const got = readSync(fd, b, 0, n, at);
      return got === n ? b : b.subarray(0, got);
    };
    return { read, length: fstatSync(fd).size, close: () => closeSync(fd) };
  }

  /** The first and last key in a table: all that is needed to pass over it. Read once. */
  #range(name) {
    const known = this.#tables.get(name);
    if (known) return known;
    const file = this.#open(name);
    try {
      const foot = file.read(file.length - 48, 48);
      if (foot.length !== 48 || foot.readBigUInt64LE(40) !== 0xdb4775248b80fb57n) return null;
      const v = varints(foot);
      v.next();
      v.next();
      const index = { at: v.next(), size: v.next() };
      const block = file.read(index.at, index.size + 1);
      if (block.length !== index.size + 1 || block[index.size]) return null; // compressed: not Core's
      const all = [...entries(block.subarray(0, index.size))];
      if (!all.length) return null;
      const start = handle(all[0].value);
      const [first] = entries(file.read(start.at, start.size));
      const range = { index, first: first.key.subarray(0, 7), last: all.at(-1).key.subarray(0, 7) };
      this.#tables.set(name, range);
      return range;
    } finally {
      file.close();
    }
  }

  /** Every transaction id that starts with these bytes. */
  async find(start, again = 0) {
    const want = Buffer.concat([Buffer.from('t'), start]);
    const cmp = (key) => Buffer.compare(key.subarray(0, want.length), want);
    const found = new Map();
    const names = this.#names();
    const there = new Set(names);
    for (const old of this.#tables.keys()) if (!there.has(old)) this.#tables.delete(old);
    let lost = false;
    let fresh = 0;
    for (const name of names) {
      if (!this.#tables.has(name) && ++fresh % 100 === 0) await new Promise(setImmediate); // let others in: the first look is long
      try {
        const range = this.#range(name);
        if (!range || cmp(range.first) > 0 || cmp(range.last) < 0) continue;
        const file = this.#open(name);
        try {
          for (const row of entries(file.read(range.index.at, range.index.size))) {
            if (cmp(row.key) < 0) continue; // everything in this piece comes before
            const { at, size } = handle(row.value);
            let past = false;
            for (const { key } of entries(file.read(at, size))) {
              const c = cmp(key);
              if (!c && key.length === 41) found.set(key.toString('latin1', 1, 33), key.subarray(1, 33));
              if (c > 0) past = true;
            }
            if (past) break;
          }
        } finally {
          file.close();
        }
      } catch {
        lost = true; // Core tidies its files as it runs: this one was just replaced by another
      }
    }
    if (fresh) this.#save();
    return lost && again < 3 ? this.find(start, again + 1) : [...found.values()];
  }
}

function varints(b, at = 0) {
  return {
    next() {
      let out = 0;
      for (let place = 1; ; place *= 128) {
        const x = b[at++];
        if (x === undefined) throw new Error('cut short');
        out += (x & 127) * place;
        if (x < 128) return out;
      }
    },
    get at() {
      return at;
    },
  };
}
const handle = (value) => {
  const v = varints(value);
  return { at: v.next(), size: v.next() };
};
/** The rows of one LevelDB block. Each key is written as "the same first n bytes as the one before, then these". */
function* entries(block) {
  const end = block.length - 4 - 4 * block.readUInt32LE(block.length - 4);
  let key = Buffer.alloc(0);
  for (let at = 0; at < end; ) {
    const v = varints(block, at);
    const [same, more, size] = [v.next(), v.next(), v.next()];
    key = Buffer.concat([key.subarray(0, same), block.subarray(v.at, v.at + more)]);
    at = v.at + more + size;
    yield { key, value: block.subarray(at - size, at) };
  }
}

// ---------- this program's own lists ----------

/**
 * A list of byte strings with the block each one came from, kept in 256 files by first byte, so looking one up reads
 * one small file. Rows are in block order, so undoing a block means cutting the ends off.
 */
export class Shelf {
  #new = new Map();
  #last = new Map(); // the newest block in each file, once known: undoing a block then opens only the files it is in

  constructor(folder, name, width) {
    this.width = width;
    this.row = width + 4;
    this.folder = join(folder, name);
    mkdirSync(this.folder, { recursive: true });
  }
  #file = (first) => join(this.folder, first.toString(16).padStart(2, '0'));

  add(key, height) {
    const row = Buffer.alloc(this.row);
    key.copy(row, 0, 0, this.width);
    row.writeUInt32LE(height, this.width);
    const list = this.#new.get(key[0]);
    if (list) list.push(row);
    else this.#new.set(key[0], [row]);
  }

  /** Rows whose key starts with `start`, oldest first: [{ key, height }]. */
  find(start) {
    const out = [];
    const look = (rows) => {
      for (let at = rows.indexOf(start); at >= 0; at = rows.indexOf(start, at + 1)) {
        if (at % this.row) continue;
        out.push({ key: rows.subarray(at, at + this.width), height: rows.readUInt32LE(at + this.width) });
      }
    };
    const file = this.#file(start[0]);
    if (existsSync(file)) look(readFileSync(file));
    look(Buffer.concat(this.#new.get(start[0]) ?? []));
    return out;
  }

  save() {
    for (const [first, rows] of this.#new) {
      const fd = openSync(this.#file(first), 'a');
      writeSync(fd, Buffer.concat(rows));
      closeSync(fd);
      this.#last.set(first, rows.at(-1).readUInt32LE(this.width));
    }
    this.#new.clear();
  }

  /** Forget everything from blocks above `height`. */
  cut(height) {
    for (const [first, rows] of this.#new) {
      const kept = rows.filter((r) => r.readUInt32LE(this.width) <= height);
      if (kept.length) this.#new.set(first, kept);
      else this.#new.delete(first);
    }
    for (const name of readdirSync(this.folder)) {
      const first = parseInt(name, 16);
      if (this.#last.get(first) <= height) continue;
      const fd = openSync(join(this.folder, name), 'r+');
      const whole = Math.floor(fstatSync(fd).size / this.row);
      const last = Buffer.alloc(4);
      let keep = whole;
      this.#last.set(first, -1);
      while (keep) {
        readSync(fd, last, 0, 4, keep * this.row - 4);
        if (last.readUInt32LE() <= height) {
          this.#last.set(first, last.readUInt32LE());
          break;
        }
        keep--;
      }
      ftruncateSync(fd, keep * this.row);
      closeSync(fd);
    }
  }
}
