import json
from pathlib import Path
import unittest

from function_sequence import InvalidValueError
from function_sequence.values import decode_json, encode_json


class ConformanceTests(unittest.TestCase):
    def test_shared_value_vectors(self):
        vectors = json.loads((Path(__file__).resolve().parents[1] / 'conformance' / 'values.json').read_text())
        for value in vectors['valid']:
            with self.subTest(value=value):
                self.assertEqual(decode_json(encode_json(value)), value)
        for source in vectors['invalid_documents']:
            with self.subTest(source=source), self.assertRaises(InvalidValueError):
                decode_json(source.encode('utf-8'))
