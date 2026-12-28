"""Enumeration changes: number moves, a type rename, and several value edits at once."""
import json
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import unittest
from dashboard.evidence import title
from patchgen.adapter import adapt, coverage
from patchgen.detector import detect
from patchgen.generator import ContractError, apply_and_validate, load_validation_profile
from patchgen.inventory_evolution import prepare, propose
from patchgen.locator import enum_symbols, locate, scan_enum
from testbed.inventory.run import check_results, expected, requests, runtime_count

ROOT = Path(__file__).resolve().parents[2]
MODES = ('state-renumber', 'state-type-rename', 'state-expansion')
SCHEMA = '''syntax="proto3"; package test;
message Item { State state=1; }
enum State { STATE_UNKNOWN=0; STATE_READY=1; STATE_HELD=2; }'''


def detected(*replacements, old=SCHEMA):
    new = old
    for before, after in replacements:
        assert before in new
        new = new.replace(before, after)
    return detect(old, new, 'item.proto', 'a' * 40, 'enum', 'explicit behavior')


def summary(result):
    return [(e['category'].removeprefix('enum_'), e.get('old_value') or e.get('value'), e['number'], e.get('new_number') or e.get('new_value'))
            for e in result['events']]


def analyzed(mode):
    case = json.loads((ROOT / f'patchgen/fixtures/inventory-{mode}/runtime-input.json').read_text())
    change = case['change']
    detector = detect(change['old_schema'], change['new_schema'], change['schema_path'], case['source_revision'],
                      change['id'], case['intended_behavior'])
    return detector, locate(ROOT, detector)


def git(*arguments):
    subprocess.run(['git', *arguments], cwd=ROOT, check=True, capture_output=True)


class DetectorTests(unittest.TestCase):
    def test_moved_numbers_are_breaking(self):
        moved = detected(('STATE_HELD=2;', 'STATE_HELD=5; reserved 2;'))
        self.assertEqual(summary(moved), [('value_renumbered', 'STATE_HELD', 2, 5)])
        self.assertEqual((moved['status'], moved['change']['category'], moved['compatibility']),
                         ('complete', 'enum_value_renumbered', 'breaking'))
        swapped = detected(('STATE_READY=1', 'STATE_READY=2'), ('STATE_HELD=2', 'STATE_HELD=1'))
        self.assertEqual(summary(swapped), [('value_renumbered', 'STATE_READY', 1, 2), ('value_renumbered', 'STATE_HELD', 2, 1)])
        self.assertEqual((swapped['status'], swapped['compatibility'], swapped['unsupported']), ('complete', 'breaking', []))

    def test_several_value_edits_are_listed_one_by_one(self):
        result = detected(('STATE_READY=1; STATE_HELD=2;', 'STATE_OPEN=1; STATE_LOST=3; reserved 2; reserved "STATE_HELD";'))
        self.assertEqual(summary(result), [('value_renamed', 'STATE_READY', 1, 'STATE_OPEN'), ('value_retired', 'STATE_HELD', 2, None),
                                           ('value_added', 'STATE_LOST', 3, None)])
        self.assertEqual((result['status'], result['change']['category'], result['compatibility']),
                         ('complete', 'multiple_changes', 'breaking'))
        self.assertEqual(len(result['event_compatibility']), 3)

    def test_type_rename_covers_nested_enums_and_only_that_edit(self):
        top = detected(('State state', 'Status state'), ('enum State', 'enum Status'))
        self.assertEqual([(e['category'], e['enum'], e['new_enum']) for e in top['events']], [('enum_type_renamed', 'test.State', 'test.Status')])
        self.assertEqual((top['status'], top['compatibility']), ('complete', 'renaming'))
        nested = 'syntax="proto3"; package test; message Item { enum State { UNKNOWN=0; } State state=1; }'
        inner = detected(('State state', 'Status state'), ('enum State', 'enum Status'), old=nested)
        self.assertEqual([(e['category'], e['new_enum']) for e in inner['events']], [('enum_type_renamed', 'test.Item.Status')])
        also = detected(('State state', 'Status state'), ('enum State', 'enum Status'), ('STATE_HELD=2', 'STATE_HELD=3'))
        self.assertTrue(also['unsupported'])

    def test_unsafe_or_unclear_edits_stay_unsupported(self):
        for label, edits in {
            'freed number not reserved': [('STATE_HELD=2', 'STATE_HELD=5')],
            'freed number taken by a new name': [('STATE_HELD=2', 'STATE_LOST=2; STATE_HELD=5')],
            'retired number taken by a moved value': [('STATE_READY=1; STATE_HELD=2;', 'STATE_HELD=1; reserved 2; reserved "STATE_READY";')],
            'unrelated number reserved': [('STATE_HELD=2;', 'STATE_HELD=5; reserved 2, 9;')],
            'reserved range too wide': [('STATE_HELD=2;', 'STATE_HELD=5; reserved 2 to 4;')],
            'removed without a reservation': [('STATE_READY=1; STATE_HELD=2;', 'STATE_OPEN=1;')],
            'default renamed': [('STATE_UNKNOWN=0', 'STATE_NONE=0'), ('STATE_READY=1', 'STATE_OPEN=1')],
            'alias': [('STATE_UNKNOWN=0;', 'option allow_alias=true; STATE_UNKNOWN=0; STATE_SAME=1;')],
            'value option changed': [('STATE_READY=1', 'STATE_READY=1 [deprecated=true]'), ('STATE_HELD=2', 'STATE_LOST=2')],
        }.items():
            with self.subTest(label):
                result = detected(*edits)
                self.assertTrue(result['unsupported'], result['events'])
                self.assertEqual((result['status'], result['compatibility']), ('partial', 'unknown'))

    def test_comments_follow_the_value_not_its_position(self):
        old = 'syntax="proto3"; enum E {\n Z=0;\n A=1; // allowed\n B=2; // blocked\n}'
        same = detected((' A=1; // allowed\n B=2; // blocked', ' B=1; // blocked\n A=2; // allowed'), old=old)
        self.assertEqual((same['status'], same['comment_changes']), ('complete', []))
        crossed = detected((' A=1; // allowed\n B=2; // blocked', ' B=1; // allowed\n A=2; // blocked'), old=old)
        self.assertEqual({c['element']: (c['old_comment'], c['new_comment']) for c in crossed['comment_changes']},
                         {'E.A': ('allowed', 'blocked'), 'E.B': ('blocked', 'allowed')})
        self.assertTrue(crossed['semantic_review'])
        removed = detected((' A=1; // allowed\n', ' reserved 1; reserved "A";\n'), old=old)
        self.assertEqual([(c['element'], c['new_comment']) for c in removed['comment_changes']], [('E.A', None)])

    def test_typescript_type_uses_and_nested_names_are_located(self):
        top = detected(('State state', 'Status state'), ('enum State', 'enum Status'))
        source = 'import * as proto from "./item";\nexport function identity(x: proto.State): proto.State { return x; }\n'
        self.assertEqual([p['start_line'] for p in scan_enum(source, 'typescript', enum_symbols(top)['symbols'], types=True)[0]], [2])
        nested = 'syntax="proto3"; package test; message Item { enum State { UNKNOWN=0; } State state=1; }'
        inner = detected(('State state', 'Status state'), ('enum State', 'enum Status'), old=nested)
        source = 'import { item_StateToJSON } from "./item";\nlet x: Item_State;\nconst label = item_StateToJSON(1);\n'
        self.assertEqual([p['start_line'] for p in scan_enum(source, 'typescript', enum_symbols(inner)['symbols'], types=True)[0]], [1, 2, 3])

    def test_edits_in_two_enums_are_not_combined(self):
        old = SCHEMA + 'enum Other { OTHER_NONE=0; OTHER_ONE=1; }'
        result = detected(('STATE_HELD=2', 'STATE_LOST=2'), ('OTHER_ONE=1', 'OTHER_TWO=1'), old=old)
        self.assertEqual((result['status'], result['change']['category']), ('partial', 'ambiguous'))


class PolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = {mode: analyzed(mode) for mode in MODES}

    def test_every_expected_line_is_located(self):
        for mode, (_, locator) in self.records.items():
            with self.subTest(mode):
                truth = json.loads((ROOT / f'patchgen/reference/inventory-{mode}/expected.json').read_text())
                self.assertEqual(coverage(truth, locator)['missed'], [])

    def test_generic_generation_stays_blocked(self):
        for mode, (detector, locator) in self.records.items():
            with self.subTest(mode), self.assertRaises(ContractError):
                adapt(ROOT, detector, locator)

    def test_changed_policy_or_schema_is_refused(self):
        for mode, (detector, locator) in self.records.items():
            for label, changed in (
                    ('behavior', dict(detector, intended_behavior='Something else.')),
                    ('schema', dict(detector, change=dict(detector['change'], new_schema=detector['change']['old_schema']))),
                    ('other enum edit', dict(detector, change=dict(detector['change'], new_schema=detector['change']['new_schema'].replace(
                        'STOCK_STATE_UNSPECIFIED = 0;', 'STOCK_STATE_UNSPECIFIED = 0; STOCK_STATE_LOST = 9;'))))):
                with self.subTest(mode=mode, change=label), self.assertRaises(ContractError):
                    prepare(ROOT, changed, locator, mode)

    def test_dashboard_titles_name_the_change(self):
        self.assertEqual(title(self.records['state-renumber'][0]['events'][0]),
                         dict(before='STOCK_STATE_QUARANTINED = 1', after='STOCK_STATE_QUARANTINED = 2'))
        self.assertEqual(title(self.records['state-type-rename'][0]['events'][0]), dict(before='StockState', after='StockCondition'))

    def test_checker_rejects_swapped_labels(self):
        for mode in MODES:
            wanted = expected(mode)
            self.assertEqual(len(wanted) * 3, runtime_count(mode))
            self.assertEqual(len(wanted), len(requests(mode)))
            wrong = json.loads(json.dumps(wanted))
            next(r for r in wrong if r['fields'].get('state_label') == 'UNKNOWN')['fields']['state_label'] = 'UNSPECIFIED'
            with self.subTest(mode), self.assertRaises(ValueError):
                check_results(wrong, wanted)


class GateTests(unittest.TestCase):
    """Real builds. A wrong patch must fail where a reviewer would expect it to."""
    WRONG = (
        ('state-renumber', "+            1: 'QUARANTINED',", "+            3: 'QUARANTINED',", 'oracle'),
        ('state-renumber', '+                    (StockState)1 => "QUARANTINED"', '+                    (StockState)1 => "UNKNOWN"', 'oracle'),
        ('state-type-rename', '+                    StockCondition.StockStateQuarantined', '+                    StockCondition.Quarantined', 'build'),
        ('state-expansion', 'STOCK_STATE_DAMAGED: return "DAMAGED"', 'STOCK_STATE_DAMAGED: return "RECALLED"', 'oracle'),
    )

    def setUp(self):
        try:
            with socket.socket() as probe:
                probe.bind(('127.0.0.1', 0))
        except OSError:
            self.skipTest('sandbox forbids loopback listeners')

    def gate(self, output, case, diff):
        output.mkdir()
        shutil.copyfile(ROOT / 'testbed/inventory/run.py', output / 'inventory-oracle-source.py')
        try:
            apply_and_validate(self.source, case, dict(diff=diff), output, True,
                               load_validation_profile(case, case['change']['id']), True)
        finally:
            subprocess.run(['git', 'worktree', 'remove', '--force', str(output / 'workspace')], cwd=ROOT, capture_output=True)

    def test_correct_patches_pass_and_wrong_patches_fail(self):
        with tempfile.TemporaryDirectory(prefix='enum-tests-') as temporary:
            base = Path(temporary).resolve()
            self.source = base / 'source'
            cases, correct = {}, {}
            for mode in MODES:
                detector, locator = analyzed(mode)
                cases[mode] = prepare(ROOT, detector, locator, mode)[0]
            git('worktree', 'add', '--detach', str(self.source), cases[MODES[0]]['source_revision'])
            try:
                for mode in MODES:
                    with self.subTest(mode):
                        folder = base / ('recipe-' + mode)
                        folder.mkdir()
                        correct[mode] = propose(cases[mode], folder, mode)['diff']
                        self.gate(base / mode, cases[mode], correct[mode])
                        report = json.loads((base / mode / 'inventory/report.json').read_text())
                        self.assertEqual((report['status'], report['runtime_cases']), ('passed', 84))
                for index, (mode, right, wrong, stage) in enumerate(self.WRONG):
                    with self.subTest(mode=mode, wrong=wrong):
                        self.assertEqual(correct[mode].count(right), 1)
                        output = base / f'wrong-{index}'
                        with self.assertRaises((ContractError, subprocess.SubprocessError)):
                            self.gate(output, cases[mode], correct[mode].replace(right, wrong))
                        report = output / 'inventory/report.json'
                        if stage == 'build':
                            self.assertFalse(report.exists())
                            self.assertIn("'StockCondition' does not contain a definition for 'Quarantined'", (output / 'validation.log').read_text())
                        else:
                            self.assertIn('mismatch', json.loads(report.read_text())['error'])
            finally:
                git('worktree', 'remove', '--force', str(self.source))
                git('worktree', 'prune')


if __name__ == '__main__':
    unittest.main()
