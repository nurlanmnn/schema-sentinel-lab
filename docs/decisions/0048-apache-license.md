# Decision 0048: release the code under Apache 2.0

Status: chosen on 2026-12-28 at the user's request. The rest of the team still has to agree, because the repository
also holds a teammate's early work.

## Why

The sponsor's proposal allows Apache 2.0 or MIT. Both let anyone use, change and sell the code. We chose Apache 2.0
because:

- It gives users a clear patent grant. MIT does not mention patents. That matters more for a government sponsor.
- It asks people to mark the files they changed.
- The locked model and ts-proto use it too.

It costs us a longer text, and people who share the code must keep the license and our notices.

## What changes

- `LICENSE` holds the standard Apache 2.0 text.
- The TypeScript service's package file said MIT. It now says Apache 2.0.
- Third-party code keeps its own license. The copies are in [docs/licenses](../licenses/).
