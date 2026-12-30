#!/usr/bin/env python3
"""Show an explicitly selected, source-checked correction; never send a reply."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from notepad import decode_json
from evidence_authority import require_correction_receipt


def require(condition):
    if not condition:
        raise ValueError("source or binding did not match")


def read_events(db):
    events = []
    for seq, body in db.execute("SELECT seq,body FROM events ORDER BY seq"):
        row = decode_json(body)
        require(seq == len(events) + 1 and isinstance(row, dict) and "seq" not in row)
        events.append(dict(row, seq=seq))
    return events


def verify(db, source, floor):
    """Current diagnostic lookup for callers with an open SQLite connection."""
    return verify_record(read_events(db), source, floor)


def verify_record(events, source, floor, *, replay=False):
    """The floor limits excerpt selection, never competing claims for current use."""
    end = source["finish_event"]
    role, uid, quote = (source[k] for k in ("role", "id", "quote"))
    require(type(end) is int and 1 < end <= floor <= len(events))
    require(type(uid) is str and uid and type(quote) is str and 0 < len(quote) <= 500)
    f = events[end - 1]
    require(f["kind"] == "finish")
    start = f["evidence_binding"]["preparation_ref"]
    require(type(start) is int and 0 < start < end)
    b = events[start - 1]
    require(b["kind"] == "begin" and b["turn"] == f["turn"])
    require(isinstance(b.get('manifest'),list) and bool(b['manifest']))
    user = b["manifest"][0]
    require(user["role"] == "user")
    if role == "user":
        require(user["id"] == uid)
        text, = [x["content"] for x in b["packet"]["context"]
                 if x["id"] == uid and x["role"] == "user"]
    elif role == "assistant":
        actions = [(e["seq"], e) for e in events[start:end-1]]
        (i, opened), = [(i, d["action"]) for i, d in actions
                        if d["kind"] == "action_start"
                        and d["action"].get("name") == "chatgpt_visible_reply"
                        and d["action"].get("target_preparation_ref") == start]
        (j, closed), = [(j, d["action"]) for j, d in actions
                        if d["kind"] == "action_result" and d["action"].get("start_ref") == i]
        args, res = opened["arguments"], closed["result"]
        text = f["response"]
        digest = hashlib.sha256(text.encode()).hexdigest()
        require(i < j and opened["origin"] == closed["origin"] == "PARTICIPANT_IMPORTED"
                and closed["status"] == "RETURNED" and closed["target_preparation_ref"] == start
                and opened["turn"] == closed["turn"] == f["turn"]
                and args["request_id"] == user["id"]
                and args["reply_id"] == res["message_id"] == uid
                and args["body_sha256"] == res["body_sha256"] == digest)
    else:
        raise ValueError("bad role")
    require(type(text) is str and quote in text)
    if role == "assistant" and not replay:
        require_correction_receipt(events, {"mistake": source})
    return {"id": uid, "finish_event": end, "role": role, "quote": quote}


def unique_keys(pairs):
    out = {}
    for k, v in pairs:
        require(k not in out)
        out[k] = v
    return out


def lookup(db_path, catalog_path, key, floor):
    try:
        catalog = json.loads(catalog_path.read_text(), object_pairs_hook=unique_keys)
        require(catalog["schema"] == "pre-reply/v1" and type(floor) is int and floor > 0)
        if key not in catalog["cards"]:
            return {"status": "no_selection", "key": key}
        card = catalog["cards"][key]
        require(set(card) == {"mistake", "correction"})
        require(card["mistake"]["finish_event"] < card["correction"]["finish_event"])
        require(card["mistake"]["role"] == "assistant" and card["correction"]["role"] == "user")
        with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            events = read_events(db)
            sources = {label: verify_record(events, card[label], floor) for label in ("mistake", "correction")}
        return {"status": "verified_excerpt_pair", "key": key, "through": floor, **sources}
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, AttributeError, IndexError):
        return {"status": "unverified", "key": key}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, required=True)
    p.add_argument("--catalog", type=Path, required=True)
    p.add_argument("--key", required=True)
    p.add_argument("--through", type=int, required=True)
    a = p.parse_args()
    answer = lookup(a.db, a.catalog, a.key, a.through)
    print(json.dumps(answer, ensure_ascii=False, indent=2))
    raise SystemExit(0 if answer["status"] == "verified_excerpt_pair" else 2)
