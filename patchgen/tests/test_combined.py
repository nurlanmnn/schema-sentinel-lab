"""Several changes in one schema edit: what is accepted, what is refused, what the patch does."""
import copy
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from patchgen import combined
from patchgen.adapter import adapt
from patchgen.detector import detect
from patchgen.generator import ContractError
from patchgen.locator import locate, scan, scan_events
from dashboard.evidence import samples
from testbed.telemetry.run import check_results, expected

ROOT = Path(__file__).resolve().parents[2]
CASES = ('telemetry-rename-pair', 'telemetry-rename-precision')
SCHEMA = 'syntax="proto3"; package test; message Entity { string name=1; float size=2; string note=3; }'


def fixture(name):
    return json.loads((ROOT / 'patchgen/fixtures' / name / 'runtime-input.json').read_text())


def detected(new, old=SCHEMA):
    return detect(old, new, 'entity.proto', 'a' * 40, 'several', 'explicit behavior')


def analyzed(name, new_schema=None):
    case = fixture(name)
    change = case['change']
    detector = detect(change['old_schema'], new_schema or change['new_schema'], change['schema_path'],
                      case['source_revision'], change['id'], case['intended_behavior'])
    return detector, locate(ROOT, detector)


def setUpModule():
    """The adapter needs a checkout of the exact pinned commit."""
    global SOURCE, FOLDER
    FOLDER = tempfile.TemporaryDirectory(prefix='combined-tests-')
    SOURCE = Path(FOLDER.name) / 'source'
    git('worktree', 'add', '--detach', str(SOURCE), fixture(CASES[0])['source_revision'])


def tearDownModule():
    git('worktree', 'remove', '--force', str(SOURCE))
    FOLDER.cleanup()
    git('worktree', 'prune')


def git(*arguments):
    subprocess.run(['git', *arguments], cwd=ROOT, check=True, capture_output=True)


def propose(case):
    with tempfile.TemporaryDirectory() as folder:
        return combined.propose(case, Path(folder)), json.loads((Path(folder) / 'assembly.json').read_text())


class DetectorTests(unittest.TestCase):
    def test_independent_changes_are_accepted_together(self):
        result = detected(SCHEMA.replace('string name', 'string title').replace('float size', 'double size').replace('string note=3;', ''))
        self.assertEqual((result['status'], result['change']['category']), ('complete', 'multiple_changes'))
        self.assertEqual([e['category'] for e in result['events']], ['field_renamed', 'field_type_changed', 'field_removed'])
        self.assertEqual(len(result['event_compatibility']), 3)

    def test_entangled_or_unsupported_changes_stay_partial(self):
        for label, new in {
            'two changes to one field': SCHEMA.replace('string name', 'bytes title'),
            'swapped names': SCHEMA.replace('string name', 'string x').replace('string note', 'string name').replace('string x', 'string note'),
            'name reused by another field': SCHEMA.replace('string name', 'string title').replace('string note', 'string name'),
            'added field': SCHEMA.replace('string name', 'string title').replace('string note=3;', 'string note=3; int32 count=4;'),
            'unsupported part': SCHEMA.replace('string name', 'string title').replace('string note=3;', 'string note=3; bytes blob=4;'),
        }.items():
            with self.subTest(label):
                result = detected(new)
                self.assertEqual(result['status'], 'partial')
                self.assertNotEqual(result['change']['category'], 'multiple_changes')

    def test_same_field_name_in_two_messages_stays_partial(self):
        old = 'syntax="proto3"; package test; message A { string name=1; } message B { string name=1; }'
        new = old.replace('A { string name', 'A { string title').replace('B { string name', 'B { string label')
        self.assertEqual(detected(new, old)['status'], 'partial')


class LocatorTests(unittest.TestCase):
    def test_shorthand_uses_are_candidates(self):
        found, _, _ = scan('const { vehicleId } = entity;\nconst copy = { vehicleId };\n', 'typescript', 'vehicle_id')
        self.assertEqual([position['start_line'] for position in found], [1, 2])


class AnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = {name: analyzed(name) for name in CASES}

    def test_every_expected_line_is_located_with_evidence_for_each_change(self):
        for name, (detector, locator) in self.records.items():
            with self.subTest(name):
                self.assertEqual((locator['status'], locator['issues']), ('complete', []))
                truth = json.loads((ROOT / 'patchgen/reference' / name / 'expected.json').read_text())
                found = {(f['path'], p['start_line']) for f in locator['files'] for p in f['positions']}
                self.assertLessEqual({(s['path'], line) for s in truth['runtime_sites'] for line in s['lines']}, found)
                shared = next(p for f in locator['files'] if f['language'] == 'python' for p in f['positions'] if p['start_line'] == 11)
                self.assertIn('vehicle_id: ', shared['reason'])
                self.assertIn('speed_mps: ', shared['reason'])
                self.assertIs(shared['required_reference'], True)
                self.assertEqual(len(shared['binding_evidence']), 2)

    def test_adapter_refuses_altered_records(self):
        detector, locator = self.records[CASES[0]]
        adapt(SOURCE, detector, locator)

        def python_file(record):
            return next(f for f in record['files'] if f['language'] == 'python')

        def lose_change(d, l): d['events'].pop()
        def claim_single(d, l): d['structural_status'] = 'single_supported_event'
        def rename_category(d, l): d['change']['category'] = 'field_renamed'
        def lose_line(d, l): python_file(l)['positions'].pop()
        def lose_file(d, l): l['files'].remove(python_file(l))
        def lose_evidence(d, l): python_file(l)['positions'][1]['binding_evidence'].pop()
        def relax(d, l): python_file(l)['positions'][1]['required_reference'] = False
        for alter in (lose_change, claim_single, rename_category, lose_line, lose_file, lose_evidence, relax):
            d, l = copy.deepcopy(detector), copy.deepcopy(locator)
            alter(d, l)
            with self.subTest(alter.__name__), self.assertRaises(ContractError):
                adapt(SOURCE, d, l)


    def test_supplied_legacy_records_cannot_describe_several_changes(self):
        detector, locator = copy.deepcopy(self.records[CASES[0]])
        legacy_detector, legacy_locator = dict(detector, producer='supplied-detector/1.0'), copy.deepcopy(locator)
        legacy_locator['producer'] = 'supplied-locator/1.0'
        for key in ('scan_manifest_version', 'scanned', 'runtime_inventory'):
            del legacy_locator[key]
        for d, l in ((legacy_detector, locator), (detector, legacy_locator), (legacy_detector, legacy_locator),
                     (dict(detector, producer='independent-descriptor-detector/1.2'), locator)):
            with self.subTest(detector=d['producer'], locator=l['producer']), self.assertRaises(ContractError):
                adapt(SOURCE, d, l)


class RecipeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {name: adapt(SOURCE, *analyzed(name))[0] for name in CASES}

    def edited(self, name, language, *replacements):
        """Change one source file, then locate again so that the lines are up to date."""
        case = copy.deepcopy(self.cases[name])
        file = next(f for f in case['affected_files'] if f['language'] == language)
        for old, new in replacements:
            self.assertEqual(file['source_context'].count(old), 1, old)
            file['source_context'] = file['source_context'].replace(old, new)
        change = case['change']
        events = detect(change['old_schema'], change['new_schema'], change['schema_path'], case['source_revision'],
                        change['id'], case['intended_behavior'])['events']
        file['positions'] = scan_events(file['source_context'], language, events, change['schema_path'], file['path'])[0]
        return case

    def test_patch_applies_both_changes_and_keeps_request_names(self):
        proposal, record = propose(self.cases[CASES[0]])
        for line in ("+    sample = VehicleTelemetry(asset_id=request['vehicle_id'], ground_speed_mps=request['speed'])",
                     '+    const fields = { asset_id: entity.assetId, ground_speed_mps: entity.groundSpeedMps };',
                     '+            var sample = new Simulation.Telemetry.VehicleTelemetry { AssetId = request.VehicleId, GroundSpeedMps = (float)request.Speed };'):
            self.assertIn(line + '\n', proposal['diff'])
        self.assertEqual(record['model_requests'], 0)
        self.assertTrue(all(d['request_names_kept'] for d in record['decisions']))

    def test_type_change_removes_the_narrowing_cast_beside_a_rename(self):
        proposal, _ = propose(self.cases[CASES[1]])
        self.assertIn('{ AssetId = request.VehicleId, SpeedMps = request.Speed };\n', proposal['diff'])

    def test_external_names_need_a_stated_policy(self):
        for sentence in ('Observation key vehicle_id becomes asset_id.', 'Request key vehicle_id stays.',
                         'Observation key speed_mps becomes ground_speed_mps.'):
            case = copy.deepcopy(self.cases[CASES[0]])
            self.assertIn(sentence, case['intended_behavior'])
            case['intended_behavior'] = case['intended_behavior'].replace(sentence, '')
            with self.subTest(sentence), self.assertRaisesRegex(ContractError, 'must state'):
                propose(case)

    def test_unknown_code_shapes_stop_the_draft(self):
        name = CASES[0]
        for language, change, message in (
            ('python', ("'vehicle_id': entity.vehicle_id", "'vehicle_id': other.vehicle_id"), 'unknown use'),
            ('python', ('sample = VehicleTelemetry(', 'sample = OtherMessage('), 'unknown use'),
            ('python', ('entity = VehicleTelemetry.FromString', 'entity = OtherMessage.FromString'), 'unknown use'),
            ('python', ('from telemetry.vehicle_pb2', 'from other.vehicle_pb2'), 'unknown use'),
            # Another function reuses the name entity for something else.
            ('python', ('def run():', 'def unrelated(entity):\n    return entity.vehicle_id\n\n\ndef run():'), 'unknown use'),
            # An escaped spelling beside an ordinary one on the same line.
            ('python', ("'speed_mps': entity.speed_mps}", "'speed_mps': entity.speed_mps, 'copy': getattr(entity, 'vehicle\\x5fid')}"), 'unknown use'),
            # Nested or unrelated keys are not observation keys.
            ('python', ("'speed_mps': entity.speed_mps}", "'speed_mps': entity.speed_mps, 'meta': {'vehicle_id': 'x'}}"), 'unknown use'),
            ('python', ("'vehicle_id': entity.vehicle_id", "'vehicle_id': entity.speed_mps"), 'unknown use'),
            ('typescript', ('speed_mps: entity.speedMps }', 'speed_mps: entity.speedMps, meta: { vehicle_id: "x" } }'), 'unknown use'),
            ('typescript', ('from "../../generated/ts/telemetry/vehicle"', 'from "../../other/vehicle"'), 'unknown use'),
            # The name request is reused for the decoded message.
            ('typescript', ('const fields =', 'const name = entity.vehicleId; { const request = entity; const copy = request.vehicleId; }\n    const fields ='), 'unknown use'),
            ('typescript', ('const fields =', 'const name = entity.vehicleId; const copy = (request => request.vehicleId)(entity);\n    const fields ='), 'unknown use'),
            ('typescript', ('const fields =', 'const { vehicleId } = entity;\n    const fields ='), 'unknown use'),
            ('typescript', ('const fields =', 'const label = `vehicle_id ${entity.vehicleId}`;\n    const fields ='), 'unknown use'),
            ('csharp', ('["vehicle_id"] = entity', '["""vehicle_id"""] = entity'), 'unknown use'),
            ('csharp', ('["vehicle_id"] = entity', '[$"vehicle_id"] = entity'), 'unknown use'),
            ('csharp', ('["vehicle_id"] = entity', '[@"vehicle_id"] = entity'), 'unknown use'),
            ('csharp', ('Simulation.Telemetry.VehicleTelemetry.Parser', 'Other.VehicleTelemetry.Parser'), 'unknown use'),
            ('csharp', ('new Simulation.Telemetry.VehicleTelemetry {', 'new Other.VehicleTelemetry {'), 'unknown use'),
            ('csharp', ('    public static void Run()', '    static string Other(Vehicle entity) => entity.VehicleId;\n    public static void Run()'), 'unknown use'),
            ('typescript', ('speed_mps: entity.speedMps', 'speed_mps: backup.speedMps'), 'unknown use'),
            ('typescript', ('const fields =', 'const labels ='), 'unknown use'),
            ('csharp', ('["vehicle_id"] = entity.VehicleId', '["vehicle_id"] = backup.VehicleId'), 'unknown use'),
        ):
            with self.subTest(language=language, change=change[1]), self.assertRaisesRegex(ContractError, message):
                propose(self.edited(name, language, change))

    def test_uses_that_were_not_located_stop_the_draft(self):
        case = copy.deepcopy(self.cases[CASES[0]])
        case['affected_files'][0]['positions'].pop()
        with self.assertRaisesRegex(ContractError, 'not located'):
            propose(case)

    def test_overlapping_edits_are_refused(self):
        edit = dict(start_byte=0, end_byte=3, before='abc', after='x')
        with self.assertRaisesRegex(ContractError, 'overlap'):
            combined.merge('abcdef', [edit, dict(edit, start_byte=2, end_byte=4, before='cd')])
        self.assertEqual(combined.merge('abcdef', [edit, dict(edit, start_byte=3, end_byte=4, before='d', after='yy')]), 'xyyef')

    def test_changes_without_a_recipe_are_refused_by_name(self):
        old = self.cases[CASES[0]]['change']['old_schema']
        detector, locator = analyzed(CASES[0], old.replace('vehicle_id = 1', 'asset_id = 1').replace('  float speed_mps = 2;\n', ''))
        case = adapt(SOURCE, detector, locator)[0]
        with self.assertRaisesRegex(ContractError, 'no combined recipe for: field_removed'):
            propose(case)


class OracleTests(unittest.TestCase):
    def test_half_finished_migrations_do_not_match(self):
        pair, precision = expected('rename-pair'), expected('rename-precision')
        for wanted, wrong in ((pair, expected('rename')), (pair, expected('baseline')),
                              (precision, expected('precision')), (precision[:8], pair)):
            with self.assertRaises(ValueError):
                check_results(wrong, wanted)
        check_results(copy.deepcopy(pair), pair)


@unittest.skipIf(os.environ.get('SCHEMA_SENTINEL_SKIP_LOOPBACK') == '1', 'loopback disabled by SCHEMA_SENTINEL_SKIP_LOOPBACK')
class FullGateTests(unittest.TestCase):
    """Real builds and services. A patch that handles only part of the edit must fail."""

    WRONG = (
        # case, correct text, wrong text, where it must fail
        (CASES[0], '+    const sample = VehicleTelemetry.encode({ assetId:', '+    const sample = VehicleTelemetry.encode({ vehicleId:', 'build'),
        (CASES[0], '["ground_speed_mps"] = entity', '["speed_mps"] = entity', 'oracle'),
        (CASES[0], "asset_id=request['vehicle_id']", "asset_id=request['asset_id']", 'runtime'),
        (CASES[1], 'SpeedMps = request.Speed }', 'SpeedMps = (float)request.Speed }', 'oracle'),
        (CASES[1], 'asset_id: entity.assetId', 'vehicle_id: entity.assetId', 'oracle'),
    )

    def setUp(self):
        try:
            with socket.socket() as probe:
                probe.bind(('127.0.0.1', 0))
        except OSError:
            self.skipTest('sandbox forbids loopback listeners')

    def pipeline(self, folder, name, *arguments):
        subprocess.run([sys.executable, '-m', 'patchgen.pipeline', '--fixture', str(ROOT / 'patchgen/fixtures' / name / 'runtime-input.json'),
                        '--output', str(folder / 'run'), '--local-codegen', '--review-output', str(folder / 'review'), *arguments],
                       cwd=ROOT, capture_output=True, text=True, timeout=300)
        return json.loads((folder / 'run/proposal/report.json').read_text())

    def test_correct_patches_pass_and_partial_patches_fail(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            correct = {}
            for name in CASES:
                with self.subTest(name):
                    report = self.pipeline(base / name, name, '--generate', '--strategy', 'deterministic_combined')
                    self.assertEqual(report['status'], 'validation_passed', report.get('error'))
                    self.assertTrue((base / name / 'review/index.html').is_file())
                    shown = samples(base / name / 'run/proposal', report, name)
                    self.assertEqual(shown['field'], 'ground_speed_mps' if name == CASES[0] else 'speed_mps')
                    self.assertTrue(all(type(row['value']) in (int, float) for row in shown['rows']))
                    correct[name] = (base / name / 'run/proposal/proposal.patch').read_text()
            for index, (name, right, wrong, stage) in enumerate(self.WRONG):
                with self.subTest(case=name, wrong=wrong):
                    self.assertEqual(correct[name].count(right), 1)
                    folder = base / f'wrong-{index}'
                    folder.mkdir()
                    (folder / 'response.json').write_text(json.dumps(dict(contract_version='1.0', outcome='patch',
                        diff=correct[name].replace(right, wrong), rationale='Deliberately wrong', confidence=0, assumptions=[])))
                    report = self.pipeline(folder, name, '--response', str(folder / 'response.json'))
                    self.assertEqual(report['status'], 'failed')
                    evidence = folder / 'run/proposal/telemetry/report.json'
                    if stage == 'build':
                        self.assertIn('vehicleId', (folder / 'run/proposal/validation.log').read_text())
                        self.assertFalse(evidence.exists())
                    else:
                        self.assertIn({'oracle': 'mismatch', 'runtime': 'python telemetry process exited'}[stage],
                                      json.loads(evidence.read_text())['error'])
        git('worktree', 'prune')


if __name__ == '__main__':
    unittest.main()
