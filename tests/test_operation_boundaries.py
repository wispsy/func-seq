import asyncio
import unittest
from function_sequence import DefinitionError, NativeResolver, Operation, Pipeline, Ref, Script, Step


class OperationBoundaryTests(unittest.TestCase):
    def test_opaque_names_preserve_unicode_long_and_external_identities(self):
        for name in ('名前.正規化','namespace.'+'x'*200,'service:normalize/v1'):
            resolver=NativeResolver({name:lambda text:text.lower()})
            bound=Pipeline('names',version='1',steps=(Step('one',name,{'text':'HELLO'}),),outputs={'text':Ref('one')}).bind(resolver,resolver_version='v1')
            self.assertEqual(bound.run({}).outputs,{'text':'hello'})
            self.assertEqual(resolver.resolve(name).describe()['id'],name)
        for name in ('','x'*513,True):
            with self.assertRaises(DefinitionError):Operation(name,lambda:None)

    def test_async_callable_instances_are_rejected_before_synchronous_effects(self):
        calls=[]
        def first(text:str)->str:calls.append('first');return text
        class Later:
            async def __call__(self,text:str)->str:calls.append('later');return text.upper()
        later=Later()
        resolver=NativeResolver({'first':first,'later':later})
        self.assertTrue(resolver.resolve('later').is_async)
        pipeline=Pipeline('mixed',version='1',steps=(Step('a','first',{'text':'hello'}),Step('b','later',{'text':Ref('a')})),outputs={'text':Ref('b')}).bind(resolver,resolver_version='v1')
        with self.assertRaises(DefinitionError):pipeline.run({})
        self.assertEqual(calls,[])
        self.assertEqual(asyncio.run(pipeline.arun({})).outputs,{'text':'HELLO'})
        calls.clear()
        script=Script('callable');result=script.add_function(first,'hello');script.add_function(later,result,step_id='later')
        with self.assertRaises(DefinitionError):script.run()
        self.assertEqual(calls,[])
        self.assertEqual(asyncio.run(script.arun()).results['later'],'HELLO')

    def test_invalid_passive_contract_annotations_are_rejected_at_registration(self):
        for fragment in ({'title':None},{'description':3},{'$schema':False},{'examples':{}},{'type':['object','object']}):
            schema={'type':'object',**fragment}
            with self.subTest(fragment=fragment),self.assertRaises(DefinitionError):
                Operation('invalid',lambda **arguments:arguments,input_schema=schema)
