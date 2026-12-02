# Operating the shared fleet machine

## Check both registrations

From the repository directory, run:

```sh
python3 scripts/fleet_status.py
python3 scripts/fleet_status.py --json
```

The check reads the two public status endpoints. It needs no join secret or
GitHub token and does not change either fleet. Exit code `0` means each fleet
has exactly one live, ready `github-linux-milo` agent and both labels identify
the same GitHub workflow run. Exit code `1` means the check found a problem.
Invalid command-line arguments use exit code `2`.

To confirm a particular workflow run, copy the number from its Actions URL:

```sh
python3 scripts/fleet_status.py --run-id 46904003650
```

Use the current run ID each time. The number above is an example, not a fixed
server identity. Fleet server numbers can change when the VM is replaced.

## Understand a replacement

One workflow job owns one VM. Two native agents share that VM and register it
independently with Billy Bishop and Hetp. The machine's capacity is shared;
two server registrations do not double its CPU, memory, or storage.

The job limit is 360 minutes and the normal agent lease is 358 minutes. Both
agents advertise their remaining lifetime. At shutdown their supervisors ask
their own control planes to drain before terminating the native processes.

An hourly trigger maintains a waiting replacement; it does not interrupt the
current job. The repository concurrency group permits one active job and one
pending job. A newer trigger can replace an older pending request. Schedules
are best effort, so allow time for queueing and VM startup during a transition.

## Diagnose the status output

| Status | Meaning | Check next |
| --- | --- | --- |
| `ready` | One live agent is ready in this fleet. | Compare the run IDs in both rows. |
| `not_ready` | The agent has connected and is warming up. | Read the active job log and the fleet's server page. |
| `missing` | No live Milo agent is visible. | Check whether the workflow is running or waiting. |
| `multiple` | More than one live Milo registration is visible. | Check whether a handover is in progress; rerun after it settles. |
| `draining` | The current registration is retiring or draining. | Confirm a replacement is pending or starting. |
| `unavailable` | The endpoint could not be read or its response was invalid. | Check the control-plane URL and the reported HTTP status. |

Two `ready` rows with different run IDs fail the overall check because the
fleets are following different workflow runs. A ready row whose run ID cannot
be identified also fails, rather than assuming it matches.

## Inspect and stop the pool

- [Workflow history](https://github.com/miloreed397445/runners-linux-agent/actions/workflows/agents.yml)
- [Billy Bishop servers](https://runners.billybishop4-workers.xyz/#/machines)
- [Hetp servers](https://runners.hetp.dev/#/machines)

Look for the `github-linux-milo` tag and the active workflow run ID. Use the
workflow's **Run workflow** button to request a replacement if none is waiting.
The concurrency group keeps that request pending while the current VM runs.

To stop the pool, disable the workflow first and then cancel its pending and
active runs. Allow both control planes to detect departure and move workloads.
A manual cancellation can have less cleanup time than a normal lease ending.

## Local checks

```sh
python3 -m unittest discover -s tests -v
```

The tests use sample credentials and mocked processes; they do not start agents
or change the live fleets. The status command is a separate read-only tool and
is not part of the worker's startup or scheduling path.
