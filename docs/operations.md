# Operating the three fleet machines

## Check all workers or one pair

```sh
python3 scripts/fleet_status.py
python3 scripts/fleet_status.py --json
python3 scripts/fleet_status.py --slot 2
```

The default read-only check requires workers 1, 2, and 3 in both Billy Bishop
Runners and Hetp Maestro. There must be exactly three live `github-linux-milo`
registrations in each fleet, with one ready registration for each worker slot.
Both registrations for a slot must identify the same workflow run. Different
slots normally have different run IDs.

Use `--slot 1`, `--slot 2`, or `--slot 3` to check just one pair. To verify a
particular Actions run, also pass `--run-id` followed by its current numeric run
ID. A run ID requires a slot because the workers have independent workflows.
Exit code 0 means healthy; 1 means a status problem; 2 means invalid arguments.

The check reads public status endpoints, needs no join secret or GitHub token,
and does not change either fleet. Server numbers can change on replacement.

## Schedules and replacements

| Worker | Workflow | Hourly minute, UTC | Concurrency group |
| --- | --- | --- | --- |
| 1 | `agents.yml` | 17 | `dual-fleet-single-machine` |
| 2 | `agents-2.yml` | 37 | `dual-fleet-machine-2` |
| 3 | `agents-3.yml` | 57 | `dual-fleet-machine-3` |

The original worker’s workflow remains unchanged. Each lane permits one active
VM and one waiting replacement. Later triggers may replace an older pending
request, but do not cancel its active VM. Initial manual leases can be staggered
with `runtime_minutes`; subsequent scheduled leases use 358 minutes.

Each VM runs two agents with separate credentials, ports, directories, and
container namespaces. At lease end both supervisors request a drain from their
own control planes before stopping. A manual cancellation may have less cleanup
time than a normal lease ending. Scheduling and VM startup can leave a gap
during a handover.

## Diagnose a worker

| Status | Meaning | Next step |
| --- | --- | --- |
| `ready` | One ready agent is visible for this fleet and slot. | Compare its run ID with the other fleet’s row. |
| `not_ready` | Its agent is connected and warming up. | Read the active Actions job log. |
| `missing` | No live registration is visible for this slot. | Check its workflow and pending replacement. |
| `multiple` | More than one registration uses this slot. | Check for an overlapping handover. |
| `draining` | The current worker is retiring. | Confirm a replacement is pending or starting. |
| `unavailable` | Status could not be read or was malformed. | Check the control-plane endpoint and HTTP status. |

The full-pool check also rejects unexpected extra live registrations. A healthy
pair must have identifiable, matching workflow run IDs.

## Inspect and stop

- [All workflow runs](https://github.com/miloreed397445/runners-linux-agent/actions)
- [Billy Bishop servers](https://runners.billybishop4-workers.xyz/#/machines)
- [Hetp Maestro servers](https://maestro.hetp.dev/#/machines)

To stop one worker, disable its workflow and cancel that lane’s pending and
active runs. Disable and cancel all three lanes to stop the complete pool.
Allow both control planes to detect departure and move workloads.

```sh
python3 -m unittest discover -s tests -v
```

These checks use sample credentials and mocked processes. They do not start
agents or modify either live fleet.
