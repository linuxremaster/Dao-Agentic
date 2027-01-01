"""Read-only index of separately sourced turn evidence; never repairs a ledger."""
import argparse
import json
from pathlib import Path
from types import SimpleNamespace

from chat_feedback import Notepad, NAME, PROPOSAL, bindings, message, readback, require, timestamp
import evidence_authority as authority
from observations import Inputs, check_original, string

SCHEMA = 'turn-evidence-index/v3'
PARK_REASON = 'Manual wrapper parked unresolved reply for later host readback'
RECOVERY_ACTION = 'chatgpt_retrospective_reply_v1'
LOCAL_GATE_RESUME = 'local_host_gate_resume_v1'


def item(status, *refs, **details):
    return {'status': status, 'event_refs': [x['seq'] for x in refs if x], **details}


def auxiliary(inputs,path,kind,bound,start):
    """No optional document can supply a visible occurrence or its clock."""
    try:
        _,record=inputs.load(path,kind)
        require(isinstance(record,dict) and record.get('channel')=='chatgpt'
                and string(record.get('message_id')), 'invalid optional envelope')
        sid=record['message_id']
        match='MATCH' if sid==bound else 'CONFLICT' if bound else 'UNBOUND'
        # Only the qualified occurrence can establish scope. An optional
        # report cannot introduce a room for an unscoped or legacy record.
        occurrence=start['action']['arguments'] if bound else {}
        fields=[k for k in ('room_id','request_id') if k in record]
        require(all(string(record[k]) for k in fields), 'invalid optional scope')
        conflicts=[k for k in fields if k in occurrence and record[k]!=occurrence[k]]
        unknown=[k for k in fields if k not in occurrence]
        if conflicts or unknown:
            reason='SCOPE_CONFLICT' if conflicts else 'SCOPE_UNVERIFIED'
            return item('UNVERIFIED',reply_id=sid,reason=reason,scope_fields=conflicts or unknown,
                        id_binding='CONFLICT' if conflicts or match=='CONFLICT' else 'UNBOUND',
                        source_sha256=inputs.receipts.get(kind))
        if kind=='accounting':
            from token_accounting import provider_usage
            usage=provider_usage(record.get('usage'),supplied=True)
            require(usage['status']=='ADAPTER_REPORTED','invalid accounting')
            if match!='MATCH':
                return item('UNVERIFIED',reply_id=sid,id_binding=match)
            return item('ADAPTER_REPORTED',start,reply_id=sid,id_binding=match,usage=usage)
        raw=record.get('status')
        require('status' not in record or string(raw),'invalid send status')
        normalized=raw.lower() if raw else ''
        outcome=('ACCEPTED_REPORTED' if normalized in ('accepted','sent','success') else
                 'FAILED_REPORTED' if normalized in ('failed','error','rejected','denied') else
                 'OUTCOME_UNKNOWN')
        return item(outcome,start,reply_id=sid,id_binding=match,host_status=raw)
    except (OSError,ValueError,TypeError,KeyError,RecursionError,ImportError):
        return item('INVALID_AUXILIARY_RECEIPT' if kind=='send' else 'INVALID_ACCOUNTING',
                    source_sha256=inputs.receipts.get(kind))


def collect(n, request_id, *, request=None, sent=None, visible=None, local_reply=None,
            witnessed=False, expected_room=None, accounting=None, inputs=None):
    inputs = inputs or Inputs()
    events = n.history()
    n._replay(events)
    steps = {k:item('NOT_RECORDED') for k in
             ('request','preparation','correction','proposal','review','send','accounting','readback','closure','recovery')}
    out = {'schema': SCHEMA,'request_id':request_id,'through_event':events[-1]['seq'],
           'steps':steps,'local_actions':[]}
    preps = [e for e in events if e['kind']=='begin'
             and (e['packet']['context'] or [{}])[0].get('id')==request_id
             and (e['packet']['context'] or [{}])[0].get('role')=='user']
    if witnessed:
        steps['request']=item('LOCAL_WITNESS_OBSERVED')
    if request:
        request=inputs.message(request,'user','request')
        steps['request'] = item('HOST_SOURCE_SUPPLIED' if request.ident==request_id
                                else 'HOST_SOURCE_CONFLICT',message_id=request.ident)
    if len(preps)>1:
        steps['preparation']=item('AMBIGUOUS', *preps)
        return out
    prep = next(iter(preps), None)
    if prep:
        out['turn']=prep['turn']
        source=prep.get('host_source')
        if source:
            require(expected_room is None or expected_room==source['room_id'],'wrong ledger room')
            expected_room=source['room_id']
        elif request:
            expected_room=request.room
        if request:
            try:
                check_original(prep,request)
            except ValueError:
                steps['request']['status']='HOST_SOURCE_CONFLICT'
                steps['readback']=item('VISIBLE_CONFLICT')
                return out
            steps['request']['status']='HOST_SOURCE_MATCH'
        elif not witnessed:
            steps['request']=item('LEDGER_ONLY',prep)
        proj=prep.get('criterion_projection', {})
        steps['preparation']=item('RECORDED',prep,criterion=proj.get('criterion_identity'),
                                  history_selection=proj.get('history_selection'),
                                  selection=authority.selection(prep))
        card=proj.get('correction')
        steps['correction']=(item('SOURCE_PAIR_RECORDED',prep,source_refs=[
            card[x]['finish_event'] for x in ('mistake','correction')])
            if card else item('NO_CARD_RECORDED',prep))
        ends=[e for e in events if e.get('turn')==prep['turn'] and e['kind'] in ('finish','abort')]
        require(len(ends)<=1, 'ambiguous closure')
        end=next(iter(ends),None)
        parked=end and end['kind']=='abort' and end.get('reason')==PARK_REASON
        steps['closure']=item('PARKED' if parked else 'FINISHED' if end and end['kind']=='finish' else
                              'ABORTED' if end else 'OPEN',end)
    qualified_receipt = None
    start, received = None,None
    if prep:
        pairs=[(a,b) for a,b in authority.pairs(events,NAME) if a['action']['target_preparation_ref']==prep['seq']]
        start,received=pairs[0] if len(pairs)==1 else (None,None)
        body=end['response'] if end and end['kind']=='finish' else None
        qualified_receipt=authority.receipt(events,prep,body=body)
        receipt_id=(start['action']['arguments'].get('reply_id') if start and isinstance(start['action']['arguments'],dict) else None)
        host_time=(received['action']['result'].get('host_sent_at')
                   if qualified_receipt['status']=='COMPLETE' else None)
        results={e['action']['start_ref']:e for e in events if e['kind']=='action_result'}
        v=authority.review(events,prep,body,host_time,receipt_id)
        steps['proposal']=item('RECORDED' if v['start'] else 'NOT_RECORDED',v['start'])
        steps['review']=item('RECORDED' if v['status']=='QUALIFIED' else v['status'],v['result'],
                             disposition=v['disposition'],reason=v['reason'],causal_status=v['causal_status'],
                             retrospective_refs=v['retrospective_refs'])
        if len(pairs)>1 or qualified_receipt['status']=='INVALID':
            refs=[e for a,b in pairs for e in (a,b) if e]
            steps['readback']=item('AMBIGUOUS' if len(pairs)>1 else 'RECEIPT_UNVERIFIED',*refs,
                                  receipt_status=qualified_receipt['status'],reason=qualified_receipt['reason'])
        for e in events:
            if e['kind']!='action_start' or e['action']['target_preparation_ref']!=prep['seq']:
                continue
            action=e['action']
            result=results.get(e['seq'])
            if action['name']==RECOVERY_ACTION:
                arguments=action['arguments'] if isinstance(action['arguments'],dict) else {}
                steps['recovery']=item('RECOVERED_RETROSPECTIVELY'
                    if authority.recovery(events,prep,e,result)['status']=='QUALIFIED' else 'RECOVERY_UNVERIFIED',
                    e,result,reply_id=arguments.get('reply_id'),park_ref=arguments.get('park_ref'))
            if action['name']==LOCAL_GATE_RESUME:
                arguments=action['arguments'] if isinstance(action['arguments'],dict) else {}
                steps['recovery']=item('LOCAL_RESUME_RECORDED'
                    if authority.recovery(events,prep,e,result)['status']=='QUALIFIED' else 'RECOVERY_UNVERIFIED',
                    e,result,reply_id=arguments.get('reply_id'),hold_ref=arguments.get('hold_ref'))
            if action['origin']=='LOCAL_EXECUTION':
                out['local_actions'].append(item(result['action']['status'] if result else 'OPEN',e,result,
                     returncode=(result['action'].get('result') or {}).get('returncode') if result else None))
    bound = (receipt_id if start and
             qualified_receipt['status'] in ('STARTED','RETURNED','COMPLETE') else None)
    if accounting:
        steps['accounting']=auxiliary(inputs,accounting,'accounting',
                                      bound if qualified_receipt and qualified_receipt['status']=='COMPLETE' else None,start)
    if sent:
        steps['send']=auxiliary(inputs,sent,'send',bound,start)
    elif local_reply:
        steps['send']=item('LOCAL_PUBLISHED',start,reply_id=local_reply.reply_id,
                           id_binding='MATCH' if bound==local_reply.reply_id else 'UNBOUND' if not bound else 'CONFLICT')
    elif start:
        steps['send']=item('OUTCOME_UNKNOWN',start,reply_id=bound,id_binding='LEDGER_ONLY')
    if received and qualified_receipt['status']!='INVALID':
        steps['readback']=item('LEDGER_RECEIPT_ONLY' if qualified_receipt['status']=='COMPLETE'
                              else 'RECEIPT_UNVERIFIED',start,received,
                              receipt_status=qualified_receipt['status'],reason=qualified_receipt['reason'])
    if visible or local_reply:
        if local_reply:
            require(local_reply.request_id==request_id, 'local visible reply belongs to another request')
            observed=(local_reply.reply_id,local_reply.text,timestamp(local_reply.sent_at))
        else:
            visible=inputs.message(visible,'aeon','reply')
            observed=message(visible,'aeon',with_timestamp=True)
        vid=observed[0]
        pairing='HOST_PARENT_MATCH' if local_reply else visible.parent_status(request_id,expected_room)
        if pairing=='PARENT_CONFLICT' or (prep and 'host_source' in prep and
                                           (local_reply or pairing!='HOST_PARENT_MATCH')):
            steps['readback']=item('VISIBLE_CONFLICT',start,received,reply_id=vid,request_pairing=pairing)
            return out
        if not bound:
            steps['readback']=item('VISIBLE_UNBOUND',reply_id=vid)
        elif bound!=vid:
            steps['readback']=item('VISIBLE_CONFLICT',start,received,reply_id=vid)
        else:
            try:
                check=readback(n,SimpleNamespace(reply=visible),observed=observed if local_reply else visible)
            except ValueError:
                steps['readback']=item('VISIBLE_CONFLICT',start,received,reply_id=vid)
            else:
                steps['readback']=item(check['status'],start,received,reply_id=vid)
                if check['status']=='MATCH':
                    steps['review'].update(text_match=check['criterion_review'],timing=check['review_timing'],
                                           reported_comparison=check['applied_criterion']['relationship'])
        steps['readback']['request_pairing']=pairing
    return out


def snapshot(db, request_id, **evidence):
    n=Notepad(db,readonly=True)
    try:
        n.db.execute('BEGIN')
        return collect(n,request_id,**evidence)
    finally:
        n.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',type=Path,required=True)
    p.add_argument('--request-id',required=True)
    p.add_argument('--request')
    p.add_argument('--send-receipt')
    p.add_argument('--accounting','--accounting-receipt')
    p.add_argument('--visible-reply')
    a=p.parse_args()
    print(json.dumps(snapshot(a.db,a.request_id,request=a.request,sent=a.send_receipt,
                              visible=a.visible_reply,accounting=a.accounting),ensure_ascii=False))


if __name__=='__main__':
    main()
