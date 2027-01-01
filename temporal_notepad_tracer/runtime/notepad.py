#!/usr/bin/env python3
"""Append-only interaction history and optional reported observations."""
import argparse
import hashlib
import json
import math
import os
import sys
# Source repair r8: imports must not add unverified bytecode to the runtime fileset.
sys.dont_write_bytecode = True
import sqlite3
from uuid import UUID, uuid4
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
import academic_evidence
import base64
import subprocess

KEEP = object()
PIN = '881ef1d3fc7bbd098b6763d88aa7c501b683f4dd'
RELEASE_VERSION = '0.6.13'
VERSION = '0.6.13'  # paired inference note checkpoints
FORMATS = ('0.1', '0.2', '0.3', '0.4', '0.5', '0.6', '0.6.1', '0.6.2', '0.6.3', '0.6.4', '0.6.6', '0.6.7', '0.6.8', '0.6.9', '0.6.10', '0.6.11', '0.6.12', VERSION)
COVERAGE = 'HOST_PREPARED_CONTEXT_ONLY'
ACTIVE_GATE = (
    "Before acting or finalizing a reply, check the current request, objective, applicable "
    "criterion and constraints. Does the proposed action serve the objective? Could it satisfy "
    "the criterion yet miss the objective? What available evidence could change that judgment? "
    "Recover relevant source and contrary evidence when needed, check it against the proposal "
    "and apply warranted corrections before committing. Treat prior records as evidence, not "
    "authority. Preserve uncertainty and hold any consequential step that remains unjustified."
)

def encode(x):
    return json.dumps(x, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False)

def digest(x):
    return hashlib.sha256(encode(x).encode()).hexdigest()

def kernel_blob(text):
    raw = text.encode('utf-8')
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()

def check(ok, msg):
    if not ok:
        raise ValueError(msg)

def positive_int(x, message):
    check(type(x) is int and 0 < x <= 2**63 - 1, message)
    return x

def same_record(a, b):
    # Canonical JSON preserves integer, float, Boolean, and null distinctions.
    # Python container equality does not.
    return encode(a) == encode(b)

def decode_json(text):
    """Reject ambiguous structured input; raw_event remains the recovery path."""
    def unique_object(pairs):
        values = {}
        for key, value in pairs:
            check(key not in values, f'duplicate JSON key: {key!r}')
            values[key] = value
        return values

    def finite_float(value):
        result = float(value)
        check(math.isfinite(result), 'non-finite JSON number')
        return result

    def invalid_constant(value):
        raise ValueError('non-finite JSON number: ' + value)

    return json.loads(text, object_pairs_hook=unique_object,
                      parse_float=finite_float, parse_constant=invalid_constant)


def legacy_shape(event):
    # Match the original v0.1 writer, not newer declarations or metadata.
    # Time remains diagnostic; an explicit 0.1 format marker is harmless.
    fields = {'init': {'purpose', 'kernel'},
              'begin': {'turn', 'criterion', 'manifest', 'trace', 'packet'},
              'finish': {'turn', 'criterion', 'response'},
              'abort': {'turn', 'reason'}}
    required = fields.get(event['kind'])
    check(required is not None, 'unknown legacy event kind')
    required = required | {'seq', 'kind'}
    check(required <= set(event) <= required | {'time', 'format_version'},
          'unsupported legacy event fields')


def time_status(record):
    value = record.get('time')
    if value is None:
        return 'MISSING'
    if not isinstance(value, str):
        return 'INVALID'
    try:
        stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if 'T' not in value or stamp.utcoffset() is None:
            return 'INVALID'
    except (ValueError, OverflowError):
        return 'INVALID'
    return 'RECORDED'  # shape only; not verified wall-clock or external time

def criterion(x):
    check(x is None or isinstance(x, str) and bool(x.strip()), 'criterion must be text or null')
    return x

def manifest(blocks, version=VERSION):
    check(isinstance(blocks, list), 'context must be an ordered list')
    seen = set()
    out = []
    for b in blocks:
        check(isinstance(b, dict) and set(b) == {'id', 'role', 'content'}, 'block requires id, role, content')
        check(all(isinstance(v, str) for v in b.values()), 'block values must be text')
        check(b['id'].strip() and b['id'] not in seen, 'duplicate or empty block id')
        seen.add(b['id'])
        entry = {'id': b['id'], 'role': b['role'], 'hash': digest(b)}
        if version in ('0.3', '0.4', '0.5', '0.6', '0.6.1', '0.6.2', '0.6.3', '0.6.4', '0.6.6', '0.6.7', '0.6.8', '0.6.9', '0.6.10', '0.6.11', '0.6.12', VERSION):
            entry['payload_hash'] = hashlib.sha256(b['content'].encode('utf-8')).hexdigest()
        out.append(entry)
    return out

def trace(old, new):
    a, b = ({v['id']: v for v in seq} for seq in (old, new))
    return {'added': [k for k in b if k not in a],
            'removed': [k for k in a if k not in b],
            'changed': [k for k in b if k in a and (a[k]['hash'] != b[k]['hash'] or a[k]['role'] != b[k]['role'])],
            'reordered': [k for k in a if k in b] != [k for k in b if k in a]}

def declaration(current):
    if current is KEEP:
        return {'status': 'NO_NEW_DECLARATION', 'value': None}
    return {'status': 'RELEASED' if current is None else 'DECLARED', 'value': criterion(current)}

def criterion_anchor(prepared, prior):
    if prepared and prepared.get('declaration', {}).get('status') != 'NO_NEW_DECLARATION':
        return historical(prepared)
    return prior


def identity_at(events, anchor):
    if not anchor or anchor['status'] != 'DECLARED':
        return None
    source = events[anchor['event_ref'] - 1]
    identity = source.get('criterion_identity')
    return {**identity, 'declaration_event_ref': source['seq']} if identity else None


def new_identity(events, anchor, d, revise_ref=None):
    prior = identity_at(events, anchor)
    if revise_ref is not None:
        check(type(revise_ref) is int and prior and revise_ref == prior['declaration_event_ref'],
              'revision must name the exact governing identified declaration')
        check(d['status'] == 'DECLARED' and d['value'] != anchor['value'], 'revision requires changed criterion text')
        return {'id': prior['id'], 'revision': prior['revision']+1, 'relation': 'revise', 'previous_event_ref': revise_ref}
    if d['status'] == 'DECLARED':
        return {'id': str(uuid4()), 'revision': 1, 'relation': 'replace' if prior else 'new',
                'previous_event_ref': prior['declaration_event_ref'] if prior else None}
    if d['status'] == 'RELEASED' and prior:
        return {'id': prior['id'], 'revision': prior['revision'], 'relation': 'release',
                'previous_event_ref': prior['declaration_event_ref']}
    return None


def validate_identity(meta, d, anchor, known, seen):
    check(isinstance(meta, dict) and set(meta) == {'id','revision','relation','previous_event_ref'},
          'invalid criterion identity fields')
    ident, rev, rel, previous = (meta[k] for k in ('id','revision','relation','previous_event_ref'))
    check(isinstance(ident, str) and str(UUID(ident)) == ident, 'invalid criterion ID')
    positive_int(rev, 'invalid criterion revision')
    if rel in ('new','replace'):
        check(d['status'] == 'DECLARED' and rev == 1 and ident not in seen,
              'invalid or duplicate new criterion identity')
        check((rel == 'new' and known is None and previous is None)
              or (rel == 'replace' and known is not None and type(previous) is int
                  and previous == known['declaration_event_ref']),
              'criterion replacement must point to the governing identified declaration')
        seen.add(ident)
        return
    check(anchor and anchor['status'] == 'DECLARED' and type(previous) is int and previous == anchor['event_ref'],
          'criterion identity predecessor is not governing')
    check(known is not None and ident == known['id'], 'criterion identity lineage mismatch')
    if rel == 'revise':
        check(d['status'] == 'DECLARED' and d['value'] != anchor['value'] and rev == known['revision']+1,
              'invalid criterion revision')
    else:
        check(rel == 'release' and d['status'] == 'RELEASED' and rev == known['revision'], 'invalid criterion release')


def projected_packet(events, prep):
    packet = prep['packet']
    binding = identity_at(events, criterion_anchor(prep, packet.get('prior_criterion')))
    output = {**packet, 'criterion_identity': binding} if binding else dict(packet)
    from evidence_authority import selection, criterion_provenance
    output['criterion_selection'] = selection(prep)
    # Current packets see later disputes. Historical callers pass only the
    # preparation prefix. The selected evidence below stays prefix-bound.
    output['criterion_provenance'] = criterion_provenance(events, criterion_anchor(prep, packet.get('prior_criterion')))
    # Historical validation stays available through event/raw-event; don't surface old prompts.
    output.pop('epistemic_gate', None)
    output.pop('kernel', None)
    # Discovery pointers are not permission to expose prior prose in the decision view.
    previous = output.get('previous_inference')
    if isinstance(previous, dict):
        output['previous_inference'] = {'closure_ref': previous.get('closure_ref')}
    record = prep.get('criterion_projection')
    if record is None:
        output['criterion_projection'] = {'status': 'PREPARATION_NOT_BOUND'}
    else:
        output['criterion_projection'] = {k: v for k, v in record.items() if k != 'formula'}
        output['criterion_projection']['selected_history'] = [
            projection_source(events[:prep['seq']-1], ref) for ref in record['historical_sources']]
        if record.get('correction') is not None:
            output['criterion_projection']['history_selection'] = 'EXPLICIT'
        output['criterion_projection']['supplied_inputs'] = output['criterion_projection'].pop('current_inputs')
        # Carry the same status to consumers that receive only this projection.
        output['criterion_projection']['criterion_provenance'] = output['criterion_provenance']
    # Guidance for the reader now, including when resuming an older preparation.
    # Never attribute this projection to the stored event or its original recipient.
    output['criterion_projection']['active_gate'] = {
        'instruction': ACTIVE_GATE, 'scope': 'CURRENT_GUIDANCE_ONLY',
        'review': 'UNOBSERVED'}
    return output


def historical(e):
    if e is None:
        return None
    d = None if e.get('format_version', '0.1') == '0.1' else e.get('declaration')
    # v0.1 conflated explicit declaration and carried value. Do not reconstruct intent.
    return {'event_ref': e['seq'], 'turn': e['turn'], 'kind': e['kind'],
            'status': d['status'] if d else 'LEGACY_DECLARATION_UNKNOWN',
            'value': d['value'] if d else e['criterion']}

def block_at(blocks, block_id):
    check(isinstance(block_id, str), 'source block id must be text')
    for b in blocks:
        if b['id'] == block_id:
            return b
    raise ValueError('unknown source block id')


def prior_event(events, ref, kinds):
    check(type(ref) is int and 1 <= ref <= len(events), 'invalid prior event reference')
    event = events[ref-1]
    check(event['seq'] == ref and event['kind'] in kinds, 'wrong source event kind')
    return event


def purpose_record(blocks, purpose, source_id):
    check((purpose is None) == (source_id is None), 'purpose and source block must be supplied together')
    if purpose is None:
        return None
    criterion(purpose)
    block_at(blocks, source_id)
    return {'value': purpose, 'source_block_id': source_id, 'status': 'PARTICIPANT_DECLARED'}


def observation_links(events, blocks, links):
    check(isinstance(links, list), 'observations must be a list')
    seen = set()
    for link in links:
        check(isinstance(link, dict) and set(link) == {'target_ref', 'source_block_id'}, 'observation requires target_ref and source_block_id')
        prior_event(events, link['target_ref'], ('finish', 'abort'))
        block_at(blocks, link['source_block_id'])
        key = (link['target_ref'], link['source_block_id'])
        check(key not in seen, 'duplicate observation link')
        seen.add(key)
    return links


def feedback_view(events, seq, index):
    source = prior_event(events, seq, ('begin',))
    links = source.get('observations', [])
    check(type(index) is int and 1 <= index <= len(links), 'unknown observation index')
    link = links[index-1]
    target = prior_event(events[:seq-1], link['target_ref'], ('finish', 'abort'))
    prepared = next(e for e in reversed(events[:target['seq']-1])
                    if e['kind'] == 'begin' and e['turn'] == target['turn'])
    return {'observation_ref': {'event_ref': seq, 'index': index},
            'relationship_status': 'PARTICIPANT_REPORTED',
            'source_block': block_at(source['packet']['context'], link['source_block_id']),
            'target_preparation_ref': prepared['seq'],
            'target_purpose': prepared.get('purpose'),
            'target_prepared_criterion': historical(prepared),
            'target_prior_criterion': prepared['packet'].get('prior_criterion'),
            'target_closure_ref': target['seq'], 'target_closure_kind': target['kind'],
            'target_closure_criterion': historical(target) if target['kind'] == 'finish' else None,
            'target_visible_response': target.get('response'),
            'target_abort_reason': target.get('reason'),
            'external_effect': 'UNKNOWN', 'provider_delivery': 'UNKNOWN'}


def recover_feedback(events, selections):
    check(isinstance(selections, list), 'feedback selections must be a list')
    result, seen = [], set()
    for selection in selections:
        check(isinstance(selection, dict) and set(selection) == {'event_ref', 'index'}, 'invalid feedback selector')
        view = feedback_view(events, selection['event_ref'], selection['index'])
        key = (selection['event_ref'], selection['index'])
        check(key not in seen, 'duplicate feedback selection')
        seen.add(key)
        result.append(view)
    return result


LEGACY_GATE_DIGESTS = {'0.6.1': '93cf49291ca89cbbde9337dd6ccac52829f9efe0fead6e7c02cf99e5f070d971', '0.6.2': 'f820fa16b8a0ae10aecb5c0aa45b569d76fe5a924b27e2a623e6f936ec57db57', '0.6.3': 'bf198f81c42c4e82e1b36539f9b14a21fbd872436bd4cfaaed763ada0f78fed3', '0.6.4': 'ae361a9102ffbb1d6f6ed0d7f05177a2a17afe76cc43074421c7359bf7c8a9ed', '0.6.6': '2d165a2c68a16ee938c8e61941b14089f69050bf2383fa35f1eedec1f4b4eb25', '0.6.7': 'a93fefc493b6d4d59f5c3efee02c7bfc648ba72a505e90665597b0c565e6e5c4', '0.6.8': '02443aef234e4a740f66a779dec263c7164c67edabda07b78faeee45398af864', '0.6.9': 'af853d2190dd445e49aa9065b1d4210c7591249ed754ab385f951fa5b7d50432', '0.6.10': '1e81c46daf50863184315b36760b3118b0b83c4bc1ac4050093e2afab0c575f7', '0.6.11': '1e81c46daf50863184315b36760b3118b0b83c4bc1ac4050093e2afab0c575f7', '0.6.12': '1e81c46daf50863184315b36760b3118b0b83c4bc1ac4050093e2afab0c575f7', '0.6.13': '1e81c46daf50863184315b36760b3118b0b83c4bc1ac4050093e2afab0c575f7'}
LEGACY_FORM_DIGEST = 'cd06186672b517e2cd80ec0e0b7d35b1e73507d30e6f4b360b1dea9363dec26d'


def history_turn(preparation, closure):
    if preparation is None:
        return None
    return {'preparation_ref': preparation['seq'], 'turn': preparation['turn'],
            'purpose': preparation.get('purpose'), 'criterion': historical(preparation),
            'context': preparation['packet']['context'],
            'closure_ref': closure['seq'] if closure else None,
            'closure_kind': closure['kind'] if closure else None,
            'response': closure.get('response') if closure else None,
            'abort_reason': closure.get('reason') if closure else None,
            'closure_criterion': historical(closure) if closure and closure['kind'] == 'finish' else None}


def history_review(events, prepared, completed, closed, closure, blocks=None, links=None):
    # Deterministic evidence, not model-selected relevance or a review receipt.
    # All explicitly linked feedback is recovered without a per-turn opt-in.
    reports = [feedback_view(events, e['seq'], i)
               for e in events if e['kind'] == 'begin'
               for i in range(1, len(e.get('observations', [])) + 1)]
    # Resolve feedback arriving in the current preparation too, with its real
    # prospective append reference. No model judgment is manufactured.
    current_reports = []
    if links:
        source = {'seq': len(events)+1, 'kind': 'begin', 'observations': links,
                  'packet': {'context': blocks}}
        current_reports = [feedback_view(events + [source], source['seq'], i)
                           for i in range(1, len(links)+1)]
    return {'source_scope': 'LOCAL_RECORDED_HISTORY_ONLY',
            'through_event_ref': events[-1]['seq'],
            'original_purpose_ref': events[0]['seq'],
            'last_completed_turn': history_turn(completed, closed),
            'other_latest_preparation': history_turn(prepared, closure) if prepared is not completed else None,
            'participant_reported_feedback': reports,
            'current_reported_feedback': current_reports,
            'earlier_source_access': 'history / event / raw-event',
            'external_history_coverage': 'UNKNOWN',
            'review_performed': 'UNKNOWN'}


def action_record(events, target_ref, name, arguments, origin):
    target = prior_event(events, target_ref, ('begin',))
    check(isinstance(name, str) and name.strip(), 'action name required')
    check(origin in ('LOCAL_EXECUTION', 'PARTICIPANT_IMPORTED'), 'invalid action origin')
    encode(arguments)
    return {'target_preparation_ref': target_ref, 'turn': target['turn'],
            'name': name, 'arguments': arguments, 'origin': origin}


def action_result_record(events, start_ref, status, result):
    start = prior_event(events, start_ref, ('action_start',))
    check(status in ('RETURNED', 'RAISED', 'UNKNOWN'), 'invalid action result status')
    check(not any(e['kind'] == 'action_result' and e['action']['start_ref'] == start_ref
                  for e in events), 'action already has a result')
    encode(result)
    return {'start_ref': start_ref, 'target_preparation_ref': start['action']['target_preparation_ref'],
            'turn': start['action']['turn'], 'origin': start['action']['origin'],
            'status': status, 'result': result}



def local_start_shape(action):
    args = action.get('arguments')
    return (action.get('origin') == 'LOCAL_EXECUTION' and
            action.get('name') == 'subprocess.run' and isinstance(args, dict) and
            set(args) == {'argv', 'cwd'} and isinstance(args['argv'], list) and
            bool(args['argv']) and all(isinstance(x, str) and chr(0) not in x for x in args['argv']) and
            isinstance(args['cwd'], str) and bool(args['cwd']))


def local_result_shape(action):
    result = action.get('result')
    if not isinstance(result, dict):
        return False
    if action.get('status') == 'RAISED':
        return (set(result) == {'type', 'message'} and
                isinstance(result['type'], str) and bool(result['type']) and
                isinstance(result['message'], str))
    if action.get('status') != 'RETURNED' or set(result) != {'returncode', 'stdout_base64', 'stderr_base64'}:
        return False
    if type(result['returncode']) is not int:
        return False
    for key in ('stdout_base64', 'stderr_base64'):
        value = result[key]
        if not isinstance(value, str):
            return False
        try:
            if base64.b64encode(base64.b64decode(value, validate=True)).decode('ascii') != value:
                return False
        except (ValueError, TypeError):
            return False
    return True


def capability_filter(claim, observed_claims):
    """Exact typed observation membership; no language interpretation."""
    return any(same_record(claim, fact) for fact in observed_claims)


def operational_boundary(events, preparation, claims=None, version=VERSION):
    """Derive only scoped writer-recorded execution facts from the existing history."""
    claims = [] if claims is None else claims
    check(isinstance(claims, list), 'operational claims must be a JSON list')
    encode(claims)
    ref = preparation['seq'] if preparation else None
    starts = {}
    observations = []
    imported = []
    historical = []
    for event in events:
        if event['kind'] not in ('action_start', 'action_result'):
            continue
        action = event['action']
        if action['target_preparation_ref'] != ref:
            continue
        if action['origin'] != 'LOCAL_EXECUTION':
            imported.append(event['seq'])
            continue
        # Old records remain recoverable but do not acquire new boundary status.
        if event.get('format_version') not in ('0.6.12', version):
            historical.append(event['seq'])
            continue
        if event['kind'] == 'action_start':
            if local_start_shape(action):
                starts[event['seq']] = action
            continue
        start_ref = action['start_ref']
        if start_ref not in starts or not local_result_shape(action):
            historical.append(event['seq'])
            continue
        start = starts.pop(start_ref)
        fact = {'kind': 'LOCAL_PROCESS_RETURNED' if action['status'] == 'RETURNED' else 'LOCAL_WRAPPER_RAISED',
                'start_ref': start_ref, 'result_ref': event['seq'],
                'start_sha256': digest(start), 'result_sha256': digest(action['result'])}
        if action['status'] == 'RETURNED':
            fact['returncode'] = action['result']['returncode']
        observations.append(fact)
    return {'scope': 'TRACER_WRITER_RECORDED_LOCAL_EXECUTION_ONLY',
            'through_event_ref': events[-1]['seq'], 'preparation_ref': ref,
            'observations': observations,
            'unmatched_local_start_refs': list(starts),
            'participant_import_refs': imported, 'historical_or_unbound_refs': historical,
            'admitted': [c for c in claims if capability_filter(c, observations)],
            'not_established': [c for c in claims if not capability_filter(c, observations)]}


def inference_note(note):
    check(note is None or isinstance(note, str), 'inference note must be text or null')
    return note


def previous_inference(closure):
    return {'closure_ref': closure['seq'] if closure else None,
            'note': inference_note(closure.get('next_inference_note')) if closure else None}


def cycle_source(events, ref):
    check(isinstance(ref, dict) and set(ref) == {'event_ref', 'block_id'}, 'invalid cycle evidence reference')
    e = prior_event(events, ref['event_ref'], ('begin', 'finish', 'abort', 'action_start', 'action_result'))
    if e['kind'] in ('action_start', 'action_result'):
        check(ref['block_id'] is None, 'action evidence requires null block_id')
        return {'reference': ref, 'kind': e['kind'], 'source': e['action']}
    if e['kind'] == 'begin':
        return {'reference': ref, 'kind': 'prepared_block',
                'source': block_at(e['packet']['context'], ref['block_id'])}
    check(ref['block_id'] is None, 'closure evidence requires null block_id')
    return {'reference': ref, 'kind': 'visible_response' if e['kind'] == 'finish' else 'reported_abort',
            'source': e['response'] if e['kind'] == 'finish' else e['reason']}


def projection_ref(value):
    seq, sep, block = value.partition(':')
    check(seq.isdecimal() and int(seq) > 0 and (not sep or block.strip()),
          'projection source must be SEQ or SEQ:BLOCK_ID')
    return {'event_ref': int(seq), 'block_id': block if sep else None}


def projection_source(events, ref):
    number = ref.get('event_ref') if isinstance(ref, dict) else None
    if (type(number) is int and 0 < number <= len(events)
            and ref.get('block_id') == '@note'
            and events[number - 1]['kind'] in ('finish', 'abort')):
        e = prior_event(events, number, ('finish', 'abort'))
        check(set(ref) == {'event_ref','block_id'} and e.get('next_inference_note') is not None,
              'selected event has no recorded next-inference note')
        return {'reference': ref, 'kind': 'recorded_note', 'source': e['next_inference_note']}
    return cycle_source(events, ref)


def criterion_projection(prefix, prep, governing, refs, correction=None, *, schema=2, replay=False):
    # Bind a prepared view; never invent a criterion, historical selection or use.
    check(isinstance(refs, list), 'projection sources must be a list')
    anchor = criterion_anchor(prep, governing)
    declared = anchor is not None and anchor['status'] == 'DECLARED'
    check(declared or not refs, 'historical projection sources require a governing declaration')
    for index, ref in enumerate(refs):
        projection_source(prefix, ref) if schema == 2 else cycle_source(prefix, ref)
        check(ref not in refs[:index], 'duplicate projection source')
    current = ([{'event_ref': prep['seq'], 'block_id': b['id']}
                for b in prep['packet']['context']] if declared else [])
    feedback = prep.get('feedback_selections', []) if declared else []
    cycles = prep.get('cycle_selections', []) if declared else []
    record = {'schema': schema,
            'status': ('BOUND' if declared else 'NO_DECLARED_CRITERION'),
            'history_through_event': prep['seq'] - 1,
            'criterion': anchor if declared else None,
            'criterion_identity': identity_at(prefix + [prep], anchor) if declared else None,
            'current_inputs': current, 'historical_sources': refs,
            'feedback_selections': feedback, 'cycle_selections': cycles,
            'history_selection': ('EXPLICIT' if refs or feedback or cycles else 'NOT_RECORDED'),
            'semantic_relevance': 'NOT_EVALUATED', 'provider_use': 'UNKNOWN'}
    if schema == 2:
        record['correction'] = check_correction(prefix, record['criterion_identity'], correction, replay=replay)
    return record


def check_correction(prefix, governing, card, *, replay=False):
    if card is None:
        return None
    check(isinstance(card, dict) and set(card) == {'criterion','mistake','correction'},
          'invalid correction card')
    expected = {k: governing[k] for k in ('id','revision','declaration_event_ref')} if governing else None
    check(expected is not None and same_record(expected, card['criterion']),
          'correction does not match governing criterion revision')
    from integrations.pre_reply.pre_reply import verify_record
    a, b = card['mistake'], card['correction']
    check(a['role'] == 'assistant' and b['role'] == 'user' and a['finish_event'] < b['finish_event'],
          'correction must follow the mistaken reply')
    # Replay retains C3's source relation. Current use must also qualify the
    # occurrence against all claims, including those outside this pair.
    return {'criterion': expected,
            'mistake': verify_record(prefix, a, len(prefix), replay=replay),
            'correction': verify_record(prefix, b, len(prefix), replay=replay)}


def select_correction(path, key):
    check((path is None) == (key is None), 'correction catalog and key must be supplied together')
    if path is None:
        return None
    catalog = decode_json(Path(path).read_text(encoding='utf-8'))
    check(isinstance(catalog, dict) and catalog.get('schema') == 'pre-reply/v2',
          'criterion-scoped correction catalog required')
    check(key in catalog['cards'], 'unknown correction key')
    return catalog['cards'][key]


def cycle_record(events, target_ref, steps, version=VERSION):
    target = prior_event(events, target_ref, ('begin',))
    legacy = version == '0.5'
    check(version in ('0.5', '0.6', '0.6.1', '0.6.2', '0.6.3', '0.6.4', '0.6.6', '0.6.7', '0.6.8', '0.6.9', '0.6.10', '0.6.11', '0.6.12', VERSION), 'unsupported sequence format')
    check(isinstance(steps, list) and len(steps) >= (2 if legacy else 1),
          'legacy cycle needs base and expansion' if legacy else 'sequence needs at least one observation')
    for i, step in enumerate(steps):
        check(isinstance(step, dict) and set(step) == {'form', 'observation', 'judgment_effect', 'evidence'}, 'invalid cycle step')
        if legacy:
            check(isinstance(step['form'], str) and step['form'].strip(), 'form must be nonempty text')
        else:
            criterion(step['form'])
        criterion(step['observation'])
        check(legacy or step['form'] is not None or step['observation'] is not None,
              'representation or observation text required')
        check(step['judgment_effect'] in ('UNKNOWN', 'CHANGE_REPORTED', 'NO_MATERIAL_CHANGE_REPORTED'), 'invalid reported judgment effect')
        check(isinstance(step['evidence'], list), 'evidence must be a list')
        seen = set()
        for ref in step['evidence']:
            cycle_source(events, ref)
            key = (ref['event_ref'], ref['block_id'])
            check(key not in seen, 'duplicate cycle evidence reference')
            seen.add(key)
        if step['judgment_effect'] != 'UNKNOWN':
            check(step['observation'] is not None and step['evidence'], 'reported effect needs observation and evidence reference')
        if legacy:
            if i == 0:
                check(digest(step['form']) == LEGACY_FORM_DIGEST, 'cycle must start at base form')
            elif i != len(steps)-1 or len(steps) == 2:
                check(digest(step['form']) != LEGACY_FORM_DIGEST, 'base return terminates cycle; use a separate record')
    # Historical v0.5 contract only. New records do not classify return.
    status = ('RETURN_RECORDED' if digest(steps[-1]['form']) == LEGACY_FORM_DIGEST else 'NO_RETURN_RECORDED') if legacy else 'NOT_EVALUATED'
    return {'target_preparation_ref': target_ref, 'turn': target['turn'], 'steps': steps,
            'representation_status': status,
            'relationship_status': 'PARTICIPANT_REPORTED', 'provider_delivery': 'UNKNOWN'}


def cycle_view(events, seq):
    e = prior_event(events, seq, ('cycle',))
    prefix = events[:seq-1]
    c = e['cycle']
    target = prior_event(prefix, c['target_preparation_ref'], ('begin',))
    closure = next((x for x in prefix[target['seq']:] if x['kind'] in ('finish', 'abort') and x['turn'] == target['turn']), None)
    return {'cycle_ref': seq, 'cycle': c, 'target_purpose': target.get('purpose'),
            'target_criterion': historical(target), 'target_prior_criterion': target['packet'].get('prior_criterion'),
            'target_closure_ref_at_recording': closure['seq'] if closure else None,
            'evidence_by_step': [[cycle_source(prefix, ref) for ref in step['evidence']] for step in c['steps']]}


def recover_cycles(events, selections):
    check(isinstance(selections, list), 'cycle selections must be a list')
    views, seen = [], set()
    for ref in selections:
        v = cycle_view(events, ref)
        check(ref not in seen, 'duplicate cycle selection')
        seen.add(ref)
        views.append(v)
    return views


def decision_binding(events, preparation, decisions, version=VERSION):
    """Record participant-reported justification, not verified semantic sufficiency."""
    check(isinstance(decisions, list), 'decisions must be a list')
    reports = []
    for d in decisions:
        check(isinstance(d, dict) and set(d) == {'decision', 'rationale', 'evidence', 'status'},
              'decision requires decision, rationale, evidence, status')
        for k in ('decision', 'rationale'):
            check(isinstance(d[k], str) and d[k].strip(), 'decision and rationale require text')
        check(d['status'] in ('JUSTIFICATION_REPORTED', 'INSUFFICIENT_EVIDENCE'), 'invalid decision status')
        check(isinstance(d['evidence'], list), 'decision evidence must be a list')
        check(d['status'] != 'JUSTIFICATION_REPORTED' or d['evidence'], 'reported justification needs evidence')
        sources = []
        seen = set()
        for ref in d['evidence']:
            check(isinstance(ref, dict) and (set(ref) == {'event_ref', 'block_id'} or
                  (version in ('0.6.6', '0.6.7', '0.6.8', '0.6.9', '0.6.10', '0.6.11', '0.6.12', VERSION) and set(ref) == {'event_ref', 'block_id', 'excerpt'})), 'invalid decision reference')
            basic_ref = {k: ref[k] for k in ('event_ref', 'block_id')}
            e = prior_event(events, ref['event_ref'], ('init', 'begin', 'finish', 'abort') + (('action_start', 'action_result') if version in ('0.6.11', '0.6.12', VERSION) else ()))
            if e['kind'] == 'init':
                check(ref['block_id'] is None, 'init evidence requires null block_id')
                source = {'reference': ref, 'kind': 'original_purpose', 'source': e['purpose']}
            else:
                source = projection_source(events, basic_ref)
            if version in ('0.6.6', '0.6.7', '0.6.8', '0.6.9', '0.6.10', '0.6.11', '0.6.12', VERSION):
                matched = next((m for m in e.get('packet', {}).get('academic_sources', [])
                                if m['block_id'] == ref['block_id']), None) if e['kind'] == 'begin' and e.get('format_version') in ('0.6.6', '0.6.7', '0.6.8', '0.6.9', '0.6.10', '0.6.11', '0.6.12', VERSION) else None
                source['origin'] = e['action']['origin'] if e['kind'] in ('action_start', 'action_result') else ('HOST_RETRIEVAL_RECORDED' if matched else 'LOCAL_OR_PARTICIPANT_REPORTED')
                source['academic_source'] = matched
                source['exposure'] = 'CURRENT_PREPARATION' if e['seq'] == preparation['seq'] else 'PRIOR_RECORD'
                if 'excerpt' in ref:
                    check(matched is not None, 'academic excerpt requires recorded host retrieval')
                    excerpt = ref['excerpt']
                    check(isinstance(excerpt, str) and excerpt.strip() and excerpt in source['source']['content'],
                          'academic excerpt not present in retrieved source')
                    source['excerpt'] = excerpt
            key = (ref['event_ref'], ref['block_id'])
            check(key not in seen, 'duplicate decision evidence reference')
            seen.add(key)
            sources.append(source)
        reports.append({**d, 'resolved_sources': sources})
    return {'preparation_ref': preparation['seq'],
            'status': 'PARTICIPANT_REPORTED' if reports else 'NOT_RECORDED',
            'decisions': reports, 'semantic_support': 'NOT_EVALUATED',
            'decision_coverage': 'UNKNOWN', 'provider_delivery': 'UNKNOWN'}


def evidence_history(events):
    return [{'closure_ref': e['seq'], 'turn': e['turn'], 'kind': e['kind'],
             'binding': e.get('evidence_binding'),
             'status': e.get('evidence_binding', {}).get('status', 'LEGACY_NOT_RECORDED')}
            for e in events if e['kind'] in ('finish', 'abort')]


def _history_ref(preparation, closure):
    if preparation is None:
        return None
    return {'preparation_ref': preparation['seq'], 'turn': preparation['turn'],
            'closure_ref': closure['seq'] if closure else None,
            'closure_kind': closure['kind'] if closure else None}


def compact_history_review(events, prepared, completed, closed, closure, links=None):
    feedback_count = 0
    latest_feedback_ref = None
    for event in events:
        if event['kind'] != 'begin':
            continue
        count = len(event.get('observations', []))
        if count:
            feedback_count += count
            latest_feedback_ref = {'event_ref': event['seq'], 'index': count}
    current_refs = []
    if links:
        event_ref = len(events) + 1
        current_refs = [{'event_ref': event_ref, 'index': i,
                         'target_ref': link['target_ref'], 'source_block_id': link['source_block_id']}
                        for i, link in enumerate(links, 1)]
    return {'source_scope': 'LOCAL_RECORDED_HISTORY_INDEX_ONLY',
            'through_event_ref': events[-1]['seq'],
            'original_purpose_ref': events[0]['seq'],
            'last_completed_turn': _history_ref(completed, closed),
            'other_latest_preparation': _history_ref(prepared, closure) if prepared is not completed else None,
            'participant_reported_feedback_count': feedback_count,
            'latest_participant_feedback_ref': latest_feedback_ref,
            'current_reported_feedback_refs': current_refs,
            'earlier_source_access': 'resume / history / event / raw-event / feedback',
            'external_history_coverage': 'UNKNOWN', 'review_performed': 'UNKNOWN'}


def compact_evidence_history(events):
    closures = [e for e in events if e['kind'] in ('finish', 'abort')]
    if not closures:
        return {'closure_count': 0, 'latest_closure': None,
                'earlier_source_access': 'resume / history / event / raw-event'}
    event = closures[-1]
    binding = event.get('evidence_binding') or {}
    return {'closure_count': len(closures),
            'latest_closure': {'closure_ref': event['seq'], 'turn': event['turn'], 'kind': event['kind'],
                               'preparation_ref': binding.get('preparation_ref'),
                               'status': binding.get('status', 'LEGACY_NOT_RECORDED'),
                               'decision_count': len(binding.get('decisions', [])) if isinstance(binding.get('decisions'), list) else 0},
            'earlier_source_access': 'resume / history / event / raw-event'}


class Notepad:
    def __init__(self, path, readonly=False):
        self.source_path = path
        if not readonly and os.fspath(path) != ':memory:':
            # Set permissions at creation, not afterward. Never chmod an existing DB.
            try:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                pass
            else:
                os.close(fd)
        self.db = sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro' if readonly else path,
                                  uri=readonly, isolation_level=None, timeout=10)
        if not readonly:
            self.db.execute('PRAGMA synchronous=FULL')
            self.db.execute('CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY, body TEXT NOT NULL)')

    def close(self): self.db.close()

    @contextmanager
    def atomic(self):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            yield
            self.db.execute('COMMIT')
        except BaseException:
            self.db.execute('ROLLBACK')
            raise

    def _events(self, through=None):
        query = 'SELECT seq, body FROM events'
        rows = self.db.execute(query + ' ORDER BY seq') if through is None else self.db.execute(query + ' WHERE seq<=? ORDER BY seq', (through,))
        try:
            for n, body in rows:
                record = decode_json(body)
                check(isinstance(record, dict) and 'seq' not in record, 'invalid stored event object')
                yield dict(seq=n, **record)
        finally:
            rows.close()

    def history(self, through=None):
        return list(self._events(through))

    def raw_event(self, seq):
        positive_int(seq, 'invalid event reference')
        row = self.db.execute('SELECT CAST(body AS BLOB) FROM events WHERE seq=?', (seq,)).fetchone()
        check(row is not None, 'unknown event reference')
        return row[0]

    def event(self, seq):
        positive_int(seq, 'invalid event reference')
        row = self.db.execute('SELECT body FROM events WHERE seq=?', (seq,)).fetchone()
        check(row is not None, 'unknown event reference')
        record = decode_json(row[0])
        check(isinstance(record, dict) and 'seq' not in record, 'invalid stored event object')
        return dict(seq=seq, **record)

    def append(self, kind, data):
        body = {'format_version': VERSION, 'kind': kind, 'time': datetime.now(timezone.utc).isoformat(), **data}
        return self.db.execute('INSERT INTO events(body) VALUES (?)', (encode(body),)).lastrowid

    def init(self, purpose, kernel=None):
        check(isinstance(purpose, str) and purpose.strip(), 'purpose required')
        text = None
        if kernel is not None:
            raw = Path(kernel).read_bytes()
            check(hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest() == PIN, 'kernel pin mismatch')
            text = raw.decode('utf-8')
        with self.atomic():
            check(not self.history(), 'already initialized; use a new run for a new purpose')
            self.append('init', {'purpose': purpose, 'kernel': text, 'kernel_git_blob': kernel_blob(text) if text is not None else None})

    def _kernel_ref(self, init):
        text = init['kernel']
        check(text is None or isinstance(text, str), 'invalid retained kernel')
        actual = kernel_blob(text) if text is not None else None
        check(actual is None or actual == PIN, 'retained kernel pin mismatch')
        if init.get('format_version') in ('0.3', '0.4', '0.5', '0.6', '0.6.1', '0.6.2', '0.6.3', '0.6.4', '0.6.6', '0.6.7', '0.6.8', '0.6.9', '0.6.10', '0.6.11', '0.6.12', VERSION):
            check(init['kernel_git_blob'] == actual, 'retained kernel binding mismatch')
        return {'event_ref': init['seq'], 'git_blob': actual} if actual is not None else None

    def _replay(self, events):
        check(events and events[0]['kind'] == 'init', 'initialize first')
        init = events[0]
        check(init['seq'] == 1, 'invalid init sequence')
        check(init.get('format_version', '0.1') in FORMATS, 'unknown init format')
        if init.get('format_version', '0.1') == '0.1':
            legacy_shape(init)
        check(isinstance(init['purpose'], str) and init['purpose'].strip(), 'invalid run purpose')
        kr = self._kernel_ref(init)
        prepared = completed = closed = prior = prepared_prior = closure = None
        pending = False
        previous_version = init.get('format_version', '0.1')
        seen_criterion_ids = set()
        for expected_seq, e in enumerate(events[1:], 2):
            check(e['seq'] == expected_seq, 'noncontiguous event history')
            version = e.get('format_version', '0.1')
            check(version in FORMATS and FORMATS.index(version) >= FORMATS.index(previous_version), 'unknown or regressed record format')
            previous_version = version
            kind = e['kind']
            if version == '0.1':
                legacy_shape(e)
            if kind == 'cycle' and version in ('0.5', '0.6', '0.6.1', '0.6.2', '0.6.3', '0.6.4', '0.6.6', '0.6.7', '0.6.8', '0.6.9', '0.6.10', '0.6.11', '0.6.12', VERSION):
                c = e['cycle']
                check(encode(c) == encode(cycle_record(events[:expected_seq-1], c['target_preparation_ref'], c['steps'], version=version)), 'invalid cycle record')
                continue
            if kind in ('action_start', 'action_result') and version in ('0.6.11', '0.6.12', VERSION):
                check(set(e) == {'seq', 'kind', 'format_version', 'time', 'action'}, 'invalid action event fields')
                a = e['action']
                prefix = events[:expected_seq-1]
                if kind == 'action_start':
                    expected = action_record(prefix, a['target_preparation_ref'], a['name'], a['arguments'], a['origin'])
                    if a['origin'] == 'LOCAL_EXECUTION':
                        check(pending and prepared['seq'] == a['target_preparation_ref'], 'local execution requires pending target')
                    if a['name'] == 'local_criterion_observation_v1':
                        check(pending and prepared['seq'] == a['target_preparation_ref']
                              and a['origin'] == 'PARTICIPANT_IMPORTED', 'invalid local criterion observation target')
                        observation = a['arguments']
                        check(set(observation) == {'criterion','relationship','source','basis','criterion_identity','invocation'},
                              'invalid local criterion observation fields')
                        p = prepared.get('criterion_projection', {})
                        check(p.get('criterion_identity') is not None
                              and same_record(observation['criterion_identity'], p['criterion_identity']),
                              'local observation criterion does not match')
                        check(observation['relationship'] in ('SAME_REPORTED','DIFFERENT_REPORTED')
                              and all(isinstance(observation[k], str) and observation[k].strip() for k in ('criterion','basis'))
                              and observation['source'] in p['current_inputs'] + p['historical_sources'],
                              'invalid observation comparison or source')
                        projection_source(prefix, observation['source'])
                else:
                    expected = action_result_record(prefix, a['start_ref'], a['status'], a['result'])
                check(same_record(a, expected), 'invalid action record')
                if version in ('0.6.12', VERSION) and a['origin'] == 'LOCAL_EXECUTION':
                    check(local_start_shape(a) if kind == 'action_start' else local_result_shape(a), 'invalid local execution payload')
                continue
            check(kind in ('begin','finish','abort'), 'unknown event kind')
            positive_int(e['turn'], 'invalid turn')
            if kind in ('begin','finish'):
                if version == '0.1':
                    criterion(e['criterion'])
                else:
                    d = e['declaration']
                    check(d == declaration(KEEP if d['status'] == 'NO_NEW_DECLARATION' else d['value']), 'invalid declaration')
                    if 'criterion_identity' in e:
                        check(version == VERSION, 'criterion identity requires current record format')
                        governing = prior if kind == 'begin' else prepared_prior
                        validate_identity(e['criterion_identity'], d, governing, identity_at(events, governing), seen_criterion_ids)
            if kind == 'begin':
                check(not pending and e['turn'] == (prepared['turn'] + 1 if prepared else 1), 'invalid begin transition')
                packet = e['packet']
                check(type(packet['turn']) is int and packet['turn'] == e['turn'], 'packet turn mismatch')
                if version == '0.1':
                    check(packet['criterion'] == e['criterion'], 'legacy packet criterion mismatch')
                    check(packet['purpose'] == init['purpose'], 'legacy packet purpose mismatch')
                    check(packet['kernel'] == init['kernel'], 'legacy packet kernel mismatch')
                    check(same_record(packet['last_output_ref'], closed['seq'] if closed else None),
                          'legacy packet output reference mismatch')
                    check(set(packet) == {'turn', 'purpose', 'criterion', 'kernel', 'context',
                                          'last_output_ref', 'trace', 'coverage'},
                          'unsupported legacy packet fields')
                    current_manifest = manifest(packet['context'], '0.1')
                    check(same_record(e['manifest'], current_manifest), 'legacy manifest mismatch')
                    # Original writer compared against the latest preparation,
                    # including an aborted one. Null visible trace is authentic.
                    prior_manifest = manifest(prepared['packet']['context'], '0.1') if prepared else []
                    expected_delta = trace(prior_manifest, current_manifest)
                    check(same_record(e.get('trace'), expected_delta), 'legacy event trace mismatch')
                    check(packet['trace'] is None or same_record(packet['trace'], expected_delta),
                          'legacy packet trace mismatch')
                    check(packet['coverage'] == COVERAGE, 'unsupported legacy packet coverage')
                else:
                    check(e['manifest'] == manifest(packet['context'], version), 'manifest mismatch')
                    comparisons = {name: {'event_ref': base['seq'] if base else None,
                                         'delta': trace(base['manifest'], e['manifest']) if base else None}
                                   for name, base in [('latest_preparation', prepared), ('last_completed_preparation', completed)]}
                    check(encode(e['comparisons']) == encode(comparisons), 'invalid recorded comparison baseline/delta')
                    expected = {'format_version': version, 'turn': e['turn'], 'original_run_purpose': init['purpose'],
                                'current_purpose': None, 'current_declaration': e['declaration'], 'prior_criterion': prior,
                                'kernel_ref': kr, 'context': packet['context'], 'last_output_ref': closed['seq'] if closed else None,
                                'comparisons': comparisons if packet['comparisons'] is not None else None,
                                'coverage': COVERAGE, 'provider_delivery': 'UNKNOWN'}
                    if version in ('0.4', '0.5', '0.6', '0.6.1', '0.6.2', '0.6.3', '0.6.4', '0.6.6', '0.6.7', '0.6.8', '0.6.9', '0.6.10', '0.6.11', '0.6.12', VERSION):
                        prefix = events[:expected_seq-1]
                        purpose = e['purpose']
                        if purpose is not None:
                            check(isinstance(purpose, dict), 'invalid purpose record')
                            check(encode(purpose) == encode(purpose_record(packet['context'], purpose['value'], purpose['source_block_id'])), 'invalid purpose record')
                        links = observation_links(prefix, packet['context'], e['observations'])
                        recovered = recover_feedback(prefix, e['feedback_selections'])
                        expected.update(current_purpose=purpose['value'] if purpose else None,
                                        purpose_declaration=purpose, observations=links,
                                        recovered_feedback=recovered)
                    if version in ('0.5', '0.6', '0.6.1', '0.6.2', '0.6.3', '0.6.4', '0.6.6', '0.6.7', '0.6.8', '0.6.9', '0.6.10', '0.6.11', '0.6.12', VERSION):
                        expected['recovered_cycles'] = recover_cycles(events[:expected_seq-1], e['cycle_selections'])
                    if version in ('0.6.1', '0.6.2', '0.6.3', '0.6.4', '0.6.6', '0.6.7', '0.6.8', '0.6.9', '0.6.10', '0.6.11', '0.6.12', VERSION):
                        if e.get('criterion_projection', {}).get('schema') != 2:
                            gate = packet.get('epistemic_gate')
                            check(digest(gate) == LEGACY_GATE_DIGESTS[version], 'invalid historical gate')
                            expected['epistemic_gate'] = gate
                    if version in ('0.6.2', '0.6.3', '0.6.4', '0.6.6'):
                        expected['history_review'] = history_review(events[:expected_seq-1], prepared, completed, closed, closure, packet['context'], links)
                        check(same_record(packet.get('history_review'), expected['history_review']),
                              'required history review evidence missing or altered')
                    elif version in ('0.6.7', '0.6.8', '0.6.9', '0.6.10', '0.6.11', '0.6.12', VERSION):
                        expected['history_review'] = compact_history_review(events[:expected_seq-1], prepared, completed, closed, closure, links)
                        check(same_record(packet.get('history_review'), expected['history_review']),
                              'required compact history review missing or altered')
                    if version in ('0.6.3', '0.6.4', '0.6.6'):
                        expected['evidence_history'] = evidence_history(events[:expected_seq-1])
                        check(same_record(packet.get('evidence_history'), expected['evidence_history']), 'required evidence history missing or altered')
                    elif version in ('0.6.7', '0.6.8', '0.6.9', '0.6.10', '0.6.11', '0.6.12', VERSION):
                        expected['evidence_history'] = compact_evidence_history(events[:expected_seq-1])
                        check(same_record(packet.get('evidence_history'), expected['evidence_history']), 'required compact evidence history missing or altered')
                    if version in ('0.6.6', '0.6.7', '0.6.8', '0.6.9', '0.6.10', '0.6.11', '0.6.12', VERSION):
                        academic_blocks, metadata = academic_evidence.materialize(e['academic_receipts'])
                        actual = [b for b in packet['context'] if b['id'].startswith('academic:')]
                        check(same_record(actual, academic_blocks), 'academic source context mismatch')
                        expected['academic_sources'] = metadata
                    if version in ('0.6.12', VERSION):
                        expected['operational_boundary'] = operational_boundary(events[:expected_seq-1], prepared, version=version)
                    if version == VERSION:
                        expected['previous_inference'] = previous_inference(closure)
                    check(encode(packet) == encode(expected), 'packet/event mismatch')
                if 'host_source' in e:
                    from evidence_authority import validate_source
                    validate_source(packet,e['host_source'])
                if 'criterion_selection' in e:
                    selection = e['criterion_selection']
                    check(isinstance(selection, dict) and set(selection)=={'mode'}, 'invalid selection fields')
                    mode=selection['mode']
                    status=e['declaration']['status']
                    check((status=='DECLARED' and mode in ('DECLARED','REVISION')) or
                          (status=='RELEASED' and mode=='RELEASED') or
                          (status=='NO_NEW_DECLARATION' and mode in ('RETAINED','CAPTURE_ONLY','EXPLICIT_CONTINUATION')), 'invalid selection/declaration')
                    check(mode!='EXPLICIT_CONTINUATION' or prior and prior['status']=='DECLARED', 'unbound continuation')
                    if mode in ('DECLARED','REVISION'):
                        relation=e.get('criterion_identity',{}).get('relation')
                        check((mode=='REVISION')==(relation=='revise'), 'selection/identity mismatch')
                if 'criterion_projection' in e:
                    check(version == VERSION, 'criterion projection requires current format')
                    p = e['criterion_projection']
                    schema = p['schema']
                    check(type(schema) is int and schema in (1, 2), 'invalid projection schema')
                    actual = dict(p)
                    if schema == 1:
                        check(digest(actual.pop('formula', None)) == LEGACY_FORM_DIGEST,
                              'invalid historical projection marker')
                    check(same_record(actual, criterion_projection(events[:expected_seq-1], e, prior,
                                                                    p['historical_sources'], p.get('correction'),
                                                                    schema=schema, replay=True)),
                          'invalid criterion projection')
                prepared, pending, closure = e, True, None
                prepared_prior = historical(e) if version == '0.1' or e.get('declaration', {}).get('status') != 'NO_NEW_DECLARATION' else prior
            else:
                check(pending and prepared['turn'] == e['turn'], 'invalid closure transition')
                if version in ('0.6.3', '0.6.4', '0.6.6', '0.6.7', '0.6.8', '0.6.9', '0.6.10', '0.6.11', '0.6.12', VERSION):
                    b = e.get('evidence_binding')
                    check(isinstance(b, dict) and isinstance(b.get('decisions'), list), 'required decision binding missing')
                    check(all(isinstance(d, dict) for d in b['decisions']), 'invalid decision report')
                    declarations = [{k: v for k, v in d.items() if k != 'resolved_sources'} for d in b['decisions']]
                    check(same_record(b, decision_binding(events[:expected_seq-1], prepared, declarations, version)), 'invalid decision evidence binding')
                if version == VERSION:
                    check('next_inference_note' in e, 'missing inference note checkpoint')
                    inference_note(e['next_inference_note'])
                if version in ('0.6.12', VERSION):
                    boundary = e.get('operational_boundary')
                    check(isinstance(boundary, dict), 'required operational boundary missing')
                    claims = e.get('operational_claims')
                    check(isinstance(claims, list), 'required operational claims missing')
                    check(same_record(boundary, operational_boundary(events[:expected_seq-1], prepared, claims, version=version)), 'invalid operational boundary')
                check(same_record(e.get('criterion_projection_ref'),
                                  prepared['seq'] if 'criterion_projection' in prepared else None),
                      'closure is not bound to its preparation projection')
                pending, closure = False, e
                if kind == 'finish':
                    check(isinstance(e['response'], str), 'invalid response')
                    if 'observed_reply_id' in e:
                        check(isinstance(e['observed_reply_id'],str) and e['observed_reply_id'].strip(),
                              'invalid observed reply identity')
                    completed, closed = prepared, e
                    prior = historical(e) if version == '0.1' or e.get('declaration', {}).get('status') != 'NO_NEW_DECLARATION' else prepared_prior
                else:
                    check(isinstance(e['reason'], str) and e['reason'].strip(), 'invalid abort reason')
                    if version != '0.1':
                        check(e['reason_status'] == 'REPORTED' and e['external_effect'] == 'UNKNOWN', 'invalid abort provenance')
        return prepared, completed, closed, prior, pending, closure

    def _view(self, events, replay=None):
        from evidence_authority import criterion_provenance
        prepared, completed, closed, prior, pending, closure = self._replay(events) if replay is None else replay
        return {'original_run_purpose': events[0]['purpose'], 'current_purpose': None,
                'current_question': None, 'unresolved_distinction': None,
                'latest_preparation_purpose': {'event_ref': prepared['seq'], **prepared['purpose']} if prepared and prepared.get('purpose') else None,
                'last_completed_preparation_purpose': {'event_ref': completed['seq'], **completed['purpose']} if completed and completed.get('purpose') else None,
                'latest_preparation_observation_count': len(prepared.get('observations', [])) if prepared else 0,
                'current_declaration': {'status': 'NO_NEW_DECLARATION', 'value': None},
                'prior_criterion': prior,
                'active_criterion_identity': identity_at(events, criterion_anchor(prepared, prior) if pending else prior),
                'criterion_provenance': criterion_provenance(events, criterion_anchor(prepared, prior) if pending else prior),
                'latest_preparation_declaration': historical(prepared),
                'turn': prepared['turn'] if prepared else 0,
                'pending': pending, 'latest_preparation_ref': prepared['seq'] if prepared else None,
                'last_completed_preparation_ref': completed['seq'] if completed else None,
                'last_output_ref': closed['seq'] if closed else None,
                'pending_packet_ref': prepared['seq'] if pending else None,
                'latest_preparation_closure_ref': closure['seq'] if closure else None,
                'latest_preparation_closure_kind': closure['kind'] if closure else None,
                'kernel_ref': self._kernel_ref(events[0]),
                'pending_packet_gate_status': (
                    'OPERATIONAL_PROJECTION' if prepared.get('criterion_projection', {}).get('schema') == 2 else
                    'PRESENT_IN_RECORDED_PACKET' if prepared.get('format_version') in ('0.6.1', '0.6.2', '0.6.3', '0.6.4', '0.6.6', '0.6.7', '0.6.8', '0.6.9', '0.6.10', '0.6.11', '0.6.12', VERSION)
                    else 'LEGACY_PACKET_NOT_GATED') if pending else 'NO_PENDING_PACKET',
                'pending_packet_history_status': (
                    'PRESENT_IN_RECORDED_PACKET' if prepared.get('format_version') in ('0.6.2', '0.6.3', '0.6.4', '0.6.6', '0.6.7', '0.6.8', '0.6.9', '0.6.10', '0.6.11', '0.6.12', VERSION)
                    else 'LEGACY_PACKET_NO_REQUIRED_HISTORY_REVIEW') if pending else 'NO_PENDING_PACKET',
                'pending_packet_evidence_status': ('PRESENT_IN_RECORDED_PACKET' if prepared.get('format_version') in ('0.6.3', '0.6.4', '0.6.6', '0.6.7', '0.6.8', '0.6.9', '0.6.10', '0.6.11', '0.6.12', VERSION) else 'LEGACY_PACKET_NO_REQUIRED_EVIDENCE_BINDING') if pending else 'NO_PENDING_PACKET',
                'pending_packet_relevance_status': ('OPERATIONAL_PROJECTION' if prepared.get('criterion_projection', {}).get('schema') == 2 else 'PRESENT_IN_RECORDED_PACKET' if prepared.get('format_version') in ('0.6.4', '0.6.6', '0.6.7', '0.6.8', '0.6.9', '0.6.10', '0.6.11', '0.6.12', VERSION) else 'LEGACY_PACKET_NO_REQUIRED_RELEVANCE_CORRECTION') if pending else 'NO_PENDING_PACKET',
                'latest_closure_evidence_binding': closure.get('evidence_binding') if closure else None,
                'coverage': COVERAGE, 'provider_delivery': 'UNKNOWN',
                'recorded_time_issues': [
                    {'event_ref': e['seq'], 'status': status}
                    for e in events if (status := time_status(e)) != 'RECORDED'
                ]}

    def state(self):
        return self._view(self.history())

    def resume(self, question=None, unresolved=None, source_seq=None):
        # Explicit optional readback annotations are not persisted or inferred.
        events = self.history()
        replay = self._replay(events)
        s = self._view(events, replay)
        prepared, completed, closed, _, _, closure = replay
        s['history_review'] = history_review(events, prepared, completed, closed, closure)
        s['evidence_history'] = evidence_history(events)
        check(unresolved is None or source_seq is not None, 'unresolved distinction needs a source event')
        if source_seq is not None:
            positive_int(source_seq, 'invalid event reference')
            check(any(e['seq'] == source_seq for e in events), 'unknown source event')
        s.update(current_question=criterion(question), unresolved_distinction=criterion(unresolved),
                 selected_source_ref=source_seq)
        return s

    def projection_audit(self):
        events = self.history()
        self._replay(events)
        rows = []
        for e in events:
            if e['kind'] == 'begin':
                p = e.get('criterion_projection')
                anchor = criterion_anchor(e, e['packet'].get('prior_criterion'))
                has_criterion = bool(anchor and anchor['status'] == 'DECLARED')
                rows.append({'turn': e['turn'], 'preparation_ref': e['seq'],
                             'criterion_ref': anchor['event_ref'] if has_criterion else None,
                             'status': p['status'] if p else ('UNBOUND_HISTORICAL' if has_criterion else 'HISTORICAL_NO_DECLARED_CRITERION'),
                             'history_selection': p['history_selection'] if p else 'NOT_RECORDED'})
            elif e['kind'] == 'finish' and e.get('declaration', {}).get('status') == 'DECLARED':
                # Declared at completion; never backdate it into the preparation.
                rows.append({'turn': e['turn'], 'criterion_ref': e['seq'],
                             'status': 'DECLARED_AT_FINISH_NOT_PREPARATION'})
        prior_checks = {}
        actions = []
        for e in events:
            if e['kind'] != 'action_start':
                continue
            a = e['action']
            if a['name'] == 'local_criterion_observation_v1':
                prior_checks[e['seq']] = a
            elif a['origin'] == 'LOCAL_EXECUTION':
                args = a['arguments']
                ref = e['seq'] - 1
                c = prior_checks.get(ref)
                matched = (c is not None and c['target_preparation_ref'] == a['target_preparation_ref']
                           and same_record(c['arguments'].get('invocation'), args))
                actions.append({'action_ref': e['seq'], 'preparation_ref': a['target_preparation_ref'],
                                'observation_ref': ref if matched else None,
                                'comparison': c['arguments']['relationship'] if matched else 'NOT_RECORDED'})
        return {'through_event': events[-1]['seq'], 'rows': rows, 'local_actions': actions}

    def begin(self, blocks, current=KEEP, feedback=True, *, purpose=None, purpose_source=None, observations=None, recover=None, cycles=None, academic_urls=None, revise_criterion_ref=None, continue_criterion_ref=None, projection_sources=None, correction_card=None, bridge_request_id=None, selection_mode=None, host_source=None):
        manifest(blocks)
        check(not any(b['id'].startswith('academic:') for b in blocks), 'academic source IDs reserved for host retrieval')
        urls = [] if academic_urls is None else academic_urls
        check(isinstance(urls, list) and all(isinstance(u, str) for u in urls), 'academic URLs must be a list of strings')
        receipts = [academic_evidence.retrieve(url) for url in urls]
        source_blocks, academic_metadata = academic_evidence.materialize(receipts)
        blocks = blocks + source_blocks
        m = manifest(blocks)
        with self.atomic():
            events = self.history()
            replay = self._replay(events)
            s = self._view(events, replay)
            prepared, completed, closed, prior, pending, closure = replay
            if bridge_request_id is not None:
                check(isinstance(bridge_request_id, str) and blocks and
                      blocks[0]['role'] == 'user' and blocks[0]['id'] == bridge_request_id,
                      'bridge request ID does not match first user block')
                check(not any(e['kind'] == 'begin' and e['manifest']
                              and e['manifest'][0]['role'] == 'user'
                              and e['manifest'][0]['id'] == bridge_request_id for e in events),
                      'request ID already recorded; recover its existing preparation')
            check(not pending, 'unfinished turn; recover or explicitly abort')
            if continue_criterion_ref is not None:
                check(current is KEEP and type(continue_criterion_ref) is int and prior
                      and prior['status'] == 'DECLARED' and prior['event_ref'] == continue_criterion_ref,
                      'continuation must name the exact governing declaration')
            d = declaration(current)
            mode = ('REVISION' if revise_criterion_ref is not None else
                    'DECLARED' if d['status']=='DECLARED' else
                    'RELEASED' if d['status']=='RELEASED' else
                    'EXPLICIT_CONTINUATION' if continue_criterion_ref is not None else 'RETAINED')
            check(selection_mode is None or (selection_mode=='CAPTURE_ONLY' and mode=='RETAINED'), 'invalid selection mode')
            mode = selection_mode or mode
            ident = new_identity(events, prior, d, revise_criterion_ref)
            purpose = purpose_record(blocks, purpose, purpose_source)
            links = observation_links(events, blocks, [] if observations is None else observations)
            selections = [] if recover is None else recover
            recovered = recover_feedback(events, selections)
            cycle_selections = [] if cycles is None else cycles
            recovered_cycles = recover_cycles(events, cycle_selections)
            comparisons = {}
            for name, base in [('latest_preparation', prepared), ('last_completed_preparation', completed)]:
                comparisons[name] = {'event_ref': base['seq'] if base else None,
                                     'delta': trace(base['manifest'], m) if base else None}
            packet = {'format_version': VERSION, 'turn': s['turn']+1,
                      'original_run_purpose': s['original_run_purpose'], 'current_purpose': purpose['value'] if purpose else None,
                      'purpose_declaration': purpose, 'observations': links, 'recovered_feedback': recovered,
                      'recovered_cycles': recovered_cycles,
                      'current_declaration': d, 'prior_criterion': s['prior_criterion'],
                      'kernel_ref': s['kernel_ref'], 'context': blocks,
                      'history_review': compact_history_review(events, prepared, completed, closed, closure, links),
                      'evidence_history': compact_evidence_history(events),
                      'academic_sources': academic_metadata,
                      'last_output_ref': s['last_output_ref'],
                      'comparisons': comparisons if feedback else None,
                      'coverage': COVERAGE, 'provider_delivery': 'UNKNOWN'}
            packet['operational_boundary'] = operational_boundary(events, prepared)
            packet['previous_inference'] = previous_inference(closure)
            data = {'turn': packet['turn'], 'declaration': d, 'manifest': m,
                    'comparisons': comparisons, 'packet': packet, 'purpose': purpose,
                    'observations': links, 'feedback_selections': selections, 'cycle_selections': cycle_selections,
                    'academic_receipts': receipts, 'criterion_selection': {'mode':mode}, **({'criterion_identity': ident} if ident else {})}
            if host_source is not None:
                from evidence_authority import validate_source
                validate_source(packet, host_source)
                data['host_source'] = host_source
            data['criterion_projection'] = criterion_projection(
                events, {**data, 'seq': len(events) + 1, 'kind': 'begin', 'format_version': VERSION},
                prior, [] if projection_sources is None else projection_sources, correction_card)
            ref = self.append('begin', data)
            prep = self.event(ref)
            return projected_packet(events + [prep], prep)

    def finish(self, turn, response, current=KEEP, *, decisions=None, operational_claims=None,
               next_inference_note=None, revise_criterion_ref=None, target_ref=None,
               _resolve_declaration=None, _observed_reply_id=None):
        positive_int(turn, 'invalid turn')
        check(isinstance(response, str), 'visible response text required')
        with self.atomic():
            s = self.state()
            check(s['pending'] and s['turn'] == turn, 'wrong/no pending turn')
            events = self.history()
            prepared = self._replay(events)[0]
            if target_ref is not None:
                check(positive_int(target_ref, 'invalid target reference') == prepared['seq'],
                      'target reference differs from pending preparation')
            closure_time = datetime.now(timezone.utc).isoformat()
            if _resolve_declaration is not None:
                # The bridge owns qualification. Give it the locked snapshot used
                # for this append, after verifying the exact pending preparation.
                check(target_ref is not None and current is KEEP and decisions is None
                      and revise_criterion_ref is None, 'conflicting closure inputs')
                current, decisions, revise_criterion_ref = _resolve_declaration(events, prepared, closure_time)
            binding = decision_binding(events, prepared, [] if decisions is None else decisions)
            claims = [] if operational_claims is None else operational_claims
            boundary = operational_boundary(events, prepared, claims)
            note = inference_note(next_inference_note)
            d = declaration(current)
            ident = new_identity(events, criterion_anchor(prepared, prepared['packet'].get('prior_criterion')), d, revise_criterion_ref)
            self.append('finish', {**({'observed_reply_id':_observed_reply_id} if _observed_reply_id is not None else {}),
                                   'time': closure_time, 'turn': turn, 'declaration': d, 'response': response, 'evidence_binding': binding,
                                   'operational_claims': claims, 'operational_boundary': boundary,
                                   'next_inference_note': note, **({'criterion_identity': ident} if ident else {}),
                                   **({'criterion_projection_ref': prepared['seq']}
                                      if 'criterion_projection' in prepared else {})})
            return self.state()

    def abort(self, turn, reason, *, decisions=None, operational_claims=None, next_inference_note=None):
        positive_int(turn, 'invalid turn')
        check(isinstance(reason, str) and reason.strip(), 'reason required')
        with self.atomic():
            s = self.state()
            check(s['pending'] and s['turn'] == turn, 'wrong/no pending turn')
            events = self.history()
            prepared = self._replay(events)[0]
            binding = decision_binding(events, prepared, [] if decisions is None else decisions)
            claims = [] if operational_claims is None else operational_claims
            boundary = operational_boundary(events, prepared, claims)
            note = inference_note(next_inference_note)
            self.append('abort', {'turn': turn, 'reason': reason, 'reason_status': 'REPORTED', 'external_effect': 'UNKNOWN', 'evidence_binding': binding,
                                  'operational_claims': claims, 'operational_boundary': boundary,
                                   'next_inference_note': note,
                                  **({'criterion_projection_ref': prepared['seq']}
                                     if 'criterion_projection' in prepared else {})})


    def _action_start(self, target_ref, name, arguments, origin):
        with self.atomic():
            events = self.history()
            prepared, _, _, _, pending, _ = self._replay(events)
            if origin == 'LOCAL_EXECUTION':
                check(pending and prepared['seq'] == target_ref, 'local execution requires pending target')
            check(name != 'local_criterion_observation_v1',
                  'reserved action name; use run-action with an explicit criterion observation')
            a = action_record(events, target_ref, name, arguments, origin)
            if origin == 'LOCAL_EXECUTION':
                check(local_start_shape(a), 'invalid local execution arguments')
            return self.append('action_start', {'action': a})

    def _action_result(self, start_ref, status, result, origin):
        with self.atomic():
            events = self.history()
            self._replay(events)
            a = action_result_record(events, start_ref, status, result)
            check(a['origin'] == origin, 'action result origin mismatch')
            if origin == 'LOCAL_EXECUTION':
                check(local_result_shape(a), 'invalid local execution result')
            return self.append('action_result', {'action': a})

    def import_action_start(self, target_ref, name, arguments):
        return self._action_start(target_ref, name, arguments, 'PARTICIPANT_IMPORTED')

    def import_action_result(self, start_ref, status, result):
        return self._action_result(start_ref, status, result, 'PARTICIPANT_IMPORTED')

    def run_action(self, target_ref, argv, observation=None):
        check(isinstance(argv, list) and argv and all(isinstance(x, str) and chr(0) not in x for x in argv),
              'argv must be a nonempty list of strings')
        invocation = {'argv': argv, 'cwd': os.getcwd()}
        if observation is None:
            start = self._action_start(target_ref, 'subprocess.run', invocation, 'LOCAL_EXECUTION')
        else:
            with self.atomic():
                events = self.history()
                prepared, _, _, _, pending, _ = self._replay(events)
                check(pending and prepared['seq'] == target_ref, 'local execution requires pending target')
                fields = {'criterion','relationship','source','basis'}
                check(isinstance(observation, dict) and set(observation) == fields,
                      'observation requires criterion, relationship, source, and basis')
                for k in ('criterion','basis'):
                    check(isinstance(observation[k], str) and observation[k].strip(), 'nonempty observation text required')
                check(observation['relationship'] in ('SAME_REPORTED','DIFFERENT_REPORTED'),
                      'unknown relationship')
                p = prepared.get('criterion_projection', {})
                check(p.get('criterion_identity') is not None, 'identified governing criterion required')
                r = observation['source']
                check(r in p['current_inputs'] + p['historical_sources'],
                      'observation source is not part of this prepared view')
                projection_source(events, r)
                note = {**observation, 'criterion_identity': p['criterion_identity'], 'invocation': invocation}
                self.append('action_start', {'action': action_record(events, target_ref,
                    'local_criterion_observation_v1', note, 'PARTICIPANT_IMPORTED')})
                start = self.append('action_start', {'action': action_record(events, target_ref,
                    'subprocess.run', invocation, 'LOCAL_EXECUTION')})
        try:
            completed = subprocess.run(argv, capture_output=True, check=False)
        except BaseException as exc:
            self._action_result(start, 'RAISED', {'type': type(exc).__name__, 'message': str(exc)}, 'LOCAL_EXECUTION')
            raise
        result = {'returncode': completed.returncode,
                  'stdout_base64': base64.b64encode(completed.stdout).decode('ascii'),
                  'stderr_base64': base64.b64encode(completed.stderr).decode('ascii')}
        end = self._action_result(start, 'RETURNED', result, 'LOCAL_EXECUTION')
        return {'start_ref': start, 'result_ref': end, **result}

    def actions(self, target_ref):
        events = self.history()
        self._replay(events)
        prior_event(events, target_ref, ('begin',))
        return {'target_preparation_ref': target_ref,
                'coverage': 'RECORDED_ACTIONS_ONLY',
                'actions': [e for e in events if e['kind'] in ('action_start', 'action_result')
                            and e['action']['target_preparation_ref'] == target_ref]}

    def record_sequence(self, target_ref, steps):
        # Explicit, retrospective or in-progress observation. Never advances turn state.
        with self.atomic():
            events = self.history()
            self._replay(events)
            c = cycle_record(events, target_ref, steps)
            seq = self.append('cycle', {'cycle': c})
            return {'cycle_ref': seq, 'cycle': c}

    # Wire/API compatibility names; new documentation uses sequence.
    record_cycle = record_sequence

    def sequence(self, seq):
        positive_int(seq, 'invalid cycle reference')
        events = self.history(through=seq)
        self._replay(events)
        return cycle_view(events, seq)

    cycle = sequence

    def feedback(self, seq, index):
        # Selected historical prefix only; later events cannot change this view.
        positive_int(seq, 'invalid feedback event reference')
        events = self.history(through=seq)
        self._replay(events)
        return feedback_view(events, seq, index)

    def packet(self, turn=None, *, expected_pending_ref=None):
        if turn is None:
            events = self.history()
            prepared, _, _, _, pending, _ = self._replay(events)
            check(pending, 'no pending turn; select --turn for historical packet')
            if expected_pending_ref is not None:
                check(positive_int(expected_pending_ref, 'invalid pending reference') == prepared['seq'],
                      'review target differs from pending preparation')
            from evidence_authority import require_correction_receipt
            require_correction_receipt(events, prepared.get('criterion_projection', {}).get('correction'))
            return projected_packet(events, prepared)
        check(expected_pending_ref is None, 'historical packet cannot verify a pending reference')
        positive_int(turn, 'invalid turn')
        # Only read and validate the history through the selected preparation.
        # A historical read is not a check of current state or the rest of the run.
        prefix = []
        with closing(self._events()) as rows:
            for event in rows:
                prefix.append(event)
                if event['kind'] == 'begin' and type(event['turn']) is int and event['turn'] == turn:
                    self._replay(prefix)
                    return projected_packet(prefix, event)
        self._replay(prefix)
        raise ValueError('unknown turn')

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', default='notepad.db')
    sub = p.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('init'); a.add_argument('--purpose', required=True); a.add_argument('--kernel')
    a = sub.add_parser('begin'); a.add_argument('--context', required=True); a.add_argument('--no-feedback', action='store_true')
    a.add_argument('--purpose'); a.add_argument('--purpose-source'); a.add_argument('--observations'); a.add_argument('--recover-feedback', action='append', default=[], metavar='SEQ:INDEX')
    a.add_argument('--academic-url', action='append', default=[], help='retrieve public scholarly HTML/text before preparation; repeat for multiple sources')
    a.add_argument('--recover-sequence', '--recover-cycle', dest='recover_cycle', action='append', type=int, default=[])
    b = sub.add_parser('finish'); b.add_argument('--turn', type=int, required=True); b.add_argument('--response', required=True); b.add_argument('--decisions', help='JSON decision evidence reports')
    b.add_argument('--operational-claims', help='JSON list of exact local execution observation objects')
    b.add_argument('--target-ref', type=int, help='require this exact pending preparation at commit')
    b.add_argument('--next-inference-note', help='UTF-8 note file for the next preparation')
    a.add_argument('--continue-criterion', type=int)
    a.add_argument('--projection-source', action='append', default=[], metavar='SEQ[:BLOCK_ID]')
    a.add_argument('--correction-catalog'); a.add_argument('--correction-key')
    for x in (a,b):
        x.add_argument('--revise-criterion-ref', type=int)
        g=x.add_mutually_exclusive_group(); g.add_argument('--criterion', default=KEEP); g.add_argument('--release', action='store_true')
    a = sub.add_parser('abort'); a.add_argument('--turn', type=int, required=True); a.add_argument('--reason', required=True); a.add_argument('--decisions', help='JSON decision evidence reports')
    a.add_argument('--operational-claims', help='JSON list of exact local execution observation objects')
    a.add_argument('--next-inference-note', help='UTF-8 note file for the next preparation')
    for name in ('view','history','projection-audit'): sub.add_parser(name)
    a = sub.add_parser('packet'); a.add_argument('--turn', type=int)
    a = sub.add_parser('event'); a.add_argument('--seq', required=True, type=int)
    a = sub.add_parser('raw-event', help='write one exact stored body to stdout')
    a.add_argument('--seq', required=True, type=int)
    a = sub.add_parser('feedback'); a.add_argument('--seq', required=True, type=int); a.add_argument('--index', required=True, type=int)
    a = sub.add_parser('record-sequence', aliases=['record-cycle']); a.add_argument('--target-ref', required=True, type=int); a.add_argument('--steps', required=True)
    a = sub.add_parser('sequence', aliases=['cycle']); a.add_argument('--seq', required=True, type=int)
    a = sub.add_parser('run-action'); a.add_argument('--target-ref', type=int, required=True); a.add_argument('--argv', required=True); a.add_argument('--criterion-observation')
    a = sub.add_parser('import-action-start'); a.add_argument('--target-ref', type=int, required=True); a.add_argument('--name', required=True); a.add_argument('--arguments', required=True)
    a = sub.add_parser('import-action-result'); a.add_argument('--start-ref', type=int, required=True); a.add_argument('--status', required=True); a.add_argument('--result', required=True)
    a = sub.add_parser('actions'); a.add_argument('--target-ref', type=int, required=True)
    a = sub.add_parser('resume'); a.add_argument('--question'); a.add_argument('--unresolved'); a.add_argument('--source-seq', type=int)
    a = p.parse_args(); n = None
    try:
        n = Notepad(a.db, readonly=a.cmd in ('view','history','packet','event','resume','feedback','cycle','sequence','raw-event','actions','projection-audit'))
        if a.cmd == 'init': n.init(a.purpose,a.kernel); out=n.state()
        elif a.cmd == 'begin':
            selections = []
            for selector in a.recover_feedback:
                parts = selector.split(':')
                check(len(parts) == 2, 'feedback selector must be SEQ:INDEX')
                selections.append({'event_ref': int(parts[0]), 'index': int(parts[1])})
            out=n.begin(decode_json(Path(a.context).read_text(encoding='utf-8')), None if a.release else a.criterion, not a.no_feedback,
                        purpose=a.purpose, purpose_source=a.purpose_source,
                        observations=decode_json(Path(a.observations).read_text(encoding='utf-8')) if a.observations else None,
                        recover=selections, cycles=a.recover_cycle, academic_urls=a.academic_url, revise_criterion_ref=a.revise_criterion_ref, continue_criterion_ref=a.continue_criterion,
                        projection_sources=[projection_ref(x) for x in a.projection_source],
                        correction_card=select_correction(a.correction_catalog, a.correction_key))
        elif a.cmd == 'finish':
            out=n.finish(a.turn, Path(a.response).read_bytes().decode('utf-8'),
                         None if a.release else a.criterion, target_ref=a.target_ref,
                         decisions=decode_json(Path(a.decisions).read_text(encoding='utf-8')) if a.decisions else None,
                         operational_claims=decode_json(Path(a.operational_claims).read_text(encoding='utf-8')) if a.operational_claims else None,
                         next_inference_note=Path(a.next_inference_note).read_bytes().decode('utf-8') if a.next_inference_note is not None else None,
                         revise_criterion_ref=a.revise_criterion_ref)
        elif a.cmd == 'abort': n.abort(a.turn,a.reason, decisions=decode_json(Path(a.decisions).read_text(encoding='utf-8')) if a.decisions else None, operational_claims=decode_json(Path(a.operational_claims).read_text(encoding='utf-8')) if a.operational_claims else None, next_inference_note=Path(a.next_inference_note).read_bytes().decode('utf-8') if a.next_inference_note is not None else None); out=n.state()
        elif a.cmd == 'run-action':
            out=n.run_action(a.target_ref, decode_json(Path(a.argv).read_text(encoding='utf-8')),
                             decode_json(Path(a.criterion_observation).read_text(encoding='utf-8'))
                             if a.criterion_observation else None)
        elif a.cmd == 'import-action-start': out={'start_ref': n.import_action_start(a.target_ref, a.name, decode_json(Path(a.arguments).read_text(encoding='utf-8')))}
        elif a.cmd == 'import-action-result': out={'result_ref': n.import_action_result(a.start_ref, a.status, decode_json(Path(a.result).read_text(encoding='utf-8')))}
        elif a.cmd == 'actions': out=n.actions(a.target_ref)
        elif a.cmd == 'view': out=n.state()
        elif a.cmd == 'history': out=n.history()
        elif a.cmd == 'projection-audit': out=n.projection_audit()
        elif a.cmd == 'event': out=n.event(a.seq)
        elif a.cmd == 'raw-event':
            sys.stdout.buffer.write(n.raw_event(a.seq))
            return
        elif a.cmd in ('record-sequence','record-cycle'): out=n.record_sequence(a.target_ref,decode_json(Path(a.steps).read_text(encoding='utf-8')))
        elif a.cmd in ('sequence','cycle'): out=n.sequence(a.seq)
        elif a.cmd == 'feedback': out=n.feedback(a.seq,a.index)
        elif a.cmd == 'resume': out=n.resume(a.question,a.unresolved,a.source_seq)
        else: out=n.packet(a.turn)
        print(json.dumps(out,ensure_ascii=True,indent=2,sort_keys=True))
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError, AttributeError) as e: p.exit(2, f'{e}\n')
    finally:
        if n is not None: n.close()

if __name__ == '__main__': main()
