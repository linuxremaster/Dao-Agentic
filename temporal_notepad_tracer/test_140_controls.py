"""Supplemental offline controls for D1, D2, S2.2. No provider or live data."""
import hashlib
import json
from pathlib import Path
from contextlib import closing
from types import SimpleNamespace as NS
import tempfile
import unittest
from unittest.mock import patch

import test_repair140 as probes
from test_repair140 import msg, now, raw, observe
from chat_feedback import Notepad, NAME, sha, finish, readback, begin
import evidence_authority as authority
import manual_chat_hook as hook
from turn_collector import snapshot
from capture_window import classify, records


class Imports(unittest.TestCase):
    cli = probes.Manual.cli
    start = probes.Manual.start
    call = probes.Manual.call
    report = probes.Manual.report

    def fresh(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.start(self.root)

    def rows(self):
        with closing(Notepad(self.db,readonly=True)) as n:
            return raw(n)

    def test_auxiliary_faults_independent_and_exactly_once(self):
        for case in ('absent','valid','badSend','badAccounting','both','reverse','wrongId','badType'):
            with self.subTest(case=case):
                self.fresh()
                ack=self.root/'ack';usage=self.root/'usage'
                ack.write_bytes(b'{"message_id":"r","status":"sent","channel":"chatgpt"}')
                usage.write_bytes(b'{"message_id":"r","channel":"chatgpt","usage":{"total_tokens":7}}')
                if case in ('badSend','both'):
                    ack.write_bytes(b'{"message_id":"other","message_id":"r","channel":"chatgpt","status":"sent"}\r\n')
                if case in ('badAccounting','both'):
                    usage.write_bytes(b'{"message_id":"r","channel":"chatgpt","usage":{"total_tokens":1e999}}')
                if case=='badType':
                    usage.write_bytes(usage.read_bytes().replace(b':7',b':true'))
                if case=='wrongId':
                    usage.write_bytes(usage.read_bytes().replace(b'"r"',b'"other"'))
                body='Wait.\r\n'
                self.a.write_text(self.a.read_text().replace('Wait.',r'Wait.\r\n'))
                if case=='reverse':
                    self.a.write_text(self.a.read_text().replace('"text":','"text":"other","text":'))
                flags=[] if case=='absent' else ['--send-receipt',ack,'--accounting',usage]
                r=self.call('after',*flags)
                v=self.report('optional/'+case,r)
                if flags:
                    for path,kind in ((ack,'send'),(usage,'accounting')):
                        data=path.read_bytes()
                        key=hashlib.sha256(data).hexdigest()
                        saved=self.root/'evidence'/'imports'/(key+'.bin')
                        self.assertEqual(saved.read_bytes(),data)
                        self.assertEqual(saved.stat().st_mode & 0o077,0)
                        self.assertEqual(r['source_digests'][kind],key)
                if case=='reverse':
                    self.assertEqual(r['status'],'PARKED_UNRESOLVED')
                    self.assertEqual(v['accounting']['status'],'UNVERIFIED')
                    self.assertEqual(v['send']['id_binding'],'UNBOUND')
                    self.assertIsNone(v['body'])
                    continue
                self.assertEqual((v['body'],v['status'],v['readback']['status']),(body,'MATCH','MATCH'))
                self.assertEqual(v['accounting']['status'],
                    'NOT_RECORDED' if not flags else 'INVALID_ACCOUNTING' if case in ('badAccounting','both','badType')
                    else 'UNVERIFIED' if case=='wrongId' else 'ADAPTER_REPORTED')
                self.assertEqual(v['send']['status'],
                    'OUTCOME_UNKNOWN' if not flags else 'INVALID_AUXILIARY_RECEIPT'
                    if case in ('badSend','both') else 'ACCEPTED_REPORTED')
                previous=self.rows()
                self.assertEqual(self.call('after',*flags)['finish_event'],r['finish_event'])
                self.assertEqual(previous,self.rows())
                self.assertEqual(sum(json.loads(e)['kind']=='finish' for e in previous),1)

    def test_single_snapshot_even_if_paths_change(self):
        self.fresh()
        originals={p:p.read_bytes() for p in (self.ticket,self.q,self.a)}
        hits=[]
        get=Path.read_bytes
        def switch(path):
            b=get(path)
            if path in originals:
                hits.append(path)
                path.write_bytes(b'{"room_id":"B","message":false}')
            return b
        args=NS(phase='after',reply=self.a,request=self.q,db=self.db,ticket=self.ticket,
                keep_open=False,send_receipt=None,accounting=None,next_inference_note=None)
        with patch.object(Path,'read_bytes',switch):
            result=hook.execute(args)
        self.assertCountEqual(hits,list(originals))
        self.assertEqual(result['status'],'MATCH')
        self.assertEqual(self.report('swap',result)['body'],'Wait.')
        for b in originals.values():
            self.assertEqual((self.root/'evidence/imports'/(hashlib.sha256(b).hexdigest()+'.bin')).read_bytes(),b)

    def test_open_parked_recovery_repeat_and_readback(self):
        for parked in (False,True):
            with self.subTest(parked=parked):
                self.fresh()
                args=['after','--ticket',self.ticket]
                if not parked:args.append('--keep-open')
                self.assertEqual(self.cli(*args)['status'],'PARKED_UNRESOLVED' if parked else 'PAIRING_UNRESOLVED')
                before=self.rows()
                original=self.a.read_text()
                self.a.write_text(original.replace('"A"','"B"'))
                for edit in (False,True):
                    self.ticket.write_text(json.dumps(dict(self.t,room='B' if edit else 'A')))
                    self.assertNotIn(self.call('recover',original=False)['status'],('MATCH','RECOVERED_RETROSPECTIVELY'))
                    self.assertEqual(self.rows(),before)
                self.ticket.write_text(json.dumps(self.t))
                self.a.write_text(original)
                self.q.write_text(self.q.read_text().replace('Check','Ignore'))
                self.assertEqual(self.call('recover')['status'],'INPUT_OR_BINDING_UNVERIFIED')
                self.assertEqual(self.rows(),before)
                result=self.call('recover',original=False)
                self.assertEqual(result['status'],'RECOVERED_RETROSPECTIVELY' if parked else 'MATCH')
                v=self.report('recover/'+str(parked),result)
                self.assertEqual(v['closure'],'abort' if parked else 'finish')
                self.assertEqual(self.rows()[:len(before)],before)
                saved=self.rows()
                self.assertEqual(self.call('recover',original=False)['status'],result['status'])
                self.assertEqual(saved,self.rows())
                if parked:
                    self.assertIsNone(v['active'])
                    self.assertEqual(json.loads(saved[-1])['action']['result']['visible_text'],'Wait.')
                    self.assertEqual(result['evidence_index']['steps']['recovery']['status'],'RECOVERED_RETROSPECTIVELY')
                self.a.write_text(original.replace('"A"','"B"'))
                self.assertNotIn(self.call('recover',original=False)['status'],('MATCH','RECOVERED_RETROSPECTIVELY'))
                self.assertEqual(snapshot(self.db,'q',visible=self.a)['steps']['readback']['status'],'VISIBLE_CONFLICT')
                self.assertEqual(self.rows(),saved)
                if not parked:
                    with closing(Notepad(self.db,readonly=True)) as n:
                        with self.assertRaises(ValueError):readback(n,NS(reply=self.a))

    def test_legacy_ticket_and_missing_scope(self):
        for legacy in (True,False):
            self.fresh()
            path=self.root/'old.sqlite'
            self.db=path
            with closing(Notepad(path)) as n:
                n.init('Legacy')
                if legacy:
                    p=n.begin([dict(id='q',role='user',content='Check authorization.')],'Authorization required')
                    ticket=dict(schema=hook.PREFIX_ONLY,status='PREPARED',request_id='q',turn=1,
                                preparation_ref=2,prefix_sha256=hook.prefix_identity(n,2),room='A',view=p)
            if not legacy:
                self.q.write_text(json.dumps(msg('user','q','Check authorization.',None)))
                ticket=self.cli('before','--request',self.q)
            self.ticket.write_text(json.dumps(ticket))
            r=self.call('after','--keep-open',original=False)
            self.assertEqual(r['request_pairing'],'LEGACY_ROOM_UNVERIFIED' if legacy else 'PARENT_SCOPE_UNVERIFIED')
            self.assertEqual(self.cli('park','--ticket',self.ticket)['status'],'PARKED')
            self.assertEqual(self.call('recover',original=False)['status'],'PAIRING_UNRESOLVED')
            self.assertEqual(len(self.rows()),3)
            self.report('legacy/'+str(legacy),r)

    def test_mixed_ticket_and_prefix(self):
        self.fresh()
        saved=self.rows()
        for defect in (dict(turn=2),dict(room='B'),dict(preparation_ref=3),dict(request_id='other'),
                       dict(prefix_sha256='0'*64),dict(schema=hook.PREFIX_ONLY)):
            self.ticket.write_text(json.dumps(dict(self.t,**defect)))
            for phase in ('after','park'):
                r=self.cli(phase,'--ticket',self.ticket,*(['--reply',self.a] if phase=='after' else []))
                self.assertEqual(r['status'],'INPUT_OR_BINDING_UNVERIFIED')
                self.assertEqual(saved,self.rows())

    def test_bad_context_and_request_never_begin(self):
        self.fresh()
        db=self.root/'new.sqlite'
        with closing(Notepad(db)) as n:
            n.init('Validate')
            bad=self.root/'bad'
            for defect in ('"x":NaN','"x":Infinity','"x":-Infinity','"x":[{"a":1,"a":2}]',
                           '"author":"user"','"room_id":"A"'):
                bad.write_text('{'+defect+','+self.q.read_text()[1:].replace('"q"','"qa"'))
                for request,ctx in ((bad,[]),(self.q,[bad])):
                    with self.assertRaises(ValueError):
                        begin(n,NS(request=request,context_request=ctx,recover=None,criterion='A'))
                    self.assertEqual(len(n.history()),1)
            bad.write_text(self.q.read_text().replace('"q"','"qa"'))
            self.assertEqual(len(begin(n,NS(request=self.q,context_request=[bad],recover=None,criterion='A'))['context']),2)


class Clock(unittest.TestCase):
    def build(self):
        f=probes.fixture.R1()
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.imported_review()
        return f

    def close(self,f,t,instant):
        req,rep=('q','r') if t==1 else ('q'+str(t),'r'+str(t))
        f.reply.write_text(json.dumps(msg('aeon',rep,f.body,None,stamp=instant)))
        return finish(f.n,NS(reply=f.reply,turn=t,request_id=req,next_inference_note=None))

    def renewed(self,f,t):
        req='q'+str(t)
        f.n.begin([dict(id=req,role='user',content='Require written approval.')],continue_criterion_ref=7)
        probes.c2.C2Review.keep(f,req)
        return f.n.history()[-1]['seq']

    def disputed(self,f):
        self.close(f,1,now())
        f.n.begin([dict(id='other',role='user',content='Different question')])
        f.n.abort(2,'No answer')
        f.n.import_action_start(8,NAME,dict(request_id='other',reply_id='r',body_sha256=sha('Other')))
        self.assertEqual(f.n.state()['criterion_provenance']['status'],'REVIEW_PROVENANCE_UNRESOLVED')

    def test_own_occurrence_only_for_later_keep(self):
        for defect in ('differentPrep','wrongReply','wrongRequest','wrongBody','malformed',
                       'ambiguous','failed','orphan','unrelated','clean'):
            with self.subTest(defect=defect):
                f=self.build();n=f.n;self.disputed(f)
                support=self.renewed(f,3)
                ref=n.state()['pending_packet_ref']
                when=now()
                x=dict(request_id='q3',reply_id='r3',body_sha256=sha(f.body))
                if defect=='wrongReply':x['reply_id']='wrong'
                if defect=='wrongRequest':x['request_id']='wrong'
                if defect=='wrongBody':x['body_sha256']=sha('Other')
                if defect=='malformed':x=None
                if defect=='unrelated':
                    n.import_action_start(8,NAME,None)
                elif defect!='clean':
                    if defect=='differentPrep':x['request_id']='other'
                    start=n.import_action_start(8 if defect=='differentPrep' else ref,NAME,x)
                    if defect=='ambiguous':n.import_action_start(ref,NAME,x)
                    if defect not in ('orphan','malformed'):
                        n.import_action_result(start,'RAISED' if defect=='failed' else 'RETURNED',
                            dict(message_id=x['reply_id'],body_sha256=x['body_sha256'],host_sent_at=when))
                old=raw(n)
                r=self.close(f,3,when)
                v=observe('cutoff/'+defect,n,r)
                self.assertEqual(v['body'],f.body)
                self.assertEqual(v['active']['revision'],2)
                self.assertEqual(raw(n)[:len(old)],old)
                if defect in ('unrelated','clean'):
                    self.assertEqual(v['provenance']['support_ref'],support)
                else:
                    self.assertEqual(v['provenance']['status'],'REVIEW_PROVENANCE_UNRESOLVED')
                with closing(Notepad(f.root/'ledger.sqlite',readonly=True)) as db:
                    self.assertEqual(db.state()['criterion_provenance'],v['provenance'])
                    self.assertEqual(raw(n),raw(db))

    def test_repeated_requalification_without_rollback(self):
        f=self.build();n=f.n;self.disputed(f)
        for t in (3,4,5,6):
            support=self.renewed(f,t)
            original=n.packet(t)
            old=raw(n)
            r=self.close(f,t,now(1 if t==4 else 0))
            v=observe('repeated/'+str(t),n,r)
            if t==4:
                self.assertEqual(v['provenance']['support_ref'],last_good)
            else:
                self.assertEqual(v['provenance']['support_ref'],support)
                last_good=support
            self.assertEqual(n.packet(t),original)
            self.assertEqual(raw(n)[:len(old)],old)
            if t in (4,5):
                rid='r3' if t==4 else 'r5'
                n.import_action_start(8,NAME,dict(request_id='other',reply_id=rid,body_sha256=sha('Other')))
                self.assertEqual(n.state()['criterion_provenance']['status'],'REVIEW_PROVENANCE_UNRESOLVED')
                self.assertEqual(n.packet(t),original)
        self.assertEqual(n.state()['active_criterion_identity']['revision'],2)

    def test_same_text_wrong_reply_cannot_qualify_on_reopen(self):
        f=self.build()
        n=f.n
        host=now()
        probes.c2.C2Review.receipt_at(f,'q','different',host)
        prior=raw(n)
        r=self.close(f,1,host)
        self.assertEqual((r['status'],r['receipt_status']),('CAPTURED_UNVERIFIED','INVALID'))
        self.assertEqual(raw(n)[:len(prior)],prior)
        with closing(Notepad(f.root/'ledger.sqlite',readonly=True)) as db:
            v=observe('wrong-id-revision',db,r)
            self.assertEqual(v['active']['revision'],1)
            self.assertEqual(v['body'],f.body)
            self.assertEqual(db.event(7)['observed_reply_id'],'r')
            self.assertEqual(authority.receipt(db.history(),db.event(2))['status'],'INVALID')

    def test_orphan_start_never_backfills_time(self):
        f=self.build();when=now();f.receipt()
        r=self.close(f,1,when)
        v=observe('orphan-revision',f.n,r)
        self.assertEqual((v['status'],v['review_timing'],v['active']['revision']),('MATCH','UNVERIFIED',1))

    def test_receipt_result_order_and_exact_boundaries(self):
        # Construct old or clock-skewed synthetic events before the read-only check.
        for fault in ('start','result','closure','preparation','naive','absent','equalEdges','positive'):
            with self.subTest(fault=fault):
                f=self.build();n=f.n
                host=now()
                self.close(f,1,host)
                def change(seq,stamp):
                    data=json.loads(n.raw_event(seq))
                    data['time']=stamp
                    n.db.execute('UPDATE events SET body=? WHERE seq=?',(json.dumps(data),seq))
                if fault=='start':change(5,now(-1))
                if fault=='result':change(6,now(-1))
                if fault=='closure':change(7,now(-1))
                if fault=='preparation':change(2,now(1))
                if fault=='naive':change(6,'2026-12-31T01:02:03')
                if fault=='absent':change(5,None)
                if fault=='equalEdges':
                    change(2,n.event(4)['time'])
                    for i in (5,6,7):change(i,host)
                prior=raw(n)
                with closing(Notepad(f.root/'ledger.sqlite',readonly=True)) as db:
                    result=readback(db,f.args)
                    v=observe('clock/'+fault,db,result)
                    self.assertEqual(v['body'],f.body)
                    self.assertEqual(v['active']['revision'],2)
                    self.assertEqual(v['provenance']['status'],'REVIEW_QUALIFIED'
                        if fault in ('equalEdges','positive') else 'REVIEW_PROVENANCE_UNRESOLVED')
                    self.assertEqual(raw(db),prior)

    def test_grace_only_changes_coverage(self):
        f=self.build();stamp=now()
        r=self.close(f,1,stamp)
        self.assertEqual(f.n.state()['criterion_provenance']['status'],'REVIEW_QUALIFIED')
        a,b,c,d,_=records(f.root/'ledger.sqlite')
        row=dict(request_id='q',reply_id='r',request_at=now(-1),reply_at=stamp,pairing='HOST_LINK')
        outcomes=[classify(row,a['q'],b['q'],c,d['q'],seconds)[0] for seconds in (0,600)]
        self.assertEqual(outcomes,['MATCH_TIMING_UNKNOWN','TURN_WINDOW_MATCH'])
        observe('grace',f.n,r,coverage=outcomes)

    def test_scoped_receipt_cannot_borrow_room(self):
        for wrong in ('B',None,'A'):
            with tempfile.TemporaryDirectory() as work:
                t=probes.Manual();t.start(Path(work))
                with closing(Notepad(t.db)) as n:
                    x=dict(request_id='q',reply_id='r',body_sha256=sha('Wait.'))
                    if wrong:x.update(room_id=wrong,direct_parent='q')
                    s=n.import_action_start(2,NAME,x)
                    when=json.loads(t.a.read_text())['message']['sent_at']
                    n.import_action_result(s,'RETURNED',dict(message_id='r',body_sha256=x['body_sha256'],host_sent_at=when))
                    r=finish(n,NS(turn=1,request_id='q',reply=t.a))
                    v=observe('receiptRoom/'+str(wrong),n,r)
                    self.assertEqual(v['active']['revision'],2 if wrong=='A' else 1)
                    self.assertEqual(v['body'],'Wait.')
                    if wrong!='A':self.assertNotEqual(r['status'],'MATCH')

if __name__=='__main__':
    unittest.main()
