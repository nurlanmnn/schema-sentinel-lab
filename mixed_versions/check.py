"""Run old and new services against each other for every benchmark migration.

For each case, messages written by one version are read by the other version's real Python,
TypeScript and C# services. Each version also reads its own messages, as a control: if a
control fails, the test itself is wrong and nothing is concluded.
"""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time

from mixed_versions.cases import CASES, LOST, Reads, request
from mixed_versions.record import describe, patch_key, publish
from random_inputs.check import ROOT, RUNTIMES, ask, b64, command, same
from testbed.pubsub.broker import create_server

BUILDS = Path(__file__).with_name('.builds')


def git(*arguments, cwd=ROOT):
    return subprocess.run(['git', *arguments], cwd=cwd, capture_output=True, check=True).stdout


def patched_as_recorded(root, tested):
    """The services about to run must hold exactly the recorded patch, or the results would name the wrong one."""
    return patch_key(git('diff', '--no-ext-diff', cwd=root)) == tested['patch']


def build_old(revision):
    """Build one old revision once. The folder is complete when its marker file exists."""
    target = BUILDS / revision[:12]
    marker = target / '.built'
    if marker.exists():
        return target
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    subprocess.run(['tar', '-x', '-C', str(target)], input=git('archive', revision, 'runtimes', 'generated', 'proto'), check=True)
    npm = shutil.which('npm')
    for step in ([npm, 'ci', '--prefer-offline', '--prefix', 'runtimes/typescript'], [npm, 'run', 'build', '--prefix', 'runtimes/typescript'],
                 ['dotnet', 'build', 'runtimes/csharp/CsharpApp.csproj', '--configuration', 'Release']):
        done = subprocess.run(step, cwd=target, capture_output=True, text=True)
        if done.returncode:
            raise RuntimeError(f'{revision[:7]} did not build: {(done.stdout + done.stderr)[-1500:]}')
    marker.touch()
    return target


def read_direct(root, runtime, flag, requests):
    """Answers in order. If the batch crashes, ask one by one to find which messages did it."""
    try:
        answers = ask(runtime, flag, requests, root)
        if len(answers) == len(requests):
            return answers
    except (RuntimeError, ValueError):
        pass
    result = []
    for item in requests:
        try:
            result += ask(runtime, flag, [item], root)
        except (RuntimeError, ValueError):
            result.append('rejected')
    return result


def read_pubsub(root, version, payloads):
    """Publish to all three subscribers. A subscriber that crashes has rejected the message."""
    server = create_server()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    environment = dict(os.environ, PUBSUB_URL=f'http://127.0.0.1:{server.server_port}', PYTHONDONTWRITEBYTECODE='1')
    processes = {}
    try:
        for runtime in RUNTIMES:
            processes[runtime] = subprocess.Popen(command(runtime, '--subscribe'), cwd=root, env=environment,
                                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 30
        while len(server.broker.state()['subscribers']) < 3:
            if time.monotonic() > deadline or any(p.poll() is not None for p in processes.values()):
                raise RuntimeError('a subscriber did not start')
            time.sleep(0.05)
        for payload in payloads:
            server.broker.dispatch('/publish', dict(topic='entity.' + version, payload=b64(payload)))
        while any(subscriber['pending'] and processes[name].poll() is None
                  for name, subscriber in server.broker.state()['subscribers'].items()):
            if time.monotonic() > deadline:
                raise RuntimeError('a subscriber stopped answering')
            time.sleep(0.05)
        seen = {(ack['runtime'], ack['message_id']): ack['fields'] for ack in server.broker.state()['acknowledgements']}
        return {runtime: [seen.get((runtime, i + 1), 'rejected') for i in range(len(payloads))] for runtime in RUNTIMES}
    finally:
        for process in processes.values():
            if process.poll() is None:
                process.terminate()
        for process in processes.values():
            process.wait(timeout=10)
        server.shutdown()
        server.server_close()


def read_all(case, root, payloads, sends=None):
    kind = CASES[case][0]
    if not kind.startswith('--'):
        return read_pubsub(root, kind, payloads)
    requests = [request(case, payload, send) for payload, send in zip(payloads, sends or [None] * len(payloads))]
    with ThreadPoolExecutor(3) as pool:
        return dict(zip(RUNTIMES, pool.map(lambda runtime: read_direct(root, runtime, kind, requests), RUNTIMES)))


def judge(got, want):
    """works, loses (as the migration intends), rejected or wrong."""
    if got == 'rejected':
        return 'rejected'
    seen = {k: v for k, v in got.items() if k != 'constructed_payload'}
    if want == LOST:
        return 'wrong'
    if isinstance(want, Reads):
        return 'loses' if same(seen, want.answer) else 'wrong'
    return 'works' if same(seen, want) else 'wrong'


def run_case(case, old_root, new_root):
    messages = list(CASES[case][1]())
    roots, result = dict(old=old_root, new=new_root), dict(case=case, control_problems=[], notes=[], directions={})
    written = {}  # For each side: (message, bytes, who writes them so)
    for side, root in roots.items():
        own = [m for m in messages if getattr(m, side) is not None]
        by_hand = [getattr(m, side) for m in own]
        answers = read_all(case, root, by_hand, [m.send for m in own])
        variants = {(index, raw): ['test'] for index, raw in enumerate(by_hand)}
        for runtime in RUNTIMES:
            for index, got in enumerate(answers[runtime]):
                if judge(got, getattr(own[index], side + '_reads')) != 'works':
                    result['control_problems'].append(f'{side} {runtime} misreads its own message "{own[index].name}": {got}')
                elif own[index].send:
                    raw = base64.b64decode(got['constructed_payload'])
                    variants.setdefault((index, raw), []).append(runtime)
        written[side] = [(own[index], raw, who) for (index, raw), who in variants.items()]
        # Services may write one meaning in different valid ways. Their own version must read those too.
        extra = [(message, raw, who) for message, raw, who in written[side] if 'test' not in who]
        if extra:
            answers = read_all(case, root, [raw for _, raw, _ in extra])
            for (message, raw, who), *got in zip(extra, *answers.values(), strict=True):
                result['notes'].append(f'{side} {", ".join(who)} writes "{message.name}" as {raw.hex()}')
                if any(judge(answer, getattr(message, side + '_reads')) != 'works' for answer in got):
                    result['control_problems'].append(f'{side} services do not agree on what {", ".join(who)} wrote for "{message.name}"')
    for sender, reader in (('old', 'new'), ('new', 'old')):
        answers = read_all(case, roots[reader], [raw for _, raw, _ in written[sender]])
        rows = []
        for runtime in RUNTIMES:
            for (message, raw, who), got in zip(written[sender], answers[runtime], strict=True):
                want = getattr(message, reader + '_reads')
                rows.append(dict(runtime=runtime, message=message.name, payload=raw.hex(), written_by=who, outcome=judge(got, want),
                                 expected=want.answer if isinstance(want, Reads) else want,
                                 drops=want.drops if isinstance(want, Reads) else None,
                                 got=got if isinstance(got, str) else {k: v for k, v in got.items() if k != 'constructed_payload'}))
        outcomes = {row['outcome'] for row in rows}
        verdict = 'breaks' if outcomes & {'wrong', 'rejected'} else 'loses' if 'loses' in outcomes else 'works'
        result['directions'][f'{sender} to {reader}'] = dict(verdict=verdict, messages=len(written[sender]), rows=rows)
    return result


def advice(result):
    old_new, new_old = (result['directions'][key]['verdict'] for key in ('old to new', 'new to old'))
    if old_new != 'breaks' and new_old != 'breaks':
        return 'Any order'
    if old_new != 'breaks':
        return 'Readers first'
    if new_old != 'breaks':
        return 'Senders first'
    return 'Not gradually'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--benchmark', type=Path, required=True, help='finished run_benchmark.py output; supplies the new services')
    parser.add_argument('--case', choices=CASES, action='append', help='run only this case; repeatable')
    parser.add_argument('--output', type=Path, help='write every answer as JSON')
    parser.add_argument('--publish', action='store_true', help='update docs/evaluation/mixed-versions.json, which the dashboard reads')
    args = parser.parse_args()
    if args.publish and args.case:
        parser.error('--publish needs all cases')
    cases = args.case or list(CASES)
    new_roots = {case: (args.benchmark / case / 'run/proposal/workspace').resolve() for case in cases}
    missing = [case for case, root in new_roots.items() if not (root / 'runtimes/typescript/dist').is_dir()]
    if missing:
        parser.error('no built services in the benchmark for: ' + ', '.join(missing))
    revisions = {case: git('rev-parse', 'HEAD', cwd=root).decode().strip() for case, root in new_roots.items()}
    tested = {case: describe(args.benchmark / case / 'run') for case in cases}
    for case, found in tested.items():
        if found is None or found['old_revision'] != revisions[case]:
            parser.error(f'{case} has no passing patch for the version it was built from')
        if not patched_as_recorded(new_roots[case], found):
            parser.error(f'the built services for {case} do not match its validated.patch')
    unique = sorted(set(revisions.values()))
    print(f'Preparing {len(unique)} old versions', flush=True)
    with ThreadPoolExecutor(3) as pool:
        old_roots = dict(zip(unique, pool.map(build_old, unique)))
    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(lambda case: run_case(case, old_roots[revisions[case]], new_roots[case]), cases))
    print(f"{'Case':28}{'New reads old':16}{'Old reads new':16}Rollout")
    for result in results:
        result.update(tested=tested[result['case']], rollout=advice(result))
        if result['control_problems']:
            result['rollout'] = 'Unknown: control failed'
        verdicts = [result['directions'][key]['verdict'] for key in ('old to new', 'new to old')]
        print(f"{result['case']:28}{verdicts[0]:16}{verdicts[1]:16}{result['rollout']}")
        for problem in result['control_problems'][:4]:
            print('    ' + problem)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(results, indent=2, ensure_ascii=False) + '\n', encoding='utf8')
    failed = any(result['control_problems'] for result in results)
    if args.publish:
        if failed:
            parser.error('a control failed, so nothing was published')
        publish(results)
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
