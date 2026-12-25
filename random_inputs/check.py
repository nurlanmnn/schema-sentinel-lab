"""Send the same random messages through Python, TypeScript and C# and check every answer.

Expected answers come from a small wire encoder and rules written here. No generated
binding is imported, so a mistake shared by all three runtimes is still caught.
A seed reproduces a run exactly. Inputs the runtimes are known to disagree on are left
out of the random messages and checked one by one in KNOWN instead.
"""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import random
import socket
import struct
import subprocess
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
RUNTIMES = ('python', 'typescript', 'csharp')
INT32 = (-(1 << 31), (1 << 31) - 1)
# Characters that often break text handling: NUL, quotes, escapes, line separators, bidi, BOM, emoji.
AWKWARD = '\0\t\n\r"\\\'<>&/\x7f\x85\u00a0\u2028\u2029\u202e\ufeff\ufffd\uffffé́箱車λΔ🚀👩‍💻\U0010ffff'


def varint(value, padding=0):
    """Encode an unsigned value. Padding adds redundant bytes that decoders must still accept.

    Padding stops at 5 bytes: protobufjs 7 misreads longer ones, which KNOWN covers."""
    result = bytearray()
    while value > 127:
        result.append((value & 127) | 128)
        value >>= 7
    result.append(value)
    for _ in range(min(padding, max(0, 5 - len(result)))):
        result[-1] |= 128
        result.append(0)
    return bytes(result)


def text_field(number, value):
    raw = value.encode('utf8')
    return varint(number << 3 | 2) + varint(len(raw)) + raw


def int_field(number, value, padding=0):
    return varint(number << 3) + varint(value & ((1 << 64) - 1), padding)


def float_field(number, value):
    return varint(number << 3 | 5) + struct.pack('<f', value)


def float32(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]


class Exact(float):
    """An expected number that must match to the last digit, for fields that are not 32-bit floats."""


def text(rng, limit=40):
    kind = rng.random()
    if kind < 0.1:
        return ''
    if kind < 0.45:
        return ''.join(rng.choice('abcXYZ019-_ .') for _ in range(rng.randint(1, limit)))
    length = rng.choice((1, 2, 5, limit)) if kind < 0.97 else 200  # 200 needs a two-byte length
    return ''.join(rng.choice(AWKWARD) if rng.random() < 0.5 else chr(rng.choice((rng.randint(1, 0xd7ff), rng.randint(0xe000, 0x10ffff))))
                   for _ in range(length))


def number(rng):
    return rng.choice((0, 1, -1, 2, 30, *INT32, rng.randint(-200, 200), rng.randint(*INT32)))


def speed(rng):
    """A finite value that is not zero-with-a-sign. KNOWN covers those."""
    near = struct.unpack('<f', struct.pack('<I', struct.unpack('<I', struct.pack('<f', 30.0))[0] + rng.randint(-3, 3)))[0]
    bits = struct.unpack('<f', struct.pack('<I', rng.getrandbits(32)))[0]
    value = rng.choice((0.0, 30.0, near, rng.uniform(-60, 60), round(rng.uniform(0, 60), 1), bits))
    return value if math.isfinite(value) and value else 0.0


def unknown(rng):
    """A field no schema here defines. Decoders must skip it."""
    tag = rng.randint(100, 5000)
    return rng.choice((int_field(tag, rng.getrandbits(60)), text_field(tag, 'later version'),
                       varint(tag << 3 | 1) + bytes(8), varint(tag << 3 | 5) + bytes(4)))


def arrange(rng, last, earlier=()):
    """Order fields freely. An earlier copy of a single field must lose to the last one."""
    parts = [*last, *(unknown(rng) for _ in range(rng.choice((0, 0, 1, 2))))]
    rng.shuffle(parts)
    return b''.join((*earlier, *parts))


def omit_defaults(rng, fields):
    """Leave out about half of the fields holding a default value. Absent and default must read the same."""
    return [f for f in fields if f[1:].strip(b'\0') or rng.random() < 0.5]


def b64(raw):
    return base64.b64encode(raw).decode()


def telemetry_case(rng):
    vehicle, sent, decoded_vehicle, decoded = text(rng), speed(rng), text(rng), float32(speed(rng))
    fields = [text_field(1, decoded_vehicle), float_field(2, decoded)]
    earlier = [text_field(1, 'old'), float_field(2, 99.0)] if rng.random() < 0.2 else []
    fields = fields if earlier else omit_defaults(rng, fields)
    built = (text_field(1, vehicle) if vehicle else b'') + (float_field(2, sent) if float32(sent) else b'')
    return (dict(vehicle_id=vehicle, speed=sent, payload=b64(arrange(rng, fields, earlier))),
            dict(fields=dict(vehicle_id=decoded_vehicle, speed_mps=decoded), speeding=decoded > 30, constructed_payload=b64(built)))


def inventory_case(rng):
    sku, warehouse, zone = text(rng), text(rng), text(rng)
    quantity, state = number(rng), rng.choice((0, 0, 1, 1, 2, 19, -1, INT32[1]))
    labels = [text(rng, 12) for _ in range(rng.choice((0, 1, 2, 5)))]
    single = [text_field(1, sku), int_field(2, quantity, rng.choice((0, 0, 3))), int_field(3, state), text_field(7, warehouse), text_field(8, zone)]
    earlier = [text_field(1, 'old'), int_field(2, 5), int_field(3, 1)] if rng.random() < 0.2 else []
    single = single if earlier else omit_defaults(rng, single)
    # Repeated fields keep their order, so insert the labels as one block.
    payload = arrange(rng, [*single, b''.join(text_field(4, label) for label in labels)], earlier)
    sent = dict(sku=text(rng), quantity=str(number(rng)), payload=b64(payload))
    fields = dict(sku=sku, quantity=str(quantity))
    if rng.random() < 0.7:
        sent['display_labels'] = [text(rng, 12) for _ in range(rng.choice((0, 1, 3)))]
        fields['display_labels'] = labels
    if rng.random() < 0.7:
        sent.update(include_route=True, warehouse=text(rng), drop_zone=text(rng))
        fields.update(warehouse=warehouse, drop_zone=zone)
    if rng.random() < 0.7:
        sent['include_state'] = True
        fields['state_label'] = {0: 'UNSPECIFIED', 1: 'QUARANTINED'}.get(state, 'UNKNOWN')
    built = ((text_field(1, sent['sku']) if sent['sku'] else b'') + (int_field(2, int(sent['quantity'])) if int(sent['quantity']) else b'')
             + b''.join(text_field(4, label) for label in sent.get('display_labels', []))
             + b''.join(text_field(n, sent[key]) for n, key in ((7, 'warehouse'), (8, 'drop_zone')) if sent.get(key)))
    return sent, dict(fields=fields, in_stock=quantity > 0 and state == 0, constructed_payload=b64(built))


def entity_case(rng):
    entity, name = text(rng), text(rng)
    earlier = [text_field(1, 'old'), text_field(2, 'old')] if rng.random() < 0.2 else []
    fields = [text_field(1, entity), text_field(2, name)]
    return arrange(rng, fields if earlier else omit_defaults(rng, fields), earlier), dict(entity_id=entity, name=name)


def command(runtime, *arguments):
    python = ROOT / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    return {'python': [str(python), 'runtimes/python/main.py'],
            'typescript': ['node', 'runtimes/typescript/dist/runtimes/typescript/main.js'],
            'csharp': ['dotnet', 'runtimes/csharp/bin/Release/net8.0/CsharpApp.dll']}[runtime] + list(arguments)


def ask(runtime, flag, requests, root=ROOT):
    """Run one runtime on a batch. Returns its answers, or raises with its error text."""
    process = subprocess.run(command(runtime, flag), cwd=root, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'), input=json.dumps(requests).encode(), capture_output=True, timeout=120)
    if process.returncode:
        raise RuntimeError((process.stderr.decode('utf8', 'replace').strip() or f'exit {process.returncode}')[-1500:])
    return json.loads(process.stdout.decode('utf8'))


def same(got, want):
    """Equal in value and in JSON type, so true never passes for 1."""
    if isinstance(want, dict):
        return isinstance(got, dict) and got.keys() == want.keys() and all(same(got[k], want[k]) for k in want)
    if isinstance(want, list):
        return isinstance(got, list) and len(got) == len(want) and all(map(same, got, want))
    if isinstance(want, Exact):
        return type(got) in (int, float) and got == want
    if isinstance(want, float):
        # C# prints the shortest text for a 32-bit float (54.4) and the others print all its digits.
        try:
            return type(got) in (int, float) and float32(got) == want
        except OverflowError:
            return False
    return type(got) is type(want) and got == want


def check_batch(kind, make, count, seed):
    rng = random.Random(f'{seed}:{kind}')
    cases = [make(rng) for _ in range(count)]
    with ThreadPoolExecutor(3) as pool:
        futures = {runtime: pool.submit(ask, runtime, '--' + kind, [sent for sent, _ in cases]) for runtime in RUNTIMES}
    failures = []
    for runtime, future in futures.items():
        try:
            answers = future.result()
        except (RuntimeError, ValueError, subprocess.SubprocessError) as error:
            failures.append(dict(runtime=runtime, error=str(error)))
            continue
        if len(answers) != count:
            failures.append(dict(runtime=runtime, error=f'{len(answers)} answers for {count} messages'))
            continue
        failures += [dict(runtime=runtime, index=i, sent=sent, expected=want, got=got)
                     for i, ((sent, want), got) in enumerate(zip(cases, answers)) if not same(got, want)]
    return dict(kind=kind, messages=count, checks=count * 3, failures=failures)


TELEMETRY = dict(vehicle_id='', speed=0.0, payload='')
INVENTORY = dict(sku='', quantity='0', payload='')
# Inputs where the runtimes disagree today: name, flag, request, each runtime's current outcome.
# An outcome is the decoded fields and the rule's result, then the bytes sent when they are the point, or 'rejected'.
# A change here is not always bad, but someone should look at it and update this table.
KNOWN = (
    ('int32 number stored in 7 bytes, as an int64 sender would for 2^42+5', '--inventory',
     dict(INVENTORY, payload=b64(int_field(2, (1 << 42) + 5) + text_field(1, 'tank'))),
     ({'sku': 'tank', 'quantity': '5', 'in_stock': True}, 'rejected', {'sku': 'tank', 'quantity': '5', 'in_stock': True})),
    ('a quarantined item with a quantity in 8 bytes, fields in the usual order', '--inventory',
     dict(INVENTORY, include_state=True, payload=b64(text_field(1, 'tank') + int_field(2, (1 << 49) + 67) + int_field(3, 1)
                                                     + text_field(4, 'x') + text_field(7, 'zone B'))),
     ({'sku': 'tank', 'quantity': '67', 'state_label': 'QUARANTINED', 'in_stock': False},
      {'sku': 'tank', 'quantity': '67', 'state_label': 'UNSPECIFIED', 'in_stock': True},
      {'sku': 'tank', 'quantity': '67', 'state_label': 'QUARANTINED', 'in_stock': False})),
    ('int32 number stored in 9 bytes, for 2^62+5', '--inventory',
     dict(INVENTORY, payload=b64(int_field(2, (1 << 62) + 5) + text_field(1, 'tank') + text_field(7, 'north'))),
     ({'sku': 'tank', 'quantity': '5', 'in_stock': True}, {'sku': '', 'quantity': '5', 'in_stock': True}, {'sku': 'tank', 'quantity': '5', 'in_stock': True})),
    ('text that is not valid UTF-8', '--telemetry', dict(TELEMETRY, payload=b64(b'\x0a\x02\xff\xfe')),
     ('rejected', {'vehicle_id': '\ufffd', 'speed_mps': 0, 'speeding': False}, {'vehicle_id': '\ufffd\ufffd', 'speed_mps': 0, 'speeding': False})),
    ('field number 0, which is illegal', '--telemetry', dict(TELEMETRY, payload=b64(b'\x00\x01')),
     ('rejected', {'vehicle_id': '', 'speed_mps': 0, 'speeding': False}, 'rejected')),
    ('speed that is not a number', '--telemetry', dict(TELEMETRY, payload=b64(float_field(2, math.nan))),
     ({'vehicle_id': '', 'speed_mps': 'NaN', 'speeding': False}, {'vehicle_id': '', 'speed_mps': None, 'speeding': False}, 'rejected')),
    ('infinite speed', '--telemetry', dict(TELEMETRY, payload=b64(float_field(2, math.inf))),
     ({'vehicle_id': '', 'speed_mps': 'Infinity', 'speeding': True}, {'vehicle_id': '', 'speed_mps': None, 'speeding': True}, 'rejected')),
    ('sending a speed of minus zero', '--telemetry', dict(TELEMETRY, speed=-0.0),
     (b64(float_field(2, -0.0)), '', '')),
    ('sending a speed too small for 32 bits', '--telemetry', dict(TELEMETRY, speed=1e-60),
     ('', b64(float_field(2, 0.0)), '')),
)


def outcome(runtime, flag, request, sending):
    try:
        answer = ask(runtime, flag, [request])[0]
    except RuntimeError:
        return 'rejected'
    if sending:
        return answer['constructed_payload']
    if answer['constructed_payload']:
        return 'sent bytes for an empty request'
    fields = {**answer['fields'], **{key: answer[key] for key in ('speeding', 'in_stock') if key in answer}}
    # NaN never equals itself, so compare the name Python's JSON reader gives it.
    return {key: json.dumps(value) if isinstance(value, float) and not math.isfinite(value) else value
            for key, value in fields.items()}


def check_known():
    def one(item):
        (name, flag, request, wanted), position = item
        return outcome(RUNTIMES[position], flag, request, name.startswith('sending'))
    items = [(case, position) for case in KNOWN for position in range(3)]
    with ThreadPoolExecutor(4) as pool:
        seen = list(pool.map(one, items))
    failures = [dict(runtime=RUNTIMES[position], index=case[0], sent=case[2]['payload'], expected=case[3][position], got=got)
                for (case, position), got in zip(items, seen) if got != case[3][position]]
    return dict(kind='known differences', messages=len(KNOWN), checks=len(items), failures=failures)


def free_ports(count):
    held = [socket.socket() for _ in range(count)]
    for item in held:
        item.bind(('127.0.0.1', 0))
    ports = [item.getsockname()[1] for item in held]
    for item in held:
        item.close()
    return ports


def check_relay(count, seed):
    """Post entities to Python, which relays to TypeScript, then C#. Uses its own free ports."""
    rng = random.Random(f'{seed}:entity')
    ports = dict(zip(RUNTIMES, free_ports(3)))
    environment = dict(os.environ, HOST='127.0.0.1', TYPESCRIPT_RELAY_URL=f"http://127.0.0.1:{ports['typescript']}/relay",
                       CSHARP_RELAY_URL=f"http://127.0.0.1:{ports['csharp']}/relay", ASPNETCORE_URLS=f"http://127.0.0.1:{ports['csharp']}")
    environment['Logging__LogLevel__Default'] = 'Warning'
    failures, servers = [], []
    try:
        for runtime in RUNTIMES:
            servers.append(subprocess.Popen(command(runtime, '--serve'), cwd=ROOT, env=dict(environment, PORT=str(ports[runtime])),
                                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        for runtime, port in ports.items():
            deadline = time.monotonic() + 30
            while True:
                try:
                    urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=1).close()
                    break
                except OSError:
                    if time.monotonic() > deadline:
                        raise RuntimeError(f'{runtime} did not start')
                    time.sleep(0.1)
        for index in range(count):
            raw, want = entity_case(rng)
            built = b''.join(text_field(n, want[key]) for n, key in ((1, 'entity_id'), (2, 'name')) if want[key])
            try:
                with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{ports['python']}/relay", data=raw), timeout=10) as response:
                    observations = json.loads(response.headers['X-Schema-Sentinel-Observations'])
                    trace = json.loads(response.headers['X-Service-Trace'])
                    body = response.read()
            except (OSError, ValueError) as error:
                failures.append(dict(runtime='relay', index=index, sent=b64(raw), expected=want, error=str(error)))
                continue
            chain = [dict(runtime=runtime, fields=want) for runtime in RUNTIMES]
            if not same(observations, chain) or trace != list(RUNTIMES):
                failures.append(dict(runtime='relay', index=index, sent=b64(raw), expected=chain, got=dict(observations=observations, trace=trace)))
            # TypeScript drops unknown fields, so exactly the known ones come back.
            if body != built:
                failures.append(dict(runtime='relay', index=index, sent=b64(raw), expected=b64(built), got=b64(body)))
    finally:
        for server in servers:
            server.terminate()
        for server in servers:
            server.wait(timeout=10)
    return dict(kind='entity relay', messages=count, checks=count * 4, failures=failures)


def describe(failure):
    where = f"{failure['runtime']}, message {failure.get('index', '-')}"
    if 'error' in failure:
        return f"{where}: {failure['error'].splitlines()[-1]}"
    return f"{where}: expected {json.dumps(failure['expected'])[:300]}\n      got {json.dumps(failure['got'])[:300]}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--count', type=int, default=2000, help='telemetry and inventory messages of each kind')
    parser.add_argument('--relay-count', type=int, default=300, help='entity messages through the HTTP relay')
    parser.add_argument('--seed', type=int, help='repeat an earlier run')
    parser.add_argument('--output', type=Path, help='write the full result as JSON')
    args = parser.parse_args()
    seed = args.seed if args.seed is not None else random.SystemRandom().randrange(1 << 32)
    print(f'Seed {seed}', flush=True)
    results = [check_batch('telemetry', telemetry_case, args.count, seed), check_batch('inventory', inventory_case, args.count, seed),
               check_relay(args.relay_count, seed), check_known()]
    for result in results:
        failures = result['failures']
        print(f"{'FAIL' if failures else 'PASS'} {result['kind']}: {result['messages']} messages, {result['checks']} checks, {len(failures)} problems")
        for failure in sorted(failures, key=lambda f: len(json.dumps(f.get('sent', ''))))[:3]:  # shortest message first
            print('    ' + describe(failure))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(dict(seed=seed, results=results), indent=2) + '\n')
    return int(any(result['failures'] for result in results))


if __name__ == '__main__':
    raise SystemExit(main())
