# Milo’s three dual-fleet Linux machines

This standalone repository contributes three independent GitHub-hosted Linux
machines. Each VM runs two native agents: one for Billy Bishop Runners and one
for Hetp Maestro. Each fleet shows three registrations under `github-linux-milo`.
The two registrations for a worker share its physical CPU, memory, disk, and
Docker daemon.

| Worker | Workflow | Hourly trigger, UTC |
| --- | --- | --- |
| 1 | `.github/workflows/agents.yml` | minute 17, preserved |
| 2 | `.github/workflows/agents-2.yml` | minute 37 |
| 3 | `.github/workflows/agents-3.yml` | minute 57 |

Each workflow has its own concurrency group with cancellation off: one active
VM and one pending replacement per worker. The original worker’s workflow,
schedule, and concurrency group are preserved.

| Agent on each VM | Control plane | Router ports | Data directory |
| --- | --- | --- | --- |
| Billy Bishop | https://runners.billybishop4-workers.xyz | 19080–19082 | `$RUNNER_TEMP/runners-dual-fleet/billy` |
| Hetp Maestro | https://maestro.hetp.dev | 19280–19282 | `$RUNNER_TEMP/runners-dual-fleet/hetp` |

Workers have distinct labels; both agents for the same worker identify the
same GitHub workflow run. Each native agent receives only its own fleet join
credential. Container and volume namespaces are derived from control-plane
origins.

## Lifetime and shutdown

Jobs have a six-hour (360-minute) limit and a normal 358-minute lease, leaving
two minutes for draining and cleanup. Both agents advertise their remaining
lifetime through `LIFETIME_MIN`. Their supervisors request `/api/drain` from
their own control planes before terminating the native agents. Both supervisors
are signalled before either is awaited. If either fails, the VM job stops so
its queued replacement can take over.

The optional `runtime_minutes` dispatch input accepts 30–358 minutes for an
initial staggered lease. Scheduled replacements use 358 minutes. Hourly triggers
maintain a pending replacement without interrupting a running VM. Scheduling
is best effort and may be delayed or dropped. GitHub disables scheduled workflows
in public repositories after 60 days without repository activity.

Runtime state is ephemeral; durable application data belongs in external storage.

## Setup and operation

The three workflows use the same encrypted repository Actions secrets:

- `BILLY_JOIN_TOKEN` — Billy Bishop fleet join credential.
- `HETP_JOIN_TOKEN` — Hetp Maestro fleet join credential.

Credentials are not committed. Native agent bundles are downloaded from their
control planes and verified against those planes’ SHA-256 digests. Checkout does
not persist credentials, and GitHub job tokens are excluded from native agent
environments.

Use **Actions > the worker’s workflow > Run workflow** to start that worker.
After it is active, run that workflow once more to request a waiting replacement.
Disable all three workflows and cancel their runs to stop the complete pool.

## Monitor

```sh
python3 scripts/fleet_status.py
python3 scripts/fleet_status.py --json
python3 scripts/fleet_status.py --slot 2
```

The default check requires exactly three live, ready workers in each fleet and
matching run IDs within each worker’s pair. `--slot` checks one pair; add
`--run-id` with its current Actions run number to check a specific run.
See [the operating guide](docs/operations.md) for troubleshooting and handovers.

## Local validation

```sh
python3 -m unittest discover -s tests -v
```

Tests cover bundle verification, environment isolation, worker labels, coordinated
shutdown, and status reporting for all three pairs. They do not launch agents or
change live fleets. The single-agent bootstrap was adapted from the existing
`elizabethbennet453857/runners-linux-agent` pool; this repository retains its own
history, secrets, workflows, and schedules.
