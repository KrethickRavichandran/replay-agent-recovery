import sys, unittest, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import replay, worker

class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.rows=replay.parse_csv(replay.DEMO_CSV)
        self.hash=worker.digest(self.rows)
    def test_recovery_matrix(self):
        for fault in ('mixed','duplicate','amount'):
            results={s:replay.run_branch(self.rows,fault,self.hash,s,'local') for s in replay.STRATEGIES}
            self.assertFalse(results['retry']['passed'])
            self.assertEqual(results['deduplicate']['passed'],fault=='duplicate')
            self.assertTrue(results['reconcile']['passed'])
            self.assertEqual(results['reconcile']['rows'],self.rows)
            self.assertEqual(len({r['branch_id'] for r in results.values()}),3)
    def test_tampered_checkpoint(self):
        with self.assertRaises(ValueError): worker.execute({"rows":self.rows,"checkpoint_hash":"wrong","strategy":"retry","fault":"mixed"})
    def test_bad_input(self):
        for bad in ['x,y\na,1','invoice_id,amount\na,10\na,12','invoice_id,amount\na,NaN\nb,12','invoice_id,amount\na,1.004\nb,12']:
            with self.assertRaises(ValueError): replay.parse_csv(bad)
    def test_real_job(self):
        jid=replay.create_job({'csv':replay.DEMO_CSV})
        for _ in range(100):
            j=replay.JOBS[jid]
            if j['status']!='running': break
            time.sleep(.05)
        self.assertEqual(j['status'],'recovered')
        self.assertEqual(j['winner']['strategy'],'reconcile')
        self.assertEqual(j['winner']['total_cents'],95500)
        self.assertEqual(len(j['branches']),3)
        self.assertGreater(len(j['events']),5)
if __name__=='__main__': unittest.main()
