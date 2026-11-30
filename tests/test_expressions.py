import unittest
from function_sequence import DefinitionError, InvalidValueError, Ref, ResolutionError
from function_sequence.expressions import Input, copy_json, expression, freeze, resolve, thaw
from function_sequence.values import decode_json, encode_json


class ExpressionTests(unittest.TestCase):
    def test_reference_and_literal_records_are_distinct_and_isolated(self):
        source = {'literal': {'ref': {'step': 'a'}}, 'selected': Ref('a')['items'][0], 'input': Input('text')}
        frozen = freeze(source)
        source['literal']['ref']['step'] = 'changed'
        actual = resolve(frozen, {'text': 'hello'}, {'a': {'items': [{'value': 4}]}})
        self.assertEqual(actual, {'literal': {'ref': {'step': 'a'}}, 'selected': {'value': 4}, 'input': 'hello'})
        actual['selected']['value'] = 9
        self.assertEqual(resolve(frozen, {'text': 'hello'}, {'a': {'items': [{'value': 4}]}})['selected'], {'value': 4})
        self.assertEqual(expression(frozen)['object']['selected'], {'ref': {'step': 'a', 'path': ['items', 0]}})
        self.assertIs(type(thaw(frozen)['selected']), Ref)

    def test_paths_limits_and_missing_values_fail_explicitly(self):
        for path in ((True,), (-1,), (object(),)):
            with self.subTest(path=path), self.assertRaises(DefinitionError):
                Input('x', path)
        with self.assertRaises(DefinitionError):
            freeze(Ref('a', ('x',) * 33))
        with self.assertRaises(ResolutionError):
            resolve(Input('x')['missing'], {'x': {}}, {})
        with self.assertRaises(InvalidValueError):
            copy_json('x' * 1_048_576)

    def test_value_profiles_preserve_native_integers_and_reject_portable_rounding(self):
        large = 2**60 + 1
        self.assertEqual(decode_json(encode_json(large)), large)
        with self.assertRaises(InvalidValueError):
            encode_json(large, portable=True)
        with self.assertRaises(InvalidValueError):
            decode_json(str(large).encode(), portable=True)
        with self.assertRaises(InvalidValueError):
            decode_json(b'{"a": 1, "a": 2}')
        self.assertEqual(decode_json(encode_json(2**53-1, portable=True), portable=True), 2**53-1)
