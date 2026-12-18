#!/usr/bin/env python3
"""Read-only operational handoff v0.2, derived from the core lifecycle view.

Constraint reports are explicitly supplied for this invocation, not inferred
from historical labels. Neither their presence nor absence grants authority.
"""
import argparse
from contextlib import closing
import csv
import json
import os
from pathlib import Path
import sqlite3
import sys

sys.dont_write_bytecode = True
from notepad import Notepad

HANDOFF_REVISION = "0.2"
HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("TRACER_ROOT", HERE.parent if HERE.name == "runtime" else HERE)).resolve()
DB = Path(os.environ.get("TRACER_DB", ROOT / "state/operational.sqlite"))


def constraint_reports(path):
    if path is None:
        return []
    reports = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(reports, list):
        raise ValueError("constraints must be a JSON list")
    for report in reports:
        if (not isinstance(report, dict) or set(report) != {"text", "source_ref"}
                or not all(isinstance(v, str) and v.strip() for v in report.values())):
            raise ValueError("each constraint report requires nonempty text and source_ref")
    return reports


def state(db=None, constraint_file=None):
    reports = constraint_reports(constraint_file)
    with closing(Notepad(DB if db is None else db, readonly=True)) as n:
        n.db.execute("PRAGMA query_only=ON")
        n.db.execute("BEGIN")
        view = n.state()
        history = n.history()
        closure_ref = view["latest_preparation_closure_ref"]
        closure = n.event(closure_ref) if closure_ref is not None else None
        previous = (n.event(view["pending_packet_ref"])["packet"].get("previous_inference", {})
                    if view["pending_packet_ref"] is not None else {})
    note = closure.get("next_inference_note") if closure is not None else previous.get("note")
    note_ref = closure_ref if closure is not None else previous.get("closure_ref")
    return {
        "handoff_revision": HANDOFF_REVISION,
        "events": len(history),
        "closed_turns": sum(e["kind"] in ("finish", "abort") for e in history),
        "pending_begin_ref": view["pending_packet_ref"],
        "latest_begin_ref": view["latest_preparation_ref"],
        "latest_finish_ref": view["last_output_ref"],
        "latest_closure_ref": closure_ref,
        "latest_closure_kind": view["latest_preparation_closure_kind"],
        "action_starts": sum(e["kind"] == "action_start" for e in history),
        "action_results": sum(e["kind"] == "action_result" for e in history),
        "next_inference_note": note,
        "inference_note_source_ref": note_ref,
        "next_inference_note_status": "NOT_SUPPLIED" if note is None else "EMPTY" if note == "" else "SUPPLIED",
        "unknown": ["provider_delivery", "packet_use", "operative_reasons", "external_durability", "native_capture"],
        "constraints": [r["text"] for r in reports],
        "constraint_sources": reports,
        "constraint_status": "NOT_SUPPLIED" if constraint_file is None else "PARTICIPANT_SUPPLIED_NOT_VERIFIED",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["csv", "emergency", "state"])
    p.add_argument("--db", type=Path, default=DB)
    p.add_argument("--constraints", type=Path, help="current-invocation participant reports, not authorization")
    a = p.parse_args()
    try:
        s = state(a.db, a.constraints)
    except (OSError, ValueError, sqlite3.Error, KeyError, TypeError) as exc:
        p.exit(1, f"handoff: {exc}\n")
    if a.mode == "state":
        print(json.dumps(s, indent=2))
    elif a.mode == "emergency":
        fields = ("pending_begin_ref", "latest_closure_ref", "latest_closure_kind", "events", "closed_turns",
                  "next_inference_note", "inference_note_source_ref", "next_inference_note_status", "unknown", "constraints", "constraint_sources", "constraint_status")
        print(json.dumps({"reason": "resource_exhaustion_or_handoff", "lvep_ref": s["latest_finish_ref"],
                          **{key: s[key] for key in fields}}, indent=2))
    else:
        w = csv.writer(sys.stdout)
        w.writerow(["kind", "ref", "delta"])
        w.writerow(["state", s["latest_closure_ref"], f"events={s['events']};closed={s['closed_turns']};actions={s['action_starts']}/{s['action_results']}"])
        w.writerow(["closure", s["latest_closure_ref"], s["latest_closure_kind"]])
        w.writerow(["constraint_status", "", s["constraint_status"]])
        for report in s["constraint_sources"]:
            w.writerow(["constraint", report["source_ref"], report["text"]])
        w.writerow(["unknown", "boundary", ";".join(s["unknown"])])
        w.writerow(["note_status", s["inference_note_source_ref"], s["next_inference_note_status"]])
        if s["next_inference_note"] is not None:
            w.writerow(["next", s["inference_note_source_ref"], s["next_inference_note"]])


if __name__ == "__main__":
    main()
