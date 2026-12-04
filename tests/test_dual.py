import importlib.util
from pathlib import Path
import sys
import signal
import subprocess
import unittest
from unittest.mock import Mock, patch

SCRIPTS = Path(__file__).parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import run_dual
import run_agent


class DualAgentTests(unittest.TestCase):
    def env(self):
        return {"RUNNER_TEMP":"/tmp/job", "BILLY_JOIN_TOKEN":"billy-test-secret",
                "HETP_JOIN_TOKEN":"hetp-test-secret", "GITHUB_REPOSITORY":"owner/repo",
                "GITHUB_RUN_ID":"123", "GITHUB_TOKEN":"excluded", "ACTIONS_RUNTIME_TOKEN":"excluded"}

    def test_one_machine_has_distinct_fleet_resources_and_credentials(self):
        configs = dict(run_dual.configurations(self.env()))
        self.assertEqual(set(configs), {"billy", "hetp"})
        self.assertNotEqual(configs["billy"]["RUNNER_TEMP"], configs["hetp"]["RUNNER_TEMP"])
        self.assertNotEqual(configs["billy"]["ROUTER_PORT"], configs["hetp"]["ROUTER_PORT"])
        for fleet, own, other in [("billy", "billy-test-secret", "hetp-test-secret"),
                                  ("hetp", "hetp-test-secret", "billy-test-secret")]:
            env = configs[fleet]
            self.assertEqual(env["JOIN_TOKEN"], own)
            self.assertNotIn(other, env.values())
            for key in ["BILLY_JOIN_TOKEN", "HETP_JOIN_TOKEN", "GITHUB_TOKEN", "ACTIONS_RUNTIME_TOKEN"]:
                self.assertNotIn(key, env)
            args = run_agent.configuration(env)
            native = run_agent.agent_environment(args[0], args[1], args[3], args[4], 330,
                       b"binary", Path(env["RUNNER_TEMP"]), env)
            self.assertEqual(native["ROUTER_PORT"], env["ROUTER_PORT"])
            self.assertEqual(native["LIFETIME_MIN"], "330")
            self.assertNotIn(other, native.values())

    def test_missing_either_secret_blocks_startup(self):
        for missing in ["BILLY_JOIN_TOKEN", "HETP_JOIN_TOKEN"]:
            env = self.env()
            del env[missing]
            with self.assertRaises(ValueError): run_dual.configurations(env)

    def test_worker_slots_have_distinct_labels_in_both_fleets(self):
        labels = []
        for slot in (1, 2, 3):
            env = self.env()
            env["WORKER_SLOT"] = str(slot)
            configs = dict(run_dual.configurations(env))
            pair = [run_agent.configuration(configs[name])[4] for name in ("billy", "hetp")]
            self.assertEqual(pair[0], pair[1])
            self.assertEqual(configs["hetp"]["CONTROL_URL"], "https://maestro.hetp.dev")
            labels.append(pair[0])
        self.assertEqual(len(set(labels)), 3)
        env["WORKER_SLOT"] = "4"
        with self.assertRaises(ValueError): run_dual.configurations(env)

    def test_both_supervisors_are_signalled_before_waiting(self):
        order = []
        children = []
        for key, pid in [("billy", 10), ("hetp", 20)]:
            process = Mock(pid=pid)
            process.poll.return_value = None
            process.wait.side_effect = lambda timeout, key=key: order.append("wait " + key)
            children.append((key, process))
        with patch.object(run_dual.os, "killpg", side_effect=lambda pid, sig: order.append("signal " + str(pid))):
            run_dual.stop_children(children)
        self.assertEqual(order, ["signal 10", "signal 20", "wait billy", "wait hetp"])

    def test_finished_child_does_not_receive_another_signal(self):
        finished, active = Mock(pid=10), Mock(pid=20)
        finished.poll.return_value = 0
        active.poll.return_value = None
        with patch.object(run_dual.os, "killpg") as send:
            run_dual.stop_children([("billy", finished), ("hetp", active)])
        send.assert_called_once_with(20, signal.SIGTERM)
        finished.wait.assert_called_once()
        active.wait.assert_called_once()

    def test_exit_during_signal_does_not_skip_the_other_fleet(self):
        first, second = Mock(pid=10), Mock(pid=20)
        first.poll.return_value = second.poll.return_value = None
        with patch.object(run_dual.os, "killpg", side_effect=[ProcessLookupError, None]) as send:
            run_dual.stop_children([("billy", first), ("hetp", second)])
        self.assertEqual(send.call_count, 2)
        first.wait.assert_called_once()
        second.wait.assert_called_once()

    def test_slow_child_is_killed_without_skipping_its_sibling(self):
        first, second = Mock(pid=10), Mock(pid=20)
        first.poll.return_value = second.poll.return_value = None
        first.wait.side_effect = [subprocess.TimeoutExpired("billy", 1), 0]
        with patch.object(run_dual.os, "killpg") as send:
            run_dual.stop_children([("billy", first), ("hetp", second)], grace=0)
        self.assertEqual([tuple(call.args) for call in send.call_args_list],
                         [(10, signal.SIGTERM), (20, signal.SIGTERM), (10, signal.SIGKILL)])
        self.assertEqual(first.wait.call_count, 2)
        second.wait.assert_called_once()

    def test_invalid_router_ports_are_rejected(self):
        for port in ["0", "65533", "invalid"]:
            env={"CONTROL_URL":"https://fleet.example", "JOIN_TOKEN":"sample", "ROUTER_PORT":port}
            with self.assertRaises(ValueError): run_agent.configuration(env)


if __name__ == "__main__": unittest.main()
