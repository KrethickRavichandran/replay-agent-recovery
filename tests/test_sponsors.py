import io, json, os, sys, unittest, types, tempfile, contextlib
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import replay, worker, review

class SponsorTests(unittest.TestCase):
    def setUp(self):
        self.rows=replay.parse_csv(replay.DEMO_CSV)
        self.job=dict(started=replay.time.monotonic(),fault="mixed",runtime="local",planner="qwen",review_requested=True,events=[])
    def reply(self,text):
        return io.BytesIO(json.dumps({"choices":[{"message":{"content":text}}]}).encode())
    @patch.dict(os.environ,dict(QWEN_API_KEY="fake",NOSANA_API_KEY="fake",NOSANA_MODEL="test"))
    def test_planner_and_review(self):
        plan=json.dumps({"candidates":[{"strategy":s,"reason":"fixture"} for s in replay.STRATEGIES]})
        with patch('urllib.request.urlopen',side_effect=[self.reply(plan),self.reply("Verified")]) as calls:
            replay.workflow(self.job,self.rows,"mixed","local","qwen")
            self.assertEqual(self.job["review"]["text"],"Verified")
            self.assertEqual(self.job["winner"]["strategy"],"reconcile")
            for call in calls.call_args_list:
                self.assertNotIn(b'INV-',call.args[0].data)
            self.assertNotIn("cents",json.dumps(review.summary(self.job)))
    def test_review_down(self):
        with patch('review.review',side_effect=TimeoutError):
            replay.workflow(self.job,self.rows,"mixed","local","local")
            self.assertEqual(self.job["status"],"recovered")
            self.assertEqual(self.job["review"]["status"],"error")
    @patch.dict(os.environ,dict(DAYTONA_API_KEY="fake",DAYTONA_VERSION="v0"))
    def test_daytona_contract(self):
        deleted=[]
        def run(code):
            stdout=io.StringIO()
            with tempfile.TemporaryDirectory() as tmp:
                prev=os.getcwd()
                try:
                    os.chdir(tmp)
                    with contextlib.redirect_stdout(stdout): exec(code,{})
                finally: os.chdir(prev)
            return types.SimpleNamespace(result=stdout.getvalue())
        sandbox=types.SimpleNamespace(id='mock',process=types.SimpleNamespace(code_run=run))
        api=types.SimpleNamespace(create=lambda:sandbox,delete=deleted.append)
        sdk=types.SimpleNamespace(Daytona=lambda:types.SimpleNamespace(v0=api))
        with patch.dict(sys.modules,{'daytona':sdk}):
            r=replay.run_branch(self.rows,'mixed',worker.digest(self.rows),'reconcile','daytona')
            self.assertTrue(r['passed'])
            self.assertEqual(deleted,[sandbox])
    def test_equal_total_wrong_invoices(self):
        self.job["review_requested"]=False
        changed=replay.DEMO_CSV.replace('125.00','140.00').replace('87.50','72.50')
        observed=replay.parse_csv(changed,export=True)
        replay.workflow(self.job,self.rows,'custom','local','local',observed)
        self.assertEqual(self.job['incident']['total_cents'],95500)
        self.assertFalse(self.job['incident']['checks'][2]['passed'])
        self.assertEqual(self.job['winner']['rows'],self.rows)
    def test_clean_export(self):
        with self.assertRaisesRegex(ValueError,"No recovery needed"):
            replay.create_job(dict(fault='custom',observed=replay.DEMO_CSV))
