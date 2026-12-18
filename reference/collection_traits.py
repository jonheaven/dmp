#!/usr/bin/env python3
"""Reference checker for ÐMP collection traits (collection-traits.md, draft registry revision 1.3).

  collection_traits.py check vectors/collection_traits_vectors.json   # recompute and compare
  collection_traits.py gen vectors/collection_traits_vectors.json     # regenerate the vectors
  collection_traits.py root table.json                                # traits_root of a table
  collection_traits.py chunk table.json out_dir                       # write text chunks for a table

table.json is {"<inscription id>": {"<key>": "<value>", ...}, ...}.

Written from the spec. Pure functions, standard library only: chain facts (chunk completion
heights, positions, tiers, member sets) are inputs. It never touches the network and signs nothing.
Update acceptance is collection-registry.md §7 and lives in reference/collection_registry.py.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

CANONICAL_ID = re.compile(r"[0-9a-f]{64}i(0|[1-9][0-9]*)")
ROOT_RE = re.compile(r"[0-9a-f]{64}")
COUNT_RE = re.compile(r"[1-9][0-9]*")

MAX_CHUNK_BYTES = 32_768
MAX_CHUNKS = 256
MAX_ROWS = 100_000
MAX_KEYS = 64
MAX_KEY_BYTES = 64
MAX_VALUE_BYTES = 128
CHUNK_WINDOW = 1_440
HEADER = "#traits"

Table = Dict[str, Dict[str, str]]
Row = Tuple[str, Dict[str, str]]


class TraitsChunkError(ValueError):
    """A malformed trait chunk (§3). The reason string is informative: consensus only needs
    malformed or not."""


def is_canonical_id(s: Any) -> bool:
    # fullmatch, not match + `$`: Python's `$` also matches before a trailing newline.
    return isinstance(s, str) and CANONICAL_ID.fullmatch(s) is not None


def forbidden(cp: int) -> bool:
    """§2: code points never allowed in a key or value."""
    return (cp <= 0x1F or 0x7F <= cp <= 0x9F or cp in (0x2028, 0x2029, 0xFEFF)
            or 0x202A <= cp <= 0x202E or 0x2066 <= cp <= 0x2069)


def text_ok(s: str) -> bool:
    return not any(forbidden(ord(c)) for c in s)

# ── chunks ────────────────────────────────────────────────────────────────────────────────────

def parse_traits_chunk(body: bytes) -> List[Row]:
    """§3. Returns every row (empty rows included) or raises TraitsChunkError."""
    if len(body) > MAX_CHUNK_BYTES:
        raise TraitsChunkError("too_big")
    try:
        text = body.decode("utf-8")  # strict: rejects overlong forms, surrogates, > U+10FFFF
    except UnicodeDecodeError:
        raise TraitsChunkError("utf8")
    if "\ufeff" in text:
        raise TraitsChunkError("forbidden_char")
    if text.endswith("\n"):
        text = text[:-1]
    lines = text.split("\n")  # 0x0A only; never splitlines()
    if any(line == "" for line in lines):
        raise TraitsChunkError("empty_line")
    head = lines[0].split("\t")  # 0x09 only, empty fields kept
    if head[0] != HEADER:
        raise TraitsChunkError("no_header")
    keys = head[1:]
    if not 1 <= len(keys) <= MAX_KEYS:
        raise TraitsChunkError("key_count")
    seen_keys = set()
    for k in keys:
        if not 1 <= len(k.encode("utf-8")) <= MAX_KEY_BYTES:
            raise TraitsChunkError("key_length")
        if not text_ok(k):
            raise TraitsChunkError("forbidden_char")
        if k in seen_keys:
            raise TraitsChunkError("duplicate_key")
        seen_keys.add(k)
    rows: List[Row] = []
    seen_ids = set()
    for line in lines[1:]:
        fields = line.split("\t")
        if len(fields) != 1 + len(keys):
            raise TraitsChunkError("field_count")
        pid = fields[0]
        if not is_canonical_id(pid):
            raise TraitsChunkError("bad_id")
        if pid in seen_ids:
            raise TraitsChunkError("duplicate_id")
        seen_ids.add(pid)
        pairs: Dict[str, str] = {}
        for k, v in zip(keys, fields[1:]):
            if len(v.encode("utf-8")) > MAX_VALUE_BYTES:
                raise TraitsChunkError("value_length")
            if not text_ok(v):
                raise TraitsChunkError("forbidden_char")
            if v:
                pairs[k] = v
        rows.append((pid, pairs))
    if not rows:
        raise TraitsChunkError("no_rows")
    return rows


def text_chunks(table: Table, keys: Optional[List[str]] = None,
                max_bytes: int = MAX_CHUNK_BYTES) -> List[bytes]:
    """Write a table as text chunks, rows sorted by id, one shared header. Every chunk is
    re-read with parse_traits_chunk before it is returned."""
    if keys is None:
        keys = sorted({k for p in table.values() for k in p}, key=lambda s: s.encode("utf-8"))
    if not 1 <= len(keys) <= MAX_KEYS:
        raise ValueError(f"need 1 to {MAX_KEYS} keys, got {len(keys)}")
    for pid, pairs in table.items():
        extra = set(pairs) - set(keys)
        if extra:
            raise ValueError(f"{pid}: keys not in header: {sorted(extra)}")
    header = ("\t".join([HEADER] + keys) + "\n").encode("utf-8")
    out: List[bytes] = []
    cur = bytearray(header)
    for pid in sorted(table, key=lambda s: s.encode("utf-8")):
        row = ("\t".join([pid] + [table[pid].get(k, "") for k in keys]) + "\n").encode("utf-8")
        if len(header) + len(row) > max_bytes:
            raise ValueError(f"{pid}: row does not fit in one chunk")
        if len(cur) + len(row) > max_bytes:
            out.append(bytes(cur))
            cur = bytearray(header)
        cur += row
    if len(cur) > len(header):
        out.append(bytes(cur))
    for c in out:
        parse_traits_chunk(c)
    return out

# ── table and root ────────────────────────────────────────────────────────────────────────────

def _b(s: str) -> bytes:
    return s.encode("utf-8")


def canonical_traits(table: Table) -> bytes:
    """§4. Ids with at least one pair, ascending by bytes; pairs ascending by key bytes."""
    lines = []
    for pid in sorted((i for i, p in table.items() if any(p.values())), key=_b):
        parts = [pid]
        for k in sorted((k for k, v in table[pid].items() if v), key=_b):
            parts += [k, table[pid][k]]
        lines.append("\t".join(parts))
    return "\n".join(lines).encode("utf-8")


def traits_root(table: Table) -> str:
    return hashlib.sha256(canonical_traits(table)).hexdigest()

# ── the traits object (§5) ────────────────────────────────────────────────────────────────────

def traits_object_errors(obj: Any) -> List[str]:
    if not isinstance(obj, dict):
        return ["not_object"]
    errs = []
    r = obj.get("traits_root")
    if not (isinstance(r, str) and ROOT_RE.fullmatch(r)):
        errs.append("traits_root")
    c = obj.get("traits_count")
    if not (isinstance(c, str) and COUNT_RE.fullmatch(c) and int(c) <= MAX_ROWS):
        errs.append("traits_count")
    ch = obj.get("traits_chunks")
    if not (isinstance(ch, list) and 1 <= len(ch) <= MAX_CHUNKS
            and all(is_canonical_id(x) for x in ch) and len(set(ch)) == len(ch)):
        errs.append("traits_chunks")
    return errs  # other keys are ignored (MUST-005)

# ── resolution (§6) ───────────────────────────────────────────────────────────────────────────

def resolve_table(obj: Any, H: int, chunks: Dict[str, Dict[str, Any]], at_height: int) -> Dict[str, Any]:
    """chunks: {chunk id: {"body_hex": str, "complete_height": int or None}}.
    H: block of the installing op. Evaluates the status at the end of block at_height."""
    if traits_object_errors(obj):
        return {"status": "invalid", "reason": "traits_malformed"}
    deadline = H + CHUNK_WINDOW
    done = []
    for cid in obj["traits_chunks"]:
        c = chunks.get(cid)
        h = c.get("complete_height") if c else None
        if h is not None and h <= min(at_height, deadline):
            done.append(c)
    if len(done) < len(obj["traits_chunks"]):
        if at_height > deadline:
            return {"status": "invalid", "reason": "traits_chunk_missing"}
        return {"status": "pending"}
    parsed: List[List[Row]] = []
    for c in done:
        try:
            parsed.append(parse_traits_chunk(bytes.fromhex(c["body_hex"])))
        except TraitsChunkError:
            return {"status": "invalid", "reason": "traits_chunk_invalid"}
    table: Table = {}
    rows = 0
    for chunk_rows in parsed:
        for pid, pairs in chunk_rows:
            if pid in table:
                return {"status": "invalid", "reason": "traits_duplicate"}
            table[pid] = pairs
            rows += 1
    if rows != int(obj["traits_count"]):
        return {"status": "invalid", "reason": "traits_count_mismatch"}
    if traits_root(table) != obj["traits_root"]:
        return {"status": "invalid", "reason": "traits_root_mismatch"}
    return {"status": "valid", "rows": rows,
            "pieces_with_traits": sum(1 for p in table.values() if p)}

# ── current and pending tables (§5.1) ─────────────────────────────────────────────────────────

def traits_state(events: List[Dict[str, Any]]) -> Dict[str, Optional[str]]:
    """events, in chain order, for one manifest:
      {"op": "install", "table": id}   root manifest `traits` or accepted update `patch.traits`
                                        (valid or malformed object)
      {"op": "remove"}                  accepted update with `patch.traits: null`
      {"op": "resolve", "table": id, "status": "valid" | "invalid"}
    A resolve for a table that is no longer pending (cancelled) changes nothing."""
    current: Optional[str] = None
    pending: Optional[str] = None
    for e in events:
        if e["op"] == "install":
            pending = e["table"]
        elif e["op"] == "remove":
            current = None
            pending = None
        elif e["op"] == "resolve" and e["table"] == pending:
            if e["status"] == "valid":
                current = pending
            pending = None
    return {"current": current, "pending": pending}

# ── which traits a piece shows (§7) ───────────────────────────────────────────────────────────

def piece_traits(piece: str, candidates: List[Dict[str, Any]]) -> Dict[str, Any]:
    """candidates: current tables of valid, unretired manifests, each
    {"manifest": id, "tier": "verified" | "community", "install_position": [height, tx, index],
     "members": [ids in force at this height], "table": {id: {key: value}}}.
    A row with no non-empty value counts as no row (the root does not see it)."""
    usable = [c for c in candidates
              if piece in c["members"] and any(c["table"].get(piece, {}).values())]
    if not usable:
        return {"source": None, "traits": {}}
    best = min(usable, key=lambda c: (0 if c["tier"] == "verified" else 1, c["install_position"]))
    return {"source": best["manifest"],
            "traits": {k: v for k, v in best["table"][piece].items() if v}}

# ── cost (informative, §8) ────────────────────────────────────────────────────────────────────

def estimate_cost(body_sizes: List[int], fee_rate_koinu_per_kb: int = 1_000_000) -> Dict[str, int]:
    """Same estimator as collection_registry.estimate_cost."""
    txs = 0
    fee = 0
    for b in body_sizes:
        n = -(-b // 1450) + 1
        txs += n
        fee += -(-((b + 330 * n) * fee_rate_koinu_per_kb) // 1000)
        fee += 1_000_000 + 100_000  # soft-dust fee and postage on the final reveal
    return {"inscriptions": len(body_sizes), "transactions": txs, "koinu": fee}

# ── vectors ───────────────────────────────────────────────────────────────────────────────────

def fake_id(n: int, idx: int = 0) -> str:
    return hashlib.sha256(f"traits-piece-{n}".encode()).hexdigest() + f"i{idx}"


def chunk_id(n: int) -> str:
    return hashlib.sha256(f"traits-chunk-{n}".encode()).hexdigest() + "i0"


def _hex(s: Any) -> str:
    return (s if isinstance(s, bytes) else s.encode("utf-8")).hex()


def _parse_result(body: bytes) -> Dict[str, Any]:
    try:
        rows = parse_traits_chunk(body)
        return {"ok": True, "rows": len(rows), "pieces_with_traits": sum(1 for _, p in rows if p)}
    except TraitsChunkError as e:
        return {"ok": False, "reason": str(e)}


def _exact_size_body() -> bytes:
    """A chunk of exactly 32,768 bytes: header (10 bytes) + 170 rows of 66-byte ids and
    124/125-byte values (170 × 68 + 21,198 = 32,758)."""
    parts = [HEADER + "\tK\n"]
    for n in range(170):
        parts.append(fake_id(10_000 + n) + "\t" + "v" * (125 if n < 118 else 124) + "\n")
    body = "".join(parts).encode()
    assert len(body) == MAX_CHUNK_BYTES, len(body)
    return body


def gen() -> Dict[str, Any]:
    p = [fake_id(n) for n in range(8)]

    # root ------------------------------------------------------------------------------------
    example = {p[0]: {"Head": "Wizard", "Fur": "Gold"},
               p[1]: {"Fur": "Black", "Eyes": "Laser"},
               p[2]: {}}
    order = {"b" * 64 + "i9": {"Zebra": "1", "apple": "2", "\u00c4ther": "\U0001f415"},
             "b" * 64 + "i10": {"Hat": "Top"},
             "a" * 64 + "i0": {"Hat": ""}}
    root_cases = [
        {"name": "example: empty rows and empty values are left out", "table": example},
        {"name": "byte order: i10 before i9, upper case before lower, ASCII before non-ASCII",
         "table": order},
        {"name": "only empty rows: root of the empty string", "table": {p[3]: {}}},
    ]
    for rc in root_cases:
        rc["canonical_traits"] = canonical_traits(rc["table"]).decode("utf-8")
        rc["traits_root"] = traits_root(rc["table"])

    # chunk parse -----------------------------------------------------------------------------
    a, b = p[0], p[1]
    exact = _exact_size_body()
    over = exact.replace(b"v" * 124 + b"\n", b"v" * 125 + b"\n", 1)
    member_chunk = (a + "\n" + b + "\n").encode()
    texts: List[Tuple[str, Any]] = [
        ("basic, trailing LF", f"#traits\tHead\tFur\n{a}\tWizard\tGold\n{b}\t\tBlack\n"),
        ("no trailing LF", f"#traits\tHead\n{a}\tWizard"),
        ("all-empty row is allowed", f"#traits\tHead\tFur\n{a}\t\t\n"),
        ("non-ASCII key and value", f"#traits\t\u00c4ther\n{a}\t\U0001f415 doge\n"),
        ("value of exactly 128 bytes", f"#traits\tK\n{a}\t{'x' * 128}\n"),
        ("key of exactly 64 bytes", f"#traits\t{'k' * 64}\n{a}\tv\n"),
        ("64 keys", "#traits\t" + "\t".join(f"k{i}" for i in range(64)) + f"\n{a}" + "\tv" * 64 + "\n"),
        ("body of exactly 32,768 bytes", exact),
        ("body of 32,769 bytes", over),
        ("CRLF line endings", f"#traits\tHead\r\n{a}\tWizard\r\n"),
        ("two trailing LFs", f"#traits\tHead\n{a}\tWizard\n\n"),
        ("empty line in the middle", f"#traits\tHead\n{a}\tWizard\n\n{b}\tElf\n"),
        ("empty body", b""),
        ("no header", f"{a}\tWizard\n"),
        ("header with a capital", f"#Traits\tHead\n{a}\tWizard\n"),
        ("header with no keys", f"#traits\n{a}\n"),
        ("header only, no rows", "#traits\tHead\n"),
        ("65 keys", "#traits\t" + "\t".join(f"k{i}" for i in range(65)) + f"\n{a}" + "\tv" * 65 + "\n"),
        ("empty key", f"#traits\tHead\t\n{a}\tWizard\t\n"),
        ("key of 65 bytes", f"#traits\t{'k' * 65}\n{a}\tv\n"),
        ("duplicate key", f"#traits\tHead\tHead\n{a}\tWizard\tElf\n"),
        ("row missing its last field (trailing TAB dropped)", f"#traits\tHead\tFur\n{a}\tWizard\n"),
        ("row with an extra field", f"#traits\tHead\n{a}\tWizard\tGold\n"),
        ("upper-case id", f"#traits\tHead\n{a.upper().replace('I', 'i')}\tWizard\n"),
        ("id with a leading-zero index", f"#traits\tHead\n{a[:-1]}01\tWizard\n"),
        ("id twice in one chunk", f"#traits\tHead\n{a}\tWizard\n{a}\tElf\n"),
        ("value of 129 bytes", f"#traits\tK\n{a}\t{'x' * 129}\n"),
        ("vertical tab in a value (splitlines would split here)", f"#traits\tK\n{a}\tx\u000by\n"),
        ("NEL U+0085 in a value", f"#traits\tK\n{a}\tx\u0085y\n"),
        ("line separator U+2028 in a value", f"#traits\tK\n{a}\tx\u2028y\n"),
        ("bidi override U+202E in a value", f"#traits\tK\n{a}\t\u202eWizard\n"),
        ("bidi isolate U+2066 in a key", f"#traits\t\u2066K\n{a}\tv\n"),
        ("DEL in a key", f"#traits\tK\u007f\n{a}\tv\n"),
        ("BOM at the start", f"\ufeff#traits\tK\n{a}\tv\n"),
        ("U+FEFF inside a value", f"#traits\tK\n{a}\tx\ufeffy\n"),
        ("invalid UTF-8 byte", f"#traits\tK\n{a}\t".encode() + b"\xff\n"),
        ("overlong UTF-8 for '/'", f"#traits\tK\n{a}\t".encode() + b"\xc0\xaf\n"),
        ("UTF-8-encoded surrogate", f"#traits\tK\n{a}\t".encode() + b"\xed\xa0\x80\n"),
        ("a member chunk is not a trait chunk", member_chunk),
    ]
    chunk_cases = []
    for name, body in texts:
        raw = body if isinstance(body, bytes) else body.encode("utf-8")
        chunk_cases.append({"name": name, "body_hex": raw.hex(), "expect": _parse_result(raw)})

    # traits object ---------------------------------------------------------------------------
    good_obj = {"traits_root": "0" * 64, "traits_count": "3", "traits_chunks": [chunk_id(1), chunk_id(2)]}
    object_cases = [
        {"name": "valid", "traits": good_obj},
        {"name": "unknown key ignored", "traits": {**good_obj, "note": "hi"}},
        {"name": "upper-case root", "traits": {**good_obj, "traits_root": "A" * 64}},
        {"name": "count zero", "traits": {**good_obj, "traits_count": "0"}},
        {"name": "count with a leading zero", "traits": {**good_obj, "traits_count": "03"}},
        {"name": "count over 100,000", "traits": {**good_obj, "traits_count": "100001"}},
        {"name": "count as a number", "traits": {**good_obj, "traits_count": 3}},
        {"name": "no chunks", "traits": {**good_obj, "traits_chunks": []}},
        {"name": "duplicate chunk", "traits": {**good_obj, "traits_chunks": [chunk_id(1), chunk_id(1)]}},
        {"name": "257 chunks", "traits": {**good_obj, "traits_chunks": [chunk_id(n) for n in range(257)]}},
        {"name": "non-canonical chunk id", "traits": {**good_obj, "traits_chunks": [chunk_id(1) + "\n"]}},
        {"name": "null", "traits": None},
    ]
    for oc in object_cases:
        oc["expect_errors"] = traits_object_errors(oc["traits"])

    # resolution ------------------------------------------------------------------------------
    H = 6_600_000
    table = {p[0]: {"Head": "Wizard", "Fur": "Gold"},
             p[1]: {"Fur": "Black", "Eyes": "Laser"},
             p[2]: {"Head": "Wizard"},
             p[3]: {"Eyes": "Laser"},
             p[4]: {"Head": "Crown", "Fur": "Gold", "Eyes": "Laser"}}
    first = {k: table[k] for k in (p[0], p[1], p[2])}
    second = {k: table[k] for k in (p[3], p[4])}
    c1 = text_chunks(first, ["Head", "Fur", "Eyes"])[0]
    c2 = text_chunks(second, ["Eyes", "Head", "Fur"])[0]  # different header order on purpose
    one = text_chunks(table)[0]
    with_empty = text_chunks({**table, p[5]: {}}, ["Head", "Fur", "Eyes"])[0]
    dup = text_chunks({p[4]: {"Head": "Crown"}, p[5]: {"Head": "Elf"}})[0]
    bad = b"#traits\tHead\n" + p[6].encode() + b"\tWizard\r\n"
    root = traits_root(table)
    obj = {"traits_root": root, "traits_count": "5", "traits_chunks": [chunk_id(1), chunk_id(2)]}

    def ch(body: bytes, h: Optional[int]) -> Dict[str, Any]:
        return {"body_hex": body.hex(), "complete_height": h}

    both = {chunk_id(1): ch(c1, H + 3), chunk_id(2): ch(c2, H + 7)}
    res_cases = [
        {"name": "both chunks complete", "traits": obj, "chunks": both, "at_height": H + 10},
        {"name": "one chunk still missing, inside the window", "traits": obj,
         "chunks": {chunk_id(1): ch(c1, H + 3), chunk_id(2): ch(c2, None)}, "at_height": H + 10},
        {"name": "evaluated before the second chunk's block", "traits": obj, "chunks": both,
         "at_height": H + 5},
        {"name": "one chunk missing after the window", "traits": obj,
         "chunks": {chunk_id(1): ch(c1, H + 3), chunk_id(2): ch(c2, None)}, "at_height": H + 1441},
        {"name": "last chunk completes in block H + 1440", "traits": obj,
         "chunks": {chunk_id(1): ch(c1, H + 3), chunk_id(2): ch(c2, H + 1440)}, "at_height": H + 1441},
        {"name": "last chunk completes in block H + 1441", "traits": obj,
         "chunks": {chunk_id(1): ch(c1, H + 3), chunk_id(2): ch(c2, H + 1441)}, "at_height": H + 1500},
        {"name": "chunks inscribed before the installing op (reuse)", "traits": obj,
         "chunks": {chunk_id(1): ch(c1, H - 5000), chunk_id(2): ch(c2, H - 4000)}, "at_height": H},
        {"name": "same table in one chunk: same root", "traits": {**obj, "traits_chunks": [chunk_id(3)]},
         "chunks": {chunk_id(3): ch(one, H + 1)}, "at_height": H + 1},
        {"name": "an all-empty row counts but leaves the root alone",
         "traits": {**obj, "traits_count": "6", "traits_chunks": [chunk_id(4)]},
         "chunks": {chunk_id(4): ch(with_empty, H + 1)}, "at_height": H + 1},
        {"name": "rows for non-members are allowed (no membership input exists)",
         "traits": obj, "chunks": both, "at_height": H + 10},
        {"name": "malformed chunk (CR)", "traits": {**obj, "traits_chunks": [chunk_id(1), chunk_id(5)]},
         "chunks": {chunk_id(1): ch(c1, H + 1), chunk_id(5): ch(bad, H + 1)}, "at_height": H + 1},
        {"name": "same id in two chunks", "traits": {**obj, "traits_chunks": [chunk_id(2), chunk_id(6)]},
         "chunks": {chunk_id(2): ch(c2, H + 1), chunk_id(6): ch(dup, H + 1)}, "at_height": H + 1},
        {"name": "count mismatch", "traits": {**obj, "traits_count": "6"}, "chunks": both,
         "at_height": H + 10},
        {"name": "root mismatch", "traits": {**obj, "traits_root": traits_root(first)}, "chunks": both,
         "at_height": H + 10},
        {"name": "malformed object is invalid at once", "traits": {**obj, "traits_count": "five"},
         "chunks": {}, "at_height": H},
    ]
    for rc in res_cases:
        rc["H"] = H
        rc["expect"] = resolve_table(rc["traits"], H, rc["chunks"], rc["at_height"])

    # current / pending -----------------------------------------------------------------------
    T = lambda n: f"table-{n}"  # noqa: E731
    state_cases = [
        {"name": "root manifest table resolves valid",
         "events": [{"op": "install", "table": T("A")}, {"op": "resolve", "table": T("A"), "status": "valid"}]},
        {"name": "invalid replacement keeps the current table",
         "events": [{"op": "install", "table": T("A")}, {"op": "resolve", "table": T("A"), "status": "valid"},
                    {"op": "install", "table": T("B")}, {"op": "resolve", "table": T("B"), "status": "invalid"}]},
        {"name": "a newer install cancels a pending one",
         "events": [{"op": "install", "table": T("A")}, {"op": "resolve", "table": T("A"), "status": "valid"},
                    {"op": "install", "table": T("B")}, {"op": "install", "table": T("C")},
                    {"op": "resolve", "table": T("B"), "status": "valid"}]},
        {"name": "... and then resolves",
         "events": [{"op": "install", "table": T("A")}, {"op": "resolve", "table": T("A"), "status": "valid"},
                    {"op": "install", "table": T("B")}, {"op": "install", "table": T("C")},
                    {"op": "resolve", "table": T("B"), "status": "valid"},
                    {"op": "resolve", "table": T("C"), "status": "valid"}]},
        {"name": "null removes current and pending at once",
         "events": [{"op": "install", "table": T("A")}, {"op": "resolve", "table": T("A"), "status": "valid"},
                    {"op": "install", "table": T("B")}, {"op": "remove"},
                    {"op": "resolve", "table": T("B"), "status": "valid"}]},
        {"name": "a malformed patch.traits still cancels the pending table",
         "events": [{"op": "install", "table": T("A")}, {"op": "resolve", "table": T("A"), "status": "valid"},
                    {"op": "install", "table": T("B")}, {"op": "install", "table": T("M")},
                    {"op": "resolve", "table": T("M"), "status": "invalid"},
                    {"op": "resolve", "table": T("B"), "status": "valid"}]},
    ]
    for sc in state_cases:
        sc["expect"] = traits_state(sc["events"])

    # display ---------------------------------------------------------------------------------
    x = p[0]

    def cand(m: str, tier: str, pos: List[int], members: List[str], tbl: Table) -> Dict[str, Any]:
        return {"manifest": m, "tier": tier, "install_position": pos, "members": members, "table": tbl}

    ver = cand("verified-late", "verified", [6_600_500, 2, 0], [x], {x: {"Head": "Wizard"}})
    com_early = cand("community-early", "community", [6_600_100, 1, 0], [x], {x: {"Head": "Elf"}})
    com_later = cand("community-later", "community", [6_600_200, 4, 0], [x], {x: {"Head": "Imp"}})
    com_rewrite = cand("community-rewritten", "community", [6_600_300, 0, 0], [x], {x: {"Head": "Ogre"}})
    display_cases = [
        {"name": "verified beats an earlier community table", "piece": x,
         "candidates": [com_early, ver]},
        {"name": "earliest installing op among community tables", "piece": x,
         "candidates": [com_later, com_early]},
        {"name": "a rewrite (later installing op) loses its place", "piece": x,
         "candidates": [com_rewrite, com_later]},
        {"name": "verified table without a row falls through", "piece": x,
         "candidates": [cand("verified-no-row", "verified", [6_600_000, 0, 0], [x], {p[1]: {"Head": "Wizard"}}),
                        com_later]},
        {"name": "an all-empty row counts as no row", "piece": x,
         "candidates": [cand("verified-empty-row", "verified", [6_600_000, 0, 0], [x], {x: {}}), com_later]},
        {"name": "row for a non-member is inert", "piece": x,
         "candidates": [cand("verified-not-member", "verified", [6_600_000, 0, 0], [p[1]], {x: {"Head": "Wizard"}}),
                        com_later]},
        {"name": "no candidate", "piece": x, "candidates": []},
    ]
    for dc in display_cases:
        dc["expect"] = piece_traits(dc["piece"], dc["candidates"])

    # cost ------------------------------------------------------------------------------------
    sizes = [32_760] * 42 + [24_080]
    cost = {"name": "10,000 pieces, 8 traits, ~140-byte rows", "chunk_body_bytes": sizes,
            "fee_rate_koinu_per_kb": 1_000_000, "expect": estimate_cost(sizes)}

    return {
        "spec": "collection-traits.md (draft registry revision 1.3)",
        "note": "Chunk-parse reasons are informative; consensus needs only ok / not ok.",
        "constants": {"max_chunk_bytes": MAX_CHUNK_BYTES, "max_chunks": MAX_CHUNKS, "max_rows": MAX_ROWS,
                      "max_keys": MAX_KEYS, "max_key_bytes": MAX_KEY_BYTES,
                      "max_value_bytes": MAX_VALUE_BYTES, "chunk_window": CHUNK_WINDOW,
                      "activation_height": None},
        "root": root_cases,
        "chunk_parse": chunk_cases,
        "object": object_cases,
        "resolution": res_cases,
        "state": state_cases,
        "display": display_cases,
        "cost": cost,
    }


def check(path: str) -> int:
    v = json.load(open(path, encoding="utf-8"))
    fails = 0

    def eq(name: str, got: Any, want: Any) -> None:
        nonlocal fails
        if got != want:
            fails += 1
            print(f"FAIL {name}: got {got!r} want {want!r}")

    for rc in v["root"]:
        eq(rc["name"], canonical_traits(rc["table"]).decode("utf-8"), rc["canonical_traits"])
        eq(rc["name"], traits_root(rc["table"]), rc["traits_root"])
    for cc in v["chunk_parse"]:
        eq(cc["name"], _parse_result(bytes.fromhex(cc["body_hex"])), cc["expect"])
    for oc in v["object"]:
        eq(oc["name"], traits_object_errors(oc["traits"]), oc["expect_errors"])
    for rc in v["resolution"]:
        eq(rc["name"], resolve_table(rc["traits"], rc["H"], rc["chunks"], rc["at_height"]), rc["expect"])
    for sc in v["state"]:
        eq(sc["name"], traits_state(sc["events"]), sc["expect"])
    for dc in v["display"]:
        eq(dc["name"], piece_traits(dc["piece"], dc["candidates"]), dc["expect"])
    c = v["cost"]
    eq("cost", estimate_cost(c["chunk_body_bytes"], c["fee_rate_koinu_per_kb"]), c["expect"])
    total = sum(len(v[k]) for k in ("root", "chunk_parse", "object", "resolution", "state", "display")) + 1
    print(f"{total - fails}/{total} vectors ok" if not fails else f"{fails} failures")
    return 1 if fails else 0


def main(argv: List[str]) -> int:
    if len(argv) >= 3 and argv[1] == "gen":
        with open(argv[2], "w", encoding="utf-8", newline="\n") as f:
            json.dump(gen(), f, indent=1, ensure_ascii=True)
            f.write("\n")
        return 0
    if len(argv) >= 3 and argv[1] == "check":
        return check(argv[2])
    if len(argv) >= 3 and argv[1] == "root":
        print(traits_root(json.load(open(argv[2], encoding="utf-8"))))
        return 0
    if len(argv) >= 4 and argv[1] == "chunk":
        table = json.load(open(argv[2], encoding="utf-8"))
        os.makedirs(argv[3], exist_ok=True)
        chunks = text_chunks(table)
        for n, body in enumerate(chunks):
            with open(os.path.join(argv[3], f"traits-{n:03d}.txt"), "wb") as f:
                f.write(body)
        rows = sum(len(parse_traits_chunk(c)) for c in chunks)
        print(json.dumps({"traits_root": traits_root(table), "traits_count": str(rows),
                          "chunks": len(chunks)}))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
