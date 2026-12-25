"""Checks of the checker itself. These need no built runtime."""
import random
import unittest
from unittest import mock

from random_inputs import check


class CheckTests(unittest.TestCase):
    def batch(self, change):
        """Run a batch where TypeScript's answers are altered and the others are right."""
        rng = random.Random('7:inventory')
        right = [want for _, want in (check.inventory_case(rng) for _ in range(50))]

        def ask(runtime, flag, requests):
            return change(right) if runtime == 'typescript' else right
        with mock.patch.object(check, 'ask', ask):
            return check.check_batch('inventory', check.inventory_case, 50, 7)['failures']

    def test_correct_answers_pass_and_the_seed_repeats(self):
        self.assertEqual(self.batch(lambda right: right), [])

    def test_one_wrong_answer_is_found_and_located(self):
        def change(right):
            return [dict(answer, in_stock=not answer['in_stock']) if i == 31 else answer for i, answer in enumerate(right)]
        [failure] = self.batch(change)
        self.assertEqual((failure['runtime'], failure['index']), ('typescript', 31))

    def test_missing_answers_and_crashes_are_failures(self):
        self.assertEqual(len(self.batch(lambda right: right[:-1])), 1)

        def crash(right):
            raise RuntimeError('boom')
        self.assertEqual(self.batch(crash)[0]['error'], 'boom')

    def test_types_must_match(self):
        self.assertFalse(check.same(1, True))
        self.assertFalse(check.same(5, '5'))
        self.assertFalse(check.same(True, 1.0))
        self.assertTrue(check.same(54.4, check.float32(54.4)))
        self.assertFalse(check.same(54.41, check.float32(54.4)))
        self.assertFalse(check.same(1e300, 1.0))
        self.assertTrue(check.same(12.5, check.Exact(12.5)))
        self.assertFalse(check.same(12.5000001, check.Exact(12.5)))

    def test_messages_include_absent_and_explicit_defaults(self):
        rng = random.Random(1)
        fields = [check.text_field(1, ''), check.int_field(3, 0), check.text_field(2, 'kept')]
        sizes = {len(check.omit_defaults(rng, fields)) for _ in range(50)}
        self.assertEqual(sizes, {1, 2, 3})

    def test_encoder_matches_the_protobuf_specification(self):
        # Examples from protobuf.dev/programming-guides/encoding.
        self.assertEqual(check.int_field(1, 150).hex(), '089601')
        self.assertEqual(check.text_field(2, 'testing').hex(), '120774657374696e67')
        self.assertEqual(check.int_field(1, -2).hex(), '08feffffffffffffffff01')
        self.assertEqual(check.varint(5, 3).hex(), '85808000')


if __name__ == '__main__':
    unittest.main()
