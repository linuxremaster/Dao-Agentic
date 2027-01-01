"""R1 read-only protocol qualification. A qualified report is not semantic warrant.

Callers validate core replay separately. Invalid imports remain source history;
these functions never write, repair history, or authenticate a participant.
"""
import hashlib
import json
from datetime import datetime

RECEIPT = 'chatgpt_visible_reply'
REVIEW = 'dot_criterion_proposal_v1'
PARK = 'Manual wrapper parked unresolved reply for later host readback'
HOLD = 'Pre-send acknowledgment requires review'
RECOVERY = 'chatgpt_retrospective_reply_v1'
RESUME = 'local_host_gate_resume_v1'
INVALID_TIME = 'INVALID_OPTIONAL_SEND_TIME'
UNBOUND_PORTABLE = 'PORTABLE_CLOSURE_IDENTITY_UNVERIFIED'
HISTORICAL_REVISION = 'HISTORICAL_REVISION'
MISSING_IDENTITY = 'HISTORICAL_CLOSURE_IDENTITY_UNVERIFIED'
TIME_CONFLICT = 'Conflicting observation timestamps; no criterion adoption'


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def same(a, b):
    from notepad import same_record
    return same_record(a, b)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def stamp(value):
    try:
        d = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return d if d.utcoffset() is not None else None
    except (ValueError, TypeError, AttributeError):
        return None


def closures(events, prep):
    return [e for e in events if e['kind'] in ('finish', 'abort')
            and same(e.get('turn'), prep['turn'])]


def pairs(events, name):
    results = {e['action']['start_ref']: e for e in events if e['kind'] == 'action_result'}
    return [(e, results.get(e['seq'])) for e in events if e['kind'] == 'action_start'
            and e['action']['name'] == name]


def request(prep):
    blocks=prep['packet']['context']
    require(isinstance(blocks,list) and blocks, 'preparation has no request')
    b = blocks[0]
    require(b['role'] == 'user' and text(b['id']), 'preparation has no request')
    return b['id']


def validate_source(packet, source):
    block = packet['context'][0]
    require(isinstance(source,dict) and
            set(source)=={'room_id','request_id','body_sha256','source_sha256','raw_sha256'}
            and (source['room_id'] is None or text(source['room_id']))
            and block['role']=='user' and source['request_id']==block['id']
            and text(source['request_id']) and source['body_sha256']==sha(block['content']),
            'invalid original request binding')
    for key in ('source_sha256','raw_sha256'):
        h=source[key]
        require(text(h) and len(h)==64 and all(c in '0123456789abcdef' for c in h),
                'invalid source digest')


def require_room(prep, arguments):
    if 'host_source' not in prep:
        return
    room = prep['host_source']['room_id']
    require(text(room) and arguments.get('room_id')==room and
            arguments.get('direct_parent') in (request(prep), f'{room}~{room}~CalpicoMessage~{request(prep)}'),
            'unverified original room or parent')


def receipt_start(events, prep, start):
    a = start['action']; x = a['arguments']
    require(a['origin'] == 'PARTICIPANT_IMPORTED' and
            same(a['target_preparation_ref'], prep['seq']) and same(a['turn'], prep['turn']),
            'receipt target or origin mismatch')
    fields = {'request_id','reply_id','body_sha256'}
    if 'host_source' in prep:
        fields.update(('room_id','direct_parent'))
    require(isinstance(x,dict) and set(x)==fields, 'invalid receipt arguments')
    require_room(prep,x)
    require(x['request_id'] == request(prep) and text(x['reply_id']), 'receipt request mismatch')
    h = x['body_sha256']
    require(isinstance(h, str) and len(h) == 64 and all(c in '0123456789abcdef' for c in h), 'invalid receipt digest')
    require(prep['seq'] < start['seq'], 'receipt precedes preparation')
    return x


def occurrence_start(events, start):
    """One structural predicate for credit, ownership and candidate selection.

    Recovery metadata extensions are retained but inert; required bindings must
    be present and valid. Receipt arguments keep their existing closed schema.
    Result failure never erases a correctly bound start.
    """
    a=start['action'];x=a['arguments'];ref=a['target_preparation_ref'];name=a['name']
    require(type(ref) is int and 0<ref<=len(events), 'invalid claim target')
    p=events[ref-1]
    require(p['kind']=='begin', 'claim target is not preparation')
    if name==RECEIPT:
        x=receipt_start(events,p,start);h=x['body_sha256']
    else:
        require(name in (RECOVERY,RESUME) and a['origin']=='PARTICIPANT_IMPORTED'
                and same(a['turn'],p['turn']) and isinstance(x,dict)
                and x.get('request_id')==request(p) and text(x.get('reply_id')), 'unbound recovery claim')
        end=closures(events,p)
        require(len(end)==1 and end[0]['kind']=='abort', 'missing original abort')
        key,reason=('park_ref',PARK) if name==RECOVERY else ('hold_ref',HOLD)
        require(same(x.get(key),end[0]['seq']) and end[0]['reason']==reason
                and p['seq']<end[0]['seq']<start['seq'], 'unbound recovery original')
        h=x.get('body_sha256' if name==RECOVERY else 'released_sha256')
        require(isinstance(h,str) and len(h)==64 and all(c in '0123456789abcdef' for c in h), 'claim digest')
        if name==RECOVERY:
            require_room(p,x)
            require({'request_id','reply_id','body_sha256','park_ref','room_id','direct_parent'}<=set(x)
                    and text(x['room_id']) and x['direct_parent'] in
                    (request(p),f"{x['room_id']}~{x['room_id']}~CalpicoMessage~{request(p)}"),
                    'malformed recovery occurrence claim')
        else:
            draft=x.get('draft_sha256')
            require({'request_id','reply_id','released_sha256','draft_sha256','hold_ref'}<=set(x)
                    and isinstance(draft,str) and len(draft)==64
                    and all(c in '0123456789abcdef' for c in draft), 'malformed resume occurrence claim')
    return {'start':start,'preparation_ref':p['seq'],'request_id':request(p),
            'reply_id':x['reply_id'],'body_sha256':h}


def occurrence_claims(events, reply_id=None):
    """Keep structurally bound claims, including conflicting returned evidence.

    A failed result cannot erase its valid observation start. An action name or
    free reply ID without a request/preparation/occurrence binding is not a claim.
    Recovery timing is evaluated later and must not hide competing ownership.
    """
    found=[]
    for name in (RECEIPT,RECOVERY,RESUME):
        for s,r in pairs(events,name):
            try:
                claim=occurrence_start(events,s)
                if reply_id is not None and claim['reply_id']!=reply_id:continue
                found.append({**claim,'result':r})
            except (ValueError,KeyError,TypeError,AttributeError,IndexError):
                continue
    return found


def _portable_denial_id(events, prep, end):
    """Recognize only the old adapter's bound denial. Never issue a receipt."""
    from notepad import decision_binding, decode_json
    binding = end['evidence_binding']
    reports = binding['decisions']
    if (not isinstance(reports, list) or len(reports) != 1
            or reports[0].get('decision') != UNBOUND_PORTABLE
            or reports[0].get('status') != 'INSUFFICIENT_EVIDENCE'
            or end.get('format_version') not in ('0.6.11', '0.6.12', '0.6.13')
            or not same(end.get('declaration'), {'status':'NO_NEW_DECLARATION', 'value':None})):
        return None
    rationale = reports[0]['rationale']
    if not text(rationale):
        return None
    data = decode_json(rationale)
    if not isinstance(data, dict) or set(data) != {'observed_reply_id'} or not text(data['observed_reply_id']):
        return None
    ident = data['observed_reply_id']
    ident.encode('utf-8')
    # Re-resolve the first user block at the closure cutoff. Require the
    # exact reference, source content, provenance and preparation binding.
    expected = decision_binding(events[:end['seq']-1], prep, [{
        'decision':UNBOUND_PORTABLE, 'status':'INSUFFICIENT_EVIDENCE',
        'rationale':rationale,
        'evidence':[{'event_ref':prep['seq'], 'block_id':request(prep)}]
    }], end['format_version'])
    return ident if same(binding, expected) else None


def observed_closures(events, reply_id=None):
    """Return bound finish observations for conflict detection and lookup only.

    A closure can contradict another preparation even if its own receipt
    names a different reply. It supplies neither a receipt nor a send time.
    """
    found = []
    for seq, end in enumerate(events, 1):
        if end['kind'] != 'finish':
            continue
        diagnostic = 'observed_reply_id' not in end
        ident = end.get('observed_reply_id')
        if not diagnostic and (not text(ident) or (reply_id is not None and ident != reply_id)):
            continue
        try:
            ref = end['evidence_binding']['preparation_ref']
            require(type(ref) is int and 0 < ref < seq and same(end['seq'], seq),
                    'invalid closure reference')
            prep = events[ref-1]
            require(prep['kind'] == 'begin' and same(prep['seq'], ref)
                    and type(prep['turn']) is int and prep['turn'] > 0
                    and same(end['turn'], prep['turn']) and isinstance(end['response'], str)
                    and same(end.get('criterion_projection_ref'),
                             ref if 'criterion_projection' in prep else None),
                    'unbound closure')
            if 'host_source' in prep:
                validate_source(prep['packet'], prep['host_source'])
                require(text(prep['host_source']['room_id']), 'unbound closure scope')
            if diagnostic:
                ident = _portable_denial_id(events, prep, end)
                if ident is None or (reply_id is not None and ident != reply_id):
                    continue
            found.append({'preparation_ref':ref, 'request_id':request(prep),
                          'reply_id':ident, 'finish_ref':seq,
                          **({'diagnostic':UNBOUND_PORTABLE} if diagnostic else {})})
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError):
            continue
    return found


def competing(events, prep, reply_id):
    claims = occurrence_claims(events, reply_id) + observed_closures(events, reply_id)
    return [c for c in claims
            if not same(c['preparation_ref'],prep['seq']) or c['request_id']!=request(prep)]


def timing(receipt, supplied=None):
    """Use persisted receipt time consistently. Never promote absent evidence."""
    r=receipt.get('result');y=r['action']['result'] if r else None
    stored=stamp(y.get('host_sent_at')) if isinstance(y,dict) else None
    present=supplied is not None
    supplied=supplied if isinstance(supplied,datetime) and supplied.utcoffset() is not None else stamp(supplied)
    invalid=receipt.get('invalid_time',False) or (present and supplied is None)
    usable=receipt['status'] in ('RETURNED','COMPLETE',HISTORICAL_REVISION)
    recorded=receipt.get('time_conflicts',[])
    conflict=bool(recorded) or usable and stored is not None and supplied is not None and stored!=supplied
    return {'host_time':None if conflict or invalid or not usable else stored,'status':'CONFLICT' if conflict else
            'RECORDED' if usable and stored and not invalid else 'UNVERIFIED','invalid_time':invalid,
            'stored':stored.isoformat() if stored else None,
            'supplied':supplied.isoformat() if supplied else None,'recorded_conflicts':recorded}


def recorded_time_conflicts(prep, closure, result):
    """Recover c2+ occurrence-bound conflict reports without rewriting them.

    The marker identifies the existing c2+ writer form, not free prose as an
    authority source. Bind it to this exact result. Unreadable observations
    preserve the reported dispute as unresolved; they cannot restore timeliness.
    These remain participant-reported observations.
    """
    if not closure or closure['kind']!='finish' or not result:return []
    binding=closure.get('evidence_binding',{})
    if not same(binding.get('preparation_ref'),prep['seq']):return []
    actual=result['action']['result']
    stored=stamp(actual.get('host_sent_at')) if isinstance(actual,dict) else None
    conflicts=[]
    from notepad import decode_json
    for d in binding.get('decisions',[]):
        if not (d.get('decision')==TIME_CONFLICT and d.get('status')=='INSUFFICIENT_EVIDENCE'
                and same(d.get('evidence'),[{'event_ref':result['seq'],'block_id':None}])):
            continue
        record={'closure_ref':closure['seq'],'receipt_result_ref':result['seq']}
        try:
            payload=decode_json(d['rationale'])
            require(isinstance(payload,dict) and set(payload)=={'stored','supplied'}, 'conflict fields')
            a,b=stamp(payload['stored']),stamp(payload['supplied'])
            require(stored is not None and a==stored and b is not None and a!=b, 'unbound conflict times')
            conflicts.append({**record,'status':'REPORTED',**payload})
        except (ValueError,KeyError,TypeError,AttributeError) as exc:
            conflicts.append({**record,'status':'UNVERIFIED','reason':str(exc)})
    return conflicts


def revision_eligible(v, installed=None):
    y=v['result']['action']['result'] if v.get('result') else None
    return (v['status']=='QUALIFIED' and v['timing']=='BEFORE_HOST_SEND_REPORTED'
            and v['disposition']=='revise' and isinstance(y,dict)
            and v['selected']['relationship']=='DIFFERENT_REPORTED'
            and v['selected']['criterion']==y['revised_criterion']
            and (installed is None or installed==y['revised_criterion']))


def receipt(events, prep, reply_id=None, body=None):
    candidates = []
    for s, r in pairs(events, RECEIPT):
        a = s['action']; x = a['arguments']
        if same(a['target_preparation_ref'], prep['seq']):
            candidates.append((s, r))
    ends=closures(events,prep)
    out = {'status':'ABSENT','start':None,'result':None,
           'closure':ends[0] if len(ends)==1 else None,'reason':None,'time_conflicts':[]}
    if not candidates:
        return out
    try:
        require(len(candidates) == 1, 'ambiguous receipt occurrence')
        s, r = candidates[0];out.update(start=s, result=r)
        x = receipt_start(events, prep, s)
        require(not competing(events,prep,x['reply_id']), 'reply occurrence claimed by another request/preparation')
        require(reply_id is None or x['reply_id'] == reply_id, 'reply identity conflict')
        require(body is None or x['body_sha256'] == sha(body), 'visible body conflict')
        ends = closures(events, prep)
        require(len(ends) <= 1, 'ambiguous closure')
        end = ends[0] if ends else None;out['closure'] = end
        require(end is None or s['seq'] < end['seq'], 'receipt is retrospective')
        if end and end['kind']=='finish' and 'observed_reply_id' in end:
            require(end['observed_reply_id']==x['reply_id'], 'closure reply identity conflict')
        if r is None:
            out['status'] = 'STARTED'
            return out
        a = r['action']; y = a['result']
        require(a['status'] == 'RETURNED' and a['origin'] == 'PARTICIPANT_IMPORTED'
                and same(a['target_preparation_ref'], prep['seq']) and same(a['turn'], prep['turn']),
                'receipt result failed or misbound')
        require(isinstance(y, dict) and {'message_id','body_sha256'} <= set(y)
                <= {'message_id','body_sha256','host_sent_at'}, 'invalid receipt result')
        require(same({k:v for k,v in y.items() if k != 'host_sent_at'},
                     {'message_id':x['reply_id'],'body_sha256':x['body_sha256']}), 'receipt result conflict')
        require('host_sent_at' not in y or stamp(y['host_sent_at']) is not None, 'invalid host timestamp')
        require(s['seq'] < r['seq'] and (end is None or r['seq'] < end['seq']), 'receipt result ordering')
        if end is not None and end['kind'] == 'finish':
            decisions=end.get('evidence_binding',{}).get('decisions',[])
            if 'observed_reply_id' not in end:
                # Preserve explicit historical C1 denials. A receipt cannot
                # supply the identity its closure said it could not establish.
                for d in decisions:
                    if d['status']!='INSUFFICIENT_EVIDENCE':
                        continue
                    require(d['decision']!=UNBOUND_PORTABLE, UNBOUND_PORTABLE)
                    if d['decision']=='Review timing insufficient for revision or renewed support':
                        require(d['rationale'] not in ('reply identity conflict','NO_BOUND_CLOSED_OCCURRENCE'),
                                UNBOUND_PORTABLE)
            out['invalid_time']=any(d['decision']==INVALID_TIME and
                    d['status']=='INSUFFICIENT_EVIDENCE' and
                    same(d['evidence'],[{'event_ref':r['seq'],'block_id':None}]) for d in decisions)
            require(sha(end['response']) == x['body_sha256'], 'closure body conflict')
            out['time_conflicts']=recorded_time_conflicts(prep,end,r)
            if 'observed_reply_id' not in end:
                # Old portable writers could not install a revision. A
                # committed revision is separately assessable under the
                # original review predicate, never a positive ID readback.
                require(end.get('criterion_identity',{}).get('relation') == 'revise'
                        and end.get('declaration',{}).get('status') == 'DECLARED',
                        MISSING_IDENTITY)
                out.update(status=HISTORICAL_REVISION, reason=MISSING_IDENTITY)
                return out
            out['status'] = 'COMPLETE'
        else:
            out['status'] = 'RETURNED'
    except (ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
        out.update(status='INVALID', reason=str(exc))
    return out


def require_correction_receipt(events, card):
    """Qualify the already source-checked assistant excerpt for current use.

    Consider the entire observation snapshot, including claims outside the
    selected pair. A subsequent conflict cannot rewrite an old preparation.
    """
    if card is None:
        return
    mistake = card['mistake']
    end = events[mistake['finish_event'] - 1]
    prep = events[end['evidence_binding']['preparation_ref'] - 1]
    rec = receipt(events, prep, mistake['id'], end['response'])
    require(rec['status'] == 'COMPLETE' and rec['closure']['seq'] == end['seq'],
            'correction receipt unverified: ' + (rec['reason'] or rec['status']))


def correction_dependency_failure(events, prep, review_result):
    """Recheck only support obtained through the prepared correction card.

    The original review resolved its cited source at the review boundary.
    A complete block or record selected independently has no card dependency.
    """
    extent = review_result['source_extent']
    if extent and extent['extent'] == 'EXCERPT_ONLY':
        try:
            require_correction_receipt(events, prep['criterion_projection']['correction'])
        except ValueError as exc:
            return str(exc)
    return None


def exposure(events, prep, ref):
    """Return the selected extent; a source locator alone never proves inspection."""
    from notepad import projection_source
    require(isinstance(ref, dict) and set(ref) == {'event_ref','block_id'}
            and type(ref['event_ref']) is int, 'invalid source reference')
    p = prep.get('criterion_projection', {})
    for selected in p.get('current_inputs', []) + p.get('historical_sources', []):
        if same(ref, selected):
            return {'extent':'BLOCK_OR_RECORD','source':projection_source(events, ref)}
    card = p.get('correction')
    if card:
        for part in ('mistake','correction'):
            entry = card[part]
            end = events[entry['finish_event']-1]
            selected = ({'event_ref':end['evidence_binding']['preparation_ref'],'block_id':entry['id']}
                        if entry['role'] == 'user' else {'event_ref':entry['finish_event'],'block_id':None})
            if same(ref, selected):
                require_correction_receipt(events, card)
                return {'extent':'EXCERPT_ONLY','quote':entry['quote'],'reference':ref}
    raise ValueError('review source is not part of this prepared view')


def selection(prep):
    return prep.get('criterion_selection', {'mode':'LEGACY_UNKNOWN'})


def receipt_order(prep, start, result, closure, host):
    # Shared by capture and review. Grace is exclusively a coverage measure.
    dates = [stamp(e.get('time')) for e in (prep,start,result,closure)]
    if not all(dates) or host is None:
        return 'MISSING_OR_INCOMPARABLE_RECEIPT_TIME'
    if not (prep['seq'] < start['seq'] < result['seq'] < closure['seq']):
        return 'RECEIPT_EVENT_ORDER'
    if not dates[0] <= host <= dates[1]:
        return 'SEND_OUTSIDE_PREPARATION_OBSERVATION'
    if not dates[1] <= dates[2] <= dates[3]:
        return 'RECEIPT_OR_CLOSURE_CLOCK_ORDER'
    return None


def review_clock(events, prep, result, body, observed_time, reply_id, closing_time):
    # Only the unique occurrence accepted by receipt() can contribute a clock.
    # Never supply a missing persisted time from a later readback.
    rec = receipt(events,prep,reply_id,body)
    clock = timing(rec,observed_time)
    if clock['status']=='CONFLICT':
        return 'CONFLICT','CONFLICTING_HOST_TIMES'
    end = rec['closure']
    if end is None and closing_time is not None and rec['status']=='RETURNED':
        end = {'seq':len(events)+1,'time':closing_time,'kind':'finish'}
    if (rec['status'] not in ('COMPLETE','RETURNED',HISTORICAL_REVISION) or not end or end['kind']!='finish'
            or reply_id is None or body is None):
        return 'UNVERIFIED',rec['reason'] or 'NO_BOUND_CLOSED_OCCURRENCE'
    if clock['invalid_time']:
        return 'UNVERIFIED',INVALID_TIME
    host = clock['host_time']
    t = stamp(result.get('time'))
    prior = stamp(prep.get('time'))
    if not (host and t and prior):
        return 'UNVERIFIED','MISSING_OR_INCOMPARABLE_TIME'
    if not t < host:
        return 'NOT_BEFORE_HOST_SEND','REVIEW_NOT_BEFORE_SEND'
    if not (prior <= t and prep['seq'] < result['seq'] < rec['start']['seq']):
        return 'UNVERIFIED','PREPARATION_REVIEW_ORDER'
    reason = receipt_order(prep,rec['start'],rec['result'],end,host)
    if reason:
        return 'UNVERIFIED',reason
    return 'BEFORE_HOST_SEND_REPORTED',None


def review(events, prep, body=None, observed_time=None, reply_id=None, *, closing_time=None):
    """Original review is qualified at the first applicable observation/closure."""
    unknown = {'criterion':None,'relationship':'UNASSESSED'}
    out = {'status':'NOT_RECORDED','reason':None,'start':None,'result':None,
           'timing':'UNVERIFIED','causal_status':'UNVERIFIED','disposition':None,
           'proposed':unknown,'selected':unknown,'source_extent':None}
    ends = closures(events, prep)
    end = ends[0] if len(ends) == 1 else None
    cutoffs = [end['seq']] if end else []
    # A correctly bound observation START remains causal evidence even if its
    # result fails. Qualification/uniqueness for capture is a separate question.
    for start, _ in pairs(events, RECEIPT):
        try:
            x = receipt_start(events, prep, start)
            require(reply_id is None or x['reply_id'] == reply_id, 'different occurrence')
            require(body is None or x['body_sha256'] == sha(body), 'different observed body')
            require(end is None or start['seq'] < end['seq'], 'retrospective receipt')
            cutoffs.append(start['seq'])
        except (ValueError, KeyError, TypeError, AttributeError, IndexError):
            continue
    cutoff = min(cutoffs) if cutoffs else len(events)+1
    all_pairs = [(s,r) for s,r in pairs(events, REVIEW)
                 if same(s['action']['target_preparation_ref'], prep['seq'])]
    original = [(s,r) for s,r in all_pairs if s['seq'] < cutoff]
    out['retrospective_refs'] = [e['seq'] for s,r in all_pairs for e in (s,r)
                                 if e and e['seq'] >= cutoff]
    if not original:
        # Report a late pre-closure attempt separately from an absent original
        # review; post-closure imports never change the original verdict.
        late=[(s,r) for s,r in all_pairs if cutoff <= s['seq'] < (end['seq'] if end else len(events)+1)]
        if late:
            out.update(status='LATE',causal_status='AFTER_OBSERVATION_OR_CLOSURE',
                       timing='NOT_BEFORE_HOST_SEND',start=late[0][0],result=late[0][1])
        return out
    try:
        require(len(original) == 1, 'ambiguous review proposal')
        s,r = original[0];out.update(start=s, result=r)
        a = s['action'];x = a['arguments'];p = prep.get('criterion_projection', {})
        identity = p.get('criterion_identity')
        require(identity is not None, 'unidentified governing criterion')
        require(a['origin'] == 'PARTICIPANT_IMPORTED' and same(a['turn'], prep['turn']), 'proposal origin/turn')
        require(isinstance(x, dict) and set(x) == {'criterion_ref','criterion_identity','proposed_reply','sha256'}, 'invalid proposal shape')
        require(same(x['criterion_identity'], identity) and same(x['criterion_ref'], identity['declaration_event_ref']), 'proposal criterion binding')
        require(text(x['proposed_reply']) and x['sha256'] == sha(x['proposed_reply']), 'proposal digest')
        require(prep['seq'] < s['seq'], 'proposal ordering')
        if r is None:
            out['status'] = 'UNREVIEWED';return out
        if r['seq'] >= cutoff:
            out.update(status='LATE',causal_status='AFTER_OBSERVATION_OR_CLOSURE',timing='NOT_BEFORE_HOST_SEND')
            return out
        a = r['action'];y = a['result']
        require(a['status'] == 'RETURNED' and a['origin'] == 'PARTICIPANT_IMPORTED'
                and same(a['turn'], prep['turn']) and same(a['target_preparation_ref'], prep['seq']), 'review result failed or misbound')
        fields = {'disposition','selected_reply','sha256','source','basis','changed_reply','revised_criterion','criterion_identity','comparison'}
        require(isinstance(y, dict) and fields <= set(y) <= fields | {'adoption'}, 'invalid review fields')
        require(same(y['criterion_identity'], identity), 'review criterion binding')
        require(text(y['selected_reply']) and y['sha256'] == sha(y['selected_reply']), 'selected digest')
        require(type(y['changed_reply']) is bool and y['changed_reply'] == (y['selected_reply'] != x['proposed_reply']), 'changed-reply binding')
        require(y['disposition'] in ('keep','restore','revise','hold') and text(y['basis']), 'review disposition/basis')
        require(y['disposition'] != 'restore' or y['changed_reply'], 'restore requires changed text')
        require((y['disposition'] == 'revise' and text(y['revised_criterion'])
                 and y['revised_criterion'] != p['criterion']['value']) or
                (y['disposition'] != 'revise' and y['revised_criterion'] is None), 'invalid criterion revision')
        out['source_extent'] = exposure(events[:r['seq']-1], prep, y['source'])
        require(y['source']['event_ref'] < s['seq'] and y['source']['event_ref'] != s['seq'], 'source ordering')
        c = y['comparison'];require(isinstance(c, dict) and set(c) == {'proposed','selected'}, 'comparison shape')
        for v in c.values():
            require(isinstance(v, dict) and set(v) == {'criterion','relationship'}, 'comparison fields')
            require((v['criterion'] is None and v['relationship'] == 'UNASSESSED') or
                    (text(v['criterion']) and v['relationship'] in ('SAME_REPORTED','DIFFERENT_REPORTED')), 'comparison value')
        if selection(prep)['mode'] in ('RETAINED','CAPTURE_ONLY','LEGACY_UNKNOWN'):
            require(same(y.get('adoption'), {'criterion_identity':identity,'source':y['source'],'basis':y['basis']}),
                    'retained criterion requires explicit current review adoption')
        timing,out['timing_reason']=review_clock(events,prep,r,body,observed_time,reply_id,closing_time)
        out.update(status='QUALIFIED' if body is None or body == y['selected_reply'] else 'MISMATCH',
                   causal_status='BEFORE_RECORDED_OBSERVATION',timing=timing,disposition=y['disposition'],
                   proposed=c['proposed'],selected=c['selected'])
    except (ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
        out.update(status='INVALID',reason=str(exc))
    return out


def recovery(events, prep, start, result):
    """Qualify recovery credit, never execute recovery or infer host delivery."""
    try:
        claim=occurrence_start(events,start)
        require(same(claim['preparation_ref'],prep['seq']), 'recovery claim target')
        a=start['action'];x=a['arguments'];y=result['action']['result'] if result else None
        require(a['name'] in (RECOVERY,RESUME) and a['origin']=='PARTICIPANT_IMPORTED'
                and result and result['action']['status']=='RETURNED'
                and result['action']['origin']=='PARTICIPANT_IMPORTED', 'recovery status/origin')
        require(isinstance(x,dict) and isinstance(y,dict) and text(y.get('visible_text')), 'recovery payload')
        occurrences=[s for s,r in pairs(events,RECOVERY)+pairs(events,RESUME)
                     if same(s['action']['target_preparation_ref'],prep['seq'])]
        require(len(occurrences)==1, 'ambiguous recovery occurrence')
        require(same(a['target_preparation_ref'],prep['seq']) and same(a['turn'],prep['turn'])
                and same(result['action']['target_preparation_ref'],prep['seq']), 'recovery target')
        require(x.get('request_id')==request(prep) and text(x.get('reply_id')), 'recovery request/reply')
        require(not competing(events,prep,x['reply_id']), 'reply occurrence claimed by another request/preparation')
        ends=closures(events,prep);require(len(ends)==1 and ends[0]['kind']=='abort', 'original abort required')
        end=ends[0];refkey='park_ref' if a['name']==RECOVERY else 'hold_ref'
        require(same(x.get(refkey),end['seq']) and end['reason']==(PARK if a['name']==RECOVERY else HOLD), 'original park/hold mismatch')
        require(end['seq']<start['seq']<result['seq'], 'recovery ordering')
        h=x.get('body_sha256') if a['name']==RECOVERY else x.get('released_sha256')
        require(h==sha(y['visible_text']), 'recovered body mismatch')
        require(y.get('pairing')==('HOST_PARENT_MATCH' if a['name']==RECOVERY else 'LOCAL_HOST_READBACK'), 'recovery pairing')
        if a['name']==RECOVERY:
            room=x.get('room_id');parent=x.get('direct_parent')
            require(text(room) and parent in (request(prep), f'{room}~{room}~CalpicoMessage~{request(prep)}'), 'recovery parent')
            require(y.get('host_sent_at') is None or stamp(y['host_sent_at']) is not None,
                    'invalid recovered host timestamp')
        else:
            draft=x.get('draft_sha256')
            require(isinstance(draft,str) and len(draft)==64 and all(c in '0123456789abcdef' for c in draft)
                    and text(y.get('review_source'))
                    and stamp(y.get('review_received_at')) is not None, 'resume review binding')
            published=stamp(y.get('published_at'));reviewed=stamp(y['review_received_at'])
            require(published is not None and reviewed<=published, 'review/publication timing unresolved or contradictory')
        # A compatible partial receipt is one occurrence, not a second recovery.
        raw=receipt(events,prep,x['reply_id'],y['visible_text'])
        require(raw['status']!='INVALID', raw['reason'] or 'invalid partial receipt')
        if raw['start']:
            z=raw['start']['action']['arguments']
            require(z['reply_id']==x['reply_id'] and z['body_sha256']==h,'partial occurrence conflict')
            prior=timing(raw)['host_time']
            recovered=stamp(y.get('host_sent_at') if a['name']==RECOVERY else y.get('published_at'))
            require(prior is None or recovered is None or prior==recovered, 'partial/recovery timestamp conflict')
        return {'status':'QUALIFIED','reply_id':x['reply_id'],'body_sha256':h,'result_ref':result['seq']}
    except (ValueError,KeyError,TypeError,AttributeError,IndexError) as exc:
        return {'status':'INVALID','reason':str(exc)}


def criterion_provenance(events, anchor):
    """Report protocol support only; never roll back or pronounce a criterion false."""
    if not anchor or anchor.get('status')!='DECLARED':
        return {'status':'NO_DECLARED_CRITERION'}
    e=events[anchor['event_ref']-1]
    if e['kind']!='finish' or not e.get('criterion_identity',{}).get('relation')=='revise':
        return {'status':'DECLARATION_RECORDED','event_ref':e['seq'],'semantic_support':'NOT_EVALUATED'}
    prep=next(p for p in events if p['kind']=='begin' and same(p['turn'],e['turn']))
    # Only review-linked revisions are classified; ordinary explicit core revisions
    # have no inferred review provenance.
    if not any(s['action']['target_preparation_ref']==prep['seq'] for s,r in pairs(events[:e['seq']],REVIEW)):
        return {'status':'DECLARATION_RECORDED','event_ref':e['seq'],'semantic_support':'NOT_EVALUATED'}
    rec=receipt(events,prep,body=e['response'])
    # Only the installed revision can use its historical receipt chain.
    # A later keep still needs a complete, independently identified occurrence.
    assessable=rec['status'] in ('COMPLETE',HISTORICAL_REVISION)
    host=timing(rec)['host_time'] if assessable else None
    reply_id=rec['start']['action']['arguments']['reply_id'] if assessable else None
    v=review(events[:e['seq']],prep,e['response'],host,reply_id)
    failure=correction_dependency_failure(events,prep,v)
    supported=assessable and revision_eligible(v,e['declaration']['value']) and failure is None
    # A later qualified, exact-text keep is a new current report, not a rewrite.
    last_keep_issue=None
    for f in events[e['seq']:]:
        if f['kind']!='finish':continue
        p=next(p for p in events if p['kind']=='begin' and same(p['turn'],f['turn']))
        pid=p.get('criterion_projection',{}).get('criterion_identity')
        if not same(pid, {**e['criterion_identity'], 'declaration_event_ref':e['seq']}):continue
        r=receipt(events,p,body=f['response'])
        h=timing(r)['host_time'] if r['status']=='COMPLETE' else None
        rid=r['start']['action']['arguments']['reply_id'] if r['start'] and r['status']=='COMPLETE' else None
        q=review(events[:f['seq']],p,f['response'],h,rid)
        if q['disposition']=='keep' and q.get('timing_reason'):
            last_keep_issue={'finish_ref':f['seq'],'reason':q['timing_reason']}
        if (r['status']=='COMPLETE' and q['status']=='QUALIFIED' and q['disposition']=='keep'
                and q['selected']['relationship']=='SAME_REPORTED' and q['selected']['criterion']==anchor['value']
                and q['timing']=='BEFORE_HOST_SEND_REPORTED' and correction_dependency_failure(events,p,q) is None):
            return {'status':'CURRENT_KEEP_REPORTED','event_ref':e['seq'],'support_ref':q['result']['seq'],'semantic_support':'NOT_EVALUATED'}
    return {'status':'REVIEW_QUALIFIED' if supported else 'REVIEW_PROVENANCE_UNRESOLVED',
            'event_ref':e['seq'],'review_status':v['status'],'reason':v['reason'] or failure or (None if assessable else rec['reason']) or v.get('timing_reason'),
            **({'review_timing':v['timing']} if v.get('timing_reason') else {}),
            **({'last_keep_timing_issue':last_keep_issue} if last_keep_issue else {}),
            'semantic_support':'NOT_EVALUATED','requires_current_disposition_when_load_bearing':not supported}
