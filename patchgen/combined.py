"""One patch for a schema edit with several independent changes; no model or answer.

Each change produces edits against the ORIGINAL source. The edits are merged only
when they do not overlap. Every use of a changed field needs a known role, so an
unfamiliar code shape stops the draft instead of being guessed.
"""
import re
from tree_sitter import Language, Parser
from patchgen.binding_analysis import analyze_bindings
from patchgen.detector import MULTIPLE, detect
from patchgen.generator import ContractError, save, unified_diff, validate_output
from patchgen.locator import FACTORIES, literal_string, names, scan, walk
from patchgen.source_spellings import csharp_field_spellings, identifier_value
from patchgen.type_precision import transform as widen
from patchgen.typescript_bindings import runtime_field_name

WIDENING = dict(message='simulation.telemetry.VehicleTelemetry', old_name='speed_mps', new_name='speed_mps',
                old_type=2, new_type=1)


def spellings(name, message):
    """Generated member names under the same naming policies that the locator uses."""
    result = dict(python=name, typescript=runtime_field_name(name), csharp=min(csharp_field_spellings(name, message, False), key=len))
    if None in result.values():
        raise ContractError('unsupported descriptor naming convention')
    return result


class Source:
    """One parsed file, for one change. `entity`, `request` and `fields` are the adopted local names."""
    def __init__(self, file, event, schema_path):
        self.language, self.event = file['language'], event
        self.raw = file['source_context'].encode()
        self.message = event['message'].split('.')[-1]
        self.csharp_type = '.'.join(part[:1].upper() + part[1:] for part in event['message'].split('.'))
        tree = Parser(Language(FACTORIES[self.language]())).parse(self.raw)
        if tree.root_node.has_error:
            raise ContractError('combined source parse error')
        self.nodes = list(walk(tree.root_node))
        references, _ = analyze_bindings(file['source_context'], self.language, event, schema_path, file['path'])
        self.proved = {(ref['line'], ref['column']) for ref in references}
        self.csharp_scope = self.decoded_scope() if self.language == 'csharp' else None
        self.one_request = self.language == 'python' or self.single_request()

    def text(self, node):
        return self.raw[node.start_byte:node.end_byte].decode() if node else ''

    def child(self, node, *fields):
        return next((self.text(found) for found in map(node.child_by_field_name, fields) if found), '')

    def position(self, node):
        start = self.raw.rfind(b'\n', 0, node.start_byte) + 1
        return node.start_point.row + 1, len(self.raw[start:node.start_byte].decode()) + 1

    def decoded_scope(self):
        """C# has no import evidence, so `entity` must have one meaning: a decoded message in one block."""
        uses = [node for node in self.nodes if node.type == 'identifier' and identifier_value(self.text(node), 'csharp') == 'entity']
        owners = [node.parent for node in uses if node.parent.type == 'variable_declarator' and node.parent.child_by_field_name('name') == node]
        reads = [node for node in uses if node.parent.type == 'member_access_expression' and node.parent.child_by_field_name('expression') == node]
        if len(owners) != 1 or len(owners) + len(reads) != len(uses):
            return None
        block = self.ancestor(owners[0], 'block')
        value = owners[0].named_children[-1]
        decoder = self.text(value.child_by_field_name('function')) if value.type == 'invocation_expression' else ''
        inside = block and all(block.start_byte <= node.start_byte < block.end_byte for node in uses)
        return block if inside and decoder == self.csharp_type + '.Parser.ParseFrom' else None

    def single_request(self):
        """`request` may be introduced once, as a parameter. Python reads it by key, which messages do not allow."""
        introduced = [node.parent.type for node in self.nodes
                      if node.type in ('identifier', 'implicit_parameter', 'shorthand_property_identifier_pattern') and self.text(node) == 'request'
                      and node.parent.type not in ('member_expression', 'member_access_expression')]
        return len(introduced) == 1 and introduced[0] in ('arrow_function', 'lambda_expression', 'parameter', 'required_parameter')

    def ancestor(self, node, *types):
        while node and node.type not in types:
            node = node.parent
        return node

    def is_field(self, node):
        """A generated member that is proved to belong to the changed message."""
        if self.language != 'csharp':
            return self.position(node) in self.proved
        parent = node.parent
        if parent.type == 'member_access_expression':
            return self.csharp_scope is not None and self.child(parent, 'expression') == 'entity'
        created = parent.parent.parent
        return created.type == 'object_creation_expression' and self.child(created, 'type') == self.csharp_type

    def observes(self, entry, value):
        """A direct entry of the `fields` dictionary whose value is the changed field itself."""
        owner = self.ancestor(entry, 'assignment', 'variable_declarator')
        depth = 3 if self.language == 'csharp' else 2  # entry -> dictionary (-> creation) -> assignment
        above = entry
        for _ in range(depth):
            above = above.parent
        member = value and (value.child_by_field_name('attribute') or value.child_by_field_name('property') or value.child_by_field_name('name'))
        return bool(owner and above == owner and self.child(owner, 'left', 'name') == 'fields'
                    and member and self.text(member) in names(self.event['old_name']) and self.is_field(member))

    def role(self, node):
        """constructed, read, observed, request, or None when unknown."""
        parent = node.parent
        if self.language == 'python':
            if parent.type == 'attribute' and parent.child_by_field_name('attribute') == node:
                return 'read' if self.is_field(node) else None
            if parent.type == 'subscript' and self.child(parent, 'value') == 'request':
                return 'request'
            if parent.type == 'keyword_argument' and parent.child_by_field_name('name') == node:
                return 'constructed' if self.is_field(node) else None
            if parent.type == 'pair' and parent.child_by_field_name('key') == node:
                return 'observed' if self.observes(parent, parent.child_by_field_name('value')) else None
        elif self.language == 'typescript':
            if parent.type == 'member_expression' and parent.child_by_field_name('property') == node:
                return 'read' if self.is_field(node) else 'request' if self.one_request and self.child(parent, 'object') == 'request' else None
            if parent.type == 'property_signature':
                owner = self.ancestor(parent, 'interface_declaration')
                return 'request' if owner and self.child(owner, 'name') == 'Request' else None
            if parent.type == 'pair' and parent.child_by_field_name('key') == node:
                return ('constructed' if self.is_field(node)
                        else 'observed' if self.observes(parent, parent.child_by_field_name('value')) else None)
        elif self.language == 'csharp':
            if parent.type == 'member_access_expression' and parent.child_by_field_name('name') == node:
                return 'read' if self.is_field(node) else 'request' if self.one_request and self.child(parent, 'expression') == 'request' else None
            record = self.ancestor(parent, 'record_declaration')
            if record:
                return 'request' if self.child(record, 'name').endswith('Request') else None
            if parent.type == 'assignment_expression' and parent.child_by_field_name('left') == node:
                return 'constructed' if self.is_field(node) else None
            entry = self.ancestor(parent, 'assignment_expression')
            if parent.type == 'argument' and entry and entry.child_by_field_name('left') == parent.parent:
                return 'observed' if self.observes(entry, entry.child_by_field_name('right')) else None
        return None

    def uses(self):
        """Every spelling of the old name, including escaped ones the recipe cannot rewrite."""
        old = self.event['old_name']
        members = names(old) | (csharp_field_spellings(old, self.event['message'], True) if self.language == 'csharp' else set())
        keys = members | {old, (self.event.get('old_field') or {}).get('json_name')}
        for node in self.nodes:
            value = self.text(node)
            if node.type in ('identifier', 'property_identifier') and identifier_value(value, self.language) in members:
                yield node, value, value in names(old)
            elif literal_string(node, self.raw, self.language) in keys:
                yield node, value, value in (f"'{old}'", f'"{old}"')

    def leftover(self, handled):
        """First line where the old name appears in code or text that was not classified. Comments are ignored."""
        old = self.event['old_name']
        word = re.compile(r'(?<!\w)(' + '|'.join(sorted(map(re.escape, names(old)))) + r')(?!\w)')
        for node in self.nodes:
            if node.child_count or 'comment' in node.type or not word.search(self.text(node)):
                continue
            if not any(start <= node.start_byte and node.end_byte <= end for start, end in handled):
                return node.start_point.row + 1
        return None


def candidate_lines(file, event):
    found, warnings, failed = scan(file['source_context'], file['language'], event['old_name'], event=event)
    if warnings or failed:
        raise ContractError('combined source scan requires review')
    lines = {position['start_line'] for position in found}
    located = {line for position in file['positions'] for line in range(position['start_line'], position['end_line'] + 1)}
    if not lines <= located:
        raise ContractError('combined change has uses that were not located')
    return lines


def rename(file, event, behavior, schema_path):
    old, new = event['old_name'], event['new_name']
    after_names = spellings(new, event['message'])
    lines, edits = candidate_lines(file, event), []
    source = Source(file, event, schema_path)
    for node, value, plain in source.uses():
        line, _ = source.position(node)
        role = source.role(node) if plain else None
        if role is None or line not in lines:
            raise ContractError(f'unknown use of {old} at {file["path"]}:{line}')
        # Both external names are policy choices, so the request must state them.
        if role == 'observed' and f'Observation key {old} becomes {new}.' not in behavior:
            raise ContractError(f'intended behavior must state the new observation key for {old}')
        if role == 'request' and f'Request key {old} stays.' not in behavior:
            raise ContractError(f'intended behavior must state that the request key {old} stays')
        if role == 'observed':
            after = value.replace(old, new)
        else:
            after = None if role == 'request' else after_names[source.language]
        edits.append(dict(change=old, line=line, role=role, start_byte=node.start_byte, end_byte=node.end_byte,
                          before=value, after=after))
    missed = source.leftover([(edit['start_byte'], edit['end_byte']) for edit in edits])
    if missed:
        raise ContractError(f'unknown use of {old} at {file["path"]}:{missed}')
    if {edit['line'] for edit in edits} != lines:
        raise ContractError(f'unresolved uses of {old} in {file["path"]}')
    return [edit for edit in edits if edit['after'] is not None], [edit for edit in edits if edit['after'] is None]


def change_type(file, event, behavior, schema_path):
    if any(event.get(key) != value for key, value in WIDENING.items()):
        raise ContractError('combined type change supports only VehicleTelemetry.speed_mps float to double')
    if 'Preserve meters per second and strict >30' not in behavior:
        raise ContractError('type change requires explicit units and threshold preservation')
    lines = candidate_lines(file, event)
    if not lines:
        return [], []
    _, evidence = widen(dict(file, positions=[dict(start_line=line, end_line=line) for line in sorted(lines)]))
    raw = file['source_context'].encode()
    return [dict(edit, change=event['old_name'], role='type', line=raw[:edit['start_byte']].count(b'\n') + 1)
            for edit in evidence['edits']], []


RECIPES = {'field_renamed': rename, 'field_type_changed': change_type}


def merge(source, edits):
    """Apply edits to the original bytes; overlapping changes need a person."""
    ordered = sorted(edits, key=lambda edit: (edit['start_byte'], edit['end_byte']))
    if any(left['end_byte'] > right['start_byte'] for left, right in zip(ordered, ordered[1:])):
        raise ContractError('combined changes overlap in the source')
    raw = source.encode()
    for edit in reversed(ordered):
        if raw[edit['start_byte']:edit['end_byte']].decode() != edit['before']:
            raise ContractError('combined edit does not match the original source')
        raw = raw[:edit['start_byte']] + edit['after'].encode() + raw[edit['end_byte']:]
    return raw.decode()


def propose(case, output):
    change, behavior = case['change'], case['intended_behavior']
    detected = detect(change['old_schema'], change['new_schema'], change['schema_path'], case['source_revision'],
                      change['id'], behavior)
    if detected['status'] != 'complete' or not detected['change']['category'] == change['category'] == MULTIPLE:
        raise ContractError('combined recipe requires several supported independent changes')
    unsupported = sorted({event['category'] for event in detected['events']} - RECIPES.keys())
    if unsupported:
        raise ContractError('no combined recipe for: ' + ', '.join(unsupported))
    diff = unified_diff(change['schema_path'], change['old_schema'], change['new_schema'])
    decisions = []
    for file in case['affected_files']:
        edits, kept = [], []
        for event in detected['events']:
            found, unchanged = RECIPES[event['category']](file, event, behavior, change['schema_path'])
            edits += found
            kept += unchanged
        edited = {edit['line'] for edit in edits}
        if any(position.get('required_reference') and not edited & set(range(position['start_line'], position['end_line'] + 1))
               for position in file['positions']):
            raise ContractError('a required reference would stay unchanged in ' + file['path'])
        updated = merge(file['source_context'], edits)
        if updated != file['source_context']:
            diff += unified_diff(file['path'], file['source_context'], updated)
        decisions.append(dict(path=file['path'], edits=edits, request_names_kept=kept))
    save(output / 'assembly.json', dict(strategy='deterministic_combined', model_requests=0, automatic_repairs=0,
                                       changes=[event['category'] + ': ' + event['old_name'] for event in detected['events']],
                                       decisions=decisions))
    return validate_output(dict(contract_version='1.0', outcome='patch', diff=diff,
        rationale='Combined patch for ' + str(len(detected['events'])) + ' independent field changes; validation and human review required.',
        confidence=0, assumptions=['The names entity, request and fields keep the roles they have in the adopted runtime code.',
                                   'All changes ship together. Mixed versions are outside this patch.',
                                   'Confidence is unestimated; zero is a placeholder. Human review required.']))
