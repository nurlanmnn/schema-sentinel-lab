"""Serve the locked Inkling 2 Mini weights on a Modal GPU, reachable only through an SSH tunnel.

Run with an environment that has the `modal` package and an authenticated token:
  python scripts/modal_inkling.py fetch     # download and verify the weights once (CPU only)
  python scripts/modal_inkling.py start     # start the GPU server, then print the tunnel command
  python scripts/modal_inkling.py stop      # terminate every server this script started
"""
import sys
import time
from pathlib import Path

import modal

APP = 'inkling-host'
RELEASE = 'https://github.com/ggml-org/llama.cpp/releases/download/b12723/'
ARCHIVES = {
    'llama-b12723-bin-ubuntu-cuda-12.8-x64.tar.gz': 'ed51c9401e8ca1b243a5379c5821b7270dc37b2738eab24d56f4e153cd9956b6',
    'cudart-llama-b12723-bin-ubuntu-cuda-12.8-x64.tar.gz': 'e976f8fa0cc5ac39be9a900b312b3bc2e6bf727b5155adf964d44e90eee94314',
}
WEIGHTS_URL = 'https://huggingface.co/ggml-org/Inkling-2-Mini-GGUF/resolve/main/Inkling-2-Mini-Q8_0.gguf'
WEIGHTS_SHA256 = 'd57542f8aea5d7639beba5fc4ae7f584754916f63ac5d5a69328c27f652f45da'
WEIGHTS = '/models/Inkling-2-Mini-Q8_0.gguf'
KEY = Path.home() / '.ssh' / 'schema_sentinel_amd'
KNOWN_HOSTS = Path.home() / '.ssh' / 'known_hosts_modal_inkling'
GPU = 'A100-80GB'  # 40 GB runs out of memory: 28 GB of weights plus a 13 GB compute buffer
LIFETIME = 2 * 60 * 60  # the server is terminated after this many seconds, even if `stop` is forgotten
LOCAL_PORT = 8090

FETCH = f'''set -eu
if ! echo "{WEIGHTS_SHA256}  {WEIGHTS}" | sha256sum -c - 2>/dev/null; then
  curl -fsSL --retry 5 --retry-all-errors -o {WEIGHTS}.part {WEIGHTS_URL}
  echo "{WEIGHTS_SHA256}  {WEIGHTS}.part" | sha256sum -c -
  mv {WEIGHTS}.part {WEIGHTS}
fi
sync /models
echo verified'''

# The model server listens on loopback only; sshd (key login only) is the single exposed port.
SERVE = f'''set -eu
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
sha256sum {WEIGHTS} > /tmp/weights.sha256 &
mkdir -p /run/sshd
/usr/sbin/sshd -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no -o PermitRootLogin=prohibit-password
BIN=$(find /opt/llama -name llama-server -type f | head -1)
export LD_LIBRARY_PATH=$(find /opt/llama -name '*.so*' -printf '%h\\n' | sort -u | paste -sd:):${{LD_LIBRARY_PATH:-}}
exec "$BIN" -m {WEIGHTS} --alias inkling-2-mini-q8_0 --host 127.0.0.1 --port 8080 -ngl 999 -c 131072 --jinja 2>&1 | tee /tmp/server.log'''

CHECK = '''curl -sf http://127.0.0.1:8080/props | python3 -c "
import json,sys; d=json.load(sys.stdin)
print('build', d.get('build_info'), 'slots', d.get('total_slots'), 'context', d['default_generation_settings']['n_ctx'])"
nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader'''


def server_image():
    fetch = [f'curl -fsSL --retry 5 -o /tmp/{name} {RELEASE}{name} && echo "{digest}  /tmp/{name}" | sha256sum -c - '
             f'&& tar xzf /tmp/{name} -C /opt/llama && rm /tmp/{name}' for name, digest in ARCHIVES.items()]
    public = KEY.with_suffix('.pub').read_text().strip()
    return (modal.Image.from_registry('ubuntu:24.04', setup_dockerfile_commands=[
                'RUN apt-get update && apt-get install -y python3 python3-pip curl ca-certificates openssh-server libgomp1'])
            .run_commands('mkdir -p /opt/llama /run/sshd /root/.ssh', *fetch,
                          f'echo "{public}" > /root/.ssh/authorized_keys', 'chmod 700 /root/.ssh',
                          'chmod 600 /root/.ssh/authorized_keys'))


def run(sandbox, script):
    process = sandbox.exec('bash', '-c', script)
    output = process.stdout.read()
    return process.wait(), output


def fetch(app, volume):
    sandbox = modal.Sandbox.create('bash', '-c', FETCH, app=app, image=server_image(), volumes={'/models': volume},
                                   cpu=2, memory=2048, timeout=1800)
    sandbox.wait(raise_on_termination=False)
    print(sandbox.stdout.read(), sandbox.stderr.read())
    if sandbox.returncode:
        raise SystemExit('weights were not verified')


def start(app, volume):
    if list(modal.Sandbox.list(app_id=app.app_id)):
        raise SystemExit('a server is already running; stop it first')
    sandbox = modal.Sandbox.create('bash', '-c', SERVE, app=app, image=server_image(),
                                   volumes={'/models': volume.with_mount_options(read_only=True)},
                                   gpu=GPU, cpu=2, memory=8192, timeout=LIFETIME, unencrypted_ports=[22])
    print('sandbox', sandbox.object_id, flush=True)
    try:
        deadline = time.monotonic() + 900
        while True:
            if sandbox.poll() is not None:
                raise SystemExit('server exited:\n' + sandbox.stdout.read()[-3000:])
            if time.monotonic() > deadline:
                raise SystemExit('server did not start:\n' + run(sandbox, 'tail -20 /tmp/server.log')[1])
            try:
                if run(sandbox, 'curl -sf http://127.0.0.1:8080/health && test -s /tmp/weights.sha256')[0] == 0:
                    break
            except modal.exception.NotFoundError:
                continue  # exited between the two calls; the next poll reports why
            time.sleep(5)
        digest = run(sandbox, 'cat /tmp/weights.sha256')[1].split()[0]
        if digest != WEIGHTS_SHA256:
            raise SystemExit('weights hash mismatch: ' + digest)
        print('weights', digest)
        print(run(sandbox, CHECK)[1])
        host, port = sandbox.tunnels()[22].tcp_socket
        host_key = run(sandbox, 'cat /etc/ssh/ssh_host_ed25519_key.pub')[1].split()
        KNOWN_HOSTS.write_text(f'[{host}]:{port} {host_key[0]} {host_key[1]}\n')
    except BaseException:
        sandbox.terminate()
        raise
    print(f'ssh -N -i {KEY} -o IdentitiesOnly=yes -o UserKnownHostsFile={KNOWN_HOSTS} -o StrictHostKeyChecking=yes '
          f'-o ServerAliveInterval=15 -o ExitOnForwardFailure=yes -L {LOCAL_PORT}:127.0.0.1:8080 -p {port} root@{host}')


def stop(app, volume):
    for sandbox in modal.Sandbox.list(app_id=app.app_id):
        sandbox.terminate()
        print('terminated', sandbox.object_id)


if __name__ == '__main__':
    actions = {'fetch': fetch, 'start': start, 'stop': stop}
    if len(sys.argv) != 2 or sys.argv[1] not in actions:
        raise SystemExit(__doc__)
    with modal.enable_output():
        actions[sys.argv[1]](modal.App.lookup(APP, create_if_missing=True),
                             modal.Volume.from_name('inkling-weights', create_if_missing=True))
