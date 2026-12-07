import tempfile, unittest
from pathlib import Path
from notepad import Notepad

def block(i,text,role='data'): return {'id':i,'role':role,'content':text}

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'run.db'
        self.n=Notepad(self.path); self.n.init('Investigate reasoning continuity')
    def tearDown(self): self.n.close(); self.tmp.cleanup()
    def test_preserve_purpose_and_criterion(self):
        self.n.begin([], 'Check mechanical operation'); self.n.finish(1,'works')
        p=self.n.begin([]); self.assertEqual(p['purpose'],'Investigate reasoning continuity'); self.assertEqual(p['criterion'],'Check mechanical operation')
    def test_release(self):
        self.n.begin([],'A'); self.n.finish(1,'done',None); self.assertIsNone(self.n.begin([])['criterion'])
    def test_explicit_change(self):
        self.n.begin([],'A'); self.n.finish(1,'done','B'); self.assertEqual(self.n.begin([])['criterion'],'B')
    def test_trace(self):
        self.n.begin([block('a','1'),block('b','2'),block('c','3')]); self.n.finish(1,'ok')
        d=self.n.begin([block('c','3'),block('a','4'),block('d','5')])['trace']; self.assertEqual(d,{'added':['d'],'removed':['b'],'changed':['a'],'reordered':True})
    def test_no_feedback(self):
        self.assertIsNone(self.n.begin([block('x','1')],feedback=False)['trace']); self.assertEqual(self.n.history()[-1]['trace']['added'],['x'])
    def test_pending_recovery(self):
        p=self.n.begin([], 'A'); self.n.close(); self.n=Notepad(self.path); self.assertEqual(p,self.n.packet()); self.n.finish(1,'ok'); self.assertEqual(self.n.begin([])['turn'],2)
    def test_reject_pending_or_wrong_turn(self):
        self.n.begin([]); before=self.n.history()
        with self.assertRaises(ValueError): self.n.begin([])
        with self.assertRaises(ValueError): self.n.finish(2,'wrong')
        self.assertEqual(before,self.n.history())
    def test_abort(self):
        self.n.begin([],'A'); self.n.abort(1,'no response'); self.assertEqual(self.n.begin([])['criterion'],'A'); self.assertEqual(self.n.state()['turn'],2)
    def test_no_mutation_on_read(self):
        before=self.n.history(); self.n.state(); self.assertEqual(before,self.n.history())
    def test_duplicate_ids(self):
        with self.assertRaises(ValueError): self.n.begin([block('x','1'),block('x','2')])
        self.assertEqual(len(self.n.history()),1)
    def test_purpose_cannot_be_overwritten(self):
        with self.assertRaises(ValueError): self.n.init('proxy')
        self.assertEqual(self.n.state()['purpose'],'Investigate reasoning continuity')
    def test_kernel_mismatch(self):
        f=Path(self.tmp.name)/'kernel'; f.write_text('wrong'); n=Notepad(Path(self.tmp.name)/'other.db')
        try:
            with self.assertRaises(ValueError): n.init('purpose',f)
            self.assertEqual(n.history(),[])
        finally: n.close()
    def test_unchanged_turn(self):
        self.n.begin([block('x','1')]); self.n.finish(1,'ok'); p=self.n.begin([block('x','1')]); self.assertEqual(p['trace'],{'added':[],'removed':[],'changed':[],'reordered':False}); self.assertEqual(p['last_output_ref'],3)

if __name__=='__main__': unittest.main()
