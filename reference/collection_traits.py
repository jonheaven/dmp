#!/usr/bin/env python3
"""Reference checker for ÐMP collection traits (collection-traits.md, draft registry revision 1.4).

  collection_traits.py check vectors/collection_traits_vectors.json   # recompute and compare
  collection_traits.py gen vectors/collection_traits_vectors.json     # regenerate the vectors
  collection_traits.py root table.json                                # traits_root of a table
  collection_traits.py chunk table.json out_dir                       # write row chunks for a table
  collection_traits.py pack metadata.json out_dir                     # a marketplace's JSON -> id and code chunks
  collection_traits.py unpack out_dir                                 # the chunks -> JSON again, checked against the root

metadata.json is a list of pieces, or an object holding one under "items", "inscriptions" or "tokens" (§9).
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
CODES_HEADER = "#codes"
NUMBER_KEY = "#"          # the piece's number (§3.3)
MAX_NUMBER = 999_999_999
DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_"
DIGIT_OF = {c: n for n, c in enumerate(DIGITS)}
MAX_LABELS = 4_095
NUMBER_RE = re.compile(r"0|[1-9][0-9]{0,8}")
RANGE_RE = re.compile(r"(0|[1-9][0-9]{0,8})-([1-9][0-9]{0,8})")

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
            if v and k == NUMBER_KEY and not NUMBER_RE.fullmatch(v):
                raise TraitsChunkError("bad_number")
            if v:
                pairs[k] = v
        rows.append((pid, pairs))
    if not rows:
        raise TraitsChunkError("no_rows")
    return rows


def parse_ids_chunk(body: bytes) -> List[str]:
    """A member chunk (collection-registry.md §3), in the order it is written. Same rules as
    collection_registry.parse_chunk, kept here so this file needs the standard library only."""
    if len(body) > MAX_CHUNK_BYTES:
        raise TraitsChunkError("too_big")
    try:
        if body[:1] == b"{":
            obj = json.loads(body.decode("utf-8"))
            if obj.get("p") != "dmp" or obj.get("op") != "collection-chunk" or obj.get("v", "1.0") != "1.0":
                raise TraitsChunkError("not_a_member_chunk")
            ids = obj.get("ids")
        else:
            text = body.decode("ascii")
            ids = (text[:-1] if text.endswith("\n") else text).split("\n")
    except (UnicodeDecodeError, ValueError) as e:
        raise e if isinstance(e, TraitsChunkError) else TraitsChunkError("not_a_member_chunk")
    if not isinstance(ids, list) or not ids or not all(is_canonical_id(i) for i in ids):
        raise TraitsChunkError("bad_id")
    if len(set(ids)) != len(ids):
        raise TraitsChunkError("duplicate_id")
    return ids


def _numbers(fields: List[str]) -> List[str]:
    """§3.3: numbers and ranges, in row order. The size of a range is checked before it is written out."""
    out: List[str] = []
    for f in fields:
        if NUMBER_RE.fullmatch(f):
            lo = hi = int(f)
        else:
            m = RANGE_RE.fullmatch(f)
            if not m or int(m[1]) >= int(m[2]):
                raise TraitsChunkError("bad_number")
            lo, hi = int(m[1]), int(m[2])
        if len(out) + hi - lo + 1 > MAX_ROWS:
            raise TraitsChunkError("too_many_rows")
        out.extend(str(n) for n in range(lo, hi + 1))
    return out


def parse_codes_chunk(body: bytes) -> Tuple[int, List[Dict[str, str]]]:
    """§3.2. Returns (position of the first row, the pairs of every row) or raises TraitsChunkError."""
    if len(body) > MAX_CHUNK_BYTES:
        raise TraitsChunkError("too_big")
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        raise TraitsChunkError("utf8")
    if "\ufeff" in text:
        raise TraitsChunkError("forbidden_char")
    if text.endswith("\n"):
        text = text[:-1]
    lines = text.split("\n")
    if any(line == "" for line in lines):
        raise TraitsChunkError("empty_line")
    head = lines[0].split("\t")
    if len(head) != 2 or head[0] != CODES_HEADER or not NUMBER_RE.fullmatch(head[1]) or int(head[1]) >= MAX_ROWS:
        raise TraitsChunkError("no_header")
    at = 1
    columns: List[Tuple[str, List[str]]] = []
    if at < len(lines) and lines[at].split("\t")[0] == NUMBER_KEY:
        columns.append((NUMBER_KEY, _numbers(lines[at].split("\t")[1:])))
        at += 1
    if (len(lines) - at) % 2:
        raise TraitsChunkError("codes_missing")
    seen = {k for k, _ in columns}
    for n in range(at, len(lines), 2):
        key, *labels = lines[n].split("\t")
        if not 1 <= len(key.encode("utf-8")) <= MAX_KEY_BYTES:
            raise TraitsChunkError("key_length")
        if key in seen or key == NUMBER_KEY:
            raise TraitsChunkError("duplicate_key")
        seen.add(key)
        if not 1 <= len(labels) <= MAX_LABELS or len(set(labels)) != len(labels):
            raise TraitsChunkError("labels")
        if any(not 1 <= len(v.encode("utf-8")) <= MAX_VALUE_BYTES for v in labels):
            raise TraitsChunkError("value_length")
        if not all(text_ok(t) for t in [key] + labels):
            raise TraitsChunkError("forbidden_char")
        width = 1 if len(labels) <= 63 else 2
        codes = lines[n + 1]
        if len(codes) % width or any(c not in DIGIT_OF for c in codes):
            raise TraitsChunkError("bad_code")
        nums = [DIGIT_OF[c] for c in codes]
        if width == 2:
            nums = [a * 64 + b for a, b in zip(nums[::2], nums[1::2])]
        if max(nums) > len(labels):
            raise TraitsChunkError("bad_code")
        columns.append((key, ["" if c == 0 else labels[c - 1] for c in nums]))
    if len(columns) > MAX_KEYS:
        raise TraitsChunkError("key_count")
    if not columns or len({len(v) for _, v in columns}) != 1 or not columns[0][1]:
        raise TraitsChunkError("row_count")
    return int(head[1]), [{k: v[i] for k, v in columns if v[i]} for i in range(len(columns[0][1]))]


def ids_chunks(ids: List[str]) -> List[bytes]:
    """Member chunks in the order given (collection-registry.md §3, text form)."""
    per = MAX_CHUNK_BYTES // max(len(i) + 1 for i in ids)
    out = [("\n".join(ids[n:n + per]) + "\n").encode("ascii") for n in range(0, len(ids), per)]
    assert [i for c in out for i in parse_ids_chunk(c)] == list(ids)
    return out


def _codes_body(first: int, rows: List[Dict[str, str]], keys: List[str]) -> bytes:
    lines = [f"{CODES_HEADER}\t{first}"]
    if rows and all(NUMBER_KEY in r for r in rows):
        runs: List[List[int]] = []
        for r in rows:
            n = int(r[NUMBER_KEY])
            if runs and runs[-1][1] + 1 == n:
                runs[-1][1] = n
            else:
                runs.append([n, n])
        lines.append("\t".join([NUMBER_KEY] + [str(a) if a == b else f"{a}-{b}" for a, b in runs]))
    for k in keys:
        labels = sorted({r[k] for r in rows if r.get(k)}, key=_b)
        if not labels:
            continue
        code = {v: n + 1 for n, v in enumerate(labels)}
        if len(labels) > MAX_LABELS:
            raise ValueError(f"{k}: more than {MAX_LABELS} values in one chunk")
        nums = [code[r[k]] if r.get(k) else 0 for r in rows]
        lines += ["\t".join([k] + labels),
                  "".join(DIGITS[n] if len(labels) <= 63 else DIGITS[n // 64] + DIGITS[n % 64] for n in nums)]
    if len(lines) == 1:  # only empty rows: a label nobody uses, so that the chunk still says how many
        lines += ["-\t-", "0" * len(rows)]
    return ("\n".join(lines) + "\n").encode("utf-8")


def codes_chunks(table: Table, order: List[str], keys: Optional[List[str]] = None) -> List[bytes]:
    """Write a table as code chunks over the ids in `order`, as many rows in each as fit. Every chunk is
    re-read before it is returned."""
    rows = [{k: v for k, v in table.get(i, {}).items() if v} for i in order]
    if any(NUMBER_KEY in r for r in rows) and not all(NUMBER_KEY in r for r in rows):
        raise ValueError("number every piece or none")
    if keys is None:
        keys = list(dict.fromkeys(k for r in rows for k in r))
    keys = [k for k in keys if k != NUMBER_KEY]
    out: List[bytes] = []
    first = 0
    while first < len(rows):
        lo, hi = 1, len(rows) - first  # the most rows that fit

        def fits(n: int) -> Optional[bytes]:
            try:
                body = _codes_body(first, rows[first:first + n], keys)
            except ValueError:
                return None
            return body if len(body) <= MAX_CHUNK_BYTES else None

        if fits(1) is None:
            raise ValueError(f"{order[first]}: row does not fit in one chunk")
        while lo < hi:
            mid = (lo + hi + 1) // 2
            lo, hi = (mid, hi) if fits(mid) is not None else (lo, mid - 1)
        body = fits(lo)
        assert body is not None and parse_codes_chunk(body) == (first, rows[first:first + lo])
        out.append(body)
        first += lo
    return out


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

def _utf8_len(s: str) -> int:
    """Bytes in UTF-8; half a surrogate pair (JSON allows writing one) is no text at all."""
    try:
        return len(s.encode("utf-8"))
    except UnicodeEncodeError:
        return MAX_CHUNK_BYTES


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
    if "traits_ids" in obj:
        ids = obj["traits_ids"]
        if not (isinstance(ids, list) and 1 <= len(ids) <= MAX_CHUNKS
                and all(is_canonical_id(x) for x in ids) and len(set(ids)) == len(ids)):
            errs.append("traits_ids")
    if "piece_name" in obj:
        n = obj["piece_name"]
        if not (isinstance(n, str) and "{n}" in n and _utf8_len(n) <= MAX_VALUE_BYTES and text_ok(n)):
            errs.append("piece_name")
    if "source_sha256" in obj:
        h = obj["source_sha256"]
        if not (isinstance(h, str) and ROOT_RE.fullmatch(h)):
            errs.append("source_sha256")
    return errs  # other keys are ignored (MUST-005)

# ── resolution (§6) ───────────────────────────────────────────────────────────────────────────

def resolve_table(obj: Any, H: int, chunks: Dict[str, Dict[str, Any]], at_height: int) -> Dict[str, Any]:
    """chunks: {chunk id: {"body_hex": str, "complete_height": int or None}}.
    H: block of the installing op. Evaluates the status at the end of block at_height."""
    if traits_object_errors(obj):
        return {"status": "invalid", "reason": "traits_malformed"}
    deadline = H + CHUNK_WINDOW
    done = []
    id_chunks = obj.get("traits_ids", [])
    wanted = id_chunks + obj["traits_chunks"]
    for cid in wanted:
        c = chunks.get(cid)
        h = c.get("complete_height") if c else None
        if h is not None and h <= min(at_height, deadline):
            done.append(c)
    if len(done) < len(wanted):
        if at_height > deadline:
            return {"status": "invalid", "reason": "traits_chunk_missing"}
        return {"status": "pending"}
    bodies = [bytes.fromhex(c["body_hex"]) for c in done]
    parsed: List[List[Row]] = []
    coded: List[Tuple[int, List[Dict[str, str]]]] = []
    try:
        order = [i for b in bodies[:len(id_chunks)] for i in parse_ids_chunk(b)]
        for b in bodies[len(id_chunks):]:
            if b.startswith(CODES_HEADER.encode()):
                coded.append(parse_codes_chunk(b))
            else:
                parsed.append(parse_traits_chunk(b))
    except TraitsChunkError:
        return {"status": "invalid", "reason": "traits_chunk_invalid"}
    if len(set(order)) != len(order):
        return {"status": "invalid", "reason": "traits_duplicate"}
    if any(first + len(rows) > len(order) for first, rows in coded):
        return {"status": "invalid", "reason": "traits_position"}
    parsed += [list(zip(order[first:first + len(rows)], rows)) for first, rows in coded]
    table: Table = {}
    numbers = set()
    rows = 0
    for chunk_rows in parsed:
        for pid, pairs in chunk_rows:
            if pid in table:
                return {"status": "invalid", "reason": "traits_duplicate"}
            table[pid] = pairs
            rows += 1
            if NUMBER_KEY in pairs:
                if pairs[NUMBER_KEY] in numbers:
                    return {"status": "invalid", "reason": "traits_number_duplicate"}
                numbers.add(pairs[NUMBER_KEY])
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

# ── marketplace JSON in and out (§9) ──────────────────────────────────────────────────────────

ID_FIELDS = ("id", "inscriptionId", "inscription_id", "inscription")
EDITION_NAME = re.compile(r".*\S\s*#\s*([0-9]{1,9})")


def _value_text(v: Any, where: str) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return json.dumps(v)
    if isinstance(v, str):
        return v
    raise ValueError(f"{where}: a trait's value is text, a number, true or false")


def table_from_metadata(data: Any) -> Tuple[Table, List[str], List[str], Optional[str]]:
    """A marketplace's JSON as (table, ids in order, keys in order, piece_name). Nothing is cleaned up or
    guessed: what cannot be written exactly is an error naming the piece."""
    if isinstance(data, dict):
        data = next((data[k] for k in ("items", "inscriptions", "tokens") if isinstance(data.get(k), list)), None)
    if not isinstance(data, list) or not data:
        raise ValueError("expected a list of pieces")
    table: Table = {}
    keys: List[str] = []
    names: Dict[str, str] = {}
    given = False  # a number field, not one read from a name
    for n, item in enumerate(data):
        meta = item.get("meta") if isinstance(item.get("meta"), dict) else {}
        pid = next((item[f] for f in ID_FIELDS if isinstance(item.get(f), str)), None)
        if not is_canonical_id(pid):
            raise ValueError(f"piece {n}: no inscription id")
        if pid in table:
            raise ValueError(f"{pid}: listed twice")
        attrs = item.get("attributes", meta.get("attributes", item.get("traits")))
        if isinstance(attrs, dict):
            attrs = [{"trait_type": k, "value": v} for k, v in attrs.items()]
        pairs: Dict[str, str] = {}
        for a in attrs or []:
            key = next((a[f] for f in ("trait_type", "key", "name") if isinstance(a.get(f), str)), None)
            value = _value_text(a.get("value"), pid)
            if not value:
                continue
            if not key or key == NUMBER_KEY or len(_b(key)) > MAX_KEY_BYTES or not text_ok(key):
                raise ValueError(f"{pid}: trait name {key!r} cannot be written")
            if len(_b(value)) > MAX_VALUE_BYTES or not text_ok(value):
                raise ValueError(f"{pid}: the value of {key!r} cannot be written")
            if key in pairs:
                raise ValueError(f"{pid}: {key!r} twice; rename one, for example {key + ' 2'!r}")
            pairs[key] = value
            if key not in keys:
                keys.append(key)
        name = item.get("name", meta.get("name"))
        number = next((item[f] for f in ("number", "edition") if isinstance(item.get(f), int)
                       and not isinstance(item[f], bool)), None)
        given = given or number is not None
        if number is None and isinstance(name, str) and EDITION_NAME.fullmatch(name):
            number = int(EDITION_NAME.fullmatch(name)[1])
        if number is not None:
            if not 0 <= number <= MAX_NUMBER:
                raise ValueError(f"{pid}: number {number} is out of range")
            pairs[NUMBER_KEY] = str(number)
        if isinstance(name, str) and name:
            names[pid] = name
        table[pid] = pairs
    numbered = [p[NUMBER_KEY] for p in table.values() if NUMBER_KEY in p]
    if given and len(numbered) != len(table):
        missing = next(i for i, p in table.items() if NUMBER_KEY not in p)
        raise ValueError(f"{missing}: no number, but other pieces have one; number every piece or none")
    if len(numbered) != len(table) or len(set(numbered)) != len(numbered):
        for p in table.values():  # not one number each: they are left out, and names are kept whole below
            p.pop(NUMBER_KEY, None)
        numbered = []
    order = sorted(table, key=(lambda i: int(table[i][NUMBER_KEY])) if numbered else _b)
    template = None
    if numbered and names:
        first = next(iter(names))
        digits = re.search(r"[0-9]+$", names[first])
        guess = names[first][:digits.start()] + "{n}" if digits else ""
        if "{n}" in guess and len(names) == len(table) \
                and all(names[i] == guess.replace("{n}", table[i][NUMBER_KEY]) for i in table) \
                and not traits_object_errors_name(guess):
            template = guess
    if names and template is None:
        if "Name" in keys:
            raise ValueError("pieces have names of their own and a trait called 'Name'; rename the trait")
        for i, name in names.items():
            if len(_b(name)) > MAX_VALUE_BYTES or not text_ok(name):
                raise ValueError(f"{i}: its name cannot be written")
            table[i]["Name"] = name
        keys.append("Name")
    return table, order, keys, template


def traits_object_errors_name(name: str) -> bool:
    return not ("{n}" in name and _utf8_len(name) <= MAX_VALUE_BYTES and text_ok(name))


def metadata_from_table(table: Table, order: List[str], piece_name: Optional[str] = None) -> List[Dict[str, Any]]:
    """§9: the plain JSON most marketplaces read. `name` when there is one, `number` when there is one."""
    out = []
    for i in order:
        p = table[i]
        item: Dict[str, Any] = {"id": i}
        if NUMBER_KEY in p:
            item["number"] = int(p[NUMBER_KEY])
        if p.get("Name"):
            item["name"] = p["Name"]
        elif piece_name and NUMBER_KEY in p:
            item["name"] = piece_name.replace("{n}", p[NUMBER_KEY])
        item["attributes"] = [{"trait_type": k, "value": v} for k, v in p.items() if v and k not in (NUMBER_KEY, "Name")]
        out.append(item)
    return out


def pack(raw: bytes) -> Tuple[Dict[str, Any], List[bytes], List[bytes]]:
    """(the traits object without its chunk ids, id chunks, code chunks) of a marketplace's JSON file."""
    table, order, keys, template = table_from_metadata(json.loads(raw.decode("utf-8")))
    ids, codes = ids_chunks(order), codes_chunks(table, order, keys)
    obj: Dict[str, Any] = {"traits_root": traits_root(table), "traits_count": str(len(order))}
    if template:
        obj["piece_name"] = template
    obj["source_sha256"] = hashlib.sha256(raw).hexdigest()
    back, border = unpack(obj, ids, codes)
    assert back == table and border == order, "the chunks do not give the table back"
    return obj, ids, codes


def unpack(obj: Dict[str, Any], ids: List[bytes], codes: List[bytes]) -> Tuple[Table, List[str]]:
    """The table and its order from chunk bodies, checked as an indexer checks them (§6)."""
    full = {**obj, "traits_ids": [chunk_id(n) for n in range(len(ids))],
            "traits_chunks": [chunk_id(len(ids) + n) for n in range(len(codes))]}
    r = resolve_table(full, 0, {chunk_id(n): {"body_hex": b.hex(), "complete_height": 0}
                                for n, b in enumerate(ids + codes)}, 0)
    if r["status"] != "valid":
        raise ValueError(r.get("reason", r["status"]))
    order = [i for b in ids for i in parse_ids_chunk(b)]
    table: Table = {}
    for b in codes:
        first, rows = parse_codes_chunk(b)
        table.update(zip(order[first:], rows))
    return table, [i for i in order if i in table]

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


def _codes_result(body: bytes) -> Dict[str, Any]:
    try:
        first, rows = parse_codes_chunk(body)
    except TraitsChunkError as e:
        return {"ok": False, "reason": str(e)}
    r: Dict[str, Any] = {"ok": True, "first": first, "rows": len(rows)}
    return {**r, "pairs": rows} if len(rows) <= 8 else r


def _codes_texts() -> List[Tuple[str, Any]]:
    many = [f"v{n}" for n in range(64)]
    c = "#codes\t0\n"
    return [
        ("basic", c + "Head\tCrown\tWizard\n201\nFur\tBlack\tGold\n120\n"),
        ("no trailing LF, first row at 500", "#codes\t500\nHead\tCrown\n1"),
        ("numbers and ranges", c + "#\t7\t1-2\t0\nHead\tCrown\n1010\n"),
        ("numbers only", c + "#\t1-3\n"),
        ("a label nobody uses", c + "Head\tCrown\tWizard\n11\n"),
        ("non-ASCII key and label", c + "\u00c4ther\t\U0001f415 doge\n1\n"),
        ("63 labels: one character each", c + "K\t" + "\t".join(many[:63]) + "\n_0\n"),
        ("64 labels: two characters each", c + "K\t" + "\t".join(many) + "\n100001\n"),
        ("64 labels and an odd number of characters", c + "K\t" + "\t".join(many) + "\n100\n"),
        ("a code past the last label", c + "Head\tCrown\n2\n"),
        ("a character that is no code", c + "Head\tCrown\n1 1\n"),
        ("columns of different lengths", c + "Head\tCrown\n11\nFur\tGold\n1\n"),
        ("fewer numbers than rows", c + "#\t1-2\nHead\tCrown\n111\n"),
        ("labels without codes", c + "Head\tCrown\n"),
        ("a key without labels", c + "Head\n0\n"),
        ("the same label twice", c + "Head\tCrown\tCrown\n12\n"),
        ("an empty label", c + "Head\tCrown\t\n1\n"),
        ("the same key twice", c + "Head\tCrown\n1\nHead\tElf\n1\n"),
        ("the numbers line after a key", c + "Head\tCrown\n1\n#\t1\n"),
        ("a range that goes down", c + "#\t3-1\n"),
        ("a range of one", c + "#\t1-1\n"),
        ("a number with a leading zero", c + "#\t01\n"),
        ("a range of a billion", c + "#\t0-999999999\n"),
        ("header without a position", "#codes\nHead\tCrown\n1\n"),
        ("position with a leading zero", "#codes\t00\nHead\tCrown\n1\n"),
        ("position 100,000", "#codes\t100000\nHead\tCrown\n1\n"),
        ("header only", c),
        ("CRLF line endings", c.replace("\n", "\r\n") + "Head\tCrown\r\n1\r\n"),
        ("bidi override in a label", c + "Head\t\u202eCrown\n1\n"),
        ("label of 129 bytes", c + "Head\t" + "x" * 129 + "\n1\n"),
        ("invalid UTF-8 byte", (c + "Head\t").encode() + b"\xff\n1\n"),
        ("body of 32,769 bytes", c + "K\tv\n" + "1" * (32_769 - 14) + "\n"),
    ]


def _import_cases() -> List[Dict[str, Any]]:
    i = [fake_id(n) for n in range(3)]
    at = lambda **kw: [{"trait_type": k, "value": v} for k, v in kw.items()]  # noqa: E731
    cases = [
        {"name": "names that follow the number", "metadata": [
            {"id": i[0], "name": "Doge #2", "attributes": at(Head="Wizard", Level=5)},
            {"id": i[1], "name": "Doge #1", "attributes": at(Head="Crown")}]},
        {"name": "the older shape: inscriptionId and meta", "metadata": [
            {"inscriptionId": i[0], "meta": {"name": "Doge #7", "attributes": at(Fur="Gold")}}]},
        {"name": "a name of its own keeps every name whole", "metadata": [
            {"id": i[0], "number": 1, "name": "Doge #1", "attributes": at(Head="Crown")},
            {"id": i[1], "number": 2, "name": "The King", "attributes": []}]},
        {"name": "two pieces with one number: numbers are left out", "metadata": [
            {"id": i[0], "number": 1, "attributes": at(Head="Crown")},
            {"id": i[1], "number": 1, "attributes": at(Head="Elf")}]},
        {"name": "true, null and empty values", "metadata": [
            {"id": i[0], "attributes": at(Shiny=True, Hat=None, Fur="")}]},
        {"name": "refused: the same trait twice", "metadata": [
            {"id": i[0], "attributes": at(Hat="A") + at(Hat="B")}]},
        {"name": "refused: a line break in a value", "metadata": [{"id": i[0], "attributes": at(Hat="A\nB")}]},
        {"name": "refused: no inscription id", "metadata": [{"name": "Doge #1", "attributes": []}]},
        {"name": "refused: a piece listed twice", "metadata": [{"id": i[0]}, {"id": i[0]}]},
        {"name": "refused: a number on some pieces only", "metadata": [
            {"id": i[0], "number": 7, "attributes": at(Hat="A")}, {"id": i[1], "attributes": at(Hat="B")}]},
        {"name": "numbers in some names only: every name is kept whole", "metadata": [
            {"id": i[0], "name": "Doge #1"}, {"id": i[1], "name": "The King"}]},
        {"name": "pieces with nothing at all", "metadata": [{"id": i[0]}, {"id": i[1], "attributes": []}]},
    ]
    for c in cases:
        c["expect"] = _import_result(c["metadata"])
    return cases


def _import_result(metadata: Any) -> Dict[str, Any]:
    try:
        obj, ids, codes = pack(json.dumps(metadata).encode("utf-8"))
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    table, order = unpack(obj, ids, codes)
    return {"ok": True, "traits_root": obj["traits_root"], "piece_name": obj.get("piece_name"),
            "code_chunks_hex": [c.hex() for c in codes],
            "metadata": metadata_from_table(table, order, obj.get("piece_name"))}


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

    codes_cases = []
    for name, body in _codes_texts():
        raw = body if isinstance(body, bytes) else body.encode("utf-8")
        codes_cases.append({"name": name, "body_hex": raw.hex(), "expect": _codes_result(raw)})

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
        {"name": "with ids, a name and a source",
         "traits": {**good_obj, "traits_ids": [chunk_id(8)], "piece_name": "Doge #{n}", "source_sha256": "0" * 64}},
        {"name": "traits_ids empty", "traits": {**good_obj, "traits_ids": []}},
        {"name": "traits_ids null", "traits": {**good_obj, "traits_ids": None}},
        {"name": "piece_name without {n}", "traits": {**good_obj, "piece_name": "Doge"}},
        {"name": "piece_name with a bidi override", "traits": {**good_obj, "piece_name": "\u202e{n}"}},
        {"name": "source_sha256 too short", "traits": {**good_obj, "source_sha256": "00"}},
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
    order5 = [p[4], p[2], p[0], p[1], p[3]]  # any order: positions follow it
    ids_a, ids_b = ids_chunks(order5[:2])[0], ids_chunks(order5[2:])[0]
    code_all = codes_chunks(table, order5)[0]
    code_a, code_b = _codes_body(0, [table[i] for i in order5[:2]], ["Head", "Fur", "Eyes"]), \
        _codes_body(2, [table[i] for i in order5[2:]], ["Eyes", "Head", "Fur"])
    A, B, C1, C2 = chunk_id(10), chunk_id(11), chunk_id(12), chunk_id(13)
    cobj = {**obj, "traits_ids": [A, B], "traits_chunks": [C1]}
    cch = {A: ch(ids_a, H + 1), B: ch(ids_b, H + 1), C1: ch(code_all, H + 1)}
    numbered = {i: {**table[i], NUMBER_KEY: str(n + 1)} for n, i in enumerate(order5)}
    num_ok = codes_chunks(numbered, order5)[0]
    num_dup = num_ok.replace(b"#\t1-5\n", b"#\t1-4\t4\n")
    res_cases += [
        {"name": "codes: the same table gives the same root as rows", "traits": cobj, "chunks": cch, "at_height": H + 1},
        {"name": "codes: two chunks, in any order, with other keys first",
         "traits": {**cobj, "traits_chunks": [C2, C1]},
         "chunks": {**cch, C1: ch(code_a, H + 1), C2: ch(code_b, H + 1)}, "at_height": H + 1},
        {"name": "codes and rows in one table", "traits": {**cobj, "traits_chunks": [C1, C2]},
         "chunks": {**cch, C1: ch(code_a, H + 1),
                    C2: ch(text_chunks({i: table[i] for i in order5[2:]})[0], H + 1)}, "at_height": H + 1},
        {"name": "codes: traits_ids in another order is another table", "traits": {**cobj, "traits_ids": [B, A]},
         "chunks": cch, "at_height": H + 1},
        {"name": "codes: an id chunk is still missing", "traits": cobj, "chunks": {**cch, B: ch(ids_b, None)},
         "at_height": H + 1},
        {"name": "codes: an id chunk is missing after the window", "traits": cobj,
         "chunks": {**cch, B: ch(ids_b, None)}, "at_height": H + 1441},
        {"name": "codes without traits_ids", "traits": {**obj, "traits_chunks": [C1]}, "chunks": cch, "at_height": H + 1},
        {"name": "codes: a row past the last id", "traits": {**cobj, "traits_ids": [A]}, "chunks": cch, "at_height": H + 1},
        {"name": "codes: two chunks cover the same row", "traits": {**cobj, "traits_chunks": [C1, C2]},
         "chunks": {**cch, C2: ch(code_b, H + 1)}, "at_height": H + 1},
        {"name": "codes: the same id in two id chunks", "traits": cobj,
         "chunks": {**cch, B: ch(ids_chunks([p[4], p[0], p[1]])[0], H + 1)}, "at_height": H + 1},
        {"name": "codes: ids with no row are allowed", "traits": {**cobj, "traits_ids": [A, B, chunk_id(14)]},
         "chunks": {**cch, chunk_id(14): ch(ids_chunks([p[6], p[7]])[0], H + 1)}, "at_height": H + 1},
        {"name": "codes: a trait chunk in traits_ids", "traits": {**cobj, "traits_ids": [A, C1]}, "chunks": cch,
         "at_height": H + 1},
        {"name": "numbers are part of the root", "traits": {**cobj, "traits_root": traits_root(numbered)},
         "chunks": {**cch, C1: ch(num_ok, H + 1)}, "at_height": H + 1},
        {"name": "numbers the root does not know", "traits": cobj, "chunks": {**cch, C1: ch(num_ok, H + 1)},
         "at_height": H + 1},
        {"name": "two pieces with one number", "traits": {**cobj, "traits_root": traits_root(numbered)},
         "chunks": {**cch, C1: ch(num_dup, H + 1)}, "at_height": H + 1},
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
        "spec": "collection-traits.md (draft registry revision 1.4)",
        "note": "Chunk-parse reasons are informative; consensus needs only ok / not ok.",
        "constants": {"max_chunk_bytes": MAX_CHUNK_BYTES, "max_chunks": MAX_CHUNKS, "max_rows": MAX_ROWS,
                      "max_keys": MAX_KEYS, "max_key_bytes": MAX_KEY_BYTES,
                      "max_value_bytes": MAX_VALUE_BYTES, "chunk_window": CHUNK_WINDOW,
                      "activation_height": None},
        "root": root_cases,
        "chunk_parse": chunk_cases,
        "codes_parse": codes_cases,
        "object": object_cases,
        "resolution": res_cases,
        "state": state_cases,
        "display": display_cases,
        "import": _import_cases(),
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
    for cc in v["codes_parse"]:
        eq(cc["name"], _codes_result(bytes.fromhex(cc["body_hex"])), cc["expect"])
    for ic in v["import"]:
        eq(ic["name"], _import_result(ic["metadata"]), ic["expect"])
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
    total = sum(len(v[k]) for k in ("root", "chunk_parse", "codes_parse", "object", "resolution", "state", "display", "import")) + 1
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
    if len(argv) >= 4 and argv[1] == "pack":
        with open(argv[2], "rb") as f:
            obj, ids, codes = pack(f.read())
        os.makedirs(argv[3])  # a new folder, so nothing old is mixed in
        for what, bodies in (("ids", ids), ("codes", codes)):
            for n, body in enumerate(bodies):
                with open(os.path.join(argv[3], f"{what}-{n:03d}.txt"), "wb") as f:
                    f.write(body)
        with open(os.path.join(argv[3], "traits.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(obj, f, indent=1, ensure_ascii=False)
            f.write("\n")
        cost = estimate_cost([len(b) for b in ids + codes])
        print(json.dumps({**obj, "id_chunks": len(ids), "code_chunks": len(codes),
                          "transactions": cost["transactions"], "doge": cost["koinu"] / 1e8}, ensure_ascii=False))
        return 0
    if len(argv) >= 3 and argv[1] == "unpack":
        def bodies(what: str) -> List[bytes]:
            names = sorted(f for f in os.listdir(argv[2]) if re.fullmatch(what + r"-[0-9]{3}\.txt", f))
            return [open(os.path.join(argv[2], f), "rb").read() for f in names]
        with open(os.path.join(argv[2], "traits.json"), encoding="utf-8") as f:
            obj = json.load(f)
        table, order = unpack(obj, bodies("ids"), bodies("codes"))
        json.dump(metadata_from_table(table, order, obj.get("piece_name")), sys.stdout, indent=1, ensure_ascii=True)
        print()
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
