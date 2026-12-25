# Installation guide

We run Schema Sentinel from a full Git checkout. Run the commands below from
the repository root. For the workflow after setup, see the [user guide](user-guide.md).

## Prerequisites

We check these tools before an end-to-end demo:

| Tool | Check in the code |
| --- | --- |
| Python 3.13 | `run_demo.py` requires major/minor 3.13. Its `.venv` must report `Python 3.13.` too. No patch version is required. |
| Node.js 22+ and npm | `run_local.py` checks Node's major version is at least 22. Both commands must be on PATH. No npm version is checked. |
| .NET 8 SDK | `dotnet --list-sdks` must include a line starting with `8.`. The runtime alone is insufficient. |
| Git | `git` must be on PATH. No version minimum is checked. We need history and worktree support. |
| Buf | `buf` must be on PATH. No version minimum is checked. We use it for descriptors and binding generation. |

The runtime-only launcher accepts Python 3.10 or newer. We use Python 3.13
for the analysis and demo workflow. Install the tools and reopen the terminal
so PATH changes take effect. The existing README gives this macOS Buf command:

```sh
brew install bufbuild/buf/buf
```

We do not provide a Windows or Linux tool installer in this repository.
`run_local.py` handles Windows, macOS and Linux after the tools are installed.
Default setup downloads Python, npm and NuGet dependencies. Default binding
generation also needs the Buf remote plugins in `buf.gen.yaml`.

## Get a full checkout

```sh
git clone https://github.com/nurlanmnn/schema-sentinel-lab.git
cd schema-sentinel-lab
git rev-parse --is-shallow-repository
```

The last command should print `false`. Do not add `--depth` to the clone.
Fixtures read runtime code at exact older commits. If an existing checkout is
shallow, we can fetch its full history when network access is available:

```sh
git fetch --unshallow
```

## Prepare Python and runtime dependencies

On macOS or Linux:

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r patchgen/pipeline-requirements.txt
python3.13 run_local.py setup
```

On Windows, in PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r patchgen/pipeline-requirements.txt
py -3.13 run_local.py setup
```

We do not need to activate the environment. On Windows, replace
`.venv/bin/python` in the user guide with `.\.venv\Scripts\python.exe`,
and replace `python3.13` with `py -3.13`. The launchers choose `Scripts/python.exe`
on Windows and `bin/python` elsewhere. We keep the same arguments and flags.

`setup` installs dependencies without building or starting services. It ends
with `Setup complete. Run this script with 'test' to run the checks.`
The full demo can also create `.venv` and install the analysis requirements.
It installs runtime dependencies separately in its validation worktree.

## Optional pinned local code generators

We can replace the remote Buf plugins with protoc **25.1** and ts-proto
**1.165.0**. Follow [tools/codegen/README.md](../tools/codegen/README.md) for
the pinned download, checksum, installation paths and license records.
That installer recipe is tested on macOS ARM64. It is not a cross-platform
installer. The generator uses fixed executable paths without Windows suffixes.
We cannot claim a supported Windows installation recipe for this optional path.

After installing those tools, add `--local-codegen` to `run_demo.py` or
`run_benchmark.py`. It still needs Buf for descriptors. It does not install
tools, silently fall back, or remove Python/npm/NuGet dependency downloads.
The model suite and repair loop always select this local generation path.

## Confirm the installation

We can inspect versions and list fixtures without starting services:

```sh
python3.13 --version
.venv/bin/python --version
node --version
npm --version
dotnet --list-sdks
git --version
buf --version
.venv/bin/python explain_change.py --list
.venv/bin/python explain_change.py --fixture telemetry-speed-rename
```

The final command should show `complete` for detection and location, with
`renaming` compatibility. It uses local Buf descriptor builds and reads Git
history. It makes no model request and starts no service.

For a runtime check, **first make ports 8000–8002 available**. Then run:

```sh
python3.13 run_local.py test
```

This builds, runs unit tests, starts the three services for the round trip,
and stops them afterward. Look for `PASS: 4/4 round-trip cases passed.`
The [user guide](user-guide.md) gives the full proposal and review check.
Run demos and evaluations one at a time because they share these ports.

## Troubleshooting

| Message or failure | What we do |
| --- | --- |
| `Port 8000 is unavailable; stop its current service before running.` (or 8001/8002) | The demo failed its port check. Wait for the current process to finish or arrange for its owner to stop it. The runtime launcher also reports `Port 8000 is unavailable. Stop the program using it and try again.` No alternate runtime-port flag is exposed by these launchers. |
| `This reproducibility demo requires Python 3.13 (the tested analysis environment).` | Invoke `python3.13`, or `py -3.13` on Windows. |
| `Existing .venv must use Python 3.13; choose a fresh clone or recreate that environment before running.` | Check `.venv` with `--version`. Use a fresh clone or move the old environment aside, then create it with Python 3.13. The launcher leaves the incompatible environment intact. |
| `Pinned testbed commit is absent. Use a full clone, or fetch full history before rerunning.` | Use a full clone. If shallow, fetch with `git fetch --unshallow`. A full checkout must contain the fixture's `source_revision` too. |
| `Missing from PATH: ...` | Install the named Node/npm/.NET tools and reopen the terminal. |
| `Node.js 22 or newer is required; found ...` | Select Node 22 or newer on PATH. |
| `Install the .NET 8 SDK. The .NET runtime alone is not enough.` | Install an 8.x SDK and confirm it appears in `dotnet --list-sdks`. |
| `Missing git on PATH. See docs/patch-generation/demo.md.` or the same message for `buf` | Install the named command and reopen the terminal. |
| `Output must be a new directory; retained runs are never overwritten.` | Choose a new `--output` path. Keep the failed run as evidence. |
| `Setup is missing. Run this script without arguments first.` | Run `run_local.py setup` before `test`. |
| Buf remote generation hits its request quota | Inspect `run/proposal/validation.log`. This is a subprocess failure, not a special quota message generated by the launcher. Install the optional pinned local tools, then retry in a new output directory with `--local-codegen`. |
| `Command failed (exit ...). See the output above.` | Inspect the preceding install/build/test output. In a demo, also inspect `demo.log`, `run/generation.log` and `run/proposal/validation.log`, if created. |

Demo preflight errors occur before it creates the output directory. Later errors
retain `demo-report.json` and `demo.log`. A failed demo is not a validated patch.

## Optional self-hosted model

We do not need a model for analysis or deterministic demos. For the locked model
workflow, follow [the self-hosted Inkling guide](patch-generation/selfhosted-amd-inkling.md)
and then the [user guide](user-guide.md). The client defaults to
`http://127.0.0.1:8080/v1/chat/completions`. It accepts only HTTP loopback
addresses at that path and uses no API key. GPU setup and the SSH tunnel are
separate from installing this checkout.
