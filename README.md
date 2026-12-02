# Milo's dual-fleet Linux machine

This standalone repository contributes **one GitHub-hosted Linux machine** that
runs **two native Runners agents**: one for Billy Bishop and one for hetp.dev.
It is an independent copy with its own history, secrets, workflow, and schedule.

| Agent | Control plane | Router ports | Data directory |
| --- | --- | --- | --- |
| Billy Bishop | https://runners.billybishop4-workers.xyz | 19080-19082 | `$RUNNER_TEMP/runners-dual-fleet/billy` |
| Hetp | https://runners.hetp.dev | 19280-19282 | `$RUNNER_TEMP/runners-dual-fleet/hetp` |

Both use the `github-linux-milo` fleet tag. Each fleet will show one new server;
these registrations share the same physical VM, CPU, memory, disk, and Docker daemon.
The native agents derive separate container and volume namespaces from their
control-plane origins. Each agent receives only its own join credential.

## Schedule and lifetime

The sole workflow is `.github/workflows/agents.yml`. It triggers at minute **17**
of each hour, UTC, and uses repository-scoped concurrency with cancellation off.
There is at most one running machine and one waiting replacement. New triggers
replace the older pending request without cancelling the active machine.

The job has a **six-hour (360-minute)** limit. Both agents begin shutting down
at **358 minutes**, leaving the final two minutes for draining and cleanup.
Each agent advertises its remaining lifetime through `LIFETIME_MIN`. When stopping,
each supervisor requests `/api/drain` from its own control plane before terminating
its native agent. Both fleet supervisors are signalled before either is awaited.
If either supervisor fails, the whole VM job stops so its replacement can take over.

Schedules are best effort and may be delayed or dropped. GitHub disables scheduled
workflows in public repositories after 60 days without repository activity.
Runtime state is ephemeral; durable application data belongs in external storage.

## Setup

Add two encrypted repository Actions secrets:

- `BILLY_JOIN_TOKEN` — Billy Bishop fleet join credential.
- `HETP_JOIN_TOKEN` — hetp.dev fleet join credential.

The control-plane URLs are fixed in `scripts/run_dual.py`. Nothing is committed
with the credentials. Both native bundles are downloaded from their respective
control planes and checked against those planes' SHA-256 digests. Checkout does
not persist credentials, and native agent environments exclude GitHub job tokens.

Use **Actions > Dual-fleet Linux machine > Run workflow** for an immediate run.
The optional `runtime_minutes` input accepts 30-358 minutes. Disable this workflow
and cancel its active job to stop this contributed machine.

## Monitor and troubleshoot

Run the read-only health check from this checkout:

```sh
python3 scripts/fleet_status.py
```

Add `--json` for structured output, or `--run-id <workflow-run-id>` to verify a
specific run. A successful check requires one ready agent in each fleet and
matching workflow run IDs. See the [operating guide](docs/operations.md) for
status meanings, replacement behavior, and stopping the pool.

## Validation

```sh
python3 -m unittest discover -s tests -v
```

The single-agent bootstrap and its original tests were adapted from the existing
`elizabethbennet453857/runners-linux-agent` pool. The dual-agent supervisor adds
port separation, per-fleet credentials, and coordinated shutdown on one VM.
