import asyncio
from dataclasses import FrozenInstanceError
import subprocess
import sys
import unittest

from function_sequence import DefinitionError, NativeResolver, Operation


class OperationTests(unittest.TestCase):
    def test_native_resolution_validates_without_effects_and_snapshots_selection(self):
        calls = []
        def repeat(text: str, count: int = 2) -> str:
            calls.append(text)
            return text * count
        functions = {'repeat': repeat}
        resolver = NativeResolver(functions, version='text-v1')
        functions.clear()
        operation = resolver.resolve('repeat')
        self.assertEqual(operation.describe()['input']['required'], ['text'])
        self.assertEqual(operation.validate({'text': 'x'}), {'text': 'x'})
        self.assertEqual(calls, [])
        self.assertEqual(operation.invoke({'text': 'x'}), 'xx')
        with self.assertRaises(ValueError): operation.invoke({'text': 3})
        with self.assertRaises(ValueError): operation.invoke({'text': 'x', 'unknown': 1})
        with self.assertRaises(DefinitionError): resolver.resolve('unselected')
        self.assertEqual(calls, ['x'])

    def test_explicit_contracts_are_immutable_and_results_are_validated(self):
        schema = {'type': 'object', 'properties': {'value': {'type': 'string'}}, 'required': ['value'], 'additionalProperties': False}
        operation = Operation('identity', lambda **values: values['value'], input_schema=schema, output_schema={'type': 'string'})
        schema['properties'].clear()
        with self.assertRaises(TypeError): operation.input_schema['type'] = 'array'
        with self.assertRaises(FrozenInstanceError): operation.version = 'changed'
        self.assertEqual(operation.serialize_result(operation.invoke({'value': 'yes'})), 'yes')
        with self.assertRaises(ValueError): operation.serialize_result(3)
        with self.assertRaises(DefinitionError): Operation('bad', lambda: None, input_schema={'type': 'object', '$ref': 'network'})

    def test_async_results_stay_in_the_callers_event_loop(self):
        async def upper(text: str) -> str:
            return text.upper()
        operation = Operation('upper', upper)
        self.assertTrue(operation.is_async)
        self.assertEqual(asyncio.run(operation.ainvoke({'text': 'hello'})), 'HELLO')

    def test_base_import_does_not_import_capabilities_or_terminal(self):
        result = subprocess.run([sys.executable, '-I', '-c', 'import sys; import function_sequence; assert not any(n in sys.modules for n in ("hidden_moves", "carets", "expose_interface"))'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
