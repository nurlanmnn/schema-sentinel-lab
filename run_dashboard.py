"""Open the local review dashboard. It records decisions and never applies or merges a patch."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
WEB = ROOT / 'dashboard/web'


def build():
    """Build the page when it is missing or older than its source."""
    page, sources = WEB / 'dist/index.html', [WEB / 'index.html', WEB / 'package-lock.json', *(WEB / 'src').iterdir()]
    if page.is_file() and page.stat().st_mtime >= max(path.stat().st_mtime for path in sources):
        return
    npm = shutil.which('npm')
    if npm is None:
        raise SystemExit('Node.js 22 or newer is needed to build the dashboard page.')
    for command in ([npm, 'ci'], [npm, 'run', 'build']):
        subprocess.run(command, cwd=WEB, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path, default=ROOT / 'patchgen/evidence', help='folder with finished runs')
    parser.add_argument('--port', type=int, default=8080)
    args = parser.parse_args()
    if 8000 <= args.port <= 8002:
        parser.error('ports 8000 to 8002 are used by the test runs')
    try:
        import uvicorn
        from dashboard.app import create
    except ImportError as error:
        raise SystemExit(f'Missing package: {error.name}. Run: {sys.executable} -m pip install -r dashboard/requirements.txt') from error
    build()
    print(f'Dashboard: http://127.0.0.1:{args.port}')
    uvicorn.run(create(args.evidence), host='127.0.0.1', port=args.port, log_level='warning')


if __name__ == '__main__':
    main()
