# Decision 0047: allow an NVIDIA host for the locked 0045 model

Status: proposed on 2026-12-28, written before the first run on this host. It becomes accepted when the user approves the merge.

## Why

The AMD credit behind the 0045 runs expired on 2026-12-02. The locked model needs a host we can use now.

## What changes

Only the machine and the llama.cpp build for it:

| Setting | 0045 | Also allowed |
| --- | --- | --- |
| GPU | AMD MI300X | NVIDIA A100, 80 GB (Modal) |
| Server | `ghcr.io/ggml-org/llama.cpp:server-rocm-b12723` | Official b12723 release for Ubuntu, CUDA 12.8 (same source commit, `abca69200`) |

Archive hashes, checked when the server image is built, are in `scripts/modal_inkling.py`.

The weights file and its hash, served name, prompt 3.1, sampling, envelope parsing and server
options (`-ngl 999 --jinja -c 131072`) stay exactly as 0045 locks them, so `--locked` still records 0045.

### Memory

A 40 GB A100 was tried first and ran out of memory at startup: with these options the CUDA build asks for
a 12.9 GB compute buffer on top of the 27.8 GB of weights. On the 80 GB card the loaded server uses
44,272 MiB, against about 33 GB measured on the MI300X. A 32 GB or 40 GB NVIDIA card would therefore need
different server options, which have not been tested.

## What this does not promise

Different GPUs round differently, so answers can differ from the MI300X run even with seed 0.
A run on this host is a separate measurement. It does not replace `locked-inkling-0045`, and
both results are reported whichever is better.

## Safety

The model server listens only on the machine's loopback address. The one exposed port is SSH, which
accepts only our key, and the host key is pinned. The server is terminated after two hours even
if nobody stops it. Only the synthetic benchmark schemas are sent; no STE data.
