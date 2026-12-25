#!/usr/bin/env node
/**
 * dmp-book: the ÐMP order book, from your own Dogecoin Core. No account, no server, no key, nothing to install but Node.
 *
 *   node dmp-book.mjs                       read the chain, then serve the book on http://127.0.0.1:8210
 *   node dmp-book.mjs compare <address>     compare this book with another index's
 *   node dmp-book.mjs help
 */
import { existsSync, readFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { Book } from './book.mjs';
import { Core, defaultFolder, readConf } from './core.mjs';
import { NETWORKS } from './rules.mjs';

const HELP = `dmp-book: every ÐMP listing on Dogecoin, read by your own Dogecoin Core.

  node dmp-book.mjs                      read the chain and serve the book
  node dmp-book.mjs compare <address>    compare with another index, for example
                                         node dmp-book.mjs compare https://dogex.command.dog/api/dmp

  --core <folder>    the folder Dogecoin Core keeps its data in, if it is not the usual one
  --keep <folder>    where this program keeps its own notes (default: .dmp-book in your home folder)
  --port <number>    where to serve the book (default 8210)
  --share            let other computers on your network read it too
  --ask <address>    ask this index for a coin's full name when Core cannot find it yet. Its answer is checked.
  --chain test       use the test chain (or regtest)

It needs Dogecoin Core running with txindex=1. It only reads. It never asks for a key and cannot send a payment.`;

// ---------- settings ----------

function settings(argv) {
  const out = { words: [], port: 8210, chain: 'main' };
  for (let i = 0; i < argv.length; i++) {
    const name = /^--([a-z]+)$/.exec(argv[i])?.[1];
    if (!name) out.words.push(argv[i]);
    else if (name === 'share' || name === 'help') out[name] = true;
    else if (['core', 'keep', 'port', 'ask', 'chain'].includes(name) && argv[i + 1]) out[name] = argv[++i];
    else throw new Error(`I do not know "${argv[i]}". Try: node dmp-book.mjs help`);
  }
  if (!NETWORKS[out.chain]) throw new Error('--chain is main, test or regtest');
  return out;
}

/** Core on this computer. The login is its own cookie file, or the one in dogecoin.conf. It is never printed or kept. */
function openCore(folder, net) {
  if (!existsSync(folder)) throw new Error(`There is no Dogecoin folder at ${folder}. Say where it is with --core <folder>`);
  const conf = readConf(folder);
  const data = join(folder, net.folder);
  const login = () => {
    if (conf.rpcpassword) return `${conf.rpcuser ?? ''}:${conf.rpcpassword}`;
    try {
      return readFileSync(join(data, '.cookie'), 'utf8').trim();
    } catch {
      throw new Error('Dogecoin Core is not running, or was started without server=1 (add that line to dogecoin.conf for Dogecoin-Qt)');
    }
  };
  return new Core({ url: `http://127.0.0.1:${conf.rpcport ?? net.port}/`, login, folder: data });
}

/** Another index's word for which coin an ask sells. Only a hint: the seller's signature has to fit it. */
const askElsewhere = (base) => async (carrier) => {
  const res = await fetch(`${base.replace(/\/$/, '')}/listing/${carrier}`, { signal: AbortSignal.timeout(10_000) });
  return res.ok ? (await res.json()).order?.utxo?.split(':')[0] : null;
};

// ---------- serving ----------

const whole = (v, otherwise, most) => (/^\d{1,9}$/.test(v ?? '') ? Math.min(Number(v), most) : otherwise);
const SORTS = {
  price_asc: (a, b) => a.net - b.net,
  price_desc: (a, b) => b.net - a.net,
  newest: (a, b) => b.entered.height - a.entered.height || b.index - a.index,
  oldest: (a, b) => a.entered.height - b.entered.height || a.index - b.index,
};

/** The answer to one question: [status, body]. The paths and fields are those of ../implementation-guide.md §11. */
export async function answer(book, path, q, state = {}) {
  const height = book.height;
  const [what, id] = path.replace(/^\/api\/dmp\/?/, '').split('/').map(decodeURIComponent);
  if (!what) {
    return [200, {
      protocol: 'ÐMP 1.0', program: 'dmp-book', profiles: ['wallet-read'], base: '/api/dmp', height, tip: state.tip ?? height, ready: Boolean(state.ready),
      chain: book.net.chain, binary_orders_active: height + 1 >= book.net.orders,
      read: {
        listings: 'GET /api/dmp/listings?status=active&seller=&min_price_koinu=&max_price_koinu=&sort=price_asc|price_desc|newest|oldest&include=order&offset=&limit=',
        listing: 'GET /api/dmp/listing/{inscription_id or carrier txid}',
        activity: 'GET /api/dmp/activity?from_block=&to_block=&limit=',
        sales_for_inscription: 'GET /api/dmp/sales/{inscription_id}',
        bids: 'GET /api/dmp/bids/{inscription_id}',
        binary_status: 'GET /api/dmp/binary/status',
        digest: 'GET /api/dmp/digest',
        notes: 'GET /api/dmp/notes?kind=refused|lost|inscribed|unchecked',
      },
      not_here: 'orders written as inscriptions, auctions, collections, bids that pay a collection royalty, pictures',
      trust: 'This program finds orders; it cannot change one. Check every order yourself before you sign (NO-INDEXER.md §3).',
    }];
  }
  if (what === 'binary' && id === 'status') return [200, { active: height + 1 >= book.net.orders, activation: book.net.orders, height }];
  if (what === 'digest') return [200, { ...book.sealed, covers: 'binary asks only', ready: Boolean(state.ready) }];
  if (what === 'notes') {
    const rows = book.notes.filter((n) => !q.get('kind') || n.kind === q.get('kind')).reverse();
    return [200, { notes: rows.slice(0, whole(q.get('limit'), 100, 1000)), total: rows.length }];
  }
  if (what === 'listing' && id) {
    const all = book.listings();
    const a = all.find((r) => r.dog === id) ?? book.asks.find((r) => r.id === id && r.entered);
    return a?.dog ? [200, book.row(a)] : [404, { error: 'no such listing' }];
  }
  if (what === 'listings') {
    const status = q.get('status');
    const [min, max] = ['min_price_koinu', 'max_price_koinu'].map((k) => q.get(k));
    if ([min, max].some((v) => v && !/^\d{1,18}$/.test(v))) return [400, { error: 'price must be whole koinu' }];
    if (q.get('sort') && !SORTS[q.get('sort')]) return [400, { error: 'sort must be price_asc, price_desc, newest or oldest' }];
    if (q.get('collection_id')) return [400, { error: 'this program does not know collections' }];
    let rows = book.listings().filter((a) => a.dog);
    if (status) rows = rows.filter((a) => (status === 'active' ? 'listed' : status) === book.status(a));
    if (min) rows = rows.filter((a) => a.net >= Number(min));
    if (max) rows = rows.filter((a) => a.net <= Number(max));
    rows.sort(SORTS[q.get('sort') || 'newest']);
    let out = rows;
    if (q.get('seller')) out = rows.filter((a) => book.row(a, false).seller === q.get('seller'));
    const from = whole(q.get('offset'), 0, 1e9);
    const order = (q.get('include') ?? '').split(',').includes('order');
    return [200, { listings: out.slice(from, from + whole(q.get('limit'), 100, 500)).map((a) => book.row(a, order)), total: out.length }];
  }
  if (what === 'bids' && id) {
    const rows = await Promise.all(book.bids.filter((b) => b.dog === id && b.ended?.kind !== 'void').map((b) => book.bidRow(b)));
    rows.sort((a, b) => b.live - a.live || b.price_koinu - a.price_koinu);
    return [200, { inscriptionId: id, bids: rows }];
  }
  const sale = (s) => ({
    type: 'settle', block_height: s.height, timestamp: s.time, inscription_id: s.dog, list_id: s.id, seller: s.seller, buyer: s.buyer,
    price: s.price, price_koinu: s.price, settlement_txid: s.txid, version: '2',
  });
  if (what === 'sales' && id) return [200, { inscription_id: id, sales: book.allSales().filter((s) => s.dog === id).reverse().map(sale) }];
  if (what === 'activity') {
    const from = whole(q.get('from_block'), 0, 1e9);
    let to = Math.min(whole(q.get('to_block'), height, 1e9), height);
    const limit = Math.max(1, whole(q.get('limit'), 500, 2000));
    const listed = book.listings().filter((a) => a.dog).map((a) => {
      const r = book.row(a, false);
      return {
        type: 'list', block_height: r.block_height, timestamp: r.timestamp, tx_index: a.index, inscription_id: a.dog, list_id: a.id, seller: r.seller,
        price: r.price_koinu, price_koinu: r.price_koinu, listing_type: null, version: '2', status: r.status, fillable: r.fillable,
      };
    });
    let events = [...listed, ...book.allSales().filter((s) => s.dog).map(sale)]
      .filter((e) => e.block_height >= from && e.block_height <= to)
      .sort((a, b) => a.block_height - b.block_height || (a.type < b.type ? -1 : a.type > b.type ? 1 : 0));
    // A page ends on a whole block, so asking again from the next one never skips or repeats anything.
    const more = events.length > limit;
    if (more) {
      const cut = events[limit].block_height;
      to = events[0].block_height < cut ? cut - 1 : cut;
      events = events.filter((e) => e.block_height <= to);
    }
    const truncated = more && to < height;
    return [200, { from_block: from, to_block: to, tip: height, events, truncated, ...(truncated && { next_from_block: to + 1 }) }];
  }
  return [404, { error: 'not here. Start at /api/dmp' }];
}

const PAGE = `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>ÐMP order book</title>
<style>:root{color-scheme:light dark}body{font:16px/1.5 system-ui,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem}table{border-collapse:collapse;width:100%}
th,td{text-align:left;padding:.5rem .75rem .5rem 0;border-bottom:1px solid #8884}td:last-child,th:last-child{text-align:right;font-variant-numeric:tabular-nums}
code{font-size:.85em}p{color:light-dark(#555,#aaa)}button{font:inherit;padding:.4rem .8rem}</style>
<h1>ÐMP order book</h1><p id="s" role="status">Reading…</p><table hidden><thead><tr><th>Inscription<th>Seller<th>Block<th>Price</tr><tbody></tbody></table>
<p><button hidden>Show more</button></p><script>
const $=(s)=>document.querySelector(s);let from=0;
const short=(s)=>s.length>20?s.slice(0,10)+'…'+s.slice(-8):s;
const doge=(k)=>(Number(k)/1e8).toLocaleString(undefined,{maximumFractionDigits:3})+' Ð';
async function more(){const a=await(await fetch('/api/dmp')).json();
const r=await(await fetch('/api/dmp/listings?status=active&sort=newest&limit=100&offset='+from)).json();
$('#s').textContent=(a.ready?'Read from your own Dogecoin Core. Block '+a.height.toLocaleString():'Still reading: block '+a.height.toLocaleString()+' of '+a.tip.toLocaleString())+'. '+r.total.toLocaleString()+(r.total===1?' dog for sale.':' dogs for sale.');
for(const l of r.listings){const tr=document.createElement('tr');for(const [v,t] of [[short(l.listed_inscription_id),l.listed_inscription_id],[short(l.seller),l.seller],[l.block_height.toLocaleString()],[doge(l.price_koinu)]]){const td=document.createElement('td');td.textContent=v;if(t)td.title=t;tr.append(td)}$('tbody').append(tr)}
from+=r.listings.length;$('table').hidden=!from;$('button').hidden=from>=r.total}
$('button').onclick=more;more().catch(()=>{$('#s').textContent='The order book program stopped. Start it again, then reload this page.'});</script></html>`;

export function serve(book, state, { port, share }) {
  const server = createServer(async (req, res) => {
    const send = (code, type, body) => {
      res.writeHead(code, { 'content-type': type, 'access-control-allow-origin': '*', 'x-content-type-options': 'nosniff', 'cache-control': 'no-store' });
      res.end(req.method === 'HEAD' ? undefined : body);
    };
    try {
      const url = new URL(req.url, 'http://book');
      if (req.method !== 'GET' && req.method !== 'HEAD') return send(405, 'application/json', '{"error":"this program only answers questions"}');
      if (url.pathname === '/') return send(200, 'text/html; charset=utf-8', PAGE);
      if (!/^\/api\/dmp(\/|$)/.test(url.pathname)) return send(404, 'application/json', '{"error":"not here. Start at /api/dmp"}');
      const [code, body] = await answer(book, url.pathname, url.searchParams, state);
      send(code, 'application/json; charset=utf-8', JSON.stringify(body));
    } catch (e) {
      send(e instanceof URIError || e.code === 'ERR_INVALID_URL' ? 400 : 503, 'application/json', JSON.stringify({ error: e.message }));
    }
  });
  return new Promise((done, fail) => server.once('error', fail).listen(port, share ? '0.0.0.0' : '127.0.0.1', () => done(server)));
}

// ---------- comparing with another index ----------

/**
 * Where two books disagree. `theirs` are their open rows, `at` the block they had read. An order that arrived or ended
 * after the lower of the two blocks is left out: that is only one of us being ahead.
 */
export function compareBooks(book, theirs, at) {
  const upTo = Math.min(book.height, at);
  const ours = new Map(book.asks.map((a) => [a.id, a]));
  const open = new Set(book.asks.filter((a) => a.dog && a.entered?.height <= upTo && (!a.ended || a.ended.height > upTo)).map((a) => a.id));
  const notes = new Map(book.notes.map((n) => [n.id, n]));
  const out = { block: upTo, same: 0, different: [], onlyTheirs: [], onlyOurs: [] };
  const seen = new Set();
  for (const t of theirs) {
    const id = t.list_inscription_id;
    if (!/^[0-9a-f]{64}$/.test(id) || t.block_height > upTo) continue; // an inscribed order, or a newer one
    seen.add(id);
    const a = ours.get(id);
    if (!open.has(id)) {
      const why = !a ? (notes.get(id)?.why ?? 'this program never saw it')
        : !a.entered ? `ours is ${a.ended ? a.ended.why ?? a.ended.kind : `timed for block ${a.locktime}`}`
        : a.ended?.kind === 'replaced' ? `ours was replaced by ${a.ended.by}`
        : a.ended ? `ours ${a.ended.why ?? a.ended.kind} in block ${a.ended.height}`
        : 'its dog could not be traced';
      out.onlyTheirs.push({ id, dog: t.listed_inscription_id, why });
      continue;
    }
    const r = book.row(a);
    const fields = [
      ['inscription', r.listed_inscription_id, t.listed_inscription_id, r.maybe_older_inscription ? ' (we could not look back far enough to be sure ours is the oldest)' : ''],
      ['seller', r.seller, t.seller],
      ['price', r.price_koinu, t.price_koinu],
      ...(t.order ? [['coin', r.order.utxo, t.order.utxo], ['signature', r.order.sig, t.order.sig]] : []),
    ].filter(([, x, y]) => x !== y);
    if (fields.length) out.different.push({ id, fields });
    else out.same++;
  }
  // Another index may show one row per dog, so ours only counts when it is that dog's newest.
  for (const a of book.listings()) if (open.has(a.id) && !seen.has(a.id)) out.onlyOurs.push({ id: a.id, dog: a.dog, block: a.entered.height });
  return out;
}

async function compare(book, base) {
  const get = async (path) => {
    const res = await fetch(`${base.replace(/\/$/, '')}${path}`, { signal: AbortSignal.timeout(30_000) });
    if (!res.ok) throw new Error(`${base} answered ${res.status}`);
    return res.json();
  };
  const { height } = await get('');
  const rows = [];
  for (;;) {
    const page = await get(`/listings?status=active&include=order&sort=oldest&limit=200&offset=${rows.length}`);
    rows.push(...page.listings);
    if (!page.listings.length || rows.length >= page.total) break;
    await new Promise((done) => setTimeout(done, 250)); // somebody else pays for that server
  }
  const r = compareBooks(book, rows, height);
  console.log(`At block ${r.block}: ${r.same} orders are the same in both books.`);
  for (const d of r.different) console.log(`DIFFERENT  ${d.id}\n${d.fields.map(([k, a, b, why = '']) => `           ${k}: ours ${a}, theirs ${b}${why}`).join('\n')}`);
  for (const d of r.onlyTheirs) console.log(`ONLY THEIRS  ${d.id}  (${d.why})`);
  for (const d of r.onlyOurs) console.log(`ONLY OURS  ${d.id}  dog ${d.dog}, block ${d.block}`);
  const odd = r.different.length + r.onlyTheirs.length + r.onlyOurs.length;
  console.log(odd ? `\n${odd} do not match. One of the two programs is wrong, and that is worth finding out: github.com/jonheaven/dmp/issues` : '\nThe two books agree.');
  return odd;
}

// ---------- running ----------

async function main() {
  const set = settings(process.argv.slice(2));
  if (set.help || set.words[0] === 'help') return console.log(HELP);
  if (set.words[0] && set.words[0] !== 'compare') throw new Error(`I do not know "${set.words[0]}". Try: node dmp-book.mjs help`);
  if (set.words[0] === 'compare' && !/^https?:\/\//.test(set.words[1] ?? '')) throw new Error('Compare with what? Give the address of an index.');
  const net = NETWORKS[set.chain];
  const core = openCore(set.core ?? defaultFolder(), net);
  const tip = await core.tip();
  if (tip.chain !== set.chain) throw new Error(`Dogecoin Core is on the "${tip.chain}" chain, not "${set.chain}"`);
  if (tip.pruned) throw new Error('This Dogecoin Core has thrown old blocks away (prune). It needs all of them.');
  const folder = set.keep ?? join(homedir(), '.dmp-book', set.chain);
  const book = new Book({ core, net, folder, elsewhere: set.ask ? askElsewhere(set.ask) : null });
  core.index.keep(join(folder, 'tables.json'));
  const first = await core.block(await core.hashAt(1));
  await core.tx(first.txs[0].hash).catch((e) => {
    throw e.code === -5 ? new Error('Dogecoin Core needs its list of old transactions. Add txindex=1 to dogecoin.conf and start it once with -reindex.') : e;
  });
  const state = { ready: false, tip: tip.height };
  const tell = (h, t) => {
    state.tip = t;
    console.log(`read to block ${h} of ${t}, ${book.asks.length} asks and ${book.bids.length} bids so far`);
  };
  if (set.words[0] === 'compare') {
    while (!(await book.follow(tell)));
    process.exitCode = (await compare(book, set.words[1])) ? 1 : 0;
    return;
  }
  const server = await serve(book, state, { port: Number(set.port), share: set.share });
  console.log(`The order book is at http://127.0.0.1:${set.port}`);
  let stop = false;
  for (const sign of ['SIGINT', 'SIGTERM']) process.once(sign, () => {
    stop = true;
    server.close();
    server.closeAllConnections();
    process.exit(0); // what is on disk is a whole book from a little earlier: nothing to repair
  });
  while (!stop) {
    try {
      const there = await book.follow(tell);
      if (there && !state.ready) console.log(`Up to date at block ${book.height}: ${book.asks.filter((a) => a.entered && !a.ended).length} dogs for sale.`);
      state.ready = there;
      state.tip = book.height;
      if (!there) continue;
    } catch (e) {
      state.ready = false;
      console.error(e.message);
    }
    await new Promise((done) => setTimeout(done, 10_000));
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((e) => {
    console.error(e.message);
    process.exitCode = 1;
  });
}
