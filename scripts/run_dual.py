#!/usr/bin/env python3
"""Supervise two independent fleet agents on one ephemeral Linux machine."""
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
import run_agent

STOPPING = False
FLEETS = (
    ("billy", "https://runners.billybishop4-workers.xyz", "BILLY_JOIN_TOKEN", 19080),
    ("hetp", "https://maestro.hetp.dev", "HETP_JOIN_TOKEN", 19280),
)


def configurations(source):
    allowed = ("PATH", "HOME", "LANG", "TMPDIR", "SSL_CERT_FILE", "SSL_CERT_DIR",
               "GITHUB_REPOSITORY", "GITHUB_RUN_ID", "MAX_RUNTIME_MINUTES", "JOB_STARTED_AT")
    root = Path(source["RUNNER_TEMP"]) / "runners-dual-fleet"
    result = []
    for key, origin, secret, port in FLEETS:
        if not source.get(secret):
            raise ValueError("Missing repository secret: " + secret)
        env = {name: source[name] for name in allowed if name in source}
        env.update(CONTROL_URL=origin, JOIN_TOKEN=source[secret], SERVER_TAG="github-linux-milo",
                   WORKER_SLOT=source.get("WORKER_SLOT", "1"), ROUTER_PORT=str(port), RUNNER_TEMP=str(root / key))
        run_agent.configuration(env)
        result.append((key, env))
    return result


def request_stop(signum, frame):
    global STOPPING
    STOPPING = True


def stop_children(children, grace=150):
    # Signal both supervisors before waiting, so both fleets can drain together.
    for key, process in children:
        if process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
    deadline = time.monotonic() + grace
    for key, process in children:
        try:
            process.wait(timeout=max(1, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=10)


def main():
    configs = configurations(os.environ)
    if "--check" in sys.argv:
        run_agent.log("Configuration is valid: one machine, two independent fleet agents")
        return 0
    if sys.platform != "linux":
        raise ValueError("The fleet supervisors require Linux")
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, request_stop)
    # Each native router reserves three adjacent infrastructure ports.
    for key, env in configs:
        for port in range(int(env["ROUTER_PORT"]), int(env["ROUTER_PORT"]) + 3):
            with socket.socket() as probe:
                probe.bind(("0.0.0.0", port))
    children = []
    try:
        for key, env in configs:
            if STOPPING:
                return 0
            Path(env["RUNNER_TEMP"]).mkdir(mode=0o700, parents=True, exist_ok=True)
            process = subprocess.Popen([sys.executable, "-u", str(Path(__file__).with_name("run_agent.py"))],
                                       env=env, start_new_session=True)
            children.append((key, process))
            run_agent.log("Started " + key + " fleet supervisor")
        while not STOPPING:
            for key, process in children:
                code = process.poll()
                if code is not None:
                    if code:
                        raise RuntimeError(key + " fleet supervisor failed")
                    run_agent.log("Shared machine lease ended; stopping both fleet agents")
                    return 0
            time.sleep(2)
        return 0
    finally:
        stop_children(children)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        run_agent.log("Dual fleet supervisor failed (" + type(error).__name__ + ")")
        sys.exit(1)
