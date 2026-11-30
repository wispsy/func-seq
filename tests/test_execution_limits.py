import unittest
from function_sequence import DefinitionError, ExecutionLimitError, Operation, execution_scope


class ExecutionLimitTests(unittest.TestCase):
    def test_inner_policy_tightens_and_cannot_expand_outer_authority(self):
        effects=[]
        operation=Operation('effect',lambda value:effects.append(value))
        with execution_scope(max_steps=4) as outer:
            with execution_scope(max_steps=1) as inner:
                operation.invoke({'value':'first'})
                with self.assertRaises(ExecutionLimitError): operation.invoke({'value':'blocked'})
                self.assertEqual(inner.used_steps,1)
            operation.invoke({'value':'second'})
            self.assertEqual(outer.used_steps,2)
        self.assertEqual(effects,['first','second'])
        with execution_scope(max_steps=1) as outer:
            with execution_scope(max_steps=8) as inner:
                operation.invoke({'value':'third'})
                with self.assertRaises(ExecutionLimitError): operation.invoke({'value':'blocked'})
                self.assertEqual((inner.used_steps,outer.used_steps),(1,1))
        self.assertEqual(effects,['first','second','third'])

    def test_invalid_limits_and_nested_depth_fail_before_effects(self):
        for value in (0,-1,True,1.5):
            with self.subTest(value=value), self.assertRaises(DefinitionError):
                with execution_scope(max_steps=value): pass
        with execution_scope(max_depth=2):
            with execution_scope(max_depth=64):
                with self.assertRaises(DefinitionError):
                    with execution_scope(): pass
