"""Offline discriminators. Run from extracted payload root, with no live records."""
import sys, json, os, subprocess, hashlib, unittest, tempfile, shutil
from datetime import datetime, timezone, timedelta
from pathlib import Path
from types import SimpleNamespace as NS
from contextlib import closing
from unittest.mock import patch

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
from chat_feedback import Notepad, begin, finish, readback, dot_propose, dot_review, NAME, sha
import evidence_authority as auth
from turn_collector import snapshot
import test_r1_c2_review as c2
import test_r1_authority as fixture
BASE = __name__ == '__main__' and '--baseline' in sys.argv
if BASE:
    sys.argv.remove('--baseline')

def now(delta=0):
    return (datetime.now(timezone.utc)+timedelta(hours=delta)).isoformat()

def raw(n):
    return [n.raw_event(e['seq']) for e in n.history()]

def observe(label,n,r,**details):
    s=n.state()
    e=next((e for e in reversed(n.history()) if e['kind'] in ('finish','abort')), {})
    fields=('status','request_pairing','review_timing','review_timing_reason','criterion_review',
            'receipt_status','finish_event','review_ref','timestamp_status','recovery_ref')
    v={k:r.get(k) for k in fields}
    v.update(case=label,closure=e.get('kind'),declaration=e.get('declaration'),
             body=e.get('response'),active=s['active_criterion_identity'],pending=s['pending'],
             provenance=s['criterion_provenance'],events=len(n.history()),**details)
    if not s['pending']:
        with closing(Notepad(':memory:')) as clone:
            # Inspect a real successor preparation without disturbing retry evidence.
            n.db.backup(clone.db)
            p=clone.begin([dict(id='inspect',role='user',content='Continue')])
            v.update(next_identity=p.get('criterion_identity'),next_support=p['criterion_provenance'])
            assert v['next_identity']==s['active_criterion_identity'] and v['next_support']==s['criterion_provenance']
    print(json.dumps(v,sort_keys=True),flush=True)
    return v

def msg(author,mid,text,room='A',parent=None,stamp=None):
    m=dict(author=author,channel='chatgpt',content={'text':text},message_id=mid)
    if parent is not None:m['reply_to_id']=parent
    if stamp is not None:m['sent_at']=stamp
    return dict(room_id=room,message=m) if room is not None else m

class Manual(unittest.TestCase):
    def cli(self,*args):
        p=subprocess.run([sys.executable,'-B','manual_chat_hook.py','--db',self.db,*args],
                         text=True,capture_output=True)
        if 'Traceback' in p.stderr:self.fail(p.stderr)
        return json.loads(p.stdout) if p.stdout else {'status':'ERROR','exit':p.returncode}

    def start(self,path):
        self.db=path/'ledger.sqlite'
        self.q,self.ticket,self.a=(path/x for x in ('q','ticket','a'))
        self.q.write_text(json.dumps(msg('user','q','Check authorization.')))
        with closing(Notepad(self.db)) as n:n.init('Check authorization.')
        self.t=self.cli('before','--request',self.q,'--criterion','Authorization required')
        self.assertEqual(self.t['status'],'PREPARED')
        self.ticket.write_text(json.dumps(self.t))
        draft=path/'draft';draft.write_text('Wait.')
        with closing(Notepad(self.db)) as n:
            dot_propose(n, NS(turn=1,request_id='q',candidate=draft))
            dot_review(n, NS(turn=1,request_id='q',selected=draft,disposition='revise',
                revised_criterion='Written approval required',source_event=2,source_block='q',
                basis='Require written approval.',proposed_criterion='Authorization required',
                proposed_relationship='same',selected_criterion='Written approval required',
                selected_relationship='different'))
        self.a.write_text(json.dumps(msg('aeon','r','Wait.','A','q',now())))

    def call(self,phase='after',*flags,original=True):
        return self.cli(phase,'--ticket',self.ticket,'--reply',self.a,
                        *(['--request',self.q] if original else []),*flags)

    def report(self,label,r):
        with closing(Notepad(self.db,readonly=True)) as n:
            steps=r.get('evidence_index',{}).get('steps',{})
            return observe('manual/'+label,n,r,send=steps.get('send'),accounting=steps.get('accounting'),
                           request=steps.get('request'),readback=steps.get('readback'))

    def test_manual(self):
        cases=('roomB','editedB','valid','omitted','editedOmit','text','id','originalRoom','parent',
               'missingRoom','doubleParent','doubleRoom','doubleText','ticket','ticketType','nan','wrapper',
               'editedView','badTimeType','doubleRequest','nestedExtra','dualEnvelope')
        for label in cases:
            with self.subTest(label=label),tempfile.TemporaryDirectory() as work:
                self.start(Path(work));a=self.a.read_text()
                if label in ('roomB','editedB','editedOmit'):a=a.replace('"A"','"B"')
                if label.startswith('edited') and label!='editedView':self.t['room']='B'
                if label=='editedView':self.t['view']['context'][0]['content']='Other'
                self.ticket.write_text(json.dumps(self.t))
                if label=='ticket':self.ticket.write_text('{"room":"B",'+self.ticket.read_text()[1:])
                if label=='ticketType':self.ticket.write_text(json.dumps(dict(self.t,turn=True)))
                if label in ('text','id','originalRoom'):
                    q=json.loads(self.q.read_text())
                    if label=='id':q['message']['message_id']='other'
                    if label=='text':q['message']['content']['text']='Other'
                    if label=='originalRoom':q['room_id']='B'
                    self.q.write_text(json.dumps(q))
                if label=='doubleRequest':self.q.write_text('{"room_id":"B",'+self.q.read_text()[1:])
                if label=='parent':a=a.replace('"q"','"other"')
                if label=='missingRoom':a=json.dumps(json.loads(a)['message'])
                if label=='doubleParent':a=a.replace('"reply_to_id":','"reply_to_id":"other","reply_to_id":')
                if label=='doubleRoom':a='{"room_id":"B",'+a[1:]
                if label=='doubleText':a=a.replace('"text":','"text":"wrong","text":')
                if label=='nan':a='{"extra":1e999,'+a[1:]
                if label=='nestedExtra':a='{"extra":[{"x":0,"x":1}],'+a[1:]
                if label=='wrapper':a='{"message_id":"wrong",'+a[1:]
                if label=='dualEnvelope':a=a.replace('"author":','"room_id":"B","author":')
                if label=='badTimeType':
                    obj=json.loads(a);obj['message']['sent_at']=True;a=json.dumps(obj)
                self.a.write_text(a)
                r=self.call(original=label not in ('omitted','editedOmit'))
                v=self.report(label,r)
                if BASE and label not in ('roomB','editedB','valid','doubleText','doubleParent'):continue
                if label=='badTimeType':
                    # A single optional clock cannot invalidate a verified reply.
                    self.assertEqual((r['status'],v['body'],v['closure'],v['receipt_status']),
                                     ('MATCH','Wait.','finish','COMPLETE'))
                    self.assertEqual((v['review_timing'],v['active']['revision']),('UNVERIFIED',1))
                    self.assertEqual(v['review_timing_reason'],'INVALID_OPTIONAL_SEND_TIME')
                    continue
                ok=label in ('valid','omitted') or BASE and label in ('editedB','doubleText','doubleParent')
                if label=='roomB':self.assertEqual(r['status'],'PARKED_UNRESOLVED')
                self.assertEqual((v['active'] or {}).get('revision'),2 if ok else (1 if v['pending'] else None))
                if ok:
                    self.assertEqual((r['status'],v['body']),('MATCH','Wait.'))
                else:
                    self.assertIsNone(v['body'])
                    with closing(Notepad(self.db,readonly=True)) as n:
                        self.assertFalse(list(auth.pairs(n.history(),NAME)))
                    self.assertNotEqual(r['status'],'MATCH')

class Timing(unittest.TestCase):
    def test_timing(self):
        for keep in (False,True):
            for label in ('ok','early','equal','future','missing','naive','conflicting','duplicateAB','duplicateBA','extreme'):
                with self.subTest(keep=keep,label=label):
                    f=fixture.R1();f.setUp()
                    try:self.run_case(f,keep,label)
                    finally:f.doCleanups()

    def run_case(self,f,keep,label):
        n=f.n;request='q';reply='r';turn=1
        if keep:
            f.imported_review()
            env=json.loads(f.reply.read_text());env['sent_at']=now();f.reply.write_text(json.dumps(env))
            finish(n,f.args)
            ref=n.state()['active_criterion_identity']['declaration_event_ref']
            n.begin([dict(id='d',role='user',content='Other')]);n.abort(2,'Disputed')
            n.import_action_start(8,NAME,dict(request_id='d',reply_id='r',body_sha256=sha('Conflict')))
            self.assertEqual(n.state()['criterion_provenance']['status'],'REVIEW_PROVENANCE_UNRESOLVED')
            request='q3';reply='r3';turn=3
            n.begin([dict(id=request,role='user',content='Written approval required')],continue_criterion_ref=ref)
            c2.C2Review.keep(f,request)
        else:f.imported_review()
        ref=n.state()['pending_packet_ref'];review=n.history()[-1];prior=raw(n)
        s={'early':now(-1),'equal':review['time'],'future':now(1),'missing':None,
           'naive':datetime.now().isoformat(),'extreme':c2.LATE}.get(label,now())
        if label=='conflicting':
            c2.C2Review.receipt_at(f,request,reply,now(-1))
        a=json.dumps(msg('aeon',reply,f.body,None,stamp=s))
        if label.startswith('duplicate'):
            extra=now(-1)
            a=a.replace('"sent_at": "'+s+'"','"sent_at": "'+extra+'","sent_at": "'+s+'"' if label.endswith('AB') else '"sent_at": "'+s+'","sent_at": "'+extra+'"')
        f.reply.write_text(a)
        args=NS(turn=turn,request_id=request,reply=f.reply,next_inference_note=None)
        try:r=finish(n,args)
        except ValueError:
            if not label.startswith('duplicate'):raise
            r=dict(status='REJECTED')
        v=observe(('keep/' if keep else 'revision/')+label,n,r)
        self.assertEqual(prior,raw(n)[:len(prior)])
        positive=label=='ok' or BASE and label in ('duplicateAB','future','extreme')
        if not BASE and label.startswith('duplicate'):
            self.assertEqual(raw(n),prior);self.assertTrue(v['pending']);return
        self.assertEqual(v['body'],f.body)
        if keep:
            self.assertEqual(v['active']['revision'],2)
            self.assertEqual(v['provenance']['status'],'CURRENT_KEEP_REPORTED' if positive else 'REVIEW_PROVENANCE_UNRESOLVED')
            if positive:self.assertEqual(v['provenance']['support_ref'],review['seq'])
        else:self.assertEqual(v['active']['revision'],2 if positive else 1)
        if label=='missing':
            f.reply.write_text(json.dumps(msg('aeon',reply,f.body,None,stamp=now())))
            before=raw(n);retry=finish(n,args)
            self.assertEqual(retry['review_timing'],'UNVERIFIED');self.assertEqual(raw(n),before)
        with closing(Notepad(f.root/'ledger.sqlite',readonly=True)) as reopened:
            self.assertEqual(reopened.state()['criterion_provenance'],v['provenance'])
            self.assertEqual(raw(reopened),raw(n))

if __name__=='__main__':unittest.main()
