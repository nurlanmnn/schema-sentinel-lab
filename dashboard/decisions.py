"""Store one person's decision per runtime. A change is approved only when all three are."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import tempfile
import threading
from dashboard.evidence import RUNTIMES, LOG_NAMES, read
from patchgen.generator import ContractError
from patchgen.review import verify


# Decisions are read, changed and written back; two quick clicks must not lose one.
LOCK = threading.Lock()


class DecisionError(ValueError):
    """The decision is not allowed for this evidence."""


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def location(root, identity):
    return root / '.dashboard' / (hashlib.sha256(identity.encode()).hexdigest()[:24] + '.json')


def outcome(runtimes):
    choices = [runtimes[name]['decision'] for name in RUNTIMES if name in runtimes]
    if 'reject' in choices:
        return 'rejected'
    return 'approved' if len(choices) == len(RUNTIMES) else 'pending'


def manifest_digest(folder):
    path = folder / 'review/manifest.json'
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def altered(folder):
    """Name the first evidence file whose bytes differ from the exported manifest."""
    manifest = read(folder / 'review/manifest.json') or {}
    for name, metadata in manifest.get('artifacts', {}).items():
        # The page shows run/, the verifier reads review/. Both must be the same bytes.
        for path in (folder / 'run' / name, folder / 'review/artifacts' / name):
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != metadata['sha256']:
                return name
    return None


def load(root, identity, folder):
    record = read(location(root, identity)) or dict(id=identity, runtimes={}, history=[], active_seconds=0)
    # Evidence that changed after a decision makes that decision stale, never silently valid.
    record['stale'] = bool(record['runtimes']) and (record.get('manifest_sha256') != manifest_digest(folder) or altered(folder) is not None)
    record['outcome'] = 'pending' if record['stale'] else outcome(record['runtimes'])
    return record


def eligible(folder):
    manifest = read(folder / 'review/manifest.json')
    return bool(manifest and manifest.get('approval_eligible') is True)


def check(folder, record):
    """Ask the existing review verifier whether this decision matches untouched evidence."""
    manifest = read(folder / 'review/manifest.json')
    if name := altered(folder):
        raise ContractError('displayed evidence differs from the review bundle: ' + name)
    notes = [f"{LOG_NAMES[name]} {choice['decision']}: {choice['reason'] or 'no note given'}"
             for name, choice in record['runtimes'].items()]
    reviewers = sorted({choice['reviewer'] for choice in record['runtimes'].values()})
    signed = dict(decision_version='1.0', manifest_sha256=record['manifest_sha256'], source_revision=manifest['source_revision'],
                  change_id=manifest['change_id'], decision='approve' if outcome(record['runtimes']) != 'rejected' else 'reject',
                  reviewer=', '.join(reviewers), rationale='; '.join(notes), reviewed_complete_bundle=True, recorded_at=now())
    with tempfile.TemporaryDirectory() as temporary:
        path = Path(temporary) / 'decision.json'
        path.write_text(json.dumps(signed))
        verify(folder / 'review', path)
    return signed


def save(root, record):
    path = location(root, record['id'])
    path.parent.mkdir(exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps({k: v for k, v in record.items() if k not in ('stale', 'outcome')}, indent=2) + '\n')
    temporary.replace(path)


def decide(root, identity, folder, **choice):
    with LOCK:
        return _decide(root, identity, folder, **choice)


def _decide(root, identity, folder, runtime, decision, reviewer, reason, acknowledged, meaning_checked, meaning_flagged,
            active_seconds, evidence):
    reviewer, reason = reviewer.strip(), reason.strip()
    if evidence != manifest_digest(folder):
        raise DecisionError('The evidence changed since this page was opened. Reload and review it again.')
    if not reviewer:
        raise DecisionError('Enter your name first.')
    if not acknowledged:
        raise DecisionError('Confirm that you read the complete patch and its checks.')
    if decision == 'reject' and not reason:
        raise DecisionError('Say why you are rejecting it.')
    if decision == 'approve' and not eligible(folder):
        raise DecisionError('This patch did not pass validation, so it can only be rejected.')
    if decision == 'approve' and meaning_flagged and not meaning_checked:
        raise DecisionError('Confirm that you checked the changed meaning first.')
    record = load(root, identity, folder)
    if record['stale']:
        record['runtimes'] = {}
    record['manifest_sha256'] = manifest_digest(folder)
    choice = dict(decision=decision, reviewer=reviewer, reason=reason, at=now(), meaning_checked=meaning_checked)
    record['runtimes'][runtime] = choice
    record['history'].append(dict(choice, runtime=runtime))
    record['active_seconds'] = max(record.get('active_seconds', 0), active_seconds)
    if record['manifest_sha256']:
        try:
            record['signed'] = check(folder, record)
        except ContractError as error:
            raise DecisionError(f'The evidence failed its integrity check: {error}') from error
    record['signed'] = record.get('signed') if outcome(record['runtimes']) != 'pending' else None
    save(root, record)
    return load(root, identity, folder)


def undo(root, identity, folder, runtime):
    with LOCK:
        record = load(root, identity, folder)
        if record['runtimes'].pop(runtime, None):
            record['history'].append(dict(runtime=runtime, decision='undo', at=now()))
            record['signed'] = None
            save(root, record)
        return load(root, identity, folder)
