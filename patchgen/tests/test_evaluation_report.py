import json
from pathlib import Path
import tempfile
import unittest
import evaluation_report as report


def row(case, category, expected, matched, extra, correct=True, status='validation_passed', elapsed=60):
    return dict(case=case, structural_category=category, expected_sites=expected, matched_sites=matched,
                extra_sites=extra, classification_correct=correct, status=status, elapsed_seconds=elapsed)


def attempt(case, status='validation_passed', elapsed=120, infrastructure=False):
    return dict(case=case, status=status, workflow_seconds=elapsed, generation_seconds=elapsed - 10,
                infrastructure_failure=infrastructure)


class EvaluationReportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def suite(self, name, results, status='completed'):
        folder = self.root / name
        folder.mkdir()
        (folder / 'summary.json').write_text(json.dumps(dict(status=status, model='m', results=results)))
        return folder

    def test_metrics_are_split_by_category(self):
        result = report.benchmark(self.suite('b', [row('a', 'field_renamed', 4, 4, 1),
                                                   row('b', 'field_removed', 6, 3, 3, correct=False, status='failed')]))
        renamed, removed = result['by_category']['field_renamed'], result['by_category']['field_removed']
        self.assertEqual((renamed['site_recall'], renamed['site_precision']), (1.0, 0.8))
        self.assertEqual((removed['site_recall'], removed['site_precision'], removed['missed_sites']), (0.5, 0.5, 3))
        self.assertEqual(removed['classification_accuracy'], 0)
        self.assertEqual((result['total']['validated'], result['total']['cases']), (1, 2))

    def test_nothing_found_is_not_reported_as_perfect_precision(self):
        self.assertIsNone(report.tally([row('a', 'x', 4, 0, 0, status='failed')])['site_precision'])

    def test_model_failures_count_and_faults_stay_visible(self):
        result = report.live(self.suite('l', [attempt('good'), attempt('bad', 'failed', 901),
                                              attempt('down', 'provider_unavailable', 5, 'infrastructure'),
                                              attempt('crash', 'failed', 1, 'harness')]))
        self.assertEqual((result['planned'], result['attempts'], result['validated']), (4, 2, 1))
        self.assertEqual(result['excluded_faults'], ['down', 'crash'])
        self.assertEqual((result['time']['within_target'], result['time']['runs']), (1, 2))

    def test_unfinished_runs_are_refused(self):
        folder = self.suite('p', [row('a', 'x', 1, 1, 0)], status='running')
        with self.assertRaises(ValueError):
            report.benchmark(folder)
        with self.assertRaises(ValueError):
            report.live(folder)

    def test_rendered_report_lists_every_case_and_fault(self):
        text = report.render(dict(benchmark=report.benchmark(self.suite('b', [row('a', 'field_renamed', 4, 4, 1)])),
                                  live=[report.live(self.suite('l', [attempt('down', 'failed', 1, 'harness')]))]))
        self.assertIn('| a | field_renamed | unmeasured | unmeasured |', text)
        self.assertIn('| l | 0 | 0 | n/a | n/a | n/a |', text)
        self.assertIn('- l: down', text)


if __name__ == '__main__':
    unittest.main()
