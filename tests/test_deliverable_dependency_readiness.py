"""Delivery ordering, acceptance freshness and retryable admission."""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import time
from types import SimpleNamespace
from unittest import mock

from codex_deepseek_team import (coordination, coordination_cli, managed,
                                 preparation_guard, worker, worker_admission)
from test_coordination import CoordinationCase


def _deliverable(identifier, scope, executor='worker', **extra):
    item = {
        'id': identifier,
        'kind': 'implementation',
        'scope': [scope],
        'executor': executor,
        'acceptance': ['reviewed behavior'],
        'dependencies': [],
        'checks': ['python3 -m unittest'],
    }
    if executor == 'native-agent':
        item['delegation_reason'] = 'Independent implementation for this bounded scope'
        item['native_exception'] = {
            'code': 'explicit_user_request',
            'evidence': 'user requested a native implementation for this bounded deliverable',
        }
    item.update(extra)
    return item


class DependencyCase(CoordinationCase):
    def setUp(self):
        super().setUp()
        self.plan_number = 0

    def plan(self, deliverables):
        self.plan_number += 1
        task = coordination.open_task(
            self.repo, session_id='deps', turn_id=str(self.plan_number),
            prompt='implement ordered deliverables', policy=self.policy(75),
        )
        return coordination.plan_task(self.repo, task['id'], {
            'classification': 'substantial',
            'deliverables': deliverables,
        })

    def save(self, task):
        coordination._atomic(coordination._task_path(self.repo, task['id']), task)

    def assignment(self, task_id, deliverable_id):
        task = coordination.load_task(self.repo, task_id)
        return next(row for row in task['assignments']
                    if row['deliverable_id'] == deliverable_id)

    def set_dependencies(self, task_id, consumer_id, dependencies):
        task = coordination.load_task(self.repo, task_id)
        item = next(item for item in task['deliverables'] if item['id'] == consumer_id)
        item['dependencies'] = list(dependencies)
        self.save(task)
        return task

    def add_dependency(self, task_id, consumer_id, dependency_id):
        return self.set_dependencies(
            task_id, consumer_id, [{'kind': 'deliverable', 'value': dependency_id}])

    def mark_terminal(self, task_id, assignment_id, status='succeeded'):
        task = coordination.load_task(self.repo, task_id)
        row = next(row for row in task['assignments'] if row['id'] == assignment_id)
        row.update(status=status, error_kind=None, failure_stage=None)
        self.save(task)

    def review(self, task_id, assignment_id, disposition='incorporated',
               evidence='reviewed current output'):
        task = coordination.load_task(self.repo, task_id)
        row = next(row for row in task['assignments'] if row['id'] == assignment_id)
        if row.get('status') not in ('succeeded', 'failed'):
            self.mark_terminal(task_id, assignment_id)
        return coordination.use_result(
            self.repo, task_id, assignment_id, disposition, evidence)

    def blockers(self, task_id):
        return coordination.dependency_blockers(
            coordination.load_task(self.repo, task_id))

    def worker_pair(self):
        task = self.plan([
            _deliverable('api-contract', 'src/contract.py'),
            _deliverable('consumer', 'src/consumer.py'),
        ])
        self.add_dependency(task['id'], 'consumer', 'api-contract')
        return task, self.assignment(task['id'], 'api-contract')['id']

    def admission_args(self, task_id, assignment_id, *, resume=False):
        return SimpleNamespace(
            state_dir=self.state,
            state_dir_requested=self.state,
            timeout=0,
            job_deadline=None,
            coord_task=task_id,
            coord_assignment=assignment_id,
            launch_reservation=None,
            resume_after_failure=resume,
            no_wait=True,
            max_workers=None,
        )


class StatusAndAcceptanceTests(DependencyCase):
    def test_status_json_and_human_name_derived_consumer_and_blocker(self):
        task, _target = self.worker_pair()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = coordination_cli.main([
                'coordination', 'status', '--path', str(self.repo),
                '--task', task['id'], '--json',
            ])
        self.assertEqual(code, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload['blocked_by'], {
            'consumer': [{'deliverable_id': 'api-contract', 'reason': 'pending'}],
        })
        self.assertNotIn('blocked_by', coordination.load_task(self.repo, task['id']))

        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = coordination_cli.main([
                'coordination', 'status', '--path', str(self.repo),
                '--task', task['id'],
            ])
        self.assertEqual(code, 0)
        text = output.getvalue()
        self.assertIn('consumer=consumer', text)
        self.assertIn('blocked_by=api-contract', text)
        self.assertIn('reason=pending', text)
        self.assertNotIn('blocked_by', coordination.load_task(self.repo, task['id']))

    def test_worker_acceptance_requires_current_affirmative_review(self):
        task, target_assignment = self.worker_pair()
        self.assertEqual(self.blockers(task['id'])['consumer'][0]['reason'], 'pending')

        self.mark_terminal(task['id'], target_assignment)
        self.assertEqual(self.blockers(task['id'])['consumer'][0]['reason'], 'pending')

        self.review(task['id'], target_assignment, 'incorporated', 'reviewed and incorporated')
        self.assertEqual(self.blockers(task['id']), {})

        coordination.record_coordinator_event(
            self.repo, task['id'], 'mutation_requested', ['src/contract.py'])
        self.assertEqual(self.blockers(task['id'])['consumer'][0]['reason'], 'stale')

        self.review(task['id'], target_assignment, 'needs-rework', 'rework required after edit')
        self.assertEqual(self.blockers(task['id'])['consumer'][0]['reason'], 'rework')
        self.review(task['id'], target_assignment, 'rejected', 'current output rejected')
        self.assertEqual(self.blockers(task['id'])['consumer'][0]['reason'], 'rejected')
        self.review(task['id'], target_assignment, 'reproduced', 'reproduced after review')
        self.assertEqual(self.blockers(task['id']), {})

        changed = coordination.load_task(self.repo, task['id'])
        row = next(row for row in changed['assignments'] if row['id'] == target_assignment)
        row.update(status='failed', error_kind='cancelled', failure_stage='before_start')
        self.save(changed)
        self.assertEqual(self.blockers(task['id'])['consumer'][0]['reason'], 'cancelled')

    def test_coordinator_and_native_results_must_be_accepted_and_current(self):
        for index, executor in enumerate(('coordinator', 'native-agent'), start=1):
            with self.subTest(executor=executor):
                task = self.plan([
                    _deliverable('api-contract', 'src/contract.py', executor=executor),
                    _deliverable('consumer', 'src/consumer.py'),
                ])
                task_id = task['id']
                self.add_dependency(task_id, 'consumer', 'api-contract')
                self.assertEqual(self.blockers(task_id)['consumer'][0]['reason'], 'pending')

                coordination.observe_coordinator_result(
                    self.repo, task_id, 'api-contract', 'accepted', 'current checks passed')
                self.assertEqual(self.blockers(task_id), {})

                coordination.record_coordinator_event(
                    self.repo, task_id, 'mutation_requested', ['src/contract.py'])
                self.assertEqual(self.blockers(task_id)['consumer'][0]['reason'], 'stale')

                coordination.observe_coordinator_result(
                    self.repo, task_id, 'api-contract', 'accepted', 'checks rerun after edit')
                self.assertEqual(self.blockers(task_id), {})
                coordination.observe_coordinator_result(
                    self.repo, task_id, 'api-contract', 'rejected', 'review rejected output')
                self.assertEqual(self.blockers(task_id)['consumer'][0]['reason'], 'rejected')

    def test_only_exact_deliverable_kind_and_value_form_an_ordering_edge(self):
        task = self.plan([
            _deliverable('api-contract', 'src/contract.py'),
            _deliverable('consumer', 'src/consumer.py'),
        ])
        task_id = task['id']
        self.set_dependencies(task_id, 'consumer', [
            'api-contract',
            {'kind': 'depends_on', 'value': 'api-contract'},
            {'kind': 'deliverable_id', 'value': 'api-contract'},
            {'deliverable_id': 'api-contract'},
            {'kind': 'deliverable', 'id': 'api-contract'},
            {'kind': 'command', 'value': 'python3', 'deliverable_id': 'api-contract'},
            {'kind': 'path', 'value': 'src/contract.py', 'deliverable_id': 'api-contract'},
        ])
        self.assertEqual(self.blockers(task_id), {})

        self.set_dependencies(task_id, 'consumer', [
            {'kind': 'deliverable', 'value': 'api-contract'},
        ])
        self.assertEqual(self.blockers(task_id), {
            'consumer': [{'deliverable_id': 'api-contract', 'reason': 'pending'}],
        })

    def test_explicitly_accepted_correction_must_be_referenced_by_its_own_id(self):
        task, target_assignment = self.worker_pair()
        task_id = task['id']
        self.review(task_id, target_assignment, 'needs-rework', 'one correction remains')

        changed = coordination.load_task(self.repo, task_id)
        changed['deliverables'].append(_deliverable('api-contract-fix', 'src/contract.py'))
        changed['assignments'].append({
            'id': 'as-' + '1' * 16,
            'deliverable_id': 'api-contract-fix',
            'status': 'succeeded',
            'correction_of': {'task_id': task_id, 'assignment_id': target_assignment},
            'disposition': {
                'kind': 'incorporated',
                'evidence': 'corrected output explicitly reviewed',
                'at': time.time(),
            },
        })
        self.save(changed)

        # The original referenced deliverable remains blocked; a correction
        # child is never followed implicitly.
        self.assertEqual(self.blockers(task_id)['consumer'][0]['reason'], 'rework')

        self.set_dependencies(task_id, 'consumer', [
            {'kind': 'deliverable', 'value': 'api-contract-fix'},
        ])
        self.assertEqual(self.blockers(task_id), {})

    def test_finalized_accepted_worker_reacceptance_restores_freshness(self):
        task, target_assignment = self.worker_pair()
        task_id = task['id']
        self.review(task_id, target_assignment, 'incorporated', 'initial accepted review')

        changed = coordination.load_task(self.repo, task_id)
        row = next(row for row in changed['assignments'] if row['id'] == target_assignment)
        row['job_finalization'] = {
            'cancelled': False, 'discarded': False, 'evidence': 'job accepted earlier',
        }
        original_evidence = row['disposition']['evidence']
        self.save(changed)

        coordination.record_coordinator_event(
            self.repo, task_id, 'mutation_requested', ['src/contract.py'])
        self.assertEqual(self.blockers(task_id)['consumer'][0]['reason'], 'stale')

        coordination.use_result(
            self.repo, task_id, target_assignment, 'incorporated',
            'fresh explicit review after the edit')
        reloaded = coordination.load_task(self.repo, task_id)
        row = next(row for row in reloaded['assignments'] if row['id'] == target_assignment)
        self.assertEqual(row['disposition']['evidence'], original_evidence)
        self.assertTrue(any(event['event']['evidence'] == 'fresh explicit review after the edit'
                            for event in row.get('lessons_feedback', [])))
        self.assertEqual(self.blockers(task_id), {})

    def test_cancelled_or_discarded_worker_stays_blocked_despite_positive_disposition(self):
        task, target_assignment = self.worker_pair()
        task_id = task['id']
        self.review(task_id, target_assignment, 'incorporated', 'initial accepted review')

        changed = coordination.load_task(self.repo, task_id)
        row = next(row for row in changed['assignments'] if row['id'] == target_assignment)
        row['job_finalization'] = {
            'cancelled': True, 'discarded': True, 'evidence': 'explicitly discarded',
        }
        self.save(changed)

        self.assertEqual(self.blockers(task_id)['consumer'][0]['reason'], 'cancelled')
        with self.assertRaises(coordination.CoordinationError) as caught:
            coordination.use_result(
                self.repo, task_id, target_assignment, 'incorporated',
                'contradictory positive review')
        self.assertEqual(caught.exception.code, 73)

    def test_coordinator_and_native_result_recording_require_prerequisites(self):
        for executor in ('coordinator', 'native-agent'):
            with self.subTest(executor=executor):
                task = self.plan([
                    _deliverable('api-contract', 'src/contract.py'),
                    _deliverable('consumer', 'src/consumer.py', executor=executor),
                ])
                task_id = task['id']
                target_assignment = self.assignment(task_id, 'api-contract')['id']
                self.add_dependency(task_id, 'consumer', 'api-contract')

                with self.assertRaises(coordination.DependencyBlocked) as caught:
                    coordination.observe_coordinator_result(
                        self.repo, task_id, 'consumer', 'accepted',
                        'premature consumer acceptance')
                self.assertEqual(caught.exception.code, 75)

                self.review(task_id, target_assignment, 'incorporated', 'dependency accepted')
                coordination.observe_coordinator_result(
                    self.repo, task_id, 'consumer', 'accepted',
                    'consumer accepted after prerequisites')

    def test_command_and_path_checks_are_not_skipped_by_extra_fields(self):
        task = self.plan([_deliverable('api-contract', 'src/contract.py')])
        task_id = task['id']
        assignment_id = self.assignment(task_id, 'api-contract')['id']
        copy = SimpleNamespace(metadata={'base_head': task['base_head']}, path=self.repo)

        self.set_dependencies(task_id, 'api-contract', [
            {'kind': 'command', 'value': 'definitely-missing-dependency-command',
             'deliverable_id': 'api-contract'},
        ])
        with self.assertRaises(coordination.CoordinationError) as caught:
            coordination.ensure_assignment_ready(
                self.repo, task_id, assignment_id, copy, environment={})
        self.assertEqual(caught.exception.constraint_code, 'dependency_unavailable')
        self.assertIn('definitely-missing-dependency-command', str(caught.exception))

        self.set_dependencies(task_id, 'api-contract', [
            {'kind': 'path', 'value': 'missing-dependency-path.txt',
             'deliverable_id': 'api-contract'},
        ])
        with self.assertRaises(coordination.CoordinationError) as caught:
            coordination.ensure_assignment_ready(
                self.repo, task_id, assignment_id, copy, environment={})
        self.assertEqual(caught.exception.constraint_code, 'dependency_unavailable')
        self.assertIn('missing-dependency-path.txt', str(caught.exception))

        self.set_dependencies(task_id, 'api-contract', ['api-contract'])
        with self.assertRaises(coordination.CoordinationError) as caught:
            coordination.ensure_assignment_ready(
                self.repo, task_id, assignment_id, copy, environment={})
        self.assertEqual(caught.exception.code, 64)

    def test_ordering_edges_do_not_hide_command_guard_declarations(self):
        task = self.plan([
            _deliverable('api-contract', 'src/contract.py'),
            _deliverable('consumer', 'src/consumer.py'),
        ])
        task_id = task['id']
        command = os.path.basename(sys.executable)
        dependency_path = str((self.repo / 'a.py').resolve())
        self.set_dependencies(task_id, 'consumer', [
            {'kind': 'deliverable', 'value': 'api-contract'},
            {'kind': 'command', 'value': command,
             'deliverable_id': 'api-contract'},
            {'kind': 'path', 'value': dependency_path,
             'deliverable_id': 'api-contract'},
        ])
        consumer_assignment = self.assignment(task_id, 'consumer')['id']
        declarations = managed._guard_declarations(
            self.repo, task_id, consumer_assignment)
        self.assertEqual(
            [(row['kind'], row['value']) for row in declarations['dependencies']],
            [('command', command), ('path', dependency_path)])
        conditions = preparation_guard.declarative_conditions(
            self.repo, state=self.state, declarations=declarations)
        self.assertEqual(conditions.unknown, ())
        self.assertIsNotNone(conditions.fingerprint)


class AdmissionOrderingTests(DependencyCase):
    def test_unmet_dependency_is_refused_before_allocation_without_failure_history(self):
        task, target_assignment = self.worker_pair()
        task_id = task['id']
        consumer_assignment = self.assignment(task_id, 'consumer')['id']
        before = coordination._task_path(self.repo, task_id).read_bytes()

        with self.assertRaises(coordination.DependencyBlocked) as caught:
            coordination.register_launch_reservation(
                self.repo, task_id, consumer_assignment)
        self.assertEqual(caught.exception.code, 75)
        self.assertIn('api-contract', str(caught.exception))
        self.assertEqual(coordination._task_path(self.repo, task_id).read_bytes(), before)
        row = self.assignment(task_id, 'consumer')
        self.assertEqual(row['status'], 'planned')
        self.assertNotIn('error_kind', row)
        self.assertNotIn('failure_stage', row)
        self.assertNotIn('launch_reservation', row)

        self.review(task_id, target_assignment, 'incorporated', 'initial review accepted')
        reservation = coordination.register_launch_reservation(
            self.repo, task_id, consumer_assignment)
        coordination.record_coordinator_event(
            self.repo, task_id, 'mutation_requested', ['src/contract.py'])

        with self.assertRaises(coordination.DependencyBlocked):
            coordination.begin_launch_allocation(
                self.repo, task_id, consumer_assignment, reservation)
        row = self.assignment(task_id, 'consumer')
        self.assertEqual(row['status'], 'planned')
        self.assertNotEqual(row.get('launch_phase'), coordination.LAUNCH_PHASE_ALLOCATION)
        self.assertNotIn('error_kind', row)
        self.assertNotIn('failure_stage', row)

        self.review(task_id, target_assignment, 'incorporated', 'reaccepted before allocation')
        coordination.begin_launch_allocation(
            self.repo, task_id, consumer_assignment, reservation)
        self.assertEqual(
            self.assignment(task_id, 'consumer')['launch_phase'],
            coordination.LAUNCH_PHASE_ALLOCATION)

    def test_changes_after_allocation_fence_do_not_block_the_admitted_launch(self):
        task, target_assignment = self.worker_pair()
        task_id = task['id']
        consumer_assignment = self.assignment(task_id, 'consumer')['id']
        self.review(task_id, target_assignment, 'incorporated', 'accepted before allocation')
        reservation = coordination.register_launch_reservation(
            self.repo, task_id, consumer_assignment)
        coordination.begin_launch_allocation(
            self.repo, task_id, consumer_assignment, reservation)

        coordination.record_coordinator_event(
            self.repo, task_id, 'mutation_requested', ['src/contract.py'])
        self.assertEqual(self.blockers(task_id)['consumer'][0]['reason'], 'stale')

        # The admission point already passed; this launch keeps its admitted
        # state and the stale edge only affects a future launch.
        coordination.validate_assignment_start(
            self.repo, task_id, consumer_assignment)
        coordination.assignment_started(
            self.repo, task_id, consumer_assignment, '', 'codex', [])
        self.assertEqual(self.assignment(task_id, 'consumer')['status'], 'running')

    def test_resume_rechecks_acceptance_even_with_a_historical_allocation(self):
        task, producer = self.worker_pair()
        task_id = task['id']
        consumer = self.assignment(task_id, 'consumer')['id']
        self.review(task_id, producer)
        launch = coordination.register_launch_reservation(self.repo, task_id, consumer)
        coordination.begin_launch_allocation(self.repo, task_id, consumer, launch)
        self.mark_terminal(task_id, consumer, status='failed')
        coordination.record_coordinator_event(
            self.repo, task_id, 'mutation_requested', ['src/contract.py'])
        with self.assertRaises(coordination.DependencyBlocked):
            coordination.register_launch_reservation(self.repo, task_id, consumer, resume=True)
        self.review(task_id, producer)
        retry = coordination.register_launch_reservation(self.repo, task_id, consumer, resume=True)
        coordination.record_coordinator_event(
            self.repo, task_id, 'mutation_requested', ['src/contract.py'])
        with self.assertRaises(coordination.DependencyBlocked):
            coordination.begin_launch_allocation(self.repo, task_id, consumer, retry)
        coordination.release_launch_reservation(self.repo, task_id, consumer, retry)
        self.assertNotEqual(self.assignment(task_id, 'consumer').get('launch_reservation'), retry)

    def test_stale_while_queued_cleans_reservation_and_retry_succeeds(self):
        task, target_assignment = self.worker_pair()
        task_id = task['id']
        consumer_assignment = self.assignment(task_id, 'consumer')['id']
        self.review(task_id, target_assignment, 'incorporated', 'accepted before queueing')
        args = self.admission_args(task_id, consumer_assignment)

        first_polled = []

        def stale_wait(state, **options):
            first_polled.append(True)
            coordination.record_coordinator_event(
                self.repo, task_id, 'mutation_requested', ['src/contract.py'])
            options['validate'](started=False)
            raise AssertionError('validation should have refused the stale job')

        with mock.patch.object(worker, 'acquire_slot', side_effect=stale_wait):
            with self.assertRaises(worker.WorkerError) as caught:
                worker_admission.acquire(args, worker, root=self.repo)
        self.assertTrue(first_polled)
        self.assertEqual(caught.exception.code, 75)
        row = self.assignment(task_id, 'consumer')
        self.assertEqual(row['status'], 'planned')
        self.assertNotIn('launch_reservation', row)
        self.assertNotIn('error_kind', row)
        self.assertNotIn('failure_stage', row)

        self.review(task_id, target_assignment, 'incorporated',
                    'dependency reaccepted for retry')

        def ready_slot(state, **options):
            options['validate'](started=False)
            return os.open(os.devnull, os.O_RDONLY)

        with mock.patch.object(worker, 'acquire_slot', side_effect=ready_slot):
            slot = worker_admission.acquire(args, worker, root=self.repo)
        try:
            self.assertIsInstance(slot, int)
            row = self.assignment(task_id, 'consumer')
            self.assertEqual(row['queue_state'], 'ready')
            self.assertNotIn('error_kind', row)
            self.assertNotIn('failure_stage', row)
        finally:
            os.close(slot)
            worker_admission.release(args, root=self.repo)
        self.assertNotIn('launch_reservation', self.assignment(task_id, 'consumer'))

    def test_ordering_refusal_does_not_mark_preparation_failed(self):
        copy = SimpleNamespace(metadata={'status': 'ready'}, failed=mock.Mock())
        error = coordination.DependencyBlocked('blocked', [
            {'deliverable_id': 'api-contract', 'reason': 'pending'},
        ])
        with self.assertRaises(coordination.DependencyBlocked):
            with managed._preparation_status(copy):
                raise error
        copy.failed.assert_not_called()

    def test_managed_preallocation_admission_is_retryable_before_capacity(self):
        task, _target = self.worker_pair()
        task_id = task['id']
        consumer_assignment = self.assignment(task_id, 'consumer')['id']

        with self.assertRaises(coordination.DependencyBlocked) as caught:
            coordination.validate_assignment_start(
                self.repo, task_id, consumer_assignment)
        self.assertEqual(caught.exception.code, 75)
        self.assertIn('api-contract', str(caught.exception))

        changed = coordination.load_task(self.repo, task_id)
        row = next(row for row in changed['assignments']
                   if row['id'] == consumer_assignment)
        row.update(status='failed', disposition={
            'kind': 'needs-rework', 'evidence': 'resume after this review', 'at': time.time()})
        self.save(changed)
        with self.assertRaises(coordination.DependencyBlocked):
            coordination.validate_assignment_start(
                self.repo, task_id, consumer_assignment)

        args = self.admission_args(task_id, consumer_assignment, resume=True)
        with mock.patch.object(
                worker, 'acquire_slot',
                side_effect=AssertionError('capacity was reached before ordering')):
            with self.assertRaises(worker.WorkerError) as caught:
                worker_admission.acquire(args, worker, root=self.repo)
        self.assertEqual(caught.exception.code, 75)
        row = self.assignment(task_id, 'consumer')
        self.assertEqual(row['status'], 'failed')
        self.assertEqual(row['disposition']['kind'], 'needs-rework')
        self.assertNotIn('launch_reservation', row)

    def test_read_only_managed_entrypoint_checks_ordering(self):
        task = coordination.open_task(
            self.repo, session_id='deps-read-only', turn_id='1',
            prompt='review ordered deliverables', policy=self.policy(25, 'read-only'))
        task = coordination.plan_task(self.repo, task['id'], {
            'classification': 'substantial',
            'deliverables': [
                _deliverable('api-contract', 'src/contract.py', kind='review'),
                _deliverable('consumer', 'src/consumer.py', kind='review'),
            ],
        })
        self.add_dependency(task['id'], 'consumer', 'api-contract')
        consumer_assignment = self.assignment(task['id'], 'consumer')['id']
        with self.assertRaises(coordination.DependencyBlocked) as caught:
            coordination.validate_assignment_start(
                self.repo, task['id'], consumer_assignment)
        self.assertEqual(caught.exception.code, 75)
        self.assertIn('pending', str(caught.exception))

    def test_direct_worker_admission_is_retryable_before_capacity(self):
        task, _target = self.worker_pair()
        task_id = task['id']
        consumer_assignment = self.assignment(task_id, 'consumer')['id']
        args = self.admission_args(task_id, consumer_assignment)
        with mock.patch.object(
                worker, 'acquire_slot',
                side_effect=AssertionError('capacity was reached before ordering')):
            with self.assertRaises(worker.WorkerError) as caught:
                worker_admission.acquire(args, worker, root=self.repo)
        self.assertEqual(caught.exception.code, 75)
        self.assertIn('api-contract', caught.exception.message)
        row = self.assignment(task_id, 'consumer')
        self.assertEqual(row['status'], 'planned')
        self.assertNotIn('launch_reservation', row)
        self.assertNotIn('error_kind', row)
        self.assertNotIn('failure_stage', row)

    def test_native_dispatch_uses_current_acceptance_without_granting_scope(self):
        task = self.plan([
            _deliverable('api-contract', 'src/contract.py'),
            _deliverable('consumer', 'src/consumer.py', executor='native-agent'),
        ])
        task_id = task['id']
        target_assignment = self.assignment(task_id, 'api-contract')['id']
        self.add_dependency(task_id, 'consumer', 'api-contract')

        with self.assertRaises(coordination.DependencyBlocked) as caught:
            coordination.authorize_native_dispatch(
                self.repo, task_id, 'consumer', 'apply_patch', 'tool-pending')
        self.assertEqual(caught.exception.code, 75)
        item = next(item for item in coordination.load_task(
            self.repo, task_id)['deliverables'] if item['id'] == 'consumer')
        self.assertNotIn('native_dispatches', item)

        self.review(task_id, target_assignment, 'incorporated', 'dependency accepted')
        approved = coordination.authorize_native_dispatch(
            self.repo, task_id, 'consumer', 'apply_patch', 'tool-accepted')
        item = next(item for item in approved['deliverables'] if item['id'] == 'consumer')
        self.assertEqual(item['native_dispatches'][0]['tool_use_id'], 'tool-accepted')


class CoordinatorHookOrderingTests(DependencyCase):
    def test_coordinator_mutation_denied_only_when_every_authorizer_is_blocked(self):
        from codex_deepseek_team import coordinator_hooks, project

        project.attach(self.repo, coordinator='codex')
        task = coordination.open_task(
            self.repo, session_id='hook-order', turn_id='1',
            prompt='implement ordered deliverables', policy=self.policy(25))
        task = coordination.plan_task(self.repo, task['id'], {
            'classification': 'substantial',
            'deliverables': [
                _deliverable('api-contract', 'src/contract.py'),
                _deliverable('consumer', 'src/consumer.py', executor='coordinator'),
                _deliverable('consumer-alt', 'src/consumer.py', executor='coordinator'),
            ],
        })
        target_assignment = self.assignment(task['id'], 'api-contract')['id']
        self.add_dependency(task['id'], 'consumer', 'api-contract')
        payload = {
            'session_id': 'hook-order',
            'turn_id': '1',
            'cwd': str(self.repo),
            'hook_event_name': 'PreToolUse',
            'tool_name': 'Write',
            'tool_input': {'file_path': 'src/consumer.py', 'content': 'VALUE = 2\n'},
        }

        # consumer is blocked, but consumer-alt authorizes the same path.
        self.assertEqual(coordinator_hooks.handle(payload), {})

        changed = coordination.load_task(self.repo, task['id'])
        changed['deliverables'] = [item for item in changed['deliverables']
                                   if item['id'] != 'consumer-alt']
        self.save(changed)
        denied = coordinator_hooks.handle(payload)
        output = denied.get('hookSpecificOutput', {})
        self.assertEqual(output.get('permissionDecision'), 'deny')
        self.assertIn('api-contract', output.get('permissionDecisionReason', ''))
        self.assertIn('pending', output.get('permissionDecisionReason', ''))

        self.review(task['id'], target_assignment, 'incorporated',
                    'ordering dependency accepted')
        self.assertEqual(coordinator_hooks.handle(payload), {})
