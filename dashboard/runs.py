"""Start one demo at a time and report its progress from the files it writes."""
from datetime import datetime
import subprocess
import sys
import threading
import time
from dashboard.evidence import read, read_log
import run_demo

STAGES = (('prepare', 'Prepare'), ('detect', 'Detect'), ('locate', 'Locate'), ('draft', 'Draft'),
          ('build', 'Build'), ('test', 'Test'), ('check', 'Check behavior'), ('review', 'Ready to review'))


class Busy(RuntimeError):
    """A run is already using the shared ports."""


def progress(folder, exit_code):
    run = folder / 'run'
    log_path = run / 'proposal/validation.log'
    log = read_log(log_path.read_text(errors='replace') if log_path.is_file() else '')
    finished = read(run / 'proposal/report.json') or {}
    done = dict(prepare=(run / 'request.json').is_file(), detect=(run / 'detector.json').is_file(),
                locate=(run / 'locator.json').is_file(), draft=(run / 'proposal/proposal.json').is_file(),
                build=log['build']['csharp'] == 'passed', test=all(t['state'] == 'passed' for t in log['trips'].values()),
                check=finished.get('status') == 'validation_passed',
                review=exit_code == 0 and (folder / 'review/index.html').is_file())
    stages, open_stage = [], True
    for key, label in STAGES:
        state = 'done' if done[key] and open_stage else 'waiting'
        if state == 'waiting' and open_stage:
            state, open_stage = 'running' if exit_code is None else 'failed', False
        stages.append(dict(key=key, label=label, state=state))
    return stages


class Runner:
    def __init__(self, root):
        self.root, self.lock, self.current = root, threading.Lock(), None

    def start(self, case):
        if case not in run_demo.CASES:
            raise KeyError(case)
        with self.lock:
            if self.current and self.current['process'].poll() is None:
                raise Busy('Another run is using ports 8000 to 8002. Wait for it to finish.')
            folder = self.root / 'dashboard-runs' / f'{case}-{datetime.now():%Y%m%d-%H%M%S}'
            folder.parent.mkdir(parents=True, exist_ok=True)
            command = [sys.executable, str(run_demo.ROOT / 'run_demo.py'), '--case', case, '--output', str(folder)]
            if (run_demo.ROOT / '.tools/protoc-25.1/bin/protoc').is_file() and (run_demo.ROOT / 'tools/codegen/node_modules').is_dir():
                command.append('--local-codegen')
            output = folder.with_suffix('.console.log')
            with output.open('w') as log:
                process = subprocess.Popen(command, cwd=run_demo.ROOT, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
            self.current = dict(case=case, folder=folder, process=process, output=output, started=time.monotonic(), ended=None)
        return self.status()

    def status(self):
        current = self.current
        if current is None:
            return None
        code = current['process'].poll()
        if code is not None and current['ended'] is None:
            current['ended'] = time.monotonic()
        folder = current['folder']
        error = None
        if code:
            demo = read(folder / 'demo-report.json') or {}
            tail = current['output'].read_text(errors='replace').strip().splitlines()
            error = demo.get('error') or (tail[-1] if tail else f'The run stopped with exit code {code}.')
        return dict(case=current['case'], id=folder.relative_to(self.root).as_posix(),
                    state='running' if code is None else 'passed' if code == 0 else 'failed',
                    seconds=(current['ended'] or time.monotonic()) - current['started'],
                    stages=progress(folder, code), error=error)
