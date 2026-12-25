"""What each migration's messages mean, how each version writes them, and how each should read them.

Bytes and expected answers are written by hand. No generated binding is imported.
`old` or `new` is None when that version cannot send the meaning at all. A reader's expected
answer is a dict, or LOST when that version has no way to show the meaning. Reads(..., drops=...)
marks an answer that is what the migration intends but leaves something out.
"""
import base64
from dataclasses import dataclass
import struct

from random_inputs.check import Exact, float32, float_field, int_field, text_field, varint

LOST = 'cannot be shown'
BIG = ((1 << 31), (1 << 42) + 5, (1 << 62) + 5, -(1 << 31) - 1)


@dataclass
class Message:
    name: str
    old: bytes | None
    new: bytes | None
    old_reads: object
    new_reads: object
    send: dict | None = None  # Request that makes a real service build these bytes; None if it has no way to.


@dataclass
class Reads:
    answer: dict
    drops: str


def stock(sku, quantity=b'', state=0, labels=(), after=b''):
    return (text_field(1, sku) + quantity + (int_field(3, state) if state else b'')
            + b''.join(text_field(4, label) for label in labels) + after)


def count(value):
    return int_field(2, value) if value else b''


def item(sku, quantity, in_stock, **fields):
    return dict(fields=dict(sku=sku, quantity=quantity, **fields), in_stock=in_stock)


def labels():
    for name, sent in (('no label', []), ('one label', ['fragile']), ('two labels', ['fragile', 'cold'])):
        last = sent[-1] if sent else ''
        lossless = item('A', '1', True, display_labels=last)
        yield Message(name, stock('A', count(1), labels=sent), stock('A', count(1), labels=sent) if len(sent) < 2 else None,
                      item('A', '1', True, display_labels=sent),
                      lossless if len(sent) < 2 else Reads(lossless, 'every label except the last'),
                      dict(sku='A', quantity='1', display_labels=sent))


def packed_bins():
    for values in ([], [7], [1, 2, 300], [-1, 0]):
        packed = b''.join(varint(v & ((1 << 64) - 1)) for v in values)
        answer = item('A', '1', True, bin_counts=values)
        yield Message(f'bins {values}', stock('A', count(1)) + b''.join(int_field(6, v) for v in values),
                      stock('A', count(1)) + (varint(6 << 3 | 2) + varint(len(packed)) + packed if values else b''),
                      answer, answer, dict(sku='A', quantity='1', bin_counts=values))


def presence():
    for value in (0, 5, -1):
        answer = item('A', str(value), value > 0)
        yield Message(f'quantity {value}', stock('A', count(value)), stock('A', int_field(2, value)), answer, answer,
                      dict(sku='A', quantity=str(value)))
    yield Message('quantity unknown', None, stock('A'), LOST, item('A', None, False), dict(sku='A', quantity=None))


def reservation():
    for held in (0, 3, 5, 6):
        # The answer never shows the hold itself, only whether anything is left.
        answer = item('A', '5', held < 5)
        yield Message(f'5 in stock, {held} reserved', stock('A', count(5)) if not held else None,
                      stock('A', count(5)) + (int_field(5, held) if held else b''), answer, answer,
                      dict(sku='A', quantity='5', reserved_quantity=held))


def routing():
    for warehouse, zone in (('', ''), ('north', ''), ('', 'dock-7')):
        raw = stock('A', count(1), after=(text_field(7, warehouse) if warehouse else b'') + (text_field(8, zone) if zone else b''))
        answer = item('A', '1', True, warehouse=warehouse, drop_zone=zone)
        yield Message(f'warehouse {warehouse!r}, drop zone {zone!r}', raw, raw, answer, answer,
                      dict(sku='A', quantity='1', warehouse=warehouse, drop_zone=zone))
    yield Message('both destinations', stock('A', count(1), after=text_field(7, 'north') + text_field(8, 'dock-7')), None,
                  item('A', '1', True, warehouse='north', drop_zone='dock-7'),
                  Reads(item('A', '1', True, warehouse='', drop_zone='dock-7'), 'the warehouse when a drop zone is also set'),
                  dict(sku='A', quantity='1', warehouse='north', drop_zone='dock-7'))


def state_rename():
    for state, old, new in ((0, 'UNSPECIFIED', 'UNSPECIFIED'), (1, 'QUARANTINED', 'ON_HOLD')):
        raw = stock('A', count(1), state)
        yield Message(f'state {old}', raw, raw, item('A', '1', not state, state_label=old), item('A', '1', not state, state_label=new),
                      None if state else dict(sku='A', quantity='1'))


def state_retirement():
    raw = stock('A', count(1))
    answer = item('A', '1', True, state_label='UNSPECIFIED')
    yield Message('no state', raw, raw, answer, answer, dict(sku='A', quantity='1'))
    yield Message('quarantined', stock('A', count(1), 1), None, item('A', '1', False, state_label='QUARANTINED'),
                  Reads(item('A', '1', False, state_label='UNKNOWN'), 'the word QUARANTINED; the item still counts as unavailable'))


def stock_release():
    for state, name, available in ((0, 'no state', True), (1, 'quarantined', False)):
        raw = stock('A', count(1), state)
        yield Message(name, raw, raw, item('A', '1', available), item('A', '1', available),
                      None if state else dict(sku='A', quantity='1'))
    yield Message('released', None, stock('A', count(1), 2), item('A', '1', True), item('A', '1', True))


def width():
    for value in (0, 1, -1, (1 << 31) - 1, -(1 << 31), *BIG):
        fits = -(1 << 31) <= value < 1 << 31
        raw, answer = stock('A', count(value)), item('A', str(value), value > 0)
        yield Message(f'quantity {value}', raw if fits else None, raw, answer if fits else LOST, answer, dict(sku='A', quantity=str(value)))


def zigzag():
    for value in (0, 1, -1, 42, (1 << 31) - 1):
        answer = item('A', str(value), value > 0)
        encoded = (value << 1) ^ (value >> 31)
        yield Message(f'quantity {value}', stock('A', count(value)), stock('A', count(encoded)), answer, answer, dict(sku='A', quantity=str(value)))


def telemetry(old_key='speed_mps', new_key='speed_mps', encode=lambda v: float_field(2, v) if v else b'', shown=float,
              speeds=(0.0, 12.5, 30.0, 30.5)):
    for value in speeds:
        name = text_field(1, 'truck')
        yield Message(f'{value} m/s', name + (float_field(2, value) if value else b''), name + encode(value),
                      dict(fields={'vehicle_id': 'truck', old_key: value}, speeding=value > 30),
                      dict(fields={'vehicle_id': 'truck', new_key: shown(value)}, speeding=value > 30),
                      dict(vehicle_id='truck', speed=value))


def double(value):
    return varint(2 << 3 | 1) + struct.pack('<d', value) if value else b''


def entity(key='name', keep=True, version='v1'):
    """Entity goes through Pub/Sub. The services have no way to be asked to send a chosen one."""
    for identity, name in (('pump-1', 'Pump'), ('箱-🚀', 'Café'), ('', '')):
        raw = text_field(1, identity) if identity else b''
        named = raw + (text_field(2, name) if name else b'')
        if version == 'v2':
            yield Message(f'id {identity!r}', raw, raw, dict(entity_id=identity), dict(entity_id=identity))
        elif keep:
            yield Message(f'id {identity!r}', named, named, dict(entity_id=identity, name=name), {'entity_id': identity, key: name})
        else:
            yield Message(f'id {identity!r}', named, None, dict(entity_id=identity, name=name),
                          Reads(dict(entity_id=identity), 'the name') if name else dict(entity_id=identity))
            yield Message(f'id {identity!r} without a name', None, raw,
                          Reads(dict(entity_id=identity, name=''), 'the name, which reads as empty'), dict(entity_id=identity))


INVENTORY, TELEMETRY = '--inventory', '--telemetry'
CASES = {
    'pubsub-rename': ('v1', lambda: entity('display_name')),
    'pubsub-removal': ('v1', lambda: entity(keep=False)),
    'pubsub-utf8': ('v2', lambda: entity(version='v2')),
    'telemetry-rename': (TELEMETRY, lambda: telemetry(new_key='ground_speed_mps')),
    'telemetry-message-rename': (TELEMETRY, telemetry),
    'telemetry-json-key': (TELEMETRY, lambda: telemetry(new_key='groundSpeed')),
    'telemetry-precision': (TELEMETRY, lambda: telemetry(encode=double, shown=Exact)),
    'telemetry-units': (TELEMETRY, lambda: telemetry(new_key='speed_kph', encode=lambda v: float_field(2, v * 3.6) if v else b'',
                                                     shown=lambda v: float32(v * 3.6))),
    # 30.5 is left out: whole numbers cannot show it, in any rollout.
    'telemetry-quantized': (TELEMETRY, lambda: telemetry(encode=count_speed, shown=int, speeds=(0.0, 12.0, 30.0, 31.0))),
    'telemetry-tag-move': (TELEMETRY, lambda: telemetry(encode=lambda v: float_field(7, v) if v else b'')),
    'inventory-width': (INVENTORY, width),
    'inventory-zigzag': (INVENTORY, zigzag),
    'inventory-stock-release': (INVENTORY, stock_release),
    'inventory-presence': (INVENTORY, presence),
    'inventory-labels': (INVENTORY, labels),
    'inventory-reservation': (INVENTORY, reservation),
    'inventory-state-rename': (INVENTORY, state_rename),
    'inventory-packed-bins': (INVENTORY, packed_bins),
    'inventory-routing-oneof': (INVENTORY, routing),
    'inventory-state-retirement': (INVENTORY, state_retirement),
}


def count_speed(value):
    return count(int(value))


def request(case, payload, send=None):
    """A request that decodes payload and, when asked, builds the given message."""
    base = dict(payload=base64.b64encode(payload).decode())
    if CASES[case][0] == TELEMETRY:
        return base | (send or dict(vehicle_id='', speed=0.0))
    base |= send or dict(sku='', quantity='0')
    if case == 'inventory-labels':
        base.setdefault('display_labels', [])
    if case == 'inventory-packed-bins':
        base.setdefault('bin_counts', [])
    if case == 'inventory-routing-oneof':
        base['include_route'] = True
    if case in ('inventory-state-rename', 'inventory-state-retirement'):
        base['include_state'] = True
    return base
