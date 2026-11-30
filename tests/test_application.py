import json
from pathlib import Path
import tempfile
import unittest

from function_sequence import NativeResolver, loads
from function_sequence.application import execute


class ApplicationTests(unittest.IsolatedAsyncioTestCase):
    async def test_memory_and_durable_outcomes_share_the_same_definition(self):
        root = Path(__file__).resolve().parents[1]
        workflow = loads((root/'examples/text.json').read_bytes())
        calls = []
        def normalize(text: str) -> str:
            calls.append('normalize')
            return text.lower()
        def report(text: str) -> dict[str,str]:
            calls.append('report')
            return {'text': text}
        resolver = NativeResolver({'text.normalize': normalize, 'text.report': report})
        outcome = await execute(workflow,resolver,resolver_version='v1',inputs={'text':'HELLO'})
        self.assertEqual(outcome['outputs'],{'report':{'text':'hello'}})
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'progress.json'
            first=await execute(workflow,resolver,resolver_version='v1',inputs={'text':'HELLO'},checkpoint=path,pace='function')
            self.assertEqual(first['status'],'paused')
            resumed=await execute(workflow,resolver,resolver_version='v1',inputs={'text':'HELLO'},checkpoint=path,resume=True)
            self.assertEqual(resumed['outputs'],outcome['outputs'])
            self.assertEqual(resumed['run_id'],first['run_id'])
            await execute(workflow,resolver,resolver_version='v1',inputs={'text':'HELLO'},checkpoint=path,resume=True)
        self.assertEqual(calls,['normalize','report','normalize','report'])
