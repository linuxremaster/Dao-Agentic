"""Mechanical checks for optional, vocabulary-independent observation sequences."""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path
from notepad import Notepad, LEGACY_BASE_FORM
from trace_graph import project

def step(form=None, observation=None, effect="UNKNOWN", evidence=None):
    return dict(form=form, observation=observation, judgment_effect=effect, evidence=evidence or [])

class RepresentationSequences(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"trace.db"
        self.n=Notepad(self.path); self.addCleanup(self.n.close)
    def fresh(self):
        self.n.init("Synthetic work")
        self.n.begin([dict(id="q",role="user",content="Inspect available evidence")])
    def legacy(self):
        fixture=Path(__file__).with_name("legacy_v05_fixture.jsonl")
        rows=[json.loads(line) for line in fixture.read_text().splitlines()]
        self.n.db.executemany("INSERT INTO events(seq,body) VALUES (?,?)", [(r["seq"],r["body"]) for r in rows])
        return rows
    def test_arbitrary_academic_notation(self):
        self.fresh(); before=self.n.state()
        steps=[step("y = h(x, psi)"),step("Inf_B(x) = {(a, a(x)) : a in B}"),step("different criterion")]
        r=self.n.record_sequence(2,steps)
        self.assertEqual(r["cycle"]["steps"],steps)
        self.assertEqual(r["cycle"]["representation_status"],"NOT_EVALUATED")
        self.assertEqual(self.n.state(),before)
    def test_plain_observation_only(self):
        self.fresh()
        steps=[step(observation="The response did not cite the supplied source.",evidence=[dict(event_ref=2,block_id="q")])]
        r=self.n.record_sequence(2,steps)
        self.assertEqual(self.n.sequence(r["cycle_ref"])["cycle"]["steps"],steps)
    def test_single_form_and_repeated_forms(self):
        self.fresh()
        for steps in ([step("h(x)")],[step("h(x)"),step("h(x)"),step("alternative"),step("h(x)")]):
            self.assertEqual(self.n.record_sequence(2,steps)["cycle"]["representation_status"],"NOT_EVALUATED")
    def test_no_classification_required_but_empty_invalid(self):
        self.fresh(); before=self.n.history()
        for steps in ([],[step()],[step(" ")],[step(observation=" ")],[step("x",effect="CHANGE_REPORTED")]):
            with self.assertRaises(ValueError): self.n.record_sequence(2,steps)
        self.assertEqual(self.n.history(),before)
    def test_legacy_replay_and_append_preserve_bytes(self):
        rows=self.legacy()
        old=self.n.sequence(4)
        self.assertEqual(old["cycle"]["representation_status"],"RETURN_RECORDED")
        self.assertEqual(self.n.packet(2)["recovered_cycles"],[old])
        new=self.n.record_sequence(2,[step(observation="Retrospective report")])
        self.assertEqual(new["cycle_ref"],7)
        packet=self.n.begin([],cycles=[4,7])
        self.assertEqual(packet["format_version"],"0.6.12")
        self.assertEqual(packet["recovered_cycles"],[old,self.n.sequence(7)])
        self.n.finish(3,"done")
        self.assertEqual(project(self.path,8)["coverage"]["selection_event_boundary"],8)
        for row in rows: self.assertEqual(self.n.raw_event(row["seq"]),row["body"].encode("utf-8"))
    def test_legacy_validation_not_relaxed(self):
        self.legacy(); event=self.n.event(4); event.pop("seq")
        event["cycle"]["steps"][0]["form"]="arbitrary"
        self.n.db.execute("UPDATE events SET body=? WHERE seq=4",(json.dumps(event),))
        with self.assertRaisesRegex(ValueError,"cycle must start at base form"): self.n.state()
    def test_new_record_cannot_assert_return(self):
        self.fresh(); r=self.n.record_sequence(2,[step(LEGACY_BASE_FORM),step(LEGACY_BASE_FORM)])
        event=self.n.event(r["cycle_ref"]); event.pop("seq")
        event["cycle"]["representation_status"]="RETURN_RECORDED"
        self.n.db.execute("UPDATE events SET body=? WHERE seq=?",(json.dumps(event),r["cycle_ref"]))
        with self.assertRaisesRegex(ValueError,"invalid cycle record"): self.n.state()
    def test_cli_neutral_names_and_explicit_recovery(self):
        self.fresh(); self.n.finish(1,"done")
        steps=self.path.with_name("steps.json"); steps.write_text(json.dumps([step(observation="Plain report")]))
        ctx=self.path.with_name("context.json"); ctx.write_text("[]")
        def cli(*args):
            r=subprocess.run([sys.executable,str(Path(__file__).with_name("notepad.py")),"--db",str(self.path),*args],capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr); return json.loads(r.stdout)
        ref=cli("record-sequence","--target-ref","2","--steps",str(steps))["cycle_ref"]
        view=cli("sequence","--seq",str(ref))
        self.assertEqual(view,cli("cycle","--seq",str(ref)))
        self.assertEqual(cli("begin","--context",str(ctx),"--recover-sequence",str(ref))["recovered_cycles"],[view])
        self.n.finish(2,"done"); self.assertEqual(self.n.begin([])["recovered_cycles"],[])
if __name__=="__main__": unittest.main()
