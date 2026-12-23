import pathlib, tempfile, unittest
import observed_history_reconciliation as adapter
ROOT=pathlib.Path(__file__).resolve().parents[1]/"criterion-bound"
class ObservationAdapter(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.runtime=adapter.load_runtime(ROOT)
        self.db=pathlib.Path(self.temp.name)/"ledger.sqlite"
        self.n=self.runtime[0](self.db)
        self.addCleanup(self.n.close)
        self.n.init("Fixture")
        self.n.begin([{"id":"first","role":"user","content":"Initial"}],"Observe")
        self.n.finish(1,"Initial reply")
    def call(self,payload,room="fixture-room"):
        return adapter.go(self.n,payload,room,"anchor",2,self.runtime)
    def page(self,boundary="anchor",rows=None,timing=None):
        p={"room_id":"fixture-room","boundary":boundary,"partial":False,
           "records":rows if rows is not None else [{"channel":"chatgpt","author":"user","message_id":"observed","content":{"text":"Repeated"}}]}
        if timing is not None:p["stage_timing"]=timing
        return p
    def test_observation_exact_stage_and_replay(self):
        r=self.call(self.page(timing={"workspace_attach_ms":21,"history_read_ms":12}))
        self.assertEqual(r["new_records"],1)
        self.assertEqual(r["stage_timing"]["caller_elapsed_ms"],{"workspace_attach_ms":21,"history_read_ms":12})
        self.assertTrue(all(v>=0 for v in r["stage_timing"]["local_elapsed_ns"].values()))
        self.n._replay(self.n.history())
        self.assertEqual(self.n.event(r["event"])["action"]["result"]["stage_timing"],r["stage_timing"])
        self.assertEqual(self.call(None)["boundary"],"observed")
    def test_empty_missing_and_invalid_stages(self):
        before=self.n.history()
        self.assertEqual(self.call(self.page(rows=[]))["status"],"NO_NEW_MESSAGES")
        for bad in ({"history_read_ms":-1},{"history_read_ms":True},{"history_read_ms":1.1},{"unknown":1}):
            with self.assertRaises(ValueError):self.call(self.page(timing=bad))
        self.assertEqual(before,self.n.history())
        self.assertEqual(self.call(self.page())["stage_timing"]["caller_elapsed_ms"],{"workspace_attach_ms":None,"history_read_ms":None})
    def test_identity_and_scope(self):
        self.call(self.page())
        before=self.n.history()
        with self.assertRaises(ValueError):self.call(self.page())
        with self.assertRaises(ValueError):self.call(None,room="other-room")
        self.assertEqual(before,self.n.history())
        r=self.call(self.page("observed",rows=[{"channel":"chatgpt","author":"user","message_id":"second","content":{"text":"Repeated"}}]))
        self.assertEqual(r["new_records"],1)
if __name__=="__main__":unittest.main()
