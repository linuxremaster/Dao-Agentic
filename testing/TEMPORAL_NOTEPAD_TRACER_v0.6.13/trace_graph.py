#!/usr/bin/env python3
"""Read-only event-reference graph for interaction history."""
import argparse
from contextlib import closing
import hashlib
import json
import sqlite3
import sys

sys.dont_write_bytecode = True

from notepad import Notepad, VERSION, decode_json, positive_int, time_status


def project(db, seq=None):
    if VERSION not in ("0.3", "0.4", "0.5", "0.6", "0.6.1", "0.6.2", "0.6.3", "0.6.4", "0.6.6", "0.6.7", "0.6.8", "0.6.9", "0.6.10", "0.6.11", "0.6.12", VERSION):
        raise ValueError("this adapter requires Tracer v0.3+ through the current compatible format")
    with closing(Notepad(db, readonly=True)) as n:
        n.db.execute("PRAGMA query_only=ON")
        n.db.execute("BEGIN")
        tail = n.db.execute("SELECT max(seq) FROM events").fetchone()[0]
        nodes, edges = {}, []

        def add_node(ref, expected_kind):
            positive_int(ref, "invalid Tracer event reference")
            body = n.db.execute("SELECT body FROM events WHERE seq=?", (ref,)).fetchone()
            if body is None:
                raise ValueError(f"missing source event {ref}")
            raw = body[0]
            event = decode_json(raw)
            if event.get("kind") != expected_kind:
                raise ValueError(f"event {ref} is not a {expected_kind} record")
            status = ("NOT_APPLICABLE" if expected_kind == "abort" else
                      ("LEGACY_DECLARATION_UNKNOWN" if event.get("format_version", "0.1") == "0.1" else
                       event.get("declaration", {}).get("status", "LEGACY_DECLARATION_UNKNOWN")))
            key = f"event:{ref}"
            nodes[key] = {
                "id": key, "kind": {"begin": "prepared", "finish": "completed", "abort": "aborted"}[expected_kind],
                "seq": ref, "turn": event["turn"], "declaration_status": status,
                "recorded_time_status": time_status(event),
                "source": {"locator": f"events.seq={ref}",
                           "format_version": event.get("format_version", "0.1"),
                           "body_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest()},
            }
            return key, event

        if seq is None:
            resume = n.state()
            root = "view:resume"
            nodes[root] = {"id": root, "kind": "resume_view", "persisted": False,
                           "pending": resume["pending"]}
            pairs = (
                ("latest_prepared_baseline", resume["latest_preparation_ref"], "begin"),
                ("completed_baseline", resume["last_completed_preparation_ref"], "begin"),
                ("last_completed_output", resume["last_output_ref"], "finish"),
                ("prior_criterion_source", (resume["prior_criterion"] or {}).get("event_ref"), (resume["prior_criterion"] or {}).get("kind")),
                ("latest_preparation_closure", resume["latest_preparation_closure_ref"], resume["latest_preparation_closure_kind"]),
            )
            selection = {"mode": "resume", "event_seq": None}
            disposition = "tracer_readback"
        else:
            root, event = add_node(seq, "begin")
            n._replay(n.history(through=seq))
            if event.get("format_version") not in ("0.2", "0.3", "0.4", "0.5", "0.6", "0.6.1", "0.6.2", "0.6.3", "0.6.4", "0.6.6", "0.6.7", "0.6.8", "0.6.9", "0.6.10", "0.6.11", "0.6.12", VERSION):
                raise ValueError("selected begin must use dual comparisons")
            comparisons = event["comparisons"]
            pairs = (
                ("latest_prepared_baseline", comparisons["latest_preparation"]["event_ref"], "begin"),
                ("completed_baseline", comparisons["last_completed_preparation"]["event_ref"], "begin"),
                ("last_completed_output", event["packet"]["last_output_ref"], "finish"),
                ("prior_criterion_source", (event["packet"]["prior_criterion"] or {}).get("event_ref"), (event["packet"]["prior_criterion"] or {}).get("kind")),
            )
            selection = {"mode": "prepared_turn", "event_seq": seq}
            disposition = "recorded_reference"

        missing = []
        for relationship, ref, expected in pairs:
            if ref is None:
                missing.append(relationship)
                continue
            if seq is not None and type(ref) is int and ref >= seq:
                raise ValueError("historical comparison must refer to an earlier event")
            dest, _ = add_node(ref, expected)
            edges.append({
                "id": f"{root}/{relationship}", "type": relationship,
                "from": root, "to": dest, "basis": root,
                "scope": selection["mode"], "disposition": disposition,
            })

        return {
            "schema_version": 1, "profile": "tracer-v0.3-breadcrumb-view",
            "selection": selection, "selected_event_ids": [] if seq is None else [root],
            "root_id": root, "nodes": list(nodes.values()), "edges": edges,
            "coverage": {
                "local_event_tail": tail, "selection_event_boundary": seq if seq is not None else tail, "scope": "one selected turn and its baseline references",
                "ids": "local to this Tracer database; not for cross-database merging",
                "relations_without_reference": missing, "external_coverage": "unknown",
                "payload_text_included": False,
            },
            "provider_delivery": "UNKNOWN",
        }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--db", required=True, help="existing Tracer v0.3 SQLite database")
    choose = cli.add_mutually_exclusive_group(required=True)
    choose.add_argument("--resume", action="store_true", help="current readback; not an event")
    choose.add_argument("--seq", type=int, help="source event sequence of a v0.2, v0.3, v0.4, v0.5, v0.6 v0.6.1 v0.6.2 v0.6.3 or v0.6.4 begin")
    args = cli.parse_args()
    try:
        print(json.dumps(project(args.db, args.seq), indent=2))
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError, AttributeError) as exc:
        cli.exit(2, f"cannot project Tracer graph: {exc}\n")


if __name__ == "__main__":
    main()
