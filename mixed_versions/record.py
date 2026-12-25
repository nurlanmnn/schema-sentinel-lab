"""The published results, and which patch each one was measured on."""
import hashlib
import json
from pathlib import Path

PUBLISHED = Path(__file__).resolve().parent.parent / 'docs/evaluation/mixed-versions.json'
ORDERS = ('Any order', 'Readers first', 'Senders first', 'Not gradually')
READER = {'old to new': 'new', 'new to old': 'old'}


def patch_key(raw):
    """Name a patch by what it changes. Git's `index` lines are left out: their length differs between clones."""
    lines = raw.replace(b'\r\n', b'\n').split(b'\n')
    return hashlib.sha256(b'\n'.join(line for line in lines if not line.startswith(b'index '))).hexdigest()


def describe(run):
    """What was tested, from a finished run folder. None when no patch passed."""
    try:
        detector = json.loads((run / 'detector.json').read_text(encoding='utf8'))
        patch = (run / 'proposal/validated.patch').read_bytes()
        return dict(old_revision=detector['source_revision'], old_schema=detector['old_schema_sha256'],
                    new_schema=detector['new_schema_sha256'], patch=patch_key(patch))
    except (OSError, ValueError, KeyError, TypeError):
        return None


def load(path=PUBLISHED):
    return json.loads(path.read_text(encoding='utf8'))


def compact(result, effect=''):
    """The published form of one check.py result: the verdicts and every wrong answer."""
    directions = result['directions']
    return dict(case=result['case'], tested=result['tested'], rollout=result['rollout'],
                new_reads_old=directions['old to new']['verdict'], old_reads_new=directions['new to old']['verdict'], effect=effect,
                readings={READER[name]: len(found['rows']) for name, found in directions.items()},
                problems=[dict(direction=name, **{key: row[key] for key in ('runtime', 'message', 'payload', 'outcome', 'expected', 'got')})
                          for name, found in directions.items() for row in found['rows'] if row['outcome'] in ('wrong', 'rejected')])


def publish(results, path=PUBLISHED):
    """Rewrite the published file. A written explanation is kept only while the schemas, verdicts and wrong answers stay the same."""
    def finding(item):
        schemas = [item['tested'].get(key) for key in ('old_revision', 'old_schema', 'new_schema')]
        return [schemas, *(item[key] for key in ('rollout', 'new_reads_old', 'old_reads_new', 'problems'))]
    before = {item['case']: item for item in load(path)} if path.is_file() else {}
    items = []
    for item in map(compact, results):
        old = before.get(item['case'])
        if old and finding(old) == finding(item):
            item['effect'] = old['effect']
        items.append(item)
    path.write_text(json.dumps(items, indent=1, ensure_ascii=False) + '\n', encoding='utf8')
