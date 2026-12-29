#!/usr/bin/env python3
"""Tracer preparation context and capture for Codex, with an explicit Dot bridge."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import time

from chat_feedback import KEEP, Notepad, begin, finish, dot_propose, dot_review, generation_instruction, require, ROOT


def codex_event(event, *, criterion=None, continuation=None, revision=None, projection_sources=(), correction_card=None):
    name = event.get('hook_event_name')
    if name not in ('UserPromptSubmit', 'Stop', 'Interrupt'):
        return {}
    session, turn = event.get('session_id'), event.get('turn_id')
    require(isinstance(session, str) and session and isinstance(turn, str) and turn,
            'Codex did not supply session and turn IDs')
    key = hashlib.sha256(json.dumps([session, turn]).encode()).hexdigest()
    ident = 'codex-turn:' + key
    folder = ROOT / 'state' / 'codex'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (hashlib.sha256(session.encode()).hexdigest() + '.sqlite')
    if name != 'UserPromptSubmit':
        require(path.is_file(), 'no preparation database for this Codex session')
    fresh = not path.exists()
    n = Notepad(path)
    try:
        if fresh:
            n.init('Ordinary-work memory for this Codex session',
                   ROOT / 'runtime/DAO_ENVIRONMENT_PLUS_NOTEPAD.md')
        events = n.history()
        entries = [e for e in events if e['kind'] == 'begin'
                   and e['packet']['context'] and e['packet']['context'][0]['id'] == ident]
        require(len(entries) <= 1, 'ambiguous Codex turn binding')
        if name == 'UserPromptSubmit':
            prompt = event.get('prompt')
            require(isinstance(prompt, str), 'Codex supplied no prompt text')
            if entries:
                require(entries[0]['packet']['context'][0]['content'] == prompt,
                        'this Codex turn ID is already bound to different prompt text')
                if n.state()['pending_packet_ref'] != entries[0]['seq']:
                    return {}
                packet = n.packet()
            else:
                packet = n.begin([{'id': ident, 'role': 'user', 'content': prompt}],
                        KEEP if criterion is None else criterion, feedback=False,
                        continue_criterion_ref=continuation, revise_criterion_ref=revision,
                        projection_sources=list(projection_sources), correction_card=correction_card)
            # Include explicitly selected context, never arbitrary prior prose.
            instruction = generation_instruction(packet, criterion, continuation)
            return {'hookSpecificOutput': {'hookEventName': name,
                                           'additionalContext': instruction}}
        else:
            require(entries, 'no matching preparation for this Codex turn')
            prior = entries[0]
            number = prior['turn']
            endings = [e for e in events if e.get('turn') == number and e['kind'] in ('finish', 'abort')]
            require(len(endings) <= 1, 'ambiguous Codex finish')
            if name == 'Interrupt':
                if not endings:
                    n.abort(number, 'Codex emitted Interrupt; no final reply recorded')
            else:
                reply = event.get('last_assistant_message')
                require(isinstance(reply, str), 'Codex supplied no assistant reply text')
                if endings:
                    require(endings[0]['kind'] == 'finish' and endings[0]['response'] == reply,
                            'Codex reported a different ending for this turn')
                else:
                    n.finish(number, reply)
    finally:
        n.close()
    return {}


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode', choices=['codex','dot-before','dot-after','dot-propose','dot-review'], default='codex')
    p.add_argument('--db', type=Path, default=ROOT/'state'/'operational.sqlite')
    p.add_argument('--request')
    selection = p.add_mutually_exclusive_group()
    selection.add_argument('--criterion')
    selection.add_argument('--continue-criterion', type=int)
    p.add_argument('--revise-criterion-ref', type=int)
    p.add_argument('--candidate')
    p.add_argument('--selected')
    p.add_argument('--disposition', choices=['keep','restore','revise','hold'])
    for stage in ('proposed','selected'):
        p.add_argument(f'--{stage}-criterion')
        p.add_argument(f'--{stage}-relationship', choices=['same','different'])
    p.add_argument('--source-event', type=int)
    p.add_argument('--source-block')
    p.add_argument('--basis')
    p.add_argument('--revised-criterion')
    p.add_argument('--recover', type=int)
    p.add_argument('--projection-source', action='append', default=[])
    p.add_argument('--correction-catalog'); p.add_argument('--correction-key')
    p.add_argument('--context-request', action='append', default=[])
    p.add_argument('--request-id')
    p.add_argument('--turn', type=int)
    p.add_argument('--reply')
    p.add_argument('--next-inference-note')
    args = p.parse_args()
    try:
        if args.mode == 'codex':
            event = json.load(sys.stdin)
            require(isinstance(event, dict), 'expected a Codex hook event object')
            from notepad import projection_ref, select_correction
            output = codex_event(event, criterion=args.criterion, continuation=args.continue_criterion,
                                 revision=args.revise_criterion_ref,
                                 projection_sources=[projection_ref(x) for x in args.projection_source],
                                 correction_card=select_correction(args.correction_catalog, args.correction_key))
        else:
            require(args.db.is_file(), 'the Dot Tracer database is missing')
            n = Notepad(args.db)
            try:
                if args.mode == 'dot-before':
                    require(args.request and (args.criterion or args.continue_criterion),
                            'request and a declaration or continuation reference are required')
                    output = begin(n, args)
                elif args.mode == 'dot-propose':
                    require(args.turn and args.request_id and args.candidate,
                            'turn, request ID and proposed reply file are required')
                    output = dot_propose(n, args)
                elif args.mode == 'dot-review':
                    require(args.turn and args.request_id and args.selected and args.disposition
                            and args.source_event and args.basis,
                            'turn, request ID, selected reply, disposition, source and basis are required')
                    output = dot_review(n, args)
                else:
                    require(args.turn and args.request_id and args.reply, 'turn, request ID and reply are required')
                    output = finish(n, args)
            finally:
                n.close()
        print(json.dumps(output, ensure_ascii=False))
    except (OSError, ValueError, sqlite3.Error) as exc:
        if args.mode != 'codex':
            p.exit(1, f'Tracer hook: {exc}\n')
        notice = f'Tracer did not record this Codex hook: {exc}'
        # Do not return a block/continue decision. Keep a visible local gap.
        gap_path = ROOT / 'state' / 'codex-hook-gaps.jsonl'
        try:
            gap_path.parent.mkdir(parents=True, exist_ok=True)
            with gap_path.open('a', encoding='utf-8') as file:
                file.write(json.dumps({'at': int(time.time()), 'reason': str(exc),
                                       'event': event.get('hook_event_name'), 'session_id': event.get('session_id'),
                                       'turn_id': event.get('turn_id')}) + '\n')
        except (OSError, NameError, AttributeError):
            pass
        print(json.dumps({'systemMessage': notice}))


if __name__ == '__main__':
    main()
