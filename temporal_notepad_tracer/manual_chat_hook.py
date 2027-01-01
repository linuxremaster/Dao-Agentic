"""Mandatory capture on invocation. Does not send replies or subscribe to the Dot."""
import argparse
import hashlib
import struct
from contextlib import closing
import json
import os
from pathlib import Path
import sys

from chat_feedback import Notepad, begin, bindings, finish, message, preparation, readback, require, sha

from turn_collector import PARK_REASON, RECOVERY_ACTION, snapshot
from observations import Inputs, check_original, string
from notepad import same_record, decode_json
import sqlite3

ROOT = Path(__file__).resolve().parent
SCHEMA = 'manual-chat-hook/v3'
PREFIX_ONLY = 'manual-chat-hook/v2'
LEGACY = 'manual-chat-hook/v1'


def switch(raw):
    if raw != 'on':
        raise ValueError('manual capture cannot be disabled')
    return raw


def attach_index(result, args, **evidence):
    try:
        result['evidence_index'] = snapshot(args.db, args.request_id, inputs=args.inputs,
                                            accounting=getattr(args,'accounting',None), **evidence)
    except (OSError, ValueError, TypeError, AttributeError, KeyError, sqlite3.Error):
        # Index generation must not turn an already committed capture into a retry.
        result['evidence_index'] = {'status': 'UNAVAILABLE'}
    return result


def recover_parked(n, prep, park, args):
    rid, body, host_time=message(args.reply,'aeon',with_timestamp=True)
    expected={'request_id':args.request_id,'reply_id':rid,'body_sha256':sha(body),
              'park_ref':park['seq'],'room_id':args.room,'direct_parent':args.reply.parent}
    actual={'visible_text':body,'host_sent_at':host_time.isoformat() if host_time else None,
            'pairing':'HOST_PARENT_MATCH','mode':'RETROSPECTIVE'}
    events=n.history()
    for a,_ in bindings(events):
        if a['action']['arguments'].get('reply_id')==rid:
            require(a['action']['target_preparation_ref']==prep['seq'] and
                    a['action']['arguments'].get('body_sha256')==sha(body),
                    'reply conflicts with an existing ledger receipt')
    starts=[e for e in events if e['kind']=='action_start' and
            e['action']['name']==RECOVERY_ACTION and
            (e['action']['target_preparation_ref']==prep['seq'] or
             e['action']['arguments'].get('reply_id')==rid)]
    require(len(starts)<=1,'ambiguous recovery')
    if starts:
        s=starts[0]
        require(s['action']['target_preparation_ref']==prep['seq'] and
                s['action']['arguments']==expected,'prior recovery conflicts with supplied host evidence')
        start=s['seq']
    else:
        start=n.import_action_start(prep['seq'],RECOVERY_ACTION,expected)
    results=[e for e in n.history() if e['kind']=='action_result' and e['action']['start_ref']==start]
    require(len(results)<=1,'ambiguous recovered result')
    if results:
        result=results[0]
        require(result['action']['status']=='RETURNED' and result['action']['result']==actual,
                'prior recovered result disagrees')
        ref=result['seq']
    else:
        ref=n.import_action_result(start,'RETURNED',actual)
    require(n.event(ref)['action']['result']==actual,'recovered result failed readback')
    return {'status':'RECOVERED_RETROSPECTIVELY','request_pairing':'HOST_PARENT_MATCH',
            'park_ref':park['seq'],'recovery_ref':ref,'reply_id':rid}


def prefix_identity(n, last):
    require(type(last) is int and last > 1, 'invalid preparation anchor')
    h=hashlib.sha256(b'Tracer manual ticket exact event prefix v2\0')
    count=0
    for seq,body in n.db.execute('SELECT seq,CAST(body AS BLOB) FROM events WHERE seq<=? ORDER BY seq',(last,)):
        count+=1
        require(seq==count,'incomplete event prefix')
        h.update(struct.pack('>QQ',seq,len(body)))
        h.update(body)
    require(count==last,'preparation missing from this ledger')
    return h.hexdigest()


def migrate_ticket(args,ticket):
    require(ticket.get('schema')==LEGACY and ticket.get('status')=='PREPARED',
            'only legacy prepared tickets can be migrated')
    if args.source_snapshot is not None:
        # Accept an independently retained trusted snapshot, not a changed path.
        import install
        snapshot_root=args.source_snapshot.resolve()
        install.verify(snapshot_root,install.INVENTORY,exact=True)
        install.verify_runtime(snapshot_root)
        meta=decode_json((snapshot_root/'snapshot/metadata.json').read_text(encoding='utf-8'))
        require(meta.get('source_database')==ticket.get('db'),'snapshot does not identify the original database')
        evidence=snapshot_root/'snapshot/evidence'
        exact=args.ticket_raw
        require(evidence.is_dir() and any(p.suffix=='.json' and p.read_bytes()==exact
                    for p in install.files(evidence)), 'snapshot does not contain the exact legacy ticket')
        source=snapshot_root/'snapshot/state.sqlite'
    else:
        source=args.source_db.resolve()
        require(ticket.get('db')==str(source),'legacy ticket requires its original source database')
    require(source.is_file(),'original source database unavailable')
    with closing(Notepad(source,readonly=True)) as old, \
         closing(Notepad(args.db,readonly=True)) as restored:
        seq=ticket['preparation_ref']
        require(preparation(old,ticket['turn'],ticket['request_id'])['seq']==seq,
                'original ticket differs from source preparation')
        digest=prefix_identity(old,seq)
        require(prefix_identity(restored,seq)==digest,'target lacks the exact original event prefix')
    updated={k:v for k,v in ticket.items() if k!='db'}
    return {**updated,'schema':PREFIX_ONLY,'prefix_sha256':digest}


def execute(args):
    args.inputs=Inputs(args.db)
    if args.phase == 'before':
        switch(os.environ.get('TRACER_MANUAL_AUTOMATION', 'on'))
        switch(args.automation or 'on')
        require(args.request, 'before with capture on needs the host request JSON')
        require((args.correction_catalog is None) == (args.correction_key is None),
                'supply both catalog and correction key')
        args.capture_only = args.criterion is None and args.continue_criterion is None
        args.recover = None
        args.revise_criterion_ref = None
        args.context_request = []
        args.manual_scope=True
        args.request=args.inputs.message(args.request,'user','request')
        args.request_id, args.room = args.request.ident, args.request.room
    else:
        # Preserve a supplied observation even if the accompanying ticket or source
        # proves unusable. Storage alone never contributes to receipt qualification.
        if args.phase in ('after','recover'):
            for kind,path in (('reply',args.reply),('request',args.request)):
                if path:
                    try:
                        args.inputs.retain(path,kind)
                    except OSError:
                        if kind=='request':
                            raise
                        args.reply=None
        args.ticket_raw,ticket=args.inputs.load(args.ticket,'ticket')
        require(isinstance(ticket,dict) and ticket.get('schema') in (SCHEMA,PREFIX_ONLY,LEGACY),
                'invalid ticket')
        if ticket.get('status')!='OFF':
            require(type(ticket.get('turn')) is int and ticket['turn']>0 and
                    type(ticket.get('preparation_ref')) is int and ticket['preparation_ref']>1 and
                    string(ticket.get('request_id')) and
                    (ticket.get('room') is None or string(ticket.get('room'))),'invalid ticket fields')
        if args.phase=='migrate-ticket':
            return migrate_ticket(args,ticket)
        if ticket.get('status') == 'OFF':
            return {'schema': SCHEMA, 'status': 'OFF'}
        require(ticket.get('status') == 'PREPARED', 'not a prepared ticket')
        if ticket['schema']==LEGACY:
            require(ticket.get('db') == str(args.db.resolve()), 'migrate legacy ticket before moving it')
        args.turn, args.request_id = ticket['turn'], ticket['request_id']
        args.room = ticket.get('room')

    require(args.db.is_file(), 'initialize the Tracer ledger first')
    n = Notepad(args.db)
    try:
        if args.phase == 'before':
            packet = begin(n, args)
            prep = preparation(n, packet['turn'], args.request_id, pending=True)
            return attach_index({'schema': SCHEMA, 'status': 'PREPARED', 'prefix_sha256':prefix_identity(n,prep['seq']),
                    'turn': packet['turn'], 'preparation_ref': prep['seq'],
                    'request_id': args.request_id, 'room': args.room, 'view': packet}, args, request=args.request)
        if ticket['schema'] in (SCHEMA,PREFIX_ONLY):
            require(prefix_identity(n,ticket['preparation_ref'])==ticket.get('prefix_sha256'),
                    'ticket does not match exact ledger prefix')
        prep = preparation(n, args.turn, args.request_id)
        require(prep['seq'] == ticket['preparation_ref'],'source preparation does not match ticket')
        binding=prep.get('host_source')
        if binding is not None:
            require(ticket['schema']==SCHEMA and 'room' in ticket and args.room==binding['room_id'],
                    'ticket room or schema differs from preparation')
            view=ticket.get('view')
            require(isinstance(view,dict) and same_record(view.get('turn'),prep['turn']) and
                    same_record(view.get('context'),prep['packet']['context']) and
                    same_record(view.get('criterion_projection',{}).get('history_through_event'),prep['seq']-1)
                    and same_record(view.get('criterion_identity'),prep['criterion_projection'].get('criterion_identity')),
                    'ticket view differs from preparation')
            args.room=binding['room_id']
        else:
            require(ticket['schema']!=SCHEMA,'missing original source binding')
            args.room=None
        ends=[e for e in n.history() if e.get('turn')==args.turn and e['kind'] in ('finish','abort')]
        require(len(ends)<=1,'ambiguous closure')
        end=next(iter(ends),None)
        parked=end and end['kind']=='abort' and end.get('reason')==PARK_REASON
        if args.phase=='park':
            if not parked:
                require(end is None,'turn already closed')
                n.abort(args.turn,PARK_REASON)
                end=next(e for e in n.history() if e.get('turn')==args.turn and e['kind']=='abort')
            return attach_index({'schema':SCHEMA,'status':'PARKED','turn':args.turn,'park_ref':end['seq']},args)
        if args.phase == 'abort':
            n.abort(args.turn, 'Manual wrapper: no verified reply supplied; capture discontinued')
            return attach_index({'schema': SCHEMA, 'status': 'ABORTED', 'turn': args.turn}, args)
        if parked and args.phase!='recover':
            return attach_index({'status':'PARKED_USE_RECOVER','park_ref':end['seq']},args)

        if args.request:
            args.request=args.inputs.message(args.request,'user','request')
            check_original(prep,args.request)
        reason='REPLY_UNAVAILABLE'
        audit_reply=None
        if args.reply:
            try:
                args.reply=args.inputs.message(args.reply,'aeon','reply')
                reason=args.reply.parent_status(args.request_id,args.room)
                if binding is None:
                    reason='LEGACY_ROOM_UNVERIFIED'
                else:
                    audit_reply=args.reply
            except (OSError,ValueError,KeyError,TypeError,AttributeError):
                reason='REPLY_EVIDENCE_INVALID'
        if reason!='HOST_PARENT_MATCH':
            result={'status':'PAIRING_UNRESOLVED','request_pairing':reason}
            if args.phase=='after' and end is None and not args.keep_open:
                # Do not let an unbound reply hold the serial slot. Preserve the
                # exact preparation and original ticket for explicit recovery.
                n.abort(args.turn,PARK_REASON)
                park=next(e for e in n.history() if e.get('turn')==args.turn and e['kind']=='abort')
                result.update(status='PARKED_UNRESOLVED',park_ref=park['seq'])
            return attach_index(result,args,request=args.request,sent=args.send_receipt,
                                visible=audit_reply,expected_room=args.room)
        if parked:
            return attach_index(recover_parked(n,prep,end,args),args,request=args.request,
                                sent=args.send_receipt,visible=args.reply,expected_room=args.room)
        result = finish(n, args)
        verified = readback(n, args)
        require(same_record(result,verified),'reply verification failed')
        verified['request_pairing']='HOST_PARENT_MATCH'
        return attach_index(verified, args, request=args.request, sent=args.send_receipt, visible=args.reply,expected_room=args.room)
    finally:
        n.close()


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', type=Path,
                   default=Path(os.environ.get('TRACER_DB', ROOT/'state/operational.sqlite')))
    cmd = p.add_subparsers(dest='phase', required=True)
    b = cmd.add_parser('before')
    b.add_argument('--automation', choices=['on'])
    b.add_argument('--request')
    scope=b.add_mutually_exclusive_group()
    scope.add_argument('--criterion')
    scope.add_argument('--continue-criterion', type=int)
    b.add_argument('--projection-source', action='append', default=[])
    b.add_argument('--correction-catalog')
    b.add_argument('--correction-key')
    for phase in ('after','recover'):
        a=cmd.add_parser(phase)
        a.add_argument('--ticket',required=True)
        a.add_argument('--reply')
        a.add_argument('--request')
        a.add_argument('--send-receipt')
        a.add_argument('--accounting','--accounting-receipt')
        a.add_argument('--next-inference-note')
        if phase=='after':
            a.add_argument('--keep-open',action='store_true',help='leave unresolved preparation open deliberately')
    migrate=cmd.add_parser('migrate-ticket')
    migrate.add_argument('--ticket',required=True)
    original=migrate.add_mutually_exclusive_group(required=True)
    original.add_argument('--source-db',type=Path)
    original.add_argument('--source-snapshot',type=Path)
    for phase in ('abort','park'):
        cmd.add_parser(phase).add_argument('--ticket',required=True)
    try:
        args=p.parse_args()
        result=execute(args)
        result['source_digests']=args.inputs.receipts
        print(json.dumps(result,ensure_ascii=False))
        if result.get('status') in ('PAIRING_UNRESOLVED','PARKED_UNRESOLVED','PARKED_USE_RECOVER','CAPTURED_UNVERIFIED','INVALID_LEDGER','INCOMPLETE'):
            return 2  # JSON distinguishes absence of capture from execution failure.
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as e:
        print(json.dumps({'status':'INPUT_OR_BINDING_UNVERIFIED',
                          'reason':str(e) if isinstance(e,ValueError) and not isinstance(e,UnicodeError) else type(e).__name__,
                          'source_digests':args.inputs.receipts}))
        print(f'Manual capture did not complete: {type(e).__name__}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
