"""Plan-level deliverable dependency graph validation."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

from codex_deepseek_team import coordination, settings


class DeliverableDependencyPlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='dst-dependency-plan-')
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.repo = base / 'repo'
        self.repo.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.repo)], check=True)
        (self.repo / 'a.py').write_text('VALUE = 1\n')
        subprocess.run(['git', '-C', str(self.repo), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(self.repo), '-c', 'user.name=Tests', '-c',
                        'user.email=tests@example.invalid', 'commit', '-qm', 'base'],
                       check=True)
        self.env = mock.patch.dict(os.environ, {
            'DEEPSEEK_TEAM_STATE_DIR': str(base / 'state'),
            'XDG_CONFIG_HOME': str(base / 'config'),
            'HOME': str(base / 'home'),
        })
        (base / 'home').mkdir()
        self.env.start()
        self.addCleanup(self.env.stop)
        settings.set_values(self.repo / settings.PROJECT_FILE,
                            delegation_level=75, access='full-access')

    def policy(self):
        return settings.Policy(75, 'full-access', {
            'delegation_level': 'test',
            'access': 'test',
        })

    def task(self, turn='1'):
        return coordination.open_task(
            self.repo, session_id='dependency-plan', turn_id=turn,
            prompt='implement the registered slice', policy=self.policy())

    def dependency(self, value, kind='deliverable'):
        return {'kind': kind, 'value': value}

    def deliverable(self, deliverable_id, **changes):
        item = {
            'id': deliverable_id, 'kind': 'implementation', 'scope': ['a.py'],
            'executor': 'worker', 'acceptance': ['works'], 'dependencies': [],
            'checks': [],
        }
        item.update(changes)
        return item

    def coordinator_deliverable(self, deliverable_id, **changes):
        return self.deliverable(deliverable_id, kind='integration',
                                executor='coordinator', **changes)

    def payload(self, *deliverables):
        return {'classification': 'substantial', 'deliverables': list(deliverables)}

    def ledger_path(self, task):
        return coordination._task_path(self.repo, task['id'])

    def snapshot(self, task):
        info = self.ledger_path(task).stat()
        return self.ledger_path(task).read_bytes(), info.st_mtime_ns, info.st_ino

    def assert_rejected_atomically(self, task, payload, code):
        before = self.snapshot(task)
        with (
            mock.patch.object(coordination, '_prepare_routing',
                              side_effect=AssertionError('routing must not run')),
            mock.patch.object(coordination, '_routing_batch',
                              side_effect=AssertionError('routing transaction must not open')),
            mock.patch.object(coordination, '_atomic',
                              side_effect=AssertionError('ledger must not be rewritten')),
        ):
            with self.assertRaises(coordination.CoordinationError) as caught:
                coordination.plan_task(self.repo, task['id'], payload)
        self.assertEqual(caught.exception.code, 64)
        self.assertIn(code, [problem['code'] for problem in caught.exception.problems])
        self.assertEqual(self.snapshot(task), before)
        return caught.exception

    def assert_cycle_diagnostic(self, error, expected_ids):
        problem = next(problem for problem in error.problems
                       if problem['code'] == 'cycle')
        rendered = problem['message'].split('cycle: ', 1)[1].rstrip('.')
        cycle = rendered.split(' -> ')
        self.assertEqual(cycle[0], cycle[-1])
        self.assertEqual(set(cycle[:-1]), set(expected_ids))
        self.assertIn(problem['deliverable_id'], expected_ids)

    def accept_coordinator(self, task, deliverable_id):
        accepted = coordination.observe_coordinator_result(
            self.repo, task['id'], deliverable_id, 'accepted',
            'Current prerequisite acceptance.')
        item = next(item for item in accepted['deliverables']
                    if item['id'] == deliverable_id)
        self.assertEqual(item['result']['outcome'], 'accepted')
        return accepted

    def test_forward_references_and_fan_in_fan_out_are_accepted(self):
        task = self.task()
        api_contract = self.deliverable(
            'api-contract',
            dependencies=[self.dependency('python3', 'command'),
                          self.dependency('a.py', 'path')])
        client = self.deliverable(
            'client', dependencies=[self.dependency('api-contract')])
        server = self.deliverable(
            'server', dependencies=[self.dependency('api-contract')])
        integration = self.deliverable(
            'integration',
            dependencies=[self.dependency('client'), self.dependency('server')])

        planned = coordination.plan_task(
            self.repo, task['id'],
            self.payload(integration, client, server, api_contract))

        saved = {item['id']: item for item in planned['deliverables']}
        self.assertEqual(
            saved['client']['dependencies'],
            [{'kind': 'deliverable', 'value': 'api-contract'}])
        self.assertEqual(
            saved['integration']['dependencies'],
            [{'kind': 'deliverable', 'value': 'client'},
             {'kind': 'deliverable', 'value': 'server'}])
        self.assertEqual(
            saved['api-contract']['dependencies'],
            [{'kind': 'command', 'value': 'python3'},
             {'kind': 'path', 'value': 'a.py'}])

    def test_invalid_deliverable_dependency_id_is_rejected_atomically(self):
        task = self.task()
        payload = self.payload(
            self.deliverable('client', dependencies=[self.dependency('bad id!')]))

        error = self.assert_rejected_atomically(task, payload, 'invalid_value')

        self.assertIn('dependencies.value', [p['field'] for p in error.problems])
        self.assertIn('deliverable ids', error.message)

    def test_unknown_deliverable_dependency_is_rejected_atomically(self):
        task = self.task()
        payload = self.payload(
            self.deliverable('client', dependencies=[self.dependency('ghost')]))

        error = self.assert_rejected_atomically(task, payload, 'unknown_reference')

        self.assertIn("'ghost'", error.message)
        self.assertIn('candidate plan', error.message)

    def test_self_dependency_is_rejected_atomically(self):
        task = self.task()
        payload = self.payload(
            self.deliverable('client', dependencies=[self.dependency('client')]))

        error = self.assert_rejected_atomically(task, payload, 'self_reference')

        self.assertIn('cannot depend on itself', error.message)

    def test_multi_node_cycle_is_rejected_with_one_concrete_diagnostic(self):
        task = self.task()
        deliverables = [
            self.deliverable('a', dependencies=[self.dependency('b')]),
            self.deliverable('b', dependencies=[self.dependency('c')]),
            self.deliverable('c', dependencies=[self.dependency('a')]),
        ]

        error = self.assert_rejected_atomically(
            task, self.payload(*deliverables), 'cycle')

        self.assert_cycle_diagnostic(error, {'a', 'b', 'c'})

    def test_long_acyclic_chain_and_cycle_detection_do_not_recurse(self):
        length = 5000
        deliverables = [
            self.deliverable(
                f'n{index}',
                dependencies=([self.dependency(f'n{index + 1}')]
                              if index + 1 < length else []))
            for index in range(length)
        ]
        self.assertEqual(coordination._plan_graph_problems(deliverables), [])

        deliverables[-1]['dependencies'] = [self.dependency(f'n{length - 2}')]
        problems = coordination._plan_graph_problems(deliverables)

        self.assertEqual([problem['code'] for problem in problems], ['cycle'])
        self.assertIn(f'n{length - 2}', problems[0]['message'])
        self.assertIn(f'n{length - 1}', problems[0]['message'])

    def test_revision_cycle_is_rejected_before_routing_with_all_started_rows(self):
        task = self.task()
        first = coordination.plan_task(
            self.repo, task['id'],
            self.payload(self.coordinator_deliverable('prerequisite')))
        self.accept_coordinator(first, 'prerequisite')
        revision = self.payload(
            self.coordinator_deliverable('prerequisite'),
            self.deliverable('a', dependencies=[self.dependency('b')]),
            self.deliverable('b', dependencies=[self.dependency('a')]),
        )

        error = self.assert_rejected_atomically(task, revision, 'cycle')

        self.assert_cycle_diagnostic(error, {'a', 'b'})

    def test_started_consumer_revision_is_immutable_after_current_acceptance(self):
        task = self.task()
        first = coordination.plan_task(
            self.repo, task['id'],
            self.payload(
                self.coordinator_deliverable('prerequisite'),
                self.deliverable('consumer',
                                 dependencies=[self.dependency('prerequisite')]),
            ))
        self.accept_coordinator(first, 'prerequisite')
        assignment = next(row for row in first['assignments']
                          if row['deliverable_id'] == 'consumer')
        coordination.assignment_started(
            self.repo, task['id'], assignment['id'], 'ws', 'codex', [],
            effort='high')

        revision = self.payload(
            self.coordinator_deliverable('prerequisite'),
            self.deliverable('consumer', dependencies=[self.dependency('other')]),
            self.deliverable('other'),
        )
        error = self.assert_rejected_atomically(
            task, revision, 'immutable_definition')

        self.assertIn('dependencies', error.message)

    def test_revision_must_resubmit_started_rows(self):
        task = self.task()
        first = coordination.plan_task(
            self.repo, task['id'],
            self.payload(
                self.coordinator_deliverable('prerequisite'),
                self.deliverable('consumer',
                                 dependencies=[self.dependency('prerequisite')]),
            ))
        self.accept_coordinator(first, 'prerequisite')
        assignment = next(row for row in first['assignments']
                          if row['deliverable_id'] == 'consumer')
        coordination.assignment_started(
            self.repo, task['id'], assignment['id'], 'ws', 'codex', [],
            effort='high')

        revision = self.payload(self.coordinator_deliverable('prerequisite'))
        error = self.assert_rejected_atomically(task, revision, 'immutable_removal')

        self.assertIn('consumer', error.message)


if __name__ == '__main__':
    unittest.main()
