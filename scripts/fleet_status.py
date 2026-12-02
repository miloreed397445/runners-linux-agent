#!/usr/bin/env python3
"""Read-only health check for the two Milo fleet registrations."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import re
import urllib.error
import urllib.request

from run_dual import FLEETS

TAG = "github-linux-milo"
MAX_STATUS_BYTES = 4 * 1024 * 1024


def fetch_status(origin):
    request = urllib.request.Request(origin + "/api/status",
                                     headers={"User-Agent": "runner-agent-bootstrap"})
    with urllib.request.urlopen(request, timeout=10) as response:
        body = response.read(MAX_STATUS_BYTES + 1)
    if len(body) > MAX_STATUS_BYTES:
        raise ValueError("Status response exceeded its size limit")
    return json.loads(body)


def fleet_summary(name, origin, data):
    result = {"fleet": name, "origin": origin, "status": "unavailable"}
    if isinstance(data, Exception):
        result["reason"] = "HTTP " + str(data.code) if isinstance(data, urllib.error.HTTPError) else type(data).__name__
        return result
    if not isinstance(data, dict) or not isinstance(data.get("runs"), list):
        result["reason"] = "Invalid status response"
        return result
    agents = [agent for agent in data["runs"] if isinstance(agent, dict)
              and agent.get("tag") == TAG and agent.get("live") is True]
    if len(agents) != 1:
        result.update(status="missing" if not agents else "multiple", live_agents=len(agents))
        return result
    agent = agents[0]
    match = re.search(r"#([0-9]+)$", str(agent.get("label", "")))
    result.update(machine=agent.get("machine"), run_id=match[1] if match else None,
                  deadline=agent.get("deadline"))
    if agent.get("draining") or agent.get("retiring"):
        result["status"] = "draining"
    else:
        result["status"] = "ready" if agent.get("ready") is True else "not_ready"
    return result


def build_report(statuses, expected_run_id=None):
    fleets = [fleet_summary(name, origin, statuses[name]) for name, origin, _, _ in FLEETS]
    reasons = [row["fleet"] + ": " + row["status"] for row in fleets if row["status"] != "ready"]
    run_ids = {row.get("run_id") for row in fleets}
    if not reasons:
        if None in run_ids:
            reasons.append("Cannot identify both workflow runs")
        elif len(run_ids) != 1:
            reasons.append("Fleet agents belong to different workflow runs")
        elif expected_run_id is not None and run_ids != {str(expected_run_id)}:
            reasons.append("Fleet agents do not match the requested workflow run")
    return {"healthy": not reasons, "tag": TAG, "fleets": fleets, "reasons": reasons}


def collect_statuses():
    with ThreadPoolExecutor(max_workers=len(FLEETS)) as pool:
        requests = {name: pool.submit(fetch_status, origin) for name, origin, _, _ in FLEETS}
        result = {}
        for name, future in requests.items():
            try:
                result[name] = future.result()
            except Exception as error:
                result[name] = error
        return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print structured status")
    parser.add_argument("--run-id", help="Require both fleets to match this GitHub workflow run ID")
    args = parser.parse_args(argv)
    if args.run_id is not None and not re.fullmatch(r"[1-9][0-9]*", args.run_id):
        parser.error("--run-id must be a positive integer")
    report = build_report(collect_statuses(), args.run_id)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for row in report["fleets"]:
            detail = " (server {machine}, run {run_id})".format(**row) if "machine" in row else ""
            print(row["fleet"] + ": " + row["status"] + detail)
        print("Overall: " + ("healthy" if report["healthy"] else "; ".join(report["reasons"])))
    return 0 if report["healthy"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
