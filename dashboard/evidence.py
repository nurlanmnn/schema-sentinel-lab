"""Read finished pipeline runs from disk. Nothing here writes, runs or judges a patch."""
import difflib
import json
from pathlib import Path
import re

RUNTIMES = ('python', 'typescript', 'csharp')
LOG_NAMES = {'python': 'Python', 'typescript': 'TypeScript', 'csharp': 'C#'}


def read(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def discover(root):
    """Map id -> folder for every run at <root>/<case> or <root>/<suite>/<case>."""
    found = {}
    for pattern in ('*/run/report.json', '*/*/run/report.json'):
        for report in root.glob(pattern):
            folder = report.parent.parent
            if folder.resolve().is_relative_to(root.resolve()):
                found[folder.relative_to(root).as_posix()] = folder
    return dict(sorted(found.items()))


def tokens(text):
    return re.findall(r'\w+(?:\.\d+)?|\s+|[^\w\s]', text)


def compare(old, new):
    """Split two versions of a line into (text, changed) parts and list what was swapped."""
    before, after = tokens(old), tokens(new)
    old_parts, new_parts, swaps = [], [], []
    for kind, a, b, c, d in difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        left, right = ''.join(before[a:b]), ''.join(after[c:d])
        if left:
            old_parts.append([left, kind != 'equal'])
        if right:
            new_parts.append([right, kind != 'equal'])
        if kind != 'equal' and (re.search(r'\w', left) or re.search(r'\w', right)):
            swaps.append(dict(before=left.strip(), after=right.strip()))
    return old_parts, new_parts, swaps


def mark(lines):
    """Pair removed lines with their replacements, add word-level parts, and return unique swaps."""
    marks, index = [], 0
    while index < len(lines):
        if lines[index]['kind'] not in ('del', 'add'):
            index += 1
            continue
        end = index
        while end < len(lines) and lines[end]['kind'] in ('del', 'add'):
            end += 1
        block = lines[index:end]
        removed, added = [x for x in block if x['kind'] == 'del'], [x for x in block if x['kind'] == 'add']
        for old in removed:
            scored = [(difflib.SequenceMatcher(None, old['text'], new['text'], autojunk=False).ratio(), -i) for i, new in enumerate(added)]
            best, position = max(scored, default=(0, 0))
            if best < 0.6:
                continue  # an unrelated line; word highlights would be noise
            new = added.pop(-position)
            old['parts'], new['parts'], swaps = compare(old['text'], new['text'])
            marks += [dict(swap, line=new['new']) for swap in swaps]
        index = end
    unique = {}
    for swap in marks:
        unique.setdefault((swap['before'], swap['after']), swap)
    return list(unique.values())


def visible(text):
    """Write out characters a browser would hide or reorder, such as line separators and bidi marks."""
    return ''.join(c if c.isprintable() or c == '\t' else f'\\u{ord(c):04x}' for c in text)


def parse_patch(text):
    """Split a unified diff into files with numbered lines."""
    files, current, old, new = [], None, 0, 0
    for line in text.split('\n'):
        if line.startswith('diff --git '):
            current = dict(path=line.split(' b/', 1)[1], lines=[], added=0, removed=0)
            files.append(current)
        elif current is None:
            continue
        elif hunk := re.match(r'@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@', line):
            old, new = int(hunk[1]), int(hunk[2])
            current['lines'].append(dict(kind='gap', text=''))
        elif not current['lines'] or not line or line.startswith('\\'):
            continue  # file headers and "no newline" markers
        elif line.startswith('+'):
            current['lines'].append(dict(kind='add', new=new, text=visible(line[1:])))
            current['added'] += 1
            new += 1
        elif line.startswith('-'):
            current['lines'].append(dict(kind='del', old=old, text=visible(line[1:])))
            current['removed'] += 1
            old += 1
        else:
            current['lines'].append(dict(kind='same', old=old, new=new, text=visible(line[1:])))
            old, new = old + 1, new + 1
    for item in files:
        item['marks'] = mark(item['lines'])
    return files


def group_of(path):
    parts = path.split('/')
    if parts[0] == 'runtimes' and len(parts) > 1 and parts[1] in RUNTIMES:
        return parts[1]
    return {'proto': 'schema', 'generated': 'generated', 'testbed': 'tests'}.get(parts[0], 'other')


def read_log(text):
    """What validation.log proves. A step passed only if the launcher went on to the next one."""
    steps = dict(typescript=r'^> .*\brun build\b', csharp=r'^> .*\bbuild \S*\.csproj',
                 unit=r'^> .*\bunittest discover\b', trip=r'^> .*run-local\.py')
    at = {name: match.start() if (match := re.search(pattern, text, re.M)) else None for name, pattern in steps.items()}

    def step(name, following):
        if at[name] is None:
            return 'not_run'
        return 'passed' if at[following] is not None else 'failed'
    ran = re.search(r'^Ran (\d+) tests? in.*\n\s*(?:OK|FAILED)(?: \((.*)\))?', text, re.M)
    counts = {name: int(n) for name, n in re.findall(r'([a-z ]+)=(\d+)', ran[2] or '')} if ran else {}
    counts = {name.strip(): n for name, n in counts.items()}
    total = re.search(r'^(?:PASS|FAIL)\w*: \d+/(\d+) round-trip', text, re.M)
    trips = {}
    for runtime, label in LOG_NAMES.items():
        results = re.findall(r'^    ' + re.escape(label) + r' \[(\w+)\]', text, re.M)
        trips[runtime] = dict(state='not_run' if not results else 'passed' if set(results) == {'PASS'} and total else 'failed',
                              passed=results.count('PASS'), total=int(total[1]) if total else len(results))
    return dict(build=dict(python='none', typescript=step('typescript', 'csharp'), csharp=step('csharp', 'unit')),
                unit=dict(state=step('unit', 'trip'), passed=int(ran[1]) - sum(counts.values()) if ran else None,
                          skipped=counts.get('skipped', 0)), trips=trips)


def behavior(report):
    """The independent checker compares all three runtimes in one run and reports one verdict."""
    for key in ('telemetry_validation', 'inventory_validation', 'fresh_validation', 'pubsub_validation'):
        result = report.get(key)
        if isinstance(result, dict):
            count = result.get('runtime_cases', result.get('decoded_deliveries'))
            state = 'passed' if result.get('status') == 'passed' else 'failed'
            return dict(state=state, per_runtime=count // len(RUNTIMES) if isinstance(count, int) else None)
    return dict(state='not_run', per_runtime=None)


def samples(proposal_folder, report, name):
    """Up to three decoded test values, only when all three languages returned the same results."""
    for kind, flag, subject in (('telemetry', 'speeding', 'vehicle_id'), ('inventory', 'in_stock', 'sku')):
        folder = proposal_folder / kind
        given = read(folder / 'expected.json')
        if not isinstance(given, dict) or (report.get(kind + '_validation') or {}).get('status') != 'passed':
            continue
        try:
            outputs = [json.loads(read(folder / f'{runtime}.json')['stdout']) for runtime in RUNTIMES]
            if any(output != given['results'] for output in outputs):
                return None
            last = given['results'][-1]['fields']
            keys = [key for key in last if key != subject]
            # The telemetry identifier can be renamed, so pick the measured number by its type.
            key = next((k for k in keys if k == name or (kind == 'telemetry' and type(last[k]) in (int, float)) or (k == 'state_label' and str(name).isupper())), None)
            if key is None:
                return None  # the saved values do not involve what changed
            rows = {}
            for request, result in zip(given['requests'], outputs[0]):
                value = result['fields'].get(key)
                if value not in (None, '', [], 0, '0'):
                    # Some requests pair a value to send with an unrelated payload to decode. Link them only
                    # when encoding the sent value produced exactly the payload that was decoded.
                    same = kind == 'telemetry' and result.get('constructed_payload') == request.get('payload')
                    rows.setdefault(json.dumps(value), dict(input=request.get('speed') if same else None,
                                                           value=value, flag=result[flag]))
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        rows = list(rows.values())
        if all(isinstance(row['value'], (int, float)) for row in rows):
            rows.sort(key=lambda row: row['value'])
            flip = next((i for i, row in enumerate(rows) if row['flag']), len(rows))
            rows = rows[max(0, flip - 2):]
        return dict(field=key, flag=flag, rows=rows[:3]) if rows else None
    return None


def clean(text):
    """Drop machine-specific folders from messages shown on screen."""
    return re.sub(r'(?<![\w.])/(?:[^/\n"\']+/)+(?=(?:workspace|runtimes|proto|run)/)', '', text or '') or None


def title(event):
    if 'new_number' in event:
        return dict(before=f"{event['old_value']} = {event['number']}", after=f"{event['old_value']} = {event['new_number']}")
    if 'new_type' in event and 'old_type' in event and 'new_enum' in event:
        return dict(before=event['old_type'], after=event['new_type'])
    names = [event.get('old_name') or event.get('old_value'), event.get('new_name') or event.get('new_value')]
    if all(names) and names[0] != names[1]:
        return dict(before=names[0], after=names[1])
    field = event.get('new_field') or event.get('old_field') or {}
    name = next((n for n in (*names, event.get('name'), event.get('value'), field.get('name'), event.get('message')) if n), None)
    return dict(before=None, after=name)


def summary(identity, folder):
    run = folder / 'run'
    report, detector = read(run / 'report.json') or {}, read(run / 'detector.json') or {}
    proposal = report.get('proposal_report') or {}
    events = detector.get('events') or []
    demo = read(folder / 'demo-report.json') or {}
    suite, _, case = identity.rpartition('/')
    return dict(id=identity, finished=(run / 'report.json').stat().st_mtime, suite=suite or 'Single runs', case=case, change_id=(detector.get('change') or {}).get('id', case),
                title=title(events[0]) if len(events) == 1 else dict(before=None, after=(detector.get('change') or {}).get('id', case)),
                category=(detector.get('change') or {}).get('category'), label=detector.get('compatibility', 'unknown'),
                meaning_flagged=bool(detector.get('semantic_review')), validation=report.get('status', 'unknown'),
                source='model' if proposal.get('mode') == 'live_model' else 'recipe' if proposal else 'none',
                seconds=demo.get('elapsed_seconds') or proposal.get('workflow_elapsed_seconds'))


def detail(identity, folder):
    run, proposal_folder = folder / 'run', folder / 'run/proposal'
    result = summary(identity, folder)
    detector, locator = read(run / 'detector.json') or {}, read(run / 'locator.json') or {}
    report = (read(run / 'report.json') or {}).get('proposal_report') or {}
    proposal, change = read(proposal_folder / 'proposal.json') or {}, detector.get('change') or {}
    log_path = proposal_folder / 'validation.log'
    log = read_log(log_path.read_text(errors='replace') if log_path.is_file() else '')
    patch = next((p for p in (proposal_folder / 'validated.patch', proposal_folder / 'proposal.patch') if p.is_file()), None)
    files = parse_patch(patch.read_bytes().decode('utf-8', 'replace')) if patch else []
    grouped = {name: [f for f in files if group_of(f['path']) == name] for name in (*RUNTIMES, 'schema', 'generated', 'tests', 'other')}
    checked = behavior(report)
    runtimes = {}
    for name in RUNTIMES:
        edited = {(f['path'], line['old']) for f in grouped[name] for line in f['lines'] if line['kind'] == 'del'}
        sites = [dict(path=f['path'], line=p['start_line'], required=bool(p.get('required_reference')),
                      edited=(f['path'], p['start_line']) in edited)
                 for f in locator.get('files', []) if f.get('language') == name for p in f.get('positions', [])]
        runtimes[name] = dict(files=grouped[name], sites=sites, build=log['build'][name], trip=log['trips'][name], behavior=checked)
    return dict(result, message=(detector.get('events') or [{}])[0].get('message'), events=[
                    dict(label, title=title(event), field_number=event.get('field_number'))
                    for event, label in zip(detector.get('events') or [], detector.get('event_compatibility') or [])],
                field_number=(detector.get('events') or [{}])[0].get('field_number'),
                unsupported=detector.get('unsupported', []), comment_changes=detector.get('comment_changes', []),
                intended_behavior=detector.get('intended_behavior'), old_schema=change.get('old_schema'),
                new_schema=change.get('new_schema'), schema_path=change.get('schema_path'), revision=detector.get('source_revision'),
                rationale=proposal.get('rationale') if result['source'] == 'model' else None,
                confidence=proposal.get('confidence') if result['source'] == 'model' else None,
                samples=samples(proposal_folder, report, result['title']['after']),
                error=clean(report.get('error') or (read(run / 'report.json') or {}).get('error')),
                unit=log['unit'], runtimes=runtimes, has_log=log_path.is_file(),
                shared={name: grouped[name] for name in ('schema', 'generated', 'tests', 'other')})
