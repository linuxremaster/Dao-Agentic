#!/usr/bin/env python3
"""Verify declared reasoning bindings against an independently trusted checkpoint."""
import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

HEX = re.compile(r"[0-9a-f]{64}")
OID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
FIELDS = {"schema", "mode", "x", "b", "p", "r", "k", "parent"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def parse(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)


def git(repo, *args):
    return subprocess.check_output(["git", "--no-replace-objects", "-C", str(repo), *args],
                                   stderr=subprocess.PIPE,
                                   env={**os.environ, "GIT_NO_REPLACE_OBJECTS": "1"})


def resolve(repo, ref, context=None):
    require(isinstance(ref, dict) and set(ref) == {"commit", "path", "sha256"}, "bad ref")
    commit, path, digest = ref["commit"], ref["path"], ref["sha256"]
    if commit == "self":
        require(context is not None, "checkpoint or parent cannot use self")
        commit = context
    require(isinstance(commit, str) and OID.fullmatch(commit), "bad commit ID")
    require(isinstance(path, str) and all(re.fullmatch(r"[A-Za-z0-9_.-]+", p) and p not in (".", "..")
            for p in path.split("/")), "bad path")
    require(isinstance(digest, str) and HEX.fullmatch(digest), "bad SHA-256")
    require(git(repo, "cat-file", "-t", commit).strip() == b"commit", "not a commit")
    if context is not None:
        git(repo, "merge-base", "--is-ancestor", commit, context)
    raw = git(repo, "cat-file", "blob", commit + ":" + path)
    require(hashlib.sha256(raw).hexdigest() == digest, "byte mismatch: " + path)
    return commit, raw


def verify(repo, checkpoint, previous=None):
    prior = None
    if previous is not None:
        commit, _ = resolve(repo, previous)
        prior = (commit, previous["path"], previous["sha256"])
    ref, seen, child = checkpoint, set(), None
    while ref is not None:
        commit, raw = resolve(repo, ref)
        if child is not None:
            require(commit != child, "parent must be an earlier commit")
            git(repo, "merge-base", "--is-ancestor", commit, child)
        identity = (commit, ref["path"], ref["sha256"])
        require(identity not in seen, "cycle")
        seen.add(identity)
        record = parse(raw)
        require(isinstance(record, dict) and set(record) == FIELDS, "bad record fields")
        require(record["schema"] == "dao-reasoning-lineage-v0.1" and record["mode"] == "DECLARED",
                "unsupported schema or mode")
        require(isinstance(record["x"], list) and record["x"], "empty source binding")
        for source in record["x"]:
            resolve(repo, source, commit)
        for field in ("b", "p", "r"):
            resolve(repo, record[field], commit)
        if record["k"] is not None:
            resolve(repo, record["k"], commit)
        child, ref = commit, record["parent"]
    require(seen, "empty checkpoint")
    require(prior is None or prior in seen, "previous trusted checkpoint absent from lineage")
    return {"ok": True, "records": len(seen), "scope": "DECLARED_BYTES_AND_ANCESTRY_ONLY"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--checkpoint", type=Path, required=True,
                        help="externally authenticated or independently retained checkpoint JSON")
    parser.add_argument("--previous-checkpoint", type=Path,
                        help="independently retained prior checkpoint required in the candidate lineage")
    args = parser.parse_args()
    try:
        previous = parse(args.previous_checkpoint.read_bytes()) if args.previous_checkpoint else None
        require(not args.previous_checkpoint or previous is not None, "empty previous checkpoint")
        print(json.dumps(verify(args.repo, parse(args.checkpoint.read_bytes()), previous), sort_keys=True))
    except (ValueError, TypeError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, sort_keys=True))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
