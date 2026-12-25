"""Look up measured rollout results for a patch. It never guesses from the schema or the label."""
import json
from mixed_versions import record

FLAGS = dict(in_stock=('in stock', 'not in stock'), speeding=('speeding', 'not speeding'))


def words(name, value):
    if name in FLAGS:
        return FLAGS[name][not value]
    if value is None:
        return f'{name} unknown'
    if value in ('', []):
        return f'{name} empty'
    if isinstance(value, float):
        value = f'{value:.7g}'  # Python prints 30.0 and a float32's extra digits; the others do not
    return f'{name} {value if isinstance(value, (str, int)) else json.dumps(value, ensure_ascii=False)}'


def flat(answer):
    return dict(answer['fields'], **{key: value for key, value in answer.items() if key != 'fields'})


def explain(problem):
    """What a service should have said and what it said, without the parts that were right."""
    expected, got = problem['expected'], problem['got']
    right = flat(expected) if isinstance(expected, dict) else {}
    seen = flat(got) if isinstance(got, dict) else {}
    differs = [key for key in {**right, **seen} if not (right and seen) or right.get(key) != seen.get(key)]
    should = ', '.join(words(key, right[key]) for key in differs if key in right) or str(expected)
    said = ', '.join(words(key, seen[key]) for key in differs if key in seen) or 'no answer'
    return should, said


def mistakes(problems):
    """One row per mistake, naming every language that made it."""
    rows = {}
    for problem in problems:
        should, said = explain(problem)
        key = (record.READER[problem['direction']], problem['message'], should, said)
        runtimes = rows.setdefault(key, [])
        if problem['runtime'] not in runtimes:
            runtimes.append(problem['runtime'])
    return [dict(reader=reader, message=message, should=should, said=said, runtimes=runtimes)
            for (reader, message, should, said), runtimes in rows.items()]


def advice(folder, path=record.PUBLISHED):
    """tested: this exact patch. other_patch: the same schema change with different code. None: no patch to roll out."""
    if not (folder / 'run/proposal/validated.patch').is_file():
        return None
    found = record.describe(folder / 'run')
    try:
        items = record.load(path)
        same = [item for item in items if found and all(item['tested'][key] == found[key] for key in ('old_revision', 'old_schema', 'new_schema'))]
        exact = next((item for item in same if item['tested']['patch'] == found['patch']), None)
        if exact is None:
            return dict(status='other_patch', rollout=same[0]['rollout']) if same and same[0]['rollout'] in record.ORDERS else dict(status='untested')
        if exact['rollout'] not in record.ORDERS or not all(type(exact['readings'][reader]) is int for reader in ('new', 'old')):
            return dict(status='untested')
        wrong = {reader: sum(record.READER[p['direction']] == reader for p in exact['problems']) for reader in ('new', 'old')}
        return dict(status='tested', rollout=exact['rollout'], effect=exact['effect'], readings=exact['readings'], wrong=wrong,
                    mistakes=mistakes(exact['problems']))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return dict(status='untested')
