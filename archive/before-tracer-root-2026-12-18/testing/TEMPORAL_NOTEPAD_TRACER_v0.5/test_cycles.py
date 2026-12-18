"""Mechanical tests of optional representation logging, not cognition."""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path
from notepad import Notepad, BASE_FORM
from trace_graph import project

def step(form, observation=None, effect='UNKNOWN', evidence=None):
    return dict(form=form, observation=observation, judgment_effect=effect, evidence=evidence or [])

class Cycles(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'trace.db'; self.n=Notepad(self.path); self.addCleanup(self.n.close)
        self.n.init('ordinary work')
        self.n.begin([dict(id='p',role='user',content='Investigate the issue')], 'initial', purpose='investigate',purpose_source='p')
    def steps(self):
        return [step(BASE_FORM),step('r_t = P(X_t, C(X_t, G_t))','Purpose considered',evidence=[dict(event_ref=2,block_id='p')]),step(BASE_FORM)]
    def test_record_no_state_change(self):
        before=self.n.state(); r=self.n.record_cycle(2,self.steps())
        self.assertEqual(r['cycle_ref'],3); self.assertEqual(self.n.state(),before)
        self.assertEqual(self.n.cycle(3)['cycle']['representation_status'],'RETURN_RECORDED')
        self.n.finish(1,'done'); self.assertIsNone(self.n.cycle(3)['target_closure_ref_at_recording'])
        self.assertEqual(self.n.state()['last_output_ref'],4)
    def test_selected_recovery_and_omission(self):
        self.n.finish(1,'done'); steps=self.steps()
        steps[1]=step('X_(t+1) = U(X_t, E_t)','No change reported','NO_MATERIAL_CHANGE_REPORTED',[dict(event_ref=3,block_id=None)])
        self.n.record_cycle(2,steps); v=self.n.cycle(4)
        self.assertEqual(v['evidence_by_step'][1][0]['source'],'done'); self.assertEqual(v['target_closure_ref_at_recording'],3)
        p=self.n.begin([],cycles=[4]); self.assertEqual(p['recovered_cycles'],[v]); self.assertEqual(p,self.n.packet(2))
        self.assertIsNone(p['current_purpose']); self.assertEqual(p['current_declaration']['status'],'NO_NEW_DECLARATION')
        self.n.finish(2,'done'); self.assertEqual(self.n.begin([])['recovered_cycles'],[])
    def test_partial_multiple_variants_abort(self):
        self.n.abort(1,'interrupted'); r=self.n.record_cycle(2,[step(BASE_FORM),step('B_t = C(X_t, G_t)'),step('X_(t+1) = U(X_t, E_t)',evidence=[dict(event_ref=3,block_id=None)])])
        self.assertEqual(r['cycle']['representation_status'],'NO_RETURN_RECORDED'); self.assertFalse(self.n.state()['pending'])
        self.assertIsNone(self.n.state()['last_completed_preparation_ref']); self.assertEqual(self.n.begin([])['comparisons']['latest_preparation']['event_ref'],2)
    def test_invalid_atomic(self):
        before=self.n.history()
        for ref in (True,2.0,1,99):
            with self.assertRaises(ValueError): self.n.record_cycle(ref,self.steps())
        for steps in ([step(BASE_FORM)], [step('wrong'),step('x')], [step(BASE_FORM),step(BASE_FORM)], [step(BASE_FORM),step('x',effect='CHANGE_REPORTED')], [step(BASE_FORM),step('x',evidence=[dict(event_ref=2,block_id='missing')])], [step(BASE_FORM),step('x',evidence=[dict(event_ref=3,block_id=None)])]):
            with self.assertRaises(ValueError): self.n.record_cycle(2,steps)
        self.assertEqual(self.n.history(),before)
        self.n.record_cycle(2,self.steps()); self.n.finish(1,'done'); before=self.n.history()
        for refs in ([3,3],[True],[99],[2]):
            with self.assertRaises(ValueError): self.n.begin([],cycles=refs)
        self.assertEqual(self.n.history(),before)
    def test_readonly_prefix_later_damage(self):
        self.n.record_cycle(2,self.steps()); self.n.finish(1,'done'); expected=self.n.cycle(3)
        self.n.db.execute("UPDATE events SET body='broken' WHERE seq=4"); before=self.path.read_bytes(); r=Notepad(self.path,readonly=True)
        try: self.assertEqual(r.cycle(3),expected)
        finally: r.close()
        self.assertEqual(self.path.read_bytes(),before)
    def test_corrupt_record(self):
        self.n.record_cycle(2,self.steps()); e=self.n.event(3);e.pop('seq');e['cycle']['representation_status']='invented'
        self.n.db.execute('UPDATE events SET body=? WHERE seq=3',(json.dumps(e),))
        with self.assertRaisesRegex(ValueError,'invalid cycle record'): self.n.state()
    def test_corrupt_recovery(self):
        self.n.record_cycle(2,self.steps());self.n.finish(1,'done');self.n.begin([],cycles=[3]);e=self.n.event(5);e.pop('seq')
        e['packet']['recovered_cycles'][0]['evidence_by_step'][1][0]['source']['content']='invented'
        self.n.db.execute('UPDATE events SET body=? WHERE seq=5',(json.dumps(e),))
        with self.assertRaisesRegex(ValueError,'packet/event mismatch'): self.n.state()
    def test_cli_graph(self):
        steps=self.path.with_name('steps.json');steps.write_text(json.dumps(self.steps()))
        def cli(*args):
            r=subprocess.run([sys.executable,str(Path(__file__).with_name('notepad.py')),'--db',str(self.path),*args],capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr);return json.loads(r.stdout)
        self.assertEqual(cli('record-cycle','--target-ref','2','--steps',str(steps))['cycle_ref'],3)
        self.assertEqual(cli('cycle','--seq','3'),self.n.cycle(3)); self.n.finish(1,'done')
        ctx=self.path.with_name('ctx.json');ctx.write_text('[]')
        self.assertEqual(cli('begin','--context',str(ctx),'--recover-cycle','3')['recovered_cycles'],[self.n.cycle(3)])
        self.assertNotIn('Purpose considered',json.dumps(project(self.path,5)));self.assertEqual(project(self.path)['coverage']['local_event_tail'],5)
if __name__=='__main__': unittest.main()
