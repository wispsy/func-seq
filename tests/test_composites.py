import asyncio
import unittest
from function_sequence import DefinitionError, Input, NativeResolver, Pipeline, Ref, Step, StepError, execution_scope

TEXT = {'type':'object','properties':{'text':{'type':'string'}},'required':['text'],'additionalProperties':False}


class CompositeTests(unittest.TestCase):
    def test_composition_is_an_operation_without_a_capability_framework(self):
        calls=[]
        def normalize(text: str) -> str:
            calls.append(text)
            return text.lower()
        inner=Pipeline('inner',version='1',steps=(Step('a','normalize',{'text':Input('text')}),),outputs={'text':Ref('a')}).bind(NativeResolver({'normalize':normalize}),resolver_version='v1')
        operation=inner.as_operation(input_schema=TEXT,output_schema=TEXT)
        outer=Pipeline('outer',version='1',steps=(Step('nested','inner',{'text':Input('text')}),),outputs={'text':Ref('nested')['text']}).bind(NativeResolver({'inner':operation}),resolver_version='v1')
        self.assertEqual(outer.run({'text':'ONE'}).outputs,{'text':'one'})
        self.assertEqual(outer.run({'text':'TWO'}).outputs,{'text':'two'})
        self.assertEqual(calls,['ONE','TWO'])
        with self.assertRaises(ValueError): outer.run({'text':3})
        self.assertEqual(calls,['ONE','TWO'])
        with execution_scope(max_steps=1):
            with self.assertRaises(StepError): outer.run({'text':'BLOCKED'})
        self.assertEqual(calls,['ONE','TWO'])

    def test_async_composites_share_the_same_interface(self):
        async def upper(text: str) -> str: return text.upper()
        inner=Pipeline('inner',version='1',steps=(Step('a','upper',{'text':Input('text')}),),outputs={'text':Ref('a')}).bind(NativeResolver({'upper':upper}),resolver_version='v1')
        operation=inner.as_operation(input_schema=TEXT,output_schema=TEXT)
        self.assertTrue(operation.is_async)
        self.assertEqual(asyncio.run(operation.ainvoke({'text':'hello'})),{'text':'HELLO'})
        with self.assertRaises(ValueError): asyncio.run(operation.ainvoke({'text':1}))
