"""Provider-free CLI coverage for task-local deliverable dependencies."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import time
import unittest

from codex_deepseek_team import worker_slots


class DeliverableDependencyIntegrationTests(unittest.TestCase):
    session = "deliverable-dependency-session"
    contract_id = "api-contract"
    consumer_ids = ("consumer-a", "consumer-b")

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="dst-deliverable-dependencies-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.home = self.root / "home"
        self.home.mkdir(mode=0o700)
        self.state = self.root / "state"
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.command = self.bin / "deepseek-team"
        self.command.write_text(
            "#!/bin/sh\nexec " + shlex.quote(sys.executable) +
            " -m codex_deepseek_team \"$@\"\n",
            encoding="utf-8",
        )
        self.command.chmod(0o700)
        self.env = {
            "PATH": str(self.bin) + os.pathsep + os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": str(self.home),
            "CODEX_HOME": str(self.root / "codex"),
            "CLAUDE_CONFIG_DIR": str(self.root / "claude"),
            "XDG_CONFIG_HOME": str(self.root / "config"),
            "XDG_STATE_HOME": str(self.root / "xdg-state"),
            "DEEPSEEK_TEAM_STATE_DIR": str(self.state),
            "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
        }
        (self.repo / "contracts").mkdir()
        (self.repo / "src").mkdir()
        (self.repo / "contracts" / "api-contract.json").write_text(
            '{"version": 1}\n', encoding="utf-8"
        )
        self.git("init", "-q", "-b", "main")
        self.git("add", ".")
        self.git(
            "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
            "commit", "-qm", "base",
        )
        attached = self.cli("init", "--coordinator", "codex", str(self.repo))
        self.assertEqual(attached.returncode, 0, attached.stderr)
        configured = self.cli(
            "config", "set", "--project", "--path", str(self.repo),
            "--delegation-level", "25", "--access", "full-access",
        )
        self.assertEqual(configured.returncode, 0, configured.stderr)
        self.task_id = None
        self.assignment_ids = {}

    def git(self, *args):
        return subprocess.run(
            ["git", "-C", str(self.repo), *args],
            env=self.env,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def cli(self, *args, input_text=None):
        return subprocess.run(
            [str(self.command), *map(str, args)],
            cwd=self.repo,
            env=self.env,
            input=input_text,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=60,
        )

    def status(self, *, session=False):
        selector = ("--session", self.session) if session else ("--task", self.task_id)
        result = self.cli(
            "coordination", "status", "--path", str(self.repo), *selector, "--json"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    @staticmethod
    def features(kind, operation):
        return {
            "kind": kind,
            "domain": "documentation" if kind == "documentation" else "python",
            "operation": operation,
            "localization": "known",
            "coupling": "local",
            "verification": "tests",
            "clarity": "clear",
            "risk": "low",
            "scope_size": "small",
            "runtime": "codex",
            "model": "deepseek-flash",
            "effort": "high",
            "context_version": "deliverable-dependency-v1",
        }

    def plan_fixture(self):
        started = self.cli(
            "coordinator-hook", "--runtime", "codex",
            input_text=json.dumps({
                "session_id": self.session,
                "turn_id": "dependency-turn",
                "cwd": str(self.repo),
                "hook_event_name": "UserPromptSubmit",
                "prompt": "Wire the two consumers to the API contract.",
            }),
        )
        self.assertEqual(started.returncode, 0, started.stderr)
        self.task_id = self.status(session=True)["id"]
        dependency = [{"kind": "deliverable", "value": self.contract_id}]
        plan = {
            "classification": "substantial",
            "deliverables": [
                {
                    "id": self.contract_id,
                    "kind": "documentation",
                    "scope": ["contracts/api-contract.json"],
                    "executor": "coordinator",
                    "acceptance": ["the API contract is accepted"],
                    "dependencies": [],
                    "checks": [],
                    "features": self.features("documentation", "document"),
                },
                {
                    "id": "consumer-a",
                    "kind": "implementation",
                    "scope": ["src/consumer_a.py"],
                    "executor": "worker",
                    "acceptance": ["consumer A implements the accepted contract"],
                    "dependencies": dependency,
                    "checks": ["python3 -c 'pass'"],
                    "features": self.features("implementation", "extend"),
                },
                {
                    "id": "consumer-b",
                    "kind": "implementation",
                    "scope": ["src/consumer_b.py"],
                    "executor": "worker",
                    "acceptance": ["consumer B implements the accepted contract"],
                    "dependencies": dependency,
                    "checks": ["python3 -c 'pass'"],
                    "features": self.features("implementation", "extend"),
                },
            ],
        }
        planned = self.cli(
            "coordination", "plan", "--path", str(self.repo), "--task", self.task_id,
            input_text=json.dumps(plan),
        )
        self.assertEqual(planned.returncode, 0, planned.stderr + planned.stdout)
        self.assignment_ids = {
            row["deliverable_id"]: row["id"]
            for row in json.loads(planned.stdout)["assignments"]
        }
        self.assertEqual(set(self.assignment_ids), set(self.consumer_ids))
        return self.status()

    def record_result(self, outcome="accepted", evidence="coordinator verified the fixture"):
        result = self.cli(
            "coordination", "result", "--path", str(self.repo), "--task", self.task_id,
            "--deliverable", self.contract_id, "--outcome", outcome, "--evidence", evidence,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return self.status()

    def mutate_contract(self):
        contract = self.repo / "contracts" / "api-contract.json"
        contract.write_text('{"version": 2}\n', encoding="utf-8")
        result = self.cli(
            "coordinator-hook", "--runtime", "codex",
            input_text=json.dumps({
                "session_id": self.session,
                "turn_id": "dependency-mutation",
                "cwd": str(self.repo),
                "hook_event_name": "PreToolUse",
                "tool_name": "Edit",
                "tool_use_id": "mutate-api-contract",
                "tool_input": {"file_path": str(contract)},
            }),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        response = json.loads(result.stdout or "{}")
        decision = response.get("hookSpecificOutput", {}).get("permissionDecision")
        self.assertNotEqual(decision, "deny", response)

    def blocked_consumers(self, status):
        mapping = status.get("blocked_by")
        self.assertIsInstance(mapping, dict)
        return {identifier: entries for identifier, entries in mapping.items() if entries}

    def assert_blocked(self, status):
        blocked = self.blocked_consumers(status)
        self.assertEqual(set(blocked), set(self.consumer_ids))
        for entries in blocked.values():
            self.assertEqual(len(entries), 1)
            entry = entries[0]
            self.assertEqual(entry.get("deliverable_id"), self.contract_id)
            self.assertIsInstance(entry.get("reason"), str)
            self.assertTrue(entry["reason"].strip())

    def assert_unblocked(self, status):
        self.assertEqual(self.blocked_consumers(status), {})

    def assignment(self, status, deliverable_id):
        return next(
            row for row in status["assignments"]
            if row["deliverable_id"] == deliverable_id
        )

    def workspace_rows(self):
        result = self.cli(
            "workspace", "list", "--state-dir", str(self.state), "--json"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_acceptance_mutation_and_reacceptance_drive_consumer_eligibility(self):
        status = self.plan_fixture()
        self.assert_blocked(status)
        for consumer_id in self.consumer_ids:
            self.assertEqual(self.assignment(status, consumer_id)["status"], "planned")

        status = self.record_result()
        self.assert_unblocked(status)
        for consumer_id in self.consumer_ids:
            self.assertEqual(self.assignment(status, consumer_id)["status"], "planned")

        self.mutate_contract()
        self.assert_blocked(self.status())

        status = self.record_result(evidence="coordinator revalidated the mutated contract")
        self.assert_unblocked(status)
        for consumer_id in self.consumer_ids:
            self.assertEqual(self.assignment(status, consumer_id)["status"], "planned")

    def test_blocked_launch_is_side_effect_free_and_leaves_assignment_planned(self):
        status = self.plan_fixture()
        self.assert_blocked(status)
        self.assertEqual(self.workspace_rows(), [])

        assignment_id = self.assignment_ids["consumer-a"]
        launched = self.cli(
            "worker", "--runtime", "codex", "--state-dir", str(self.state),
            "--coord-task", self.task_id, "--coord-assignment", assignment_id,
            "--max-workers", "1", "--no-wait", "Implement consumer A.",
        )
        self.assertEqual(launched.returncode, 75, launched.stderr)

        status = self.status()
        self.assert_blocked(status)
        row = self.assignment(status, "consumer-a")
        self.assertEqual(row["status"], "planned")
        self.assertFalse(row.get("workspace_id"))
        self.assertFalse(row.get("job_id"))
        self.assertIsNone(row.get("finished_at"))
        self.assertIsNone(row.get("error_kind"))
        self.assertIsNone(row.get("exit_code"))
        self.assertEqual(self.workspace_rows(), [])
        self.assertEqual(list(self.state.glob("worker-*.lock")), [])
        self.assertEqual(list(self.state.glob("slot-owner-*.json")), [])

    def test_acceptance_does_not_import_contract_files_or_widen_access(self):
        status = self.plan_fixture()
        private_contract_file = self.repo / "contracts" / "api-contract.private-fixture"
        private_contract_file.write_text("not part of any accepted contract\n", encoding="utf-8")
        status = self.record_result()
        self.assert_unblocked(status)
        by_id = {item["id"]: item for item in status["deliverables"]}
        for consumer_id in self.consumer_ids:
            consumer = by_id[consumer_id]
            self.assertEqual(consumer["scope"], ["src/" + consumer_id.replace("-", "_") + ".py"])
            self.assertNotIn("write_scope", consumer)
            self.assertNotIn("integration_of", consumer)

        revoked = self.cli(
            "config", "set", "--project", "--path", str(self.repo), "--access", "read-only"
        )
        self.assertEqual(revoked.returncode, 0, revoked.stderr)
        assignment_id = self.assignment_ids["consumer-b"]
        launched = self.cli(
            "worker", "--runtime", "codex", "--state-dir", str(self.state),
            "--coord-task", self.task_id, "--coord-assignment", assignment_id,
            "--max-workers", "1", "--no-wait", "Implement consumer B.",
        )
        self.assertEqual(launched.returncode, 78, launched.stderr)
        self.assertEqual(self.workspace_rows(), [])
        self.assertFalse(any(self.state.rglob(private_contract_file.name)))
        configured = self.cli(
            "config", "show", "--path", str(self.repo), "--json"
        )
        self.assertEqual(configured.returncode, 0, configured.stderr)
        self.assertEqual(json.loads(configured.stdout)["effective_access"], "read-only")

    def test_acceptance_revoked_while_waiting_for_a_slot_can_be_reaccepted(self):
        self.plan_fixture()
        self.assert_unblocked(self.record_result())
        holder = worker_slots.acquire(self.state, limit=1, wait=False)
        self.addCleanup(os.close, holder)
        args = [
            "worker", "--runtime", "codex", "--state-dir", str(self.state),
            "--coord-task", self.task_id, "--coord-assignment", self.assignment_ids["consumer-a"],
            "--max-workers", "1",
        ]
        with subprocess.Popen(
            [str(self.command), *args, "--timeout", "30", "Implement consumer A."],
            cwd=self.repo, env=self.env, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True,
        ) as waiter:
            try:
                deadline = time.monotonic() + 20
                while self.assignment(self.status(), "consumer-a").get("queue_state") != "waiting":
                    if waiter.poll() is not None:
                        self.fail(f"Worker exited before queuing: {waiter.communicate()!r}")
                    if time.monotonic() >= deadline:
                        self.fail("Worker did not enter the capacity queue")
                    time.sleep(0.05)
                self.mutate_contract()
                _, error = waiter.communicate(timeout=10)
                self.assertEqual(waiter.returncode, 75, error)
                self.assertIn(self.contract_id, error)
            finally:
                if waiter.poll() is None:
                    waiter.kill()

        self.assert_blocked(self.status())
        self.assertEqual(self.workspace_rows(), [])
        self.assert_unblocked(self.record_result(evidence="reviewed the updated contract"))
        # Reaching the occupied slot proves the same assignment passed ordering
        # on retry. The capacity refusal keeps the test entirely provider-free.
        retry = self.cli(*args, "--no-wait", "Implement consumer A.")
        self.assertEqual(retry.returncode, 75, retry.stderr)
        self.assertIn("worker slots are busy", retry.stderr)
        self.assertEqual(self.workspace_rows(), [])


if __name__ == "__main__":
    unittest.main()
