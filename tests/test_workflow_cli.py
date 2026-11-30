import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


@unittest.skipUnless(importlib.util.find_spec('expose_interface'), 'optional cli profile')
class WorkflowCommandTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root=Path(self.temporary.name)
        self.workflow=str(Path(__file__).resolve().parents[1]/'examples/text.json')
        (self.root/'inputs.json').write_text(json.dumps({'schema':1,'inputs':{'text':' HéLLo 🌍 '}}),encoding='utf-8')
        (self.root/'host.py').write_text("from pathlib import Path\nfrom function_sequence import NativeResolver\ndef normalize(text: str) -> str:\n    print('diagnostic')\n    with Path('calls').open('a') as out: out.write('normalize\\n')\n    return ' '.join(text.lower().split())\ndef report(text: str) -> dict[str,str]:\n    with Path('calls').open('a') as out: out.write('report\\n')\n    return {'text':text}\nresolver=NativeResolver({'text.normalize':normalize,'text.report':report})\n")
        self.options=['--inputs','inputs.json','--resolver','host:resolver','--select','text.normalize','--select','text.report','--resolver-version','v1']

    def call(self,*arguments):
        return subprocess.run([sys.executable,'-I','-m','function_sequence','workflow',*arguments],cwd=self.root,env={**os.environ,'PYTHONIOENCODING':'cp1252'},capture_output=True)

    def test_passive_inspect_and_unicode_results(self):
        inspected=self.call('inspect',self.workflow)
        self.assertEqual(inspected.returncode,0,inspected.stderr)
        result=self.call('run',self.workflow,*self.options)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)['outputs'],{'report':{'text':'héllo 🌍'}})
        self.assertIn(b'diagnostic',result.stderr)

    def test_invalid_input_has_no_effect_and_usage_has_a_json_error(self):
        (self.root/'inputs.json').write_text('{"schema":1,"inputs":{"text":2}}')
        result=self.call('run',self.workflow,*self.options)
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(result.stdout,b'')
        self.assertEqual(json.loads(result.stderr.splitlines()[-1])['status'],'error')
        self.assertFalse((self.root/'calls').exists())
        missing=self.call('run',self.workflow)
        self.assertEqual(missing.returncode,2)

    def test_pause_resume_retains_run_identity_without_replay(self):
        first=self.call('run',self.workflow,*self.options,'--checkpoint','progress.json','--pace','function')
        self.assertEqual(first.returncode,0,first.stderr)
        resumed=self.call('resume',self.workflow,*self.options,'--checkpoint','progress.json')
        self.assertEqual(resumed.returncode,0,resumed.stderr)
        self.assertEqual(json.loads(first.stdout)['run_id'],json.loads(resumed.stdout)['run_id'])
        again=self.call('resume',self.workflow,*self.options,'--checkpoint','progress.json')
        self.assertEqual(again.returncode,0,again.stderr)
        self.assertEqual((self.root/'calls').read_text().splitlines(),['normalize','report'])
