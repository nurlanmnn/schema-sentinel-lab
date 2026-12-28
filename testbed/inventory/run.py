"""Independent inventory wire and eligibility oracle; imports no generated bindings."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
CASES = ('baseline', 'width', 'zigzag', 'stock-release', 'presence', 'labels', 'reservation', 'state-rename',
         'packed-bins', 'routing-oneof', 'state-retirement', 'state-renumber', 'state-type-rename', 'state-expansion')
ARTIFACTS = ('report.json', 'expected.json', 'python.json', 'typescript.json', 'csharp.json')


def varint(value):
    if not 0 <= value < 1 << 64:
        raise ValueError('varint outside uint64')
    result = bytearray()
    while value > 127:
        result.append((value & 127) | 128)
        value >>= 7
    result.append(value)
    return bytes(result)


def encode(sku, quantity, *, zigzag=False, state=0, explicit_presence=False, labels=(), reserved=0):
    bits = 32 if zigzag else 64
    if (not (explicit_presence and quantity is None)
            and (type(quantity) is not int or not -(1 << (bits - 1)) <= quantity < 1 << (bits - 1))):
        raise ValueError(f'quantity outside int{bits}')
    raw = sku.encode('utf8')
    result = b'\x0a' + varint(len(raw)) + raw if raw else b''
    if quantity or (explicit_presence and quantity == 0):
        encoded = ((quantity << 1) ^ (quantity >> 31)) if zigzag else quantity & ((1 << 64) - 1)
        result += b'\x10' + varint(encoded)
    if state:
        result += b'\x18' + varint(state)
    for label in labels:
        data = label.encode('utf8')
        result += b'\x22' + varint(len(data)) + data
    if reserved:
        result += b'\x28' + varint(reserved & ((1 << 64) - 1))
    return base64.b64encode(result).decode()


def stock_vectors():
    states = [('legacy', 0, True), ('quarantined', 1, False),
              ('released', 2, True), ('unknown', 19, False)]
    return [(sku, quantity, state, eligible and quantity > 0)
            for sku, state, eligible in states for quantity in (-1, 0, 1, (1 << 31) - 1)]


def presence_vectors():
    states = [('legacy', 0), ('quarantined', 1), ('unknown', 19), ('positive-edge', 0)]
    for sku, state in states:
        values = (None, 0, (1 << 31) - 1, -(1 << 31)) if sku == 'positive-edge' else (None, 0, 1, -1)
        for index, decoded in enumerate(values):
            yield sku, state, decoded, values[(index + 1) % len(values)]


def decimal_or_null(quantity):
    return None if quantity is None else str(quantity)


def label_vectors():
    lists = ([], ['single'], ['first', '箱-β'], ['earlier', ''],
             ['', 'last'], ['same', 'same'], ['with\nline', 'two'],
             ['old', 'λ' * 70])
    for state in (0, 1):
        for index, decoded in enumerate(lists):
            yield f'label-{index}', state, decoded, lists[(index + 3) % len(lists)]


def reservation_vectors():
    maximum = (1 << 31) - 1
    minimum = -(1 << 31)
    situations = (
        ('legacy-positive', 0, 1, 0, True),
        ('legacy-zero', 0, 0, 0, False),
        ('legacy-negative', 0, -1, 0, False),
        ('available', 0, 5, 4, True),
        ('fully-reserved', 0, 5, 5, False),
        ('over-reserved', 0, 5, 6, False),
        ('invalid-negative-hold', 0, 5, -1, False),
        ('negative-extreme', 0, maximum, minimum, False),
        ('highest-available', 0, maximum, maximum - 1, True),
        ('highest-fully-reserved', 0, maximum, maximum, False),
        ('negative-total', 0, minimum, maximum, False),
        ('quarantined-legacy', 1, 1, 0, False),
        ('quarantined-available', 1, 5, 4, False),
        ('unknown-available', 19, 5, 4, False),
        ('empty-oversold', 0, 0, 1, False),
        ('箱-positive', 0, 42, 1, True),
    )
    producer_holds = (None, 0, 1, -1, maximum, minimum, 9)
    for index, (sku, state, total, held, eligible) in enumerate(situations):
        yield sku, state, total, held, eligible, producer_holds[index % len(producer_holds)]


def state_rename_vectors():
    states = (('legacy', 0, 'UNSPECIFIED'), ('held', 1, 'ON_HOLD'),
              ('unknown', 19, 'UNKNOWN'), ('other', 127, 'UNKNOWN'))
    return [(sku, state, label, q, q != -1)
            for sku, state, label in states for q in (-1, 0, 1, (1 << 31) - 1)]


# Stock state number -> label that a consumer must report. Every other number is UNKNOWN.
STATE_LABELS = {
    'state-renumber': {0: 'UNSPECIFIED', 1: 'QUARANTINED', 2: 'QUARANTINED'},
    'state-type-rename': {0: 'UNSPECIFIED', 1: 'QUARANTINED'},
    'state-expansion': {0: 'UNSPECIFIED', 1: 'ON_HOLD', 2: 'DAMAGED', 3: 'RECALLED'},
}


def runtime_count(case):
    """Fixed totals for three runtimes, so a shortened run cannot pass."""
    return 84 if case in STATE_LABELS else 48


def state_change_vectors(case):
    labels = STATE_LABELS[case]
    return [(f'state-{state}', state, labels.get(state, 'UNKNOWN'), q, q != -1)
            for state in (0, 1, 2, 3, 4, 19, 127) for q in (-1, 0, 1, (1 << 31) - 1)]


def append_wire(payload, suffix):
    return base64.b64encode(base64.b64decode(payload) + suffix).decode()


def counts_wire(counts, packed):
    items = [varint(count & ((1 << 64) - 1)) for count in counts]
    if packed and items:
        data = b''.join(items)
        return b'\x32' + varint(len(data)) + data
    return b''.join(b'\x30' + item for item in items)


def bin_vectors():
    bins = ((), (0,), (1, 2, 1), (127, 128), (-1,), (2147483647, -2147483648),
            (8, 0, -3, 8), (42, 17))
    for packed in (False, True):
        for index, decoded in enumerate(bins):
            yield f'bins-{index}', decoded, bins[1 + index % (len(bins) - 1)], packed


def destination_wire(warehouse, drop_zone):
    output = bytearray()
    for tag, value in ((0x3a, warehouse), (0x42, drop_zone)):
        if value:
            data = value.encode('utf8')
            output.extend(bytes([tag]) + varint(len(data)) + data)
    return bytes(output)


def routing_vectors():
    incoming = (('', ''), ('north', ''), ('', 'dock-7'), ('箱-α', ''))
    outgoing = (('warehouse', 'preferred'), ('warehouse', ''), ('', 'dock-8'), ('', ''))
    for index, (warehouse, drop_zone) in enumerate(incoming):
        for requested_warehouse, requested_drop_zone in outgoing:
            yield f'route-{index}', warehouse, drop_zone, requested_warehouse, requested_drop_zone


def requests(case='baseline'):
    if case not in CASES:
        raise ValueError('unknown inventory oracle case')
    if case == 'packed-bins':
        return [dict(sku=sku, quantity='2', bin_counts=list(produced),
                     payload=append_wire(encode(sku, 1), counts_wire(decoded, packed)))
                for sku, decoded, produced, packed in bin_vectors()]
    if case == 'routing-oneof':
        return [dict(sku=sku, quantity='2', include_route=True, warehouse=out_wh, drop_zone=out_dz,
                     payload=append_wire(encode(sku, 1), destination_wire(in_wh, in_dz)))
                for sku, in_wh, in_dz, out_wh, out_dz in routing_vectors()]
    if case in STATE_LABELS:
        return [dict(sku=sku, quantity=str(2 - q), include_state=include,
                     payload=encode(sku, q, state=state))
                for sku, state, _, q, include in state_change_vectors(case)]
    if case in ('state-rename', 'state-retirement'):
        return [dict(sku=sku, quantity=str(2 - q), include_state=include,
                     payload=encode(sku, q, state=state))
                for sku, state, _, q, include in state_rename_vectors()]
    if case == 'reservation':
        return [dict(sku=sku, quantity='2', payload=encode(sku, total, state=state, reserved=held),
                     **({'reserved_quantity': produced} if produced is not None else {}))
                for sku, state, total, held, _, produced in reservation_vectors()]
    if case == 'labels':
        return [dict(sku=sku, quantity='2', display_labels=produced,
                     payload=encode(sku, 1, state=state, labels=decoded))
                for sku, state, decoded, produced in label_vectors()]
    if case == 'presence':
        return [dict(sku=sku, quantity=decimal_or_null(produced),
                     payload=encode(sku, decoded, state=state, explicit_presence=True))
                for sku, state, decoded, produced in presence_vectors()]
    if case == 'stock-release':
        return [dict(sku=sku, quantity=str(q), payload=encode(sku, q, state=state))
                for sku, q, state, _ in stock_vectors()]
    values = [('empty-stock', 0), ('single', 1), ('backorder', -1),
              ('int32-max', (1 << 31) - 1), ('int32-min', -(1 << 31)),
              ('箱-α', 42), ('', 7), ('long-' + 'x' * 128, 123)]
    if case == 'width':
        values += [('above32', 1 << 31), ('below32', -(1 << 31) - 1),
                   ('safe-max', (1 << 53) - 1), ('safe-edge', 1 << 53),
                   ('unsafe-next', (1 << 53) + 1), ('unsafe-negative', -(1 << 53) - 1),
                   ('int64-max', (1 << 63) - 1), ('int64-min', -(1 << 63))]
    if case == 'zigzag':
        values += [('one-byte-min', -64), ('one-byte-max', 63), ('two-byte-negative', -65),
                   ('two-byte-positive', 64), ('two-byte-min', -8192), ('two-byte-max', 8191),
                   ('three-byte-negative', -8193), ('three-byte-positive', 8192)]
    return [dict(sku=sku, quantity=str(q), payload=encode(sku, q, zigzag=case == 'zigzag')) for sku, q in values]


def expected(case):
    if case == 'packed-bins':
        return [dict(fields=dict(sku=sku, quantity='1', bin_counts=list(decoded)), in_stock=True,
                     constructed_payload=append_wire(encode(sku, 2), counts_wire(produced, True)))
                for sku, decoded, produced, _ in bin_vectors()]
    if case == 'routing-oneof':
        return [dict(fields=dict(sku=sku, quantity='1', warehouse=in_wh, drop_zone=in_dz), in_stock=True,
                     constructed_payload=append_wire(encode(sku, 2), destination_wire('' if out_dz else out_wh, out_dz)))
                for sku, in_wh, in_dz, out_wh, out_dz in routing_vectors()]
    if case in STATE_LABELS:
        return [dict(fields=dict(sku=sku, quantity=str(q), **({'state_label': label} if include else {})),
                     in_stock=state == 0 and q > 0, constructed_payload=encode(sku, 2 - q))
                for sku, state, label, q, include in state_change_vectors(case)]
    if case in ('state-rename', 'state-retirement'):
        return [dict(fields=dict(sku=sku, quantity=str(q), **({'state_label': 'UNKNOWN' if case == 'state-retirement' and state == 1 else label} if include else {})),
                     in_stock=state == 0 and q > 0, constructed_payload=encode(sku, 2 - q))
                for sku, state, label, q, include in state_rename_vectors()]
    if case == 'reservation':
        return [dict(fields=dict(sku=sku, quantity=str(total)), in_stock=eligible,
                     constructed_payload=encode(sku, 2, reserved=produced or 0))
                for sku, _, total, _, eligible, produced in reservation_vectors()]
    if case == 'labels':
        return [dict(fields=dict(sku=sku, quantity='1', display_labels=decoded[-1] if decoded else ''),
                     in_stock=state == 0,
                     constructed_payload=encode(sku, 2, labels=produced[-1:] if produced and produced[-1] else ()))
                for sku, state, decoded, produced in label_vectors()]
    if case == 'presence':
        return [dict(fields=dict(sku=sku, quantity=decimal_or_null(decoded)),
                     in_stock=state == 0 and decoded is not None and decoded > 0,
                     constructed_payload=encode(sku, produced, explicit_presence=True))
                for sku, state, decoded, produced in presence_vectors()]
    if case == 'stock-release':
        return [dict(fields=dict(sku=sku, quantity=str(q)), in_stock=eligible,
                     constructed_payload=encode(sku, q))
                for sku, q, _, eligible in stock_vectors()]
    return [dict(fields=dict(sku=r['sku'], quantity=r['quantity']),
                 in_stock=int(r['quantity']) > 0, constructed_payload=r['payload']) for r in requests(case)]


def check_results(actual, wanted):
    if not isinstance(actual, list) or len(actual) != len(wanted):
        raise ValueError('inventory result count mismatch')
    for index, (got, want) in enumerate(zip(actual, wanted, strict=True)):
        if (not isinstance(got, dict) or got != want or type(got.get('in_stock')) is not bool
                or not isinstance(got.get('fields'), dict)
                or type(got['fields'].get('quantity')) is not type(want['fields']['quantity'])
                or any(type(count) is not int for count in got['fields'].get('bin_counts', []))):
            raise ValueError(f'inventory value/wire/predicate mismatch at case {index}')


def run(root, output, case):
    root, output = root.resolve(), output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    report = dict(status='failed', case=case, runtime_revision=subprocess.check_output(
        ['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip(),
        source_dirty=bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=root, text=True).strip()),
        source_sha256={str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
                       for pattern in ('runtimes/**/*.*', 'proto/**/*.proto', 'generated/**/*.*', 'buf.gen.yaml')
                       for p in root.glob(pattern) if p.is_file() and not any(
                           part in ('node_modules', 'dist', 'bin', 'obj', '__pycache__') for part in p.relative_to(root).parts)},
        runtime_cases=0, model_requests=0,
        scope='authored decimal quantity, wire and eligibility cases; excludes arbitrary input and mixed versions')
    wanted = expected(case)
    (output / 'expected.json').write_text(json.dumps(dict(requests=requests(case), results=wanted), indent=2) + '\n')
    python = root / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    commands = {
        'python': [str(python), 'runtimes/python/main.py', '--inventory'],
        'typescript': ['node', 'runtimes/typescript/dist/runtimes/typescript/main.js', '--inventory'],
        'csharp': ['dotnet', 'runtimes/csharp/bin/Release/net8.0/CsharpApp.dll', '--inventory'],
    }
    try:
        for name, command in commands.items():
            process = subprocess.run(command, cwd=root, input=json.dumps(requests(case)), capture_output=True, text=True, timeout=20)
            record = dict(command=command, exit_code=process.returncode, stdout=process.stdout, stderr=process.stderr)
            (output / (name + '.json')).write_text(json.dumps(record, indent=2) + '\n')
            if process.returncode:
                raise ValueError(f'{name} inventory process exited {process.returncode}')
            check_results(json.loads(process.stdout), wanted)
            report['runtime_cases'] += len(wanted)
        report['status'] = 'passed'
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        report['error'] = str(error)
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', choices=CASES, default='baseline')
    args = parser.parse_args()
    report = run(args.root, args.output, args.case)
    print(json.dumps(report, indent=2))
    return int(report['status'] != 'passed')


if __name__ == '__main__':
    raise SystemExit(main())
