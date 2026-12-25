"""Checks of the checker and of the published table. These need no built runtime."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from mixed_versions import cases, check, record
from random_inputs.check import ROOT, RUNTIMES


class MixedVersionTests(unittest.TestCase):
    def run_case(self, change):
        """Run the reservation case with services that answer right, except where change says otherwise."""
        messages = list(cases.CASES['inventory-reservation'][1]())

        def read_all(case, root, payloads, sends=None):
            answers = []
            for payload in payloads:
                message = next(m for m in messages if payload in (m.old, m.new))
                raw = getattr(message, root)
                answers.append(dict(message.new_reads, constructed_payload=check.b64(raw) if raw is not None else ''))
            return {runtime: [change(root, runtime, i, a) for i, a in enumerate(answers)] for runtime in RUNTIMES}
        with mock.patch.object(check, 'read_all', read_all):
            return check.run_case('inventory-reservation', 'old', 'new')

    def test_right_answers_work_in_any_order(self):
        result = self.run_case(lambda root, runtime, i, answer: answer)
        self.assertEqual((result['control_problems'], check.advice(result)), ([], 'Any order'))

    def test_one_wrong_old_reader_means_readers_first(self):
        def change(root, runtime, i, answer):
            return dict(answer, in_stock=True) if root == 'old' and runtime == 'csharp' else answer
        result = self.run_case(change)
        self.assertEqual((result['control_problems'], check.advice(result)), ([], 'Readers first'))

    def test_a_version_that_misreads_itself_is_a_control_problem(self):
        result = self.run_case(lambda root, runtime, i, answer: 'rejected' if root == 'new' and i == 0 else answer)
        self.assertTrue(result['control_problems'])

    def test_judge(self):
        want = dict(fields=dict(sku='A'), in_stock=True)
        self.assertEqual(check.judge(dict(want, constructed_payload='x'), want), 'works')
        self.assertEqual(check.judge(dict(want, in_stock=1), want), 'wrong')
        self.assertEqual(check.judge(want, cases.Reads(want, 'a label')), 'loses')
        self.assertEqual(check.judge(want, cases.LOST), 'wrong')
        self.assertEqual(check.judge('rejected', want), 'rejected')

    def test_every_case_has_messages_both_ways(self):
        for name, (_, make) in cases.CASES.items():
            messages = list(make())
            self.assertTrue(any(m.old is not None for m in messages) and any(m.new is not None for m in messages), name)

    def test_published_table_matches_the_recorded_results(self):
        folder = ROOT / 'docs/evaluation'
        recorded = json.loads((folder / 'mixed-versions.json').read_text(encoding='utf8'))
        rows = [[cell.strip() for cell in line.strip('| \n').split('|')]
                for line in (folder / 'mixed-versions.md').read_text(encoding='utf8').splitlines()]
        table = {row[0]: row[2:5] for row in rows if row[0] in cases.CASES}
        self.assertEqual(table, {r['case']: [r['new_reads_old'], r['old_reads_new'], r['rollout']] for r in recorded})
        self.assertEqual(set(table), set(cases.CASES))
        self.assertEqual({row[0]: ''.join(row[5:]) for row in rows if row[0] in cases.CASES}, {r['case']: r['effect'] for r in recorded})

    def test_publishing_drops_an_explanation_whose_result_changed(self):
        row = dict(runtime='python', message='m', payload='', outcome='wrong', expected='a', got='b')

        def result(old_reads_new, *rows):
            return dict(case='x', tested={}, rollout='Readers first', control_problems=[],
                        directions={'old to new': dict(verdict='works', rows=[]), 'new to old': dict(verdict=old_reads_new, rows=list(rows))})
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'published.json'
            path.write_text(json.dumps([record.compact(result('breaks'), 'Why.')]))
            record.publish([result('breaks')], path)
            self.assertEqual(record.load(path)[0]['effect'], 'Why.')
            for changed in (result('works'), result('breaks', row)):
                path.write_text(json.dumps([record.compact(result('breaks'), 'Why.')]))
                record.publish([changed], path)
                self.assertEqual(record.load(path)[0]['effect'], '')

    def test_services_must_hold_the_recorded_patch(self):
        tested = dict(patch=record.patch_key(b'index 1..2\n+a\n'))
        for raw, same in ((b'index 123..456\n+a\n', True), (b'index 1..2\n+b\n', False)):
            with mock.patch.object(check, 'git', return_value=raw):
                self.assertEqual(check.patched_as_recorded('root', tested), same)


if __name__ == '__main__':
    unittest.main()
