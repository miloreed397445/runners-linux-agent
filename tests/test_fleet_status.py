from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import urllib.error

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import fleet_status


def agent(run="42", **overrides):
    return {"machine": 5, "tag": fleet_status.TAG, "live": True, "ready": True,
            "label": "GitHub Linux owner/repo #" + run, **overrides}


def snapshots(billy=None, hetp=None):
    return {"billy": {"runs": [agent()] if billy is None else billy},
            "hetp": {"runs": [agent()] if hetp is None else hetp}}


class FleetStatusTests(unittest.TestCase):
    def test_ready_agents_must_share_the_requested_run(self):
        self.assertTrue(fleet_status.build_report(snapshots(), "42")["healthy"])
        self.assertFalse(fleet_status.build_report(snapshots(), "43")["healthy"])
        self.assertFalse(fleet_status.build_report(snapshots(hetp=[agent("43")]))["healthy"])

    def test_stale_and_unrelated_agents_do_not_hide_missing_worker(self):
        data = snapshots(billy=[agent(live=False), agent(tag="other")])
        result = fleet_status.build_report(data)
        self.assertFalse(result["healthy"])
        self.assertEqual(result["fleets"][0]["status"], "missing")

    def test_duplicates_and_warming_agents_are_not_reported_healthy(self):
        for rows, status in [([agent(), agent()], "multiple"), ([agent(ready=False)], "not_ready")]:
            result = fleet_status.build_report(snapshots(billy=rows))
            self.assertFalse(result["healthy"])
            self.assertEqual(result["fleets"][0]["status"], status)

    def test_retirement_is_visible_even_when_agent_is_ready(self):
        for field in ["draining", "retiring"]:
            result = fleet_status.build_report(snapshots(hetp=[agent(**{field: True})]))
            self.assertEqual(result["fleets"][1]["status"], "draining")
            self.assertFalse(result["healthy"])

    def test_unknown_run_labels_are_not_a_success(self):
        result = fleet_status.build_report(snapshots(hetp=[agent(label="unknown")]))
        self.assertFalse(result["healthy"])

    def test_http_failures_and_malformed_responses_are_safe_to_report(self):
        result = fleet_status.build_report({"billy": urllib.error.HTTPError("https://example", 503, "private detail", {}, None), "hetp": {"unexpected": []}})
        self.assertFalse(result["healthy"])
        self.assertEqual(result["fleets"][0]["reason"], "HTTP 503")
        self.assertNotIn("private detail", str(result))
        self.assertEqual(result["fleets"][1]["reason"], "Invalid status response")

    def test_cli_exit_status_and_json_match_health(self):
        for data, expected in [(snapshots(), 0), (snapshots(billy=[]), 1)]:
            output = io.StringIO()
            with patch.object(fleet_status, "collect_statuses", return_value=data), redirect_stdout(output):
                code = fleet_status.main(["--json", "--slot", "1", "--run-id", "42"])
            self.assertEqual(code, expected)
            self.assertIn('"healthy": ' + ("true" if expected == 0 else "false"), output.getvalue())

    def test_full_pool_matches_runs_within_each_worker_slot(self):
        agents = [agent("42"), agent("43", label="GitHub Linux owner/repo worker 2 #43"),
                  agent("44", label="GitHub Linux owner/repo worker 3 #44")]
        statuses = snapshots(billy=agents, hetp=agents)
        report = fleet_status.build_pool_report(statuses)
        self.assertTrue(report["healthy"])
        self.assertEqual(len(report["workers"]), 3)
        wrong = [agents[0], agents[1], agent("45", label="GitHub Linux owner/repo worker 3 #45")]
        self.assertFalse(fleet_status.build_pool_report(snapshots(billy=agents, hetp=wrong))["healthy"])

    def test_full_pool_rejects_extra_workers_and_can_check_one_slot(self):
        agents = [agent("42"), agent("43", label="GitHub Linux owner/repo worker 2 #43"),
                  agent("44", label="GitHub Linux owner/repo worker 3 #44")]
        extra = agent("99", label="Unrecognized worker #99")
        self.assertFalse(fleet_status.build_pool_report(snapshots(billy=agents + [extra], hetp=agents))["healthy"])
        self.assertTrue(fleet_status.build_pool_report(snapshots(billy=agents, hetp=agents), "43", (2,))["healthy"])


if __name__ == "__main__": unittest.main()
