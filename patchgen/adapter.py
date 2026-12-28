"""Versioned detector/locator boundary; never parses diagnostic prose as semantics."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from patchgen.binding_analysis import analyze_bindings, reference_requires_edit
from patchgen.runtime_inventory import LANGUAGES, inventory, blocking_entries
from patchgen.generator import ContractError, command, require, safe_path, validate_input, verify_source, save

CATEGORIES={'field_removed','field_renamed','field_type_changed','enum_value_added','multiple_changes'}


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def producer_version(record, family):
    producer = record.get('producer')
    match = re.fullmatch(re.escape(family) + r'/(\d+)\.(\d+)', producer) if isinstance(producer, str) else None
    return tuple(map(int, match.groups())) if match else None


def scan_manifest(repo, revision, locator):
    """Check an explicit scan inventory against the exact supported runtime tree."""
    version = producer_version(locator, 'independent-tree-sitter-locator')
    manifest = locator.get('scan_manifest_version')
    # These are consistency checks on self-described capabilities, not producer
    # authentication. Genuine supplied legacy fixtures have no manifest fields.
    if version and version >= (1, 4) and manifest != '1.1':
        raise ContractError('advertised locator requires scan manifest 1.1')
    if 'scan_manifest_version' not in locator:
        if version and version >= (1, 3) or 'scanned' in locator or 'runtime_inventory' in locator:
            raise ContractError('missing scan manifest version for advertised scan inventory')
        return None
    if locator['scan_manifest_version'] not in ('1.0', '1.1'):
        raise ContractError('unsupported scan manifest version')
    entries = inventory(repo, revision)
    if blocking_entries(entries):
        raise ContractError('scan manifest contains unsupported runtime inventory entries')
    if locator['scan_manifest_version'] == '1.1' and locator.get('runtime_inventory') != entries:
        raise ContractError('runtime inventory does not match pinned Git tree')
    expected = {entry['path'] for entry in entries if entry['disposition'] == 'source'}
    entries = require(locator, 'scanned', list, 'locator')
    contexts = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ContractError('invalid scan manifest entry')
        path = safe_path(require(entry, 'path', str, 'scan manifest'))
        if path not in expected or path in contexts or entry.get('language') != LANGUAGES[Path(path).suffix]:
            raise ContractError('scan manifest path/language mismatch')
        context = command(['git','show',revision+':'+path], repo)
        if entry.get('source_sha256') != digest(context):
            raise ContractError('stale scan manifest source hash')
        contexts[path] = context
    if set(contexts) != expected:
        raise ContractError('incomplete scan manifest')
    return contexts


def verify_detector_record(detector):
    """Recompute advertised live descriptor claims; legacy fixtures stay explicit.

    Uses the owning detector implementation, so this is consistency validation,
    not an independent implementation or producer authentication.
    """
    version = producer_version(detector, 'independent-descriptor-detector')
    if not version or version < (1, 1):
        return 'legacy supplied classification; descriptor claims not recomputed'
    from patchgen.detector import combinable, detect
    events = detector.get('events')
    single = isinstance(events, list) and len(events) == 1 and detector.get('structural_status') == 'single_supported_event'
    # The recomputation below rejects altered events, so this only selects the shape.
    several = (version >= (1, 3) and isinstance(events, list) and detector.get('structural_status') == 'multiple_events'
               and detector['change']['category'] == 'multiple_changes')
    if detector.get('unsupported') != [] or not (single or several):
        raise ContractError('advertised detector requires supported events and explicit structural status')
    change = detector['change']
    expected = detect(change['old_schema'], change['new_schema'], change['schema_path'],
                      detector['source_revision'], change['id'],
                      require(detector, 'intended_behavior', str, 'detector'))
    keys = ('status', 'structural_status', 'events', 'unsupported', 'old_schema_sha256',
            'new_schema_sha256', 'old_descriptor_sha256', 'new_descriptor_sha256')
    if version >= (1, 2):
        keys += ('compatibility', 'event_compatibility', 'comment_changes', 'semantic_review')
    if expected['change']['category'] != change['category'] or any(detector.get(key) != expected[key] for key in keys):
        raise ContractError('detector claims do not match schema descriptor recomputation')
    if several and not combinable(expected['events']):
        raise ContractError('the combined changes are not independent')
    return 'schema hashes, descriptor hashes and supported event recomputed; not independent analysis'


def verify_locator_candidates(locator, contexts, events, schema_path):
    version = producer_version(locator, 'independent-tree-sitter-locator')
    if not version or version < (1, 10):
        return 'legacy supplied candidates; syntax claims not recomputed'
    if not events or any(not isinstance(event.get('old_name'), str) for event in events) or not contexts:
        raise ContractError('advertised locator needs a supported field event and pinned sources')
    from patchgen.locator import scan, scan_events
    expected = {}
    for path, source in contexts.items():
        language = LANGUAGES[Path(path).suffix]
        if len(events) > 1:
            found, warnings, parse_error, _ = scan_events(source, language, events, schema_path, path)
            candidates = [{key: position[key] for key in ('start_line', 'end_line', 'reason', 'resolution')} for position in found]
        else:
            candidates, warnings, parse_error = scan(source, language, events[0]['old_name'], event=events[0])
        if parse_error or warnings:
            raise ContractError('pinned syntax scan requires review: ' + path)
        if candidates:
            expected[path] = candidates
    fields = ('start_line', 'end_line', 'reason', 'resolution')
    supplied = {file['path']: [{key: pos[key] for key in fields} for pos in file['positions']]
                for file in locator['files']}
    if supplied != expected:
        raise ContractError('locator syntax candidates do not match pinned source recomputation')
    return 'syntax candidates and scan warnings recomputed from pinned source; not independent analysis'


def adapt(repo, detector, locator):
    for name,record in [('detector',detector),('locator',locator)]:
        if require(record,'adapter_version',str,name)!='1.0':raise ContractError('unsupported '+name+' adapter_version')
        require(record,'producer',str,name)
        if record.get('status')!='complete':raise ContractError(name+': incomplete or ambiguous input; review required')
    revision=require(detector,'source_revision',str,'detector')
    if not re.fullmatch(r'[0-9a-f]{40}',revision):raise ContractError('source_revision must be exact commit')
    change=require(detector,'change',dict,'detector')
    for key in ('id','category','old_schema','new_schema','schema_path'):require(change,key,str,'change')
    safe_path(change['schema_path'])
    if change.get('category') not in CATEGORIES:raise ContractError('unknown or ambiguous change category')
    if (locator.get('source_revision')!=revision or locator.get('change_id')!=change.get('id')
            or locator.get('old_schema_sha256')!=digest(change.get('old_schema',''))):
        raise ContractError('locator revision/change/schema identity mismatch')
    detector_verification = verify_detector_record(detector)
    contexts = scan_manifest(repo, revision, locator)
    if change['category'] == 'multiple_changes' and (
            (producer_version(detector, 'independent-descriptor-detector') or (0,)) < (1, 3)
            or (producer_version(locator, 'independent-tree-sitter-locator') or (0,)) < (1, 12) or contexts is None):
        # Supplied legacy records skip recomputation, so they may describe only one change.
        raise ContractError('several changes require records that can be recomputed')
    events = detector.get('events', [])
    if (not isinstance(events, list) or any(not isinstance(event, dict) for event in events)
            or len(events) == 1 and events[0].get('category') != change['category']
            or (len(events) > 1) != (change['category'] == 'multiple_changes')):
        raise ContractError('invalid or inconsistent detector events')

    def bound_references(context, language, path):
        """(reference, must be edited) pairs for every change, in change order."""
        return [(ref, reference_requires_edit(language, event)) for event in events or [None]
                for ref in analyze_bindings(context, language, event, change['schema_path'], path)[0]]
    files=[]
    for item in require(locator,'files',list,'locator'):
        path=safe_path(require(item,'path',str,'locator.file'))
        if not path.startswith('runtimes/') or LANGUAGES.get(Path(path).suffix)!=item.get('language'):
            raise ContractError('unsupported runtime path/language')
        if contexts is not None and path not in contexts:
            raise ContractError('locator file missing from scan manifest')
        context=contexts[path] if contexts is not None else command(['git','show',revision+':'+path],repo)
        if item.get('source_sha256')!=digest(context):raise ContractError('stale locator source hash: '+path)
        positions=require(item,'positions',list,path)
        ranges=[]
        for pos in positions:
            start=pos.get('start_line');end=pos.get('end_line')
            if type(start) is not int or type(end) is not int or not 1<=start<=end<=len(context.splitlines()):raise ContractError('invalid locator range')
            if any(start<=b and end>=a for a,b in ranges):raise ContractError('duplicate or overlapping locator ranges')
            if pos.get('resolution') not in ('candidate', 'resolved'):raise ContractError('ambiguous locator site')
            ranges.append((start,end))
        output_positions = []
        try:
            bound = bound_references(context, item['language'], path)
        except SyntaxError as error:
            raise ContractError('binding source cannot be parsed') from error
        if any(must_edit and not any(a <= ref['line'] <= b for a, b in ranges) for ref, must_edit in bound):
            raise ContractError('missing required bound reference positions')
        for pos in positions:
            result = dict(start_line=pos['start_line'], end_line=pos['end_line'], reason=require(pos,'reason',str,path))
            covered = [(ref, must_edit) for ref, must_edit in bound if pos['start_line'] <= ref['line'] <= pos['end_line']]
            expected = [ref for ref, _ in covered]
            required = any(must_edit for _, must_edit in covered)
            if expected or 'required_reference' in pos or 'binding_evidence' in pos:
                if not events:
                    raise ContractError('binding evidence requires a supported detector event')
                if type(pos.get('required_reference')) is not bool or not isinstance(pos.get('binding_evidence'), list) or not pos['binding_evidence']:
                    raise ContractError('required-reference flag needs binding evidence')
                if (pos['required_reference'] is not required or
                        json.dumps(pos['binding_evidence'], sort_keys=True) != json.dumps(expected, sort_keys=True)):
                    raise ContractError('binding evidence/required flag does not match pinned source analysis')
                result.update(required_reference=required, binding_evidence=expected)
            output_positions.append(result)
        files.append(dict(path=path,language=item['language'],source_context=context,positions=output_positions))
    if contexts is not None and events:
        if any(event.get('old_name') and event['category'] in ('field_renamed', 'field_removed') for event in events):
            included = {file['path'] for file in files}
            for path, context in contexts.items():
                if path in included:
                    continue
                try:
                    bound = bound_references(context, LANGUAGES[Path(path).suffix], path)
                except SyntaxError as error:
                    raise ContractError('omitted binding source cannot be parsed') from error
                if any(must_edit for _, must_edit in bound):
                    raise ContractError('locator omitted a file with required bound references')
    candidate_verification = verify_locator_candidates(locator, contexts, events, change['schema_path'])
    case=validate_input(dict(contract_version='1.0',source_revision=revision,change=change,
        intended_behavior=require(detector,'intended_behavior',str,'detector'),affected_files=files))
    verify_source(repo,case)
    provenance=dict(adapter_version='1.0',detector_verification=detector_verification,candidate_verification=candidate_verification,detector_producer=detector['producer'],locator_producer=locator['producer'],
        detector_sha256=digest(json.dumps(detector,sort_keys=True)),locator_sha256=digest(json.dumps(locator,sort_keys=True)),
        scan_verification=('exact runtime tree inventory and supported source manifest' if locator.get('scan_manifest_version') == '1.1' else 'exact supported tracked-runtime manifest') if contexts is not None else 'legacy supplied files only',
        binding_verification='positive claims recomputed under declared repository Python/ts-proto policies; not independent analysis',
        source_revision=revision, site_resolution='candidate; optional bounded binding evidence', integration_scope='validated supplied records; syntax scan is bounded and does not prove complete impact coverage')
    return case,provenance


def coverage(reference, locator):
    expected={(f['path'],line) for f in reference['runtime_sites'] for line in f['lines']}
    actual={(f['path'],line) for f in locator['files'] for p in f['positions'] for line in range(p['start_line'],p['end_line']+1)}
    hits=expected & actual
    return dict(expected_sites=len(expected),matched_sites=len(hits),recall=len(hits)/len(expected) if expected else None,
        missed=[dict(path=p,line=l) for p,l in sorted(expected-actual)],extra=[dict(path=p,line=l) for p,l in sorted(actual-expected)])


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path,required=True);parser.add_argument('--detector',type=Path,required=True);parser.add_argument('--locator',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=False)
    try:
        case,provenance=adapt(args.source.resolve(),json.loads(args.detector.read_text()),json.loads(args.locator.read_text()))
        save(args.output/'input.json',case);save(args.output/'provenance.json',provenance)
    except (ValueError,OSError,KeyError) as error:
        save(args.output/'error.json',dict(status='rejected',error=str(error)));raise SystemExit(str(error))


if __name__=='__main__':main()
