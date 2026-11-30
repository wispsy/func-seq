import unittest
from function_sequence import NativeResolver, Pipeline, Ref, Step, StepError, execution_scope


class SharedExecutionTests(unittest.TestCase):
    def test_ordinary_runs_create_fresh_scripts_and_use_the_common_runtime(self):
        calls = []
        def effect(value: str) -> str:
            calls.append(value)
            return value
        bound = Pipeline('fresh', version='1', steps=(Step('a', 'effect', {'value': 'x'}),), outputs={'value': Ref('a')}).bind(NativeResolver({'effect': effect}), resolver_version='1')
        self.assertEqual(bound.run({}).outputs, {'value': 'x'})
        self.assertEqual(bound.run({}).outputs, {'value': 'x'})
        self.assertEqual(calls, ['x', 'x'])

    def test_nested_operation_budget_is_shared_and_prevents_further_effects(self):
        calls = []
        def effect(value: str) -> str:
            calls.append(value)
            return value
        bound = Pipeline('budget', version='1', steps=tuple(Step(str(i), 'effect', {'value': str(i)}) for i in range(3)), outputs={}).bind(NativeResolver({'effect': effect}), resolver_version='1')
        with execution_scope(max_steps=2):
            with self.assertRaises(StepError): bound.run({})
        self.assertEqual(calls, ['0', '1'])
        bound.run({})
        self.assertEqual(calls[-3:], ['0', '1', '2'])

    def test_unexpected_awaitable_is_closed_and_consumer_never_runs(self):
        calls = []
        async def result(): return 'x'
        def unexpected() -> str: return result()
        def consumer(value: str) -> str:
            calls.append(value)
            return value
        bound = Pipeline('awaitable', version='1', steps=(Step('a', 'unexpected', {}), Step('b', 'consumer', {'value': Ref('a')})), outputs={}).bind(NativeResolver({'unexpected': unexpected, 'consumer': consumer}), resolver_version='1')
        with self.assertRaises(StepError): bound.run({})
        self.assertEqual(calls, [])
