"""Dashboard rules on synthetic temporary runs. No real approval is recorded here."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from fastapi.testclient import TestClient
from dashboard import evidence, rollout, runs
from dashboard.app import create
from mixed_versions import record
from patchgen.review import export

PATCH = '''diff --git a/runtimes/python/app.py b/runtimes/python/app.py
--- a/runtimes/python/app.py
+++ b/runtimes/python/app.py
@@ -4,3 +4,3 @@
 keep = 1
-fast = entity.speed_mps > 30.0
+fast = entity.speed_kph > 108.0
 --- odd but unchanged
diff --git a/generated/ts/x.ts b/generated/ts/x.ts
--- a/generated/ts/x.ts
+++ b/generated/ts/x.ts
@@ -1 +1 @@
-old
+new
'''


class DashboardTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.make('suite/good')
        self.make('suite/bad', status='failed')
        self.make('suite/units', meaning=True)
        self.client = TestClient(create(self.root, web=self.root / 'none'), base_url='http://127.0.0.1')

    def make(self, identity, status='validation_passed', meaning=False):
        folder = self.root / identity
        (folder / 'run/proposal').mkdir(parents=True)
        change = dict(id=folder.name, category='field_renamed')
        case = dict(source_revision='a' * 40, change=change, intended_behavior='Preserve values.')
        report = dict(source_revision='a' * 40, status=status, mode='deterministic_proposal', strategy='test-only')
        detector = dict(change=change, compatibility='renaming', semantic_review=meaning,
                        events=[dict(category='field_renamed', old_name='speed_mps', new_name='speed_kph', field_number=2)])
        for name, value in {'input.json': case, 'detector.json': detector, 'report.json': dict(report, proposal_report=report),
                            'proposal/report.json': report}.items():
            (folder / 'run' / name).write_text(json.dumps(value))
        (folder / 'run/proposal/validated.patch').write_text(PATCH)
        export(folder / 'run', folder / 'review')

    def test_every_change_in_one_edit_is_listed(self):
        path = self.root / 'suite/good/run/detector.json'
        detector = json.loads(path.read_text())
        detector['events'].append(dict(category='field_type_changed', old_name='mass', new_name='mass', field_number=3))
        detector['event_compatibility'] = [dict(category='field_renamed', label='renaming', reason='one'),
                                           dict(category='field_type_changed', label='breaking', reason='two')]
        path.write_text(json.dumps(detector))
        events = self.client.get('/api/change', params=dict(id='suite/good')).json()['events']
        self.assertEqual([(e['title'], e['field_number'], e['reason']) for e in events],
                         [(dict(before='speed_mps', after='speed_kph'), 2, 'one'), (dict(before=None, after='mass'), 3, 'two')])

    def decide(self, identity='suite/good', runtime='python', decision='approve', **extra):
        manifest = self.root / identity / 'review/manifest.json'
        body = dict(dict(evidence=hashlib.sha256(manifest.read_bytes()).hexdigest(), runtime=runtime, decision=decision, reviewer='SYNTHETIC TEST', acknowledged=True), **extra)
        return self.client.post('/api/decision', params=dict(id=identity), json=body)

    def test_all_three_languages_must_be_approved(self):
        self.assertEqual(self.decide().json()['outcome'], 'pending')
        partial = self.decide(runtime='typescript').json()
        self.assertEqual(partial['outcome'], 'pending')
        self.assertIsNone(partial['signed'])
        final = self.decide(runtime='csharp', active_seconds=42).json()
        self.assertEqual((final['outcome'], final['active_seconds']), ('approved', 42))
        self.assertEqual(final['signed']['decision'], 'approve')

    def test_one_rejection_rejects_the_change_and_undo_reopens_it(self):
        self.decide()
        self.assertEqual(self.decide(runtime='csharp', decision='reject').status_code, 409)
        rejected = self.decide(runtime='csharp', decision='reject', reason='Wrong limit').json()
        self.assertEqual((rejected['outcome'], rejected['signed']['decision']), ('rejected', 'reject'))
        reopened = self.client.post('/api/undo', params=dict(id='suite/good'), json=dict(runtime='csharp')).json()
        self.assertEqual((reopened['outcome'], list(reopened['runtimes'])), ('pending', ['python']))
        self.assertEqual([entry['decision'] for entry in reopened['history']], ['approve', 'reject', 'undo'])

    def test_failed_patch_can_only_be_rejected(self):
        self.assertIn('did not pass validation', self.decide('suite/bad').json()['detail'])
        self.assertEqual(self.decide('suite/bad', decision='reject', reason='Build failed').json()['outcome'], 'rejected')

    def test_required_confirmations(self):
        self.assertEqual(self.decide(acknowledged=False).status_code, 409)
        self.assertEqual(self.decide(reviewer='  ').status_code, 409)
        self.assertIn('changed meaning', self.decide('suite/units').json()['detail'])
        self.assertEqual(self.decide('suite/units', meaning_checked=True).status_code, 200)

    def test_changed_evidence_blocks_approval(self):
        shown = self.root / 'suite/good/run/proposal/validated.patch'
        shown.write_text(PATCH.replace('108.0', '999.0'))
        self.assertIn('integrity', self.decide().json()['detail'])
        self.assertFalse((self.root / '.dashboard').exists())
        shown.write_text(PATCH)
        self.assertEqual(self.decide().status_code, 200)
        manifest = self.root / 'suite/good/review/manifest.json'
        manifest.write_text(manifest.read_text() + '\n')
        change = self.client.get('/api/change', params=dict(id='suite/good')).json()
        self.assertTrue(change['review']['stale'])
        self.assertEqual(change['review']['outcome'], 'pending')

    def test_quick_decisions_are_all_kept_and_old_pages_are_refused(self):
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(lambda runtime: self.decide(runtime=runtime), evidence.RUNTIMES))
        [item] = [i for i in self.client.get('/api/changes').json() if i['id'] == 'suite/good']
        self.assertEqual(item['review']['outcome'], 'approved')
        self.assertIn('Reload', self.decide('suite/units', meaning_checked=True, evidence='0' * 64).json()['detail'])

    def test_patch_is_split_by_language_with_exact_words(self):
        change = self.client.get('/api/change', params=dict(id='suite/good')).json()
        self.assertEqual(change['title'], dict(before='speed_mps', after='speed_kph'))
        [shown] = change['runtimes']['python']['files']
        self.assertEqual((shown['added'], shown['removed'], shown['lines'][-1]['text']), (1, 1, '--- odd but unchanged'))
        self.assertEqual([(m['before'], m['after']) for m in shown['marks']], [('speed_mps', 'speed_kph'), ('30.0', '108.0')])
        self.assertEqual(change['runtimes']['csharp']['files'], [])
        self.assertEqual(len(change['shared']['generated']), 1)

    def test_log_reports_what_was_not_reached(self):
        log = '> npm run build\nerror\n'
        result = evidence.read_log(log)
        self.assertEqual(result['build']['typescript'], 'failed')
        self.assertEqual((result['build']['csharp'], result['unit']['state'], result['trips']['python']['state']), ('not_run',) * 3)

    def test_editing_the_patch_after_approval_cancels_it(self):
        for runtime in evidence.RUNTIMES:
            self.decide(runtime=runtime)
        shown = self.root / 'suite/good/run/proposal/validated.patch'
        shown.write_text(PATCH.replace('108.0', '999.0'))
        review = self.client.get('/api/change', params=dict(id='suite/good')).json()['review']
        self.assertEqual((review['stale'], review['outcome']), (True, 'pending'))

    def test_hidden_characters_stay_inside_their_line(self):
        [shown] = evidence.parse_patch('diff --git a/x b/x\n@@ -1 +1 @@\n-a = 1\n+a = "b\u2028HIDDEN\u202e"\n')
        self.assertEqual([(l['kind'], l['text']) for l in shown['lines'][1:]], [('del', 'a = 1'), ('add', 'a = "b\\u2028HIDDEN\\u202e"')])

    def test_skipped_tests_are_not_counted_as_passed(self):
        log = '> python -m unittest discover\nRan 23 tests in 0.5s\n\nOK (skipped=1, expected failures=2)\n> python testbed/scripts/run-local.py\n'
        self.assertEqual(evidence.read_log(log)['unit'], dict(state='passed', passed=20, skipped=1))

    def test_sent_values_are_linked_only_to_their_own_payload(self):
        folder = self.root / 'telemetry'
        folder.mkdir()
        results = [dict(fields=dict(speed=29), speeding=False, constructed_payload='other'),
                   dict(fields=dict(speed=31), speeding=True, constructed_payload='same')]
        given = dict(requests=[dict(speed=2147483646.75, payload='mine'), dict(speed=31.0, payload='same')], results=results)
        (folder / 'expected.json').write_text(json.dumps(given))
        for runtime in evidence.RUNTIMES:
            (folder / f'{runtime}.json').write_text(json.dumps(dict(stdout=json.dumps(results))))
        report = dict(telemetry_validation=dict(status='passed'))
        self.assertEqual([r['input'] for r in evidence.samples(self.root, report, 'speed')['rows']], [None, 31.0])
        (folder / 'csharp.json').write_text(json.dumps(dict(stdout='[]')))
        self.assertIsNone(evidence.samples(self.root, report, 'speed'))

    def test_rollout_advice_needs_the_exact_tested_patch(self):
        folder, path = self.root / 'suite/good', self.root / 'published.json'
        detector = json.loads((folder / 'run/detector.json').read_text())
        detector.update(source_revision='a' * 40, old_schema_sha256='old', new_schema_sha256='new')
        (folder / 'run/detector.json').write_text(json.dumps(detector))
        self.assertEqual(rollout.advice(folder, path), dict(status='untested'))  # no published file
        wrong = dict(direction='new to old', message='5 reserved', payload='', outcome='wrong',
                     expected=dict(fields=dict(sku='A'), in_stock=False), got=dict(fields=dict(sku='A'), in_stock=True))
        item = dict(case='x', tested=record.describe(folder / 'run'), rollout='Readers first', effect='Why.', readings=dict(new=3, old=3),
                    problems=[dict(wrong, runtime=runtime) for runtime in ('python', 'csharp')])
        path.write_text(json.dumps([item]))
        found = rollout.advice(folder, path)
        self.assertEqual((found['status'], found['rollout'], found['wrong']), ('tested', 'Readers first', dict(new=0, old=2)))
        self.assertEqual(found['mistakes'], [dict(reader='old', message='5 reserved', should='not in stock', said='in stock', runtimes=['python', 'csharp'])])
        for damage in (dict(rollout='Unknown: control failed'), dict(readings=None), dict(problems=[dict(wrong, got=None, expected=dict())])):
            path.write_text(json.dumps([dict(item, **damage)]))
            self.assertEqual(rollout.advice(folder, path), dict(status='untested'), damage)
        path.write_text(json.dumps([item]))
        patch = folder / 'run/proposal/validated.patch'
        patch.write_text(PATCH.replace('--- a/runtimes', 'index 1234567..89abcde 100644\n--- a/runtimes'))
        self.assertEqual(rollout.advice(folder, path)['status'], 'tested')  # git writes these lines differently per clone
        patch.write_text(PATCH.replace('108.0', '999.0'))
        self.assertEqual(rollout.advice(folder, path), dict(status='other_patch', rollout='Readers first'))
        item['tested']['new_schema'] = 'another'
        path.write_text(json.dumps([item]))
        self.assertEqual(rollout.advice(folder, path), dict(status='untested'))
        patch.unlink()
        self.assertIsNone(rollout.advice(folder, path))

    def test_every_published_mistake_can_be_shown(self):
        for item in record.load():
            for row in rollout.mistakes(item['problems']):
                self.assertNotEqual(row['should'], row['said'], (item['case'], row))

    def test_paths_hosts_and_other_sites_are_refused(self):
        for identity in ('../suite/good', '/etc', 'suite/good/run', ''):
            self.assertEqual(self.client.get('/api/change', params=dict(id=identity)).status_code, 404)
        self.assertEqual(self.client.get('/api/changes', headers=dict(host='evil.example')).status_code, 400)
        denied = self.client.post('/api/run', json=dict(case='telemetry-units'), headers=dict(origin='https://evil.example'))
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(self.client.post('/api/run', json=dict(case='--output')).status_code, 404)

    def test_one_run_at_a_time_and_failure_is_reported(self):
        real, waiting = subprocess.Popen, self.root / 'release'
        code = f"import os,time\nwhile not os.path.exists({os.fspath(waiting)!r}): time.sleep(.02)\nprint('port busy'); raise SystemExit(1)"
        fake = lambda command, **options: real([sys.executable, '-c', code], **options)
        with mock.patch.object(runs.subprocess, 'Popen', fake):
            started = self.client.post('/api/run', json=dict(case='telemetry-units')).json()
            self.assertEqual((started['state'], started['stages'][0]['state']), ('running', 'running'))
            self.assertEqual(self.client.post('/api/run', json=dict(case='removal')).status_code, 409)
            waiting.touch()
            deadline = time.monotonic() + 10
            while (status := self.client.get('/api/run').json())['state'] == 'running' and time.monotonic() < deadline:
                time.sleep(.02)
        self.assertEqual((status['state'], status['error'], status['stages'][0]['state']), ('failed', 'port busy', 'failed'))


if __name__ == '__main__':
    unittest.main()
