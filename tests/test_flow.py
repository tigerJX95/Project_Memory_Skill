import hashlib
import json
import os
import py_compile
from pathlib import Path
from contextlib import closing
import sqlite3
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

cli = Path(__file__).resolve().parents[1] / 'scripts/project_memory.py'


class Flow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        folder = self.base / 'source/tests'
        folder.mkdir(parents=True)
        (folder / '__init__.py').touch()
        self.file = folder / 'test_case.py'
        self.file.write_text('import unittest\nclass Case(unittest.TestCase):\n def test_ok(self): pass\n')
        self.tasks = [dict(id=i, minimum=1, checks=['tests.test_case'], timeout=10) for i in 'ab']

    def call(self, mode, *args, code=0, env_overrides=None):
        (self.base/'q').write_text(json.dumps(dict(project='demo', attempts=2, tasks=self.tasks)))
        p = subprocess.run([sys.executable, '-B', str(cli), 'flow', mode, '--source', 'source',
                            '--queue', 'q', '--state', 'db', *args], cwd=self.base,
                           capture_output=True, text=True,
                           env=dict(os.environ, **(env_overrides or {})))
        self.assertEqual(p.returncode, code, p.stderr)
        return json.loads(p.stdout.splitlines()[-1]) if code == 0 else p.stderr

    def test_resume(self):
        self.call('plan')
        self.assertFalse((self.base/'db').exists())
        self.assertFalse(self.call('run','--limit','1')['complete'])
        self.assertEqual(self.call('status')['done'], ['a'])
        self.assertTrue(self.call('resume')['complete'])
        self.assertEqual(len(self.call('resume')['history']), 2)
        self.call('run', code=2)

    def alter(self, mutate):
        with closing(sqlite3.connect(self.base/'db')) as db, db:
            state = json.loads(db.execute('SELECT data FROM progress').fetchone()[0])
            mutate(state)
            db.execute('UPDATE progress SET data=?', (json.dumps(state),))

    def test_interrupted_attempt_remains_visible_and_blocks_resume(self):
        marker = self.base/'started'
        gate = self.base/'release-child'
        child_done = self.base/'child-done'
        self.file.write_text(
            "import time, unittest\nfrom pathlib import Path\nclass Case(unittest.TestCase):\n"
            " def test_ok(self):\n"
            f"  with Path({str(marker)!r}).open('a') as f: f.write('ran\\n')\n"
            f"  while not Path({str(gate)!r}).exists(): time.sleep(.02)\n"
            f"  Path({str(child_done)!r}).write_text('done')\n")
        for task in self.tasks:
            task['timeout'] = 30
        plan = self.call('plan', '--limit', '1')
        proc = subprocess.Popen([sys.executable, '-B', str(cli), 'flow', 'run',
                            '--source', 'source', '--queue', 'q', '--state', 'db',
                            '--limit', '1', '--expect-plan', plan['plan_token']],
                            cwd=self.base, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        def wait_for(path):
            end = time.monotonic() + 10
            while not path.exists() or not path.read_text():
                self.assertLess(time.monotonic(), end, f"Timed out waiting for {path.name}")
                time.sleep(.02)
        try:
            wait_for(marker)
            db = self.base/'db'
            before = db.read_bytes()
            before_mtime = db.stat().st_mtime_ns
            active_status = self.call('status')
            self.assertEqual(active_status['pending_attempt'], {'task':'a','attempt':1})
            self.assertTrue(active_status['resume_blocked'])
            self.assertFalse(active_status['complete'])
            self.assertIn('Executor active', self.call('resume',code=2))
            plan = self.call('settle')
            self.assertFalse(plan['write_performed'])
            self.assertIn('Executor active', self.call('settle','--expect-settlement',
                         plan['settlement_token'],'--processes-stopped',code=2))
            self.assertEqual(marker.read_text().splitlines(), ['ran'])
            proc.kill()
            proc.wait(timeout=10)
            gate.touch()
            wait_for(child_done)
            stopped_status = self.call('status')
            self.assertEqual(stopped_status['pending_attempt'], {'task':'a','attempt':1})
            self.assertEqual(stopped_status['history'], [])
            self.assertEqual(stopped_status['done'], [])
            self.assertEqual(stopped_status['attempts'], {})
            self.assertTrue(stopped_status['resume_blocked'])
            self.assertIn('Unresolved pending attempt', self.call('resume',code=2))
            self.assertEqual(marker.read_text().splitlines(), ['ran'])
            self.assertEqual(db.read_bytes(), before)
            self.assertEqual(db.stat().st_mtime_ns, before_mtime)
            # The original preview still matches, but only the now-stopped
            # fixture is eligible for explicit settlement. No test runs here.
            settled = self.call('settle','--expect-settlement',plan['settlement_token'],
                                '--processes-stopped')
            self.assertEqual(settled['history'],[{'task':'a','attempt':1,'ok':False,
                                                'result':'interrupted_unverified'}])
            self.assertEqual(marker.read_text().splitlines(),['ran'])
            self.assertFalse(settled['complete'])
            final = self.call('resume')
            self.assertEqual(final['attempts'],{'a':2,'b':1})
            self.assertTrue(final['complete'])
            self.assertEqual(marker.read_text().splitlines(),['ran','ran','ran'])
        finally:
            gate.touch()
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)

    def stale_fixture(self, target, marker, external_prefix=None):
        # Legitimate timestamp-based cache with same-size and same-mtime edit.
        before = ("import unittest\nfrom pathlib import Path\n"
                  "class Case(unittest.TestCase):\n def test_ok(self):\n"
                  f"  Path({str(marker)!r}).write_text('old')\n"
                  "  self.assertTrue(1)\n")
        after = before.replace("'old'", "'new'").replace("assertTrue(1)", "assertTrue(0)")
        self.assertEqual(len(before), len(after))
        target.write_text(before, encoding='utf-8')
        stamp = target.stat()
        dst = None
        if external_prefix is not None:
            dst = subprocess.check_output(
                [sys.executable,'-B','-X',f'pycache_prefix={external_prefix}',
                 '-c','import importlib.util,sys;print(importlib.util.cache_from_source(sys.argv[1]))',
                 str(target.resolve())], text=True).strip()
        cache = Path(py_compile.compile(str(target), cfile=dst, doraise=True,
                                       invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP))
        target.write_text(after, encoding='utf-8')
        os.utime(target, ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
        self.assertEqual(target.stat().st_size,stamp.st_size)
        return cache

    def test_stale_source_cache_does_not_report_false_pass(self):
        marker = self.base/'stale-marker'
        cache = self.stale_fixture(self.file,marker)
        saved = cache.read_bytes()
        source = self.file.read_bytes()
        plan = self.call('plan','--limit','1')
        result = self.call('run','--limit','1','--expect-plan',plan['plan_token'])
        self.assertFalse(result['complete'])
        self.assertFalse(result['history'][0]['ok'])
        self.assertEqual(result['history'][0]['result']['exit'],1)
        self.assertEqual(marker.read_text(),'new')
        self.assertEqual(cache.read_bytes(),saved)
        self.assertEqual(self.file.read_bytes(),source)

    def test_stale_cache_inserted_after_pause_does_not_accept_resume(self):
        marker = self.base/'stale-marker'
        target=self.file.with_name('test_stale.py')
        cache=self.stale_fixture(target,marker)
        saved=cache.read_bytes()
        cache.unlink()  # only the test fixture's own temporary compiled file
        self.tasks[1]['checks']=['tests.test_stale']
        plan=self.call('plan','--limit','1')
        first=self.call('run','--limit','1','--expect-plan',plan['plan_token'])
        self.assertEqual(first['done'],['a'])
        cache.write_bytes(saved)
        db=self.base/'db'
        before=db.read_bytes()
        mtime=db.stat().st_mtime_ns
        self.assertEqual(self.call('status')['done'],['a'])
        self.assertEqual(db.read_bytes(),before)
        self.assertEqual(db.stat().st_mtime_ns,mtime)
        final=self.call('resume','--limit','1')
        self.assertEqual(final['done'],['a'])
        self.assertFalse(final['complete'])
        self.assertFalse(final['history'][-1]['ok'])
        self.assertEqual(marker.read_text(),'new')
        self.assertEqual(cache.read_bytes(),saved)

    def test_inherited_external_cache_prefix_is_overridden(self):
        marker=self.base/'stale-marker'
        prefix=self.base/'external-cache'
        prefix.mkdir()
        cache=self.stale_fixture(self.file,marker,external_prefix=prefix)
        saved=cache.read_bytes()
        env={'PYTHONPYCACHEPREFIX':str(prefix)}
        plan=self.call('plan','--limit','1',env_overrides=env)
        self.assertIn('Plan changed',self.call('run','--limit','1','--expect-plan',
                      plan['plan_token'],code=2))
        self.assertFalse((self.base/'db').exists())
        result=self.call('run','--limit','1','--expect-plan',plan['plan_token'],
                         env_overrides=env)
        self.assertFalse(result['complete'])
        self.assertFalse(result['history'][0]['ok'])
        self.assertEqual(marker.read_text(),'new')
        self.assertEqual(cache.read_bytes(),saved)

    def test_checkpoint_rejects_identical_bytes_at_different_paths(self):
        marker = self.base / 'actual-source'
        self.file.write_text(
            "import unittest\nfrom pathlib import Path\n"
            "class Case(unittest.TestCase):\n def test_ok(self):\n"
            f"  with Path({str(marker)!r}).open('a') as f: "
            "f.write(str(Path.cwd()) + '\\n')\n", encoding='utf-8')
        # Windows temp paths may use 8.3 spelling, while Path.cwd()
        # returns the long canonical location used by the runner.
        source = (self.base / 'source').resolve()
        moved = self.base / 'identical checkout'
        def actual_sources():
            return [Path(line).resolve() for line in marker.read_text().splitlines()]
        shutil.copytree(source, moved)
        plan = self.call('plan','--limit','1')
        self.call('run','--limit','1','--expect-plan',plan['plan_token'])
        self.assertEqual(actual_sources(), [source])
        new_queue = self.base / 'copy queue'
        shutil.copyfile(self.base/'q', new_queue)
        db = self.base/'db'
        new_db = self.base/'cloned db'
        shutil.copyfile(db, new_db)
        (self.base/'cloned db.executor.lock').touch()
        checkpoint_bytes = db.read_bytes()
        checkpoint_mtime = db.stat().st_mtime_ns
        clone_mtime = new_db.stat().st_mtime_ns
        for args in (('--source',str(moved)), ('--queue',str(new_queue)),
                     ('--state',str(new_db))):
            for mode in ('status','resume','settle'):
                self.assertIn('Baseline changed', self.call(mode,*args,code=2))
                self.assertEqual(db.read_bytes(), checkpoint_bytes)
                self.assertEqual(db.stat().st_mtime_ns, checkpoint_mtime)
                self.assertEqual(new_db.read_bytes(), checkpoint_bytes)
                self.assertEqual(new_db.stat().st_mtime_ns, clone_mtime)
                self.assertEqual(actual_sources(), [source])
        # Equivalent absolute and relative spellings resolve to the reviewed
        # paths, so a true same-checkout resume retains settled history.
        final = self.call('resume','--source',str(source),
                          '--queue',str(self.base/'q'),'--state',str(db))
        self.assertTrue(final['complete'])
        self.assertEqual(final['attempts'], {'a':1,'b':1})
        self.assertEqual(actual_sources(), [source,source])
        self.assertEqual(new_db.read_bytes(), checkpoint_bytes)

    def test_timeout_keeps_pending_and_requires_settlement_before_retry(self):
        # First task finishes normally. Second task times out on attempt 1,
        # then can pass on the next separately authorized invocation.
        marker = self.base / 'slow-started'
        slow = self.file.with_name('test_slow.py')
        slow.write_text(
            "import time, unittest\nfrom pathlib import Path\n"
            "class Case(unittest.TestCase):\n def test_slow(self):\n"
            f"  p = Path({str(marker)!r})\n"
            "  first = not p.exists()\n"
            "  with p.open('a') as f: f.write('ran\\n')\n"
            "  if first: time.sleep(30)\n", encoding='utf-8')
        self.tasks[1].update(checks=['tests.test_slow'], timeout=3)
        plan = self.call('plan')
        self.assertIn('Test timed out; attempt remains unresolved',
                      self.call('run','--expect-plan',plan['plan_token'],code=2))
        db = self.base / 'db'
        before = db.read_bytes()
        mtime = db.stat().st_mtime_ns
        status = self.call('status')
        self.assertEqual(status['done'], ['a'])
        self.assertEqual(status['attempts'], {'a':1})
        self.assertEqual(status['pending_attempt'], {'task':'b','attempt':1})
        self.assertTrue(status['resume_blocked'])
        self.assertFalse(status['complete'])
        self.assertFalse(status['attempt_budget_exhausted'])
        self.assertEqual(len(status['history']), 1)
        self.assertEqual(marker.read_text().splitlines(), ['ran'])
        self.assertIn('Unresolved pending attempt', self.call('resume',code=2))
        preview = self.call('settle')
        self.assertEqual(preview['remaining_attempts_after'], 1)
        self.assertFalse(preview['write_performed'])
        self.assertFalse(preview['execution_performed'])
        self.assertEqual(db.read_bytes(), before)
        self.assertEqual(db.stat().st_mtime_ns, mtime)
        self.assertEqual(marker.read_text().splitlines(), ['ran'])
        # This isolated test spawns no descendants. subprocess.run has waited
        # for the timed-out direct child, so settlement is safe here.
        settled = self.call('settle','--expect-settlement',preview['settlement_token'],
                            '--processes-stopped')
        self.assertEqual(settled['done'], ['a'])
        self.assertEqual(settled['history'][1],
                         {'task':'b','attempt':1,'ok':False,'result':'interrupted_unverified'})
        self.assertEqual(marker.read_text().splitlines(), ['ran'])
        final = self.call('resume')
        self.assertTrue(final['complete'])
        self.assertEqual(final['attempts'], {'a':1,'b':2})
        self.assertEqual(marker.read_text().splitlines(), ['ran','ran'])

    def test_timeout_on_limited_run_leaves_pending_even_at_limit(self):
        self.file.write_text(
            "import time, unittest\nclass Case(unittest.TestCase):\n"
            " def test_ok(self): time.sleep(30)\n")
        self.tasks[0]['timeout'] = 2
        plan = self.call('plan','--limit','1')
        self.assertIn('Test timed out',
                      self.call('run','--limit','1','--expect-plan',plan['plan_token'],code=2))
        status = self.call('status')
        self.assertEqual(status['pending_attempt'], {'task':'a','attempt':1})
        self.assertEqual(status['history'], [])
        self.assertFalse(status['complete'])
        self.assertTrue(status['resume_blocked'])

    def test_pending_marker_wrong_task_or_attempt_rejected(self):
        self.call('run','--limit','1')
        for bad in ({'task':'a','attempt':2}, {'task':'b','attempt':2},
                    {'task':'b','attempt':True}, {'task':'b'}, 'pending'):
            self.alter(lambda s: s.update(pending_attempt=bad))
            before = (self.base/'db').read_bytes()
            for mode in ('status','resume'):
                self.assertIn('Invalid pending attempt', self.call(mode,code=2))
            self.assertEqual((self.base/'db').read_bytes(), before)

    def test_valid_current_pending_blocks_without_writes(self):
        self.call('run','--limit','1')
        self.alter(lambda s: s.update(pending_attempt={'task':'b','attempt':1}))
        before = (self.base/'db').read_bytes()
        result = self.call('status')
        self.assertEqual(result['done'],['a'])
        self.assertTrue(result['resume_blocked'])
        self.assertFalse(result['complete'])
        self.assertIn('Unresolved pending attempt',self.call('resume',code=2))
        self.assertEqual((self.base/'db').read_bytes(), before)

    def test_settle_consumes_budget_preserves_history_and_requires_separate_resume(self):
        self.call('run','--limit','1')
        self.alter(lambda s: s.update(pending_attempt={'task':'b','attempt':1}))
        db = self.base/'db'
        before = db.read_bytes()
        old_mtime = db.stat().st_mtime_ns
        preview = self.call('settle')
        self.assertEqual(preview['action'],'settlement_preview')
        self.assertEqual(preview['remaining_attempts_after'],1)
        self.assertFalse(preview['write_performed'])
        self.assertFalse(preview['execution_performed'])
        token = preview['settlement_token']
        self.assertIn('--processes-stopped', self.call('settle','--expect-settlement',token,code=2))
        self.assertIn('Settlement changed', self.call('settle','--expect-settlement','0'*64,
                                                     '--processes-stopped',code=2))
        self.assertEqual(db.read_bytes(),before)
        self.assertEqual(db.stat().st_mtime_ns,old_mtime)
        result = self.call('settle','--expect-settlement',token,'--processes-stopped')
        self.assertEqual(result['action'],'settled_interrupted')
        self.assertTrue(result['write_performed'])
        self.assertFalse(result['execution_performed'])
        self.assertEqual(result['done'],['a'])
        self.assertEqual(result['attempts'],{'a':1,'b':1})
        self.assertEqual(result['history'][-1],{'task':'b','attempt':1,'ok':False,
                                             'result':'interrupted_unverified'})
        self.assertIsNone(result['pending_attempt'])
        self.assertFalse(result['resume_blocked'])
        self.assertFalse(result['complete'])
        after = db.read_bytes()
        self.assertIn('No unresolved pending attempt', self.call('settle','--expect-settlement',
                           token,'--processes-stopped',code=2))
        self.assertEqual(db.read_bytes(),after)
        final = self.call('resume')
        self.assertTrue(final['complete'])
        self.assertEqual(final['attempts'],{'a':1,'b':2})
        self.assertEqual(final['history'][1]['result'],'interrupted_unverified')
        self.assertEqual(final['history'][2]['attempt'],2)

    def test_settlement_exhausts_budget_without_accepting(self):
        # Limit of one is represented by a pending first attempt in a
        # real run's checkpoint; reuse existing queue attempt budget=2
        # and settle the pending second attempt after a recorded failure.
        self.tasks[0]['minimum']=2
        self.call('run','--limit','1')
        self.alter(lambda s: s.update(pending_attempt={'task':'a','attempt':2}))
        preview = self.call('settle')
        self.assertEqual(preview['remaining_attempts_after'],0)
        result = self.call('settle','--expect-settlement',preview['settlement_token'],'--processes-stopped')
        self.assertTrue(result['attempt_budget_exhausted'])
        self.assertTrue(result['resume_blocked'])
        self.assertFalse(result['complete'])
        self.assertEqual(result['done'],[])
        before=(self.base/'db').read_bytes()
        self.assertIn('Attempt limit',self.call('resume',code=2))
        self.assertEqual((self.base/'db').read_bytes(),before)

    def test_settlement_token_binds_checkpoint_and_path(self):
        self.call('run','--limit','1')
        self.alter(lambda s: s.update(pending_attempt={'task':'b','attempt':1}))
        token=self.call('settle')['settlement_token']
        source=self.base/'db'
        copy=self.base/'another.db'
        copy.write_bytes(source.read_bytes())
        before=source.read_bytes()
        copy_mtime=copy.stat().st_mtime_ns
        # The relocated pending checkpoint must now fail on baseline identity
        # before token validation or any lock creation, including preview.
        for mode in ('status','settle'):
            self.assertIn('Baseline changed', self.call(mode,'--state','another.db',code=2))
        self.assertIn('Baseline changed', self.call('settle','--state','another.db',
                                    '--expect-settlement',token,'--processes-stopped',code=2))
        self.assertFalse((self.base/'another.db.executor.lock').exists())
        self.assertEqual(copy.read_bytes(),before)
        self.assertEqual(copy.stat().st_mtime_ns,copy_mtime)
        self.assertEqual(source.read_bytes(),before)
        self.tasks[1]['timeout']=11
        self.assertIn('Baseline changed',self.call('settle','--expect-settlement',token,
                                                   '--processes-stopped',code=2))
        self.assertEqual(source.read_bytes(),before)

    def test_settlement_rejects_changed_logical_checkpoint_under_same_baseline(self):
        self.call('run','--limit','1')
        self.alter(lambda s: s.update(pending_attempt={'task':'b','attempt':1}))
        token=self.call('settle')['settlement_token']
        def changed(s):
            s['attempts']['b']=1
            s['history'].append({'task':'b','attempt':1,'ok':False,'result':'timeout'})
            s['pending_attempt']={'task':'b','attempt':2}
        self.alter(changed)
        before=(self.base/'db').read_bytes()
        self.assertIn('Settlement changed',self.call('settle','--expect-settlement',token,
                                                      '--processes-stopped',code=2))
        self.assertEqual((self.base/'db').read_bytes(),before)
        self.assertEqual(self.call('status')['pending_attempt'],{'task':'b','attempt':2})

    def test_settlement_preview_no_write_and_bad_flags(self):
        self.call('run','--limit','1')
        self.assertIn('No unresolved pending attempt',self.call('settle',code=2))
        self.assertIn('--limit',self.call('settle','--limit','1',code=2))
        self.assertIn('--expect-settlement',self.call('resume','--expect-settlement','0'*64,
                                                      '--processes-stopped',code=2))
        self.assertIn('--processes-stopped',self.call('settle','--processes-stopped',code=2))

    def test_missing_or_invalid_executor_lock_fails_closed(self):
        self.call('run','--limit','1')
        db=self.base/'db'
        lock=self.base/'db.executor.lock'
        before=db.read_bytes()
        self.assertTrue(lock.is_file())
        lock.unlink()
        self.assertIn('No such file', self.call('resume',code=2))
        self.assertEqual(db.read_bytes(),before)
        self.assertFalse(lock.exists())
        self.assertEqual(self.call('status')['done'],['a'])
        lock.write_bytes(b'unrelated')
        self.assertIn('Invalid executor lock',self.call('resume',code=2))
        self.assertEqual(lock.read_bytes(),b'unrelated')
        self.assertEqual(db.read_bytes(),before)

    def test_plan_does_not_create_executor_lock(self):
        self.call('plan')
        self.assertFalse((self.base/'db').exists())
        self.assertFalse((self.base/'db.executor.lock').exists())

    def test_pending_after_completion_is_inconsistent(self):
        self.call('run')
        self.alter(lambda s: s.update(pending_attempt={'task':'b','attempt':2}))
        self.assertIn('Invalid pending attempt',self.call('status',code=2))

    def test_normal_attempt_clears_pending_and_can_resume(self):
        result = self.call('run','--limit','1')
        self.assertIsNone(result['pending_attempt'])
        self.assertFalse(result['resume_blocked'])
        final = self.call('resume')
        self.assertTrue(final['complete'])
        self.assertIsNone(final['pending_attempt'])
        self.assertFalse(final['resume_blocked'])

    def test_duplicate_done_cannot_complete(self):
        self.call('run','--limit','1')
        self.alter(lambda s: s.update(done=['a','a']))
        for mode in ('status','resume'):
            self.assertIn('Invalid checkpoint totals', self.call(mode,code=2))

    def test_missing_history_cannot_complete(self):
        self.call('run','--limit','1')
        self.alter(lambda s: s.update(history=[]))
        self.assertIn('Invalid checkpoint totals', self.call('status',code=2))

    def test_wrong_project_rejected(self):
        self.call('run','--limit','1')
        self.alter(lambda s: s.update(project='another'))
        self.assertIn('Invalid checkpoint project', self.call('resume',code=2))

    def test_wrong_task_rejected(self):
        self.call('run','--limit','1')
        self.alter(lambda s: s['history'][0].update(task='b'))
        self.assertIn('Invalid checkpoint attempt sequence', self.call('resume',code=2))

    def test_insufficient_result_rejected(self):
        self.call('run','--limit','1')
        self.alter(lambda s: s['history'][0]['result'].update(passed=0))
        self.assertIn('Invalid checkpoint acceptance', self.call('status',code=2))

    def test_duplicate_attempt_rejected(self):
        self.call('run','--limit','1')
        self.alter(lambda s: s['history'].append(s['history'][0]))
        self.assertIn('Invalid checkpoint attempt sequence', self.call('status',code=2))

    def test_duplicate_db_row_rejected(self):
        self.call('run','--limit','1')
        with closing(sqlite3.connect(self.base/'db')) as db, db:
            db.execute('INSERT INTO progress SELECT data FROM progress')
        self.assertIn('Invalid checkpoint row count', self.call('status',code=2))

    def test_status_does_not_change_state(self):
        self.call('run','--limit','1')
        before = (self.base/'db').read_bytes()
        self.assertEqual(self.call('status')['done'], ['a'])
        self.assertEqual((self.base/'db').read_bytes(), before)

    def test_approved_plan_runs_only_once(self):
        token = self.call('plan')['plan_token']
        self.assertFalse((self.base/'db').exists())
        result = self.call('run','--limit','1','--expect-plan',token)
        self.assertTrue(result['plan_verified'])
        self.assertEqual(result['done'], ['a'])
        self.assertFalse(result['complete'])
        self.assertTrue(self.call('resume')['complete'])

    def test_limited_plan_must_keep_limit(self):
        plan = self.call('plan','--limit','1')
        self.assertEqual(plan['max_attempts_this_run'], 1)
        token = plan['plan_token']
        self.assertFalse((self.base/'db').exists())
        self.assertIn('Plan changed', self.call('run','--expect-plan',token,code=2))
        self.assertFalse((self.base/'db').exists())
        self.assertIn('Plan changed', self.call('run','--limit','2','--expect-plan',token,code=2))
        self.assertFalse((self.base/'db').exists())
        result = self.call('run','--limit','1','--expect-plan',token)
        self.assertTrue(result['plan_verified'])
        self.assertEqual(result['done'], ['a'])
        self.assertFalse(result['complete'])
        self.assertEqual(len(result['history']), 1)

    def test_limited_preview_rejects_different_smaller_limit(self):
        token = self.call('plan','--limit','2')['plan_token']
        self.assertIn('Plan changed', self.call('run','--limit','1','--expect-plan',token,code=2))
        self.assertFalse((self.base/'db').exists())

    def test_unrestricted_plan_supports_partial_or_full_run(self):
        plan = self.call('plan')
        self.assertIsNone(plan['max_attempts_this_run'])
        result = self.call('run','--expect-plan',plan['plan_token'])
        self.assertTrue(result['plan_verified'])
        self.assertTrue(result['complete'])

    def dependency_fixture(self):
        for name in ("approved", "changed"):
            folder = self.base / name
            folder.mkdir()
            (folder / "pm_flow_fixture_dependency.py").write_text(f"LABEL = {name!r}\n")
        marker = self.base / "executed.txt"
        self.file.write_text(
            "import unittest\nfrom pathlib import Path\n"
            "from pm_flow_fixture_dependency import LABEL\n"
            "class Case(unittest.TestCase):\n"
            " def test_ok(self):\n"
            f"  with Path({str(marker)!r}).open('a') as f: f.write(LABEL+'\\n')\n"
        )
        return marker

    def test_pythonpath_change_invalidates_plan_before_writes(self):
        marker = self.dependency_fixture()
        approved = {"PYTHONPATH": str(self.base / "approved")}
        changed = {"PYTHONPATH": str(self.base / "changed")}
        plan = self.call('plan', env_overrides=approved)
        self.assertIn("PYTHONPATH", plan["environment_keys_checked"])
        self.assertNotIn(approved["PYTHONPATH"], json.dumps(plan))
        self.assertIn('Plan changed', self.call('run','--expect-plan',plan['plan_token'],
                                             env_overrides=changed,code=2))
        self.assertFalse((self.base/'db').exists())
        self.assertFalse(marker.exists())
        result = self.call('run','--limit','1','--expect-plan',plan['plan_token'],
                           env_overrides=approved)
        self.assertTrue(result['plan_verified'])
        self.assertEqual(marker.read_text().splitlines(), ['approved'])

    def test_pythonpath_change_invalidates_status_and_resume(self):
        marker = self.dependency_fixture()
        approved = {"PYTHONPATH": str(self.base / "approved")}
        changed = {"PYTHONPATH": str(self.base / "changed")}
        self.call('run','--limit','1',env_overrides=approved)
        before = (self.base/'db').read_bytes()
        for mode in ('status','resume'):
            self.assertIn('Baseline changed', self.call(mode,env_overrides=changed,code=2))
            self.assertEqual((self.base/'db').read_bytes(), before)
            self.assertEqual(marker.read_text().splitlines(), ['approved'])
        self.assertTrue(self.call('resume',env_overrides=approved)['complete'])
        self.assertEqual(marker.read_text().splitlines(), ['approved','approved'])

    def test_dependency_bytes_change_invalidates_approved_plan(self):
        marker = self.dependency_fixture()
        dep = self.base / "approved/pm_flow_fixture_dependency.py"
        env = {"PYTHONPATH": str(dep.parent)}
        args = ("--dependency-evidence", str(dep))
        original = dep.read_bytes()
        plan = self.call('plan', '--limit', '1', *args, env_overrides=env)
        self.assertEqual(plan["dependency_evidence"], [
            {"path": str(dep.resolve()), "sha256": hashlib.sha256(original).hexdigest()}])
        self.assertNotIn("LABEL = ", json.dumps(plan))
        dep.write_text("LABEL = 'changed'\n")
        self.assertIn('Plan changed', self.call('run', '--limit', '1', *args,
                        '--expect-plan', plan['plan_token'], env_overrides=env, code=2))
        self.assertFalse((self.base/'db').exists())
        self.assertFalse(marker.exists())
        dep.write_bytes(original)
        self.assertTrue(self.call('run', '--limit', '1', *args,
                        '--expect-plan', plan['plan_token'], env_overrides=env)['plan_verified'])
        self.assertEqual(marker.read_text().splitlines(), ['approved'])

    def test_dependency_bytes_change_or_omission_invalidates_checkpoint(self):
        marker = self.dependency_fixture()
        dep = self.base / "approved/pm_flow_fixture_dependency.py"
        env = {"PYTHONPATH": str(dep.parent)}
        args = ('--dependency-evidence', str(dep))
        original = dep.read_bytes()
        self.call('run', '--limit', '1', *args, env_overrides=env)
        db = self.base/'db'
        before = db.read_bytes()
        dep.write_text("LABEL = 'changed'\n")
        for mode in ('status', 'resume'):
            self.assertIn('Baseline changed', self.call(mode, *args, env_overrides=env, code=2))
            self.assertIn('Baseline changed', self.call(mode, env_overrides=env, code=2))
            self.assertEqual(db.read_bytes(), before)
            self.assertEqual(marker.read_text().splitlines(), ['approved'])
        dep.write_bytes(original)
        self.assertTrue(self.call('resume', *args, env_overrides=env)['complete'])
        self.assertEqual(marker.read_text().splitlines(), ['approved', 'approved'])

    def test_dependency_file_identity_and_order(self):
        first = self.base/'first dependency.txt'
        second = self.base/'other dependency.txt'
        first.write_text('same bytes')
        second.write_bytes(first.read_bytes())
        a = ('--dependency-evidence', str(first))
        b = ('--dependency-evidence', str(second))
        plan = self.call('plan', *a, *b)
        self.assertEqual(plan['plan_token'], self.call('plan', *b, *a)['plan_token'])
        single = self.call('plan', *a)
        self.assertNotEqual(single['plan_token'], self.call('plan', *b)['plan_token'])
        self.assertIn('Plan changed', self.call('run', *b, '--expect-plan',
                                               single['plan_token'], code=2))
        self.assertIn('Plan changed', self.call('run', '--expect-plan',
                                               single['plan_token'], code=2))
        self.assertFalse((self.base/'db').exists())

    def test_dependency_evidence_rejects_invalid_selection(self):
        first = self.base/'dep.txt'
        first.write_text('file')
        args = ('--dependency-evidence', str(first))
        self.assertIn('Duplicate dependency evidence', self.call('plan', *args, *args, code=2))
        self.assertIn('regular file', self.call('plan', '--dependency-evidence', str(self.base), code=2))
        self.call('plan', '--dependency-evidence', 'missing.txt', code=2)
        self.assertIn('Too many dependency evidence', self.call('plan', *(args*33), code=2))
        with first.open('wb') as f:
            f.truncate(16*1024*1024+1)
        self.assertIn('size limit', self.call('plan', *args, code=2))
        self.assertFalse((self.base/'db').exists())

    def test_dependency_evidence_state_cannot_be_selected(self):
        self.call('run','--limit','1')
        before = (self.base/'db').read_bytes()
        self.assertIn('state file used as evidence', self.call('status', '--dependency-evidence',
                                                               'db', code=2))
        self.assertEqual((self.base/'db').read_bytes(), before)

    def test_dependency_evidence_changed_during_test_not_accepted(self):
        dep = self.base/'external evidence.txt'
        dep.write_text('approved')
        self.file.write_text(
            "import unittest\nfrom pathlib import Path\nclass Case(unittest.TestCase):\n"
            f" def test_ok(self): Path({str(dep)!r}).write_text('changed')\n")
        args = ('--dependency-evidence', str(dep))
        plan = self.call('plan', *args)
        self.assertIn('Inputs changed during test', self.call('run', *args,
                         '--expect-plan', plan['plan_token'], code=2))
        with closing(sqlite3.connect(self.base/'db')) as db:
            state = json.loads(db.execute('SELECT data FROM progress').fetchone()[0])
        self.assertEqual(state['done'], [])
        self.assertEqual(state['history'], [])
        self.assertEqual(state['pending_attempt'], {'task':'a','attempt':1})
        self.assertIn('Baseline changed', self.call('status', *args, code=2))

    def test_no_dependency_evidence_default_is_empty(self):
        plan = self.call('plan')
        self.assertEqual(plan["dependency_evidence"], [])
        self.assertTrue(self.call('run', '--expect-plan', plan['plan_token'])['complete'])

    def test_unrelated_environment_value_not_collected(self):
        name = 'PM_FAKE_UNRELATED_CREDENTIAL'
        a = self.call('plan',env_overrides={name:'fictional-private-value-A'})
        b = self.call('plan',env_overrides={name:'fictional-private-value-B'})
        self.assertEqual(a['plan_token'], b['plan_token'])
        self.assertNotIn(name,a['environment_keys_checked'])
        self.assertNotIn('fictional-private-value',json.dumps(a))
        self.assertFalse((self.base/'db').exists())
        self.assertNotIn('fictional-private-value',json.dumps(b))

    def test_changed_queue_rejects_approved_plan(self):
        token = self.call('plan')['plan_token']
        self.tasks[0]['timeout'] = 11
        self.assertIn('Plan changed', self.call('run','--expect-plan',token,code=2))
        self.assertFalse((self.base/'db').exists())

    def test_changed_source_rejects_approved_plan(self):
        token = self.call('plan')['plan_token']
        self.file.write_text(self.file.read_text()+'# changed\n')
        self.assertIn('Plan changed', self.call('run','--expect-plan',token,code=2))
        self.assertFalse((self.base/'db').exists())

    def test_changed_state_path_rejects_approved_plan(self):
        token = self.call('plan')['plan_token']
        self.assertIn('Plan changed', self.call('run','--state','another.db','--expect-plan',token,code=2))
        self.assertFalse((self.base/'db').exists())
        self.assertFalse((self.base/'another.db').exists())

    def test_changed_queue_path_rejects_approved_plan(self):
        token = self.call('plan')['plan_token']
        (self.base/'another-q').write_bytes((self.base/'q').read_bytes())
        self.assertIn('Plan changed', self.call('run','--queue','another-q','--expect-plan',token,code=2))
        self.assertFalse((self.base/'db').exists())

    def test_invalid_or_misplaced_plan_token(self):
        self.assertIn('--expect-plan', self.call('run','--expect-plan','bad',code=2))
        token = self.call('plan')['plan_token']
        self.assertIn('--expect-plan', self.call('plan','--expect-plan',token,code=2))
        self.assertFalse((self.base/'db').exists())

    def test_direct_legacy_run_not_plan_verified(self):
        result = self.call('run','--limit','1')
        self.assertFalse(result['plan_verified'])
        self.assertFalse(result['complete'])

    def test_changed(self):
        self.call('run','--limit','1')
        self.file.write_text('')
        self.assertIn('Baseline changed', self.call('resume',code=2))

    def test_budget(self):
        self.tasks[0]['minimum'] = 2
        self.call('run',code=2)
        self.assertIn('Attempt limit',self.call('resume',code=2))
        self.assertEqual(self.call('status')['done'], [])

    def test_reject(self):
        self.tasks[0]['checks'] = ['echo hi']
        self.call('run',code=2)
        self.assertFalse((self.base/'db').exists())

    def test_skip(self):
        self.file.write_text(self.file.read_text().replace('pass','self.skipTest("skip")'))
        self.call('run',code=2)
        self.assertFalse(self.call('status')['complete'])


if __name__ == '__main__':
    unittest.main()
